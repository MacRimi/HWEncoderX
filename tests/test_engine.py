import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from hwencoderx.engine import Engine, DEFAULTS
from hwencoderx import hdr, media, metadata, perceptual

GPU = {'ready': True, 'backends': [{'id': 'nvenc', 'codecs': ['hevc', 'h264']}], 'libplacebo': True}
INFO = {'duration': 10, 'video_index': 0, 'hdr': 'SDR', 'dv_profile': None, 'streams': [
    {'codec_type': 'video', 'codec_name': 'h264'}, {'codec_type': 'audio', 'codec_name': 'aac'},
    {'codec_type': 'subtitle', 'codec_name': 'subrip'}]}


class QueueTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.source = self.base / 'input'
        self.source.mkdir()
        self.file = self.source / 'movie.mkv'
        self.file.write_bytes(b'video')
        os.utime(self.file, (time.time()-60, time.time()-60))
        self.e = Engine(self.base/'config', self.source, self.base/'output')
        self.e.gpu = GPU.copy()

    def tearDown(self):
        self.e.db.close()
        self.temp.cleanup()

    def test_recheck_exposes_progress_and_prevents_overlapping_checks(self):
        def detect(report):
            report({'total': 1})
            report({'id': 'probe', 'label': 'Test', 'state': 'running'})
            snapshot = self.e.gpu_check_snapshot()
            self.assertEqual(snapshot['state'], 'running')
            self.assertEqual(snapshot['completed'], 0)
            with self.assertRaisesRegex(ValueError, 'GPU queden libres'):
                self.e.recheck_gpu()
            report({'id': 'probe', 'state': 'supported'})
            return {**GPU, 'device_count': 1}
        with patch.object(media, 'detect_gpu', side_effect=detect):
            self.e.recheck_gpu()
        snapshot = self.e.gpu_check_snapshot()
        self.assertEqual(snapshot['state'], 'completed')
        self.assertEqual(snapshot['completed'], 1)
        self.assertEqual(snapshot['device_count'], 1)
        self.assertFalse(self.e.checking_gpu)

    def test_completed_history_is_paginated_beyond_recent_jobs(self):
        rows = [(str(i), str(i), f'video-{i}.mkv', 'completed', i, 1000+i, '{}') for i in range(325)]
        self.e.db.executemany('INSERT INTO jobs(id,fingerprint,source,state,created,finished,settings) VALUES(?,?,?,?,?,?,?)', rows)
        self.e.db.execute("INSERT INTO jobs(id,fingerprint,source,state,created,settings) VALUES('pending','pending','pending.mkv','queued',2000,'{}')")
        self.e.db.commit()
        first = self.e.completed_page(1)
        self.assertEqual(first['total'],325)
        self.assertEqual(first['pages'],33)
        self.assertEqual(len(first['items']),10)
        self.assertEqual(first['items'][0]['source'],'video-324.mkv')
        last = self.e.completed_page(99)
        self.assertEqual(last['page'],33)
        self.assertEqual(len(last['items']),5)
        self.assertEqual(last['items'][-1]['source'],'video-0.mkv')
        self.assertEqual(self.e.job_counts(), {'completed':325, 'queued':1})

    def test_all_job_tabs_are_paginated_independently_of_recent_jobs(self):
        rows = []
        for state, count in [('running', 2), ('queued', 19), ('failed', 13), ('cancelled', 12), ('interrupted', 1), ('skipped', 22), ('completed', 325)]:
            for i in range(count):
                ident = f'{state}-{i}'
                rows.append((ident, ident, ident+'.mkv', state, len(rows), len(rows)+1000, '{}'))
        self.e.db.executemany('INSERT INTO jobs(id,fingerprint,source,state,created,finished,settings) VALUES(?,?,?,?,?,?,?)', rows)
        self.e.db.commit()
        for tab, expected in [('active',21), ('failed',26), ('skipped',22), ('completed',325)]:
            first = self.e.job_page(tab, 1)
            self.assertEqual(first['total'], expected)
            pages = [self.e.job_page(tab, n) for n in range(1, first['pages']+1)]
            self.assertTrue(all(len(page['items']) <= 10 for page in pages))
            ids = [job['id'] for page in pages for job in page['items']]
            self.assertEqual(len(set(ids)), expected)
            self.assertEqual(len(ids), expected)
            self.assertEqual(self.e.job_page(tab, 999)['page'], first['pages'])
        active = self.e.job_page('active', 1)['items']
        self.assertEqual([j['state'] for j in active[:2]], ['running','running'])
        self.assertEqual(active[2]['id'], 'queued-0')
        incidents = self.e.job_page('failed', 1)['items']
        self.assertEqual(incidents[0]['state'], 'interrupted')
        self.assertTrue(all(j['state'] in ('failed','cancelled','interrupted') for j in incidents))

    def test_failed_complete_gpu_probe_queues_another_route_without_starting_ffmpeg(self):
        ident = self.e.enqueue('movie.mkv')
        job = dict(self.e.db.execute('SELECT * FROM jobs WHERE id=?', (ident,)).fetchone())
        engine = GPU['backends'][0]
        with patch.object(media, 'probe', return_value=INFO), patch.object(media, 'probe_gpu_plan', side_effect=ValueError('unsupported hardware decoder')), patch.object(media, 'probe_engine'), patch('hwencoderx.engine.subprocess.Popen') as start:
            self.e.execute(job, engine)
        start.assert_not_called()
        self.assertEqual(self.e.jobs()[0]['state'], 'queued')
        self.assertIn((media.gpu_id(engine),'nvenc'), self.e.route_failures[ident])
        self.e.dispatch_once()
        self.assertEqual(self.e.jobs()[0]['state'], 'failed')
        self.assertIn('Ninguna GPU supera', self.e.jobs()[0]['detail'])

    def test_queued_video_waits_for_gpu_after_restart(self):
        ident = self.e.enqueue('movie.mkv')
        self.e.gpu = {'ready': False, 'error': 'GPU required'}
        self.e.dispatch_once()
        self.assertEqual(self.e.jobs()[0]['state'], 'queued')
        self.e.gpu = GPU
        with patch('threading.Thread.start'):
            self.e.dispatch_once()
        self.assertIn(ident, self.e.active)

    def test_no_gpu_no_enqueue(self):
        self.e.gpu = {'ready': False, 'error': 'GPU required'}
        with self.assertRaisesRegex(ValueError, 'GPU required'):
            self.e.scan()
        self.assertEqual(self.e.jobs(), [])

    def test_deduplicate_and_keep_profile_snapshot(self):
        ident = self.e.enqueue('movie.mkv')
        self.e.configure({'codec': 'h264'})
        self.assertIsNone(self.e.enqueue('movie.mkv'))
        self.assertEqual(self.e.jobs()[0]['settings']['codec'], 'hevc')
        self.e.cancel(ident)
        self.e.retry(ident)
        self.assertEqual(self.e.jobs()[0]['settings']['codec'], 'h264')

    def test_manual_add_retries_cancelled_job_but_scan_does_not(self):
        ident = self.e.enqueue('movie.mkv')
        self.e.cancel(ident)
        self.e.configure({'codec': 'h264'})
        self.assertEqual(self.e.scan()['added'], 0)
        self.assertEqual(self.e.jobs()[0]['state'], 'cancelled')
        self.assertEqual(self.e.enqueue('movie.mkv', retry_existing=True), ident)
        job = self.e.jobs()[0]
        self.assertEqual(job['state'], 'queued')
        self.assertEqual(job['settings']['codec'], 'h264')
        self.assertEqual(job['progress'], 0)
        self.assertIsNone(self.e.enqueue('movie.mkv', retry_existing=True))
        self.assertEqual(len(self.e.jobs()), 1)
        self.e.update(ident, state='completed')
        self.assertEqual(self.e.scan()['added'], 0)
        next_id = self.e.enqueue('movie.mkv', retry_existing=True)
        self.assertNotEqual(next_id, ident)
        self.assertTrue(next(j for j in self.e.jobs() if j['id'] == next_id)['settings']['_version'])

    def test_numbered_versions_keep_original_and_skip_existing_numbers(self):
        folder = self.base / 'versions'
        folder.mkdir()
        original = folder / 'movie_HEVC_SDR.mkv'
        original.write_bytes(b'original')
        temporary = folder / '.partial.mkv'
        temporary.write_bytes(b'conversion')
        second = self.e.publish_output(temporary, original, version=True)
        self.assertEqual(second.name, 'movie_HEVC_SDR_2.mkv')
        self.assertEqual(original.read_bytes(), b'original')
        third = self.e.publish_output(temporary, original, version=True)
        self.assertEqual(third.name, 'movie_HEVC_SDR_3.mkv')
        ident = self.e.enqueue('movie.mkv')
        self.e.update(ident, state='completed', output=str(third))
        third.unlink()
        fourth = self.e.publish_output(temporary, original, version=True)
        self.assertEqual(fourth.name, 'movie_HEVC_SDR_4.mkv')

    def test_completed_source_can_be_manually_reprocessed_when_compliant(self):
        ident = self.e.enqueue('movie.mkv')
        self.e.update(ident, state='completed')
        self.e.configure({'skip_compliant': True, 'codec': 'h264'})
        info = {**INFO, 'codec': 'h264', 'width': 1920, 'height': 1080}
        with patch.object(media, 'probe', return_value=info):
            self.assertTrue(self.e.files()[0]['manual_repeat'])
            self.assertEqual(self.e.scan()['added'], 0)
            new = self.e.enqueue('movie.mkv', retry_existing=True)
        self.assertNotEqual(ident, new)
        self.assertTrue(next(j for j in self.e.jobs() if j['id']==new)['settings']['_version'])

    def test_manual_add_retries_failed_and_interrupted_jobs(self):
        ident = self.e.enqueue('movie.mkv')
        for status in ('failed', 'interrupted'):
            self.e.update(ident, state=status, progress=50, detail='Anterior')
            self.assertEqual(self.e.enqueue('movie.mkv', retry_existing=True), ident)
            self.assertEqual(self.e.jobs()[0]['state'], 'queued')
            self.assertEqual(self.e.jobs()[0]['progress'], 0)

    def test_manual_add_retries_latest_cancelled_version(self):
        completed = self.e.enqueue('movie.mkv')
        self.e.update(completed, state='completed')
        variant = self.e.reconvert(completed)
        self.e.cancel(variant)
        self.assertEqual(self.e.enqueue('movie.mkv', retry_existing=True), variant)
        job = next(j for j in self.e.jobs() if j['id'] == variant)
        self.assertEqual(job['state'], 'queued')
        self.assertTrue(job['settings']['_version'])
        self.assertEqual(len(self.e.jobs()), 2)

    def test_comparison_snapshots_one_output_against_original(self):
        profile = {**DEFAULTS, 'quality_mode': 'manual', 'quality': 28}
        info = {**INFO, 'duration': 60, 'codec': 'h264', 'width': 1920, 'height': 1080}
        with patch.object(media, 'probe', return_value=info):
            group = self.e.enqueue_comparison('movie.mkv', 20, 15, [profile])
            sample, = self.e.comparison(group)['jobs']
            self.assertEqual(sample['settings']['quality'], 28)
            self.assertEqual(sample['settings']['sample_start'], 20)
            self.assertTrue(sample['settings']['preview_reference'])
            self.assertIsNone(self.e.preview_source('movie.mkv')['latest'])
            self.e.configure({'quality': 31})
            self.e.cancel(sample['id'])
            self.e.retry(sample['id'])
            self.assertEqual(self.e.comparison(group)['jobs'][0]['settings']['quality'], 28)
            self.e.update(sample['id'], state='completed', resolved=json.dumps({'value':28,'cq_maxrate':12000000}))
            full_id = self.e.enqueue_from_preview(sample['id'])
            full = next(j for j in self.e.jobs() if j['id']==full_id)
            self.assertEqual(full['settings']['quality'], 28)
            self.assertEqual(full['settings']['_perceptual_value'],28)
            self.assertEqual(full['settings']['_nvenc_cq_maxrate'],12000000)
            self.assertNotIn('sample_start', full['settings'])
            self.assertNotIn('preview_group', full['settings'])
            self.assertNotIn('preview_reference', full['settings'])
            self.e.discard_comparison(group)
            self.assertFalse(any(j['id']==sample['id'] for j in self.e.jobs()))
            self.assertTrue(any(j['id']==full_id for j in self.e.jobs()))

    def test_discard_comparison_is_exclusive_to_sample_artifacts(self):
        info = {**INFO, 'duration':60, 'codec':'h264','width':1920,'height':1080}
        with patch.object(media,'probe',return_value=info):
            group = self.e.enqueue_comparison('movie.mkv',20,15,[DEFAULTS])
            sample = self.e.comparison(group)['jobs'][0]['id']
            folder=self.e.destination/'HWEncoderX-Pruebas'
            folder.mkdir(parents=True)
            out=folder/f'movie_SAMPLE_balanced_{sample[:8]}.mkv'
            out.write_bytes(b'sample')
            self.e.update(sample,state='completed',output=str(out))
            preview=self.e.data/'previews'/sample
            preview.mkdir(parents=True)
            (preview/'frame.png').write_bytes(b'image')
            artwork=self.e.data/'artwork'/(sample+'.jpg')
            artwork.write_bytes(b'image')
            other=self.e.destination/'full.mkv'
            other.write_bytes(b'full')
            self.e.discard_comparison(group)
            self.e.discard_comparison(group)
            self.assertFalse(out.exists())
            self.assertFalse(preview.exists())
            self.assertFalse(artwork.exists())
            self.assertEqual(other.read_bytes(),b'full')
            self.assertTrue(self.file.exists())
            self.assertFalse(any(j['id']==sample for j in self.e.jobs()))

    def test_hdr_recompression_preview_and_apply_keep_original_video_format(self):
        info = {**INFO, 'duration':60, 'codec':'hevc', 'width':3840, 'height':2160,
                'hdr':'Dolby Vision', 'dv_profile':8, 'dv_compatibility_id':1, 'dv_el_present':False,
                'hdr10plus':True, 'bit_depth':10, 'color_primaries':'bt2020',
                'color_space':'bt2020nc', 'color_transfer':'smpte2084',
                'streams':[{'codec_type':'video', 'codec_name':'hevc', 'index':0}]}
        self.e.gpu = {**GPU, 'backends':[{'id':'nvenc','codecs':['hevc','h264'],
                      'pixel_formats':{'hevc':['nv12','p010le']},'hdr_repack_verified':True}]}
        profile = {**DEFAULTS, 'operation':'recompress', 'codec':'hevc', 'color':'preserve',
                   'resolution':'original', 'bit_depth':'auto', 'perceptual':False}
        with patch.object(media, 'probe', return_value=info):
            source = self.e.preview_source('movie.mkv')
            self.assertEqual(source['dv_profile'],8)
            self.assertEqual(source['dv_compatibility_id'],1)
            self.assertTrue(source['hdr10plus'])
            group = self.e.enqueue_comparison('movie.mkv',20,15,[profile])
            sample, = self.e.comparison(group)['jobs']
            self.assertEqual(sample['settings']['operation'],'recompress')
            self.assertEqual(sample['settings']['color'],'preserve')
            self.e.update(sample['id'],state='completed')
            full_id = self.e.enqueue_from_preview(sample['id'])
        full = next(j for j in self.e.jobs() if j['id']==full_id)
        self.assertEqual(full['settings']['operation'],'recompress')
        self.assertEqual(full['settings']['codec'],'hevc')
        self.assertEqual(full['settings']['resolution'],'original')
        self.assertEqual(full['settings']['color'],'preserve')

    def test_apply_perceptual_preview_reuses_measured_value_without_analysis(self):
        profile = {**DEFAULTS, 'perceptual': True, 'perceptual_trial': True, 'resolution': 'auto', 'quality_mode': 'balanced', 'viewing_display': 'fhd'}
        info = {**INFO, 'duration': 60, 'codec': 'h264', 'width': 1920, 'height': 1080}
        with patch.object(media, 'probe', return_value=info), patch('hwencoderx.perceptual.available', return_value=True):
            group = self.e.enqueue_comparison('movie.mkv', 20, 15, [profile])
            sample = self.e.comparison(group)['jobs'][0]
            self.e.update(sample['id'], state='completed', output_size=80,
                info=json.dumps({**info, 'preview_original': {'size': 100}}), resolved=json.dumps({
                'value': 9, 'resolution': '1080', 'scale_mode': 'quality', 'cq_maxrate': 32000000,
                'perceptual': {'selected': {'value': 9, 'resolution': '1080', 'passed': True}}}))
            ident = self.e.enqueue_from_preview(sample['id'])
        fixed = next(j for j in self.e.jobs() if j['id']==ident)['settings']
        self.assertFalse(fixed['perceptual'])
        self.assertFalse(fixed['perceptual_trial'])
        self.assertTrue(fixed['_fixed_perceptual'])
        self.assertEqual(fixed['_perceptual_value'], 9)
        self.assertEqual(fixed['_nvenc_cq_maxrate'], 32000000)
        self.assertEqual(fixed['resolution'], '1080')

    def test_apply_native_perceptual_preview_reuses_measured_bitrate(self):
        profile = {**DEFAULTS, 'operation':'recompress', 'perceptual':True, 'perceptual_trial':True,
                   'quality_mode':'disabled','limit_mode':'none','backend':'qsv','color':'preserve'}
        info = {**INFO, 'duration':60, 'codec':'hevc', 'width':3840, 'height':2160,
                'hdr':'Dolby Vision', 'dv_profile':8, 'dv_compatibility_id':1, 'bit_depth':10,
                'color_primaries':'bt2020','color_space':'bt2020nc','color_transfer':'smpte2084',
                'streams':[{'codec_type':'video','codec_name':'hevc','index':0}]}
        self.e.gpu = {**GPU, 'backends':[{'id':'qsv','codecs':['hevc'],'pixel_formats':{'hevc':['p010le']},
                    'hdr_repack_verified':True,'qsv_adaptive_bitrate_formats':{'hevc':['p010le']}}]}
        with patch.object(media,'probe',return_value=info), patch('hwencoderx.perceptual.available',return_value=True):
            group = self.e.enqueue_comparison('movie.mkv',20,15,[profile])
            sample = self.e.comparison(group)['jobs'][0]
            self.e.update(sample['id'],state='completed',output_size=80,resolved=json.dumps({
                'native_perceptual_rate':True,'rate_control':'vbr','bitrate':74_000_000,'maxrate':88_000_000,
                'rate_scale':.84,'perceptual':{'control':'vbr','selected':{'resolution':'original','passed':True}}}))
            ident = self.e.enqueue_from_preview(sample['id'])
        fixed = next(j for j in self.e.jobs() if j['id']==ident)['settings']
        self.assertFalse(fixed['perceptual'])
        self.assertEqual(fixed['_perceptual_bitrate'],74_000_000)
        self.assertEqual(fixed['_perceptual_maxrate'],88_000_000)
        self.assertEqual(fixed['limit_mode'],'none')

    def test_apply_automatic_qsv_preview_reuses_measured_bitrate(self):
        profile = {**DEFAULTS,'operation':'recompress','perceptual':False,'quality_mode':'balanced',
                   'limit_mode':'none','backend':'qsv','color':'preserve'}
        info = {**INFO,'duration':60,'codec':'hevc','width':3840,'height':2160,'bit_depth':10,
                'streams':[{'codec_type':'video','codec_name':'hevc','index':0}]}
        self.e.gpu = {**GPU,'backends':[{'id':'qsv','name':'Alder Lake-P','codecs':['hevc'],
                    'pixel_formats':{'hevc':['p010le']},'qsv_adaptive_bitrate_formats':{'hevc':['p010le']}}]}
        with patch.object(media,'probe',return_value=info):
            group = self.e.enqueue_comparison('movie.mkv',20,15,[profile])
            sample = self.e.comparison(group)['jobs'][0]
            self.e.update(sample['id'],state='completed',output_size=80,resolved=json.dumps({
                'native_automatic_rate':True,'rate_control':'vbr','bitrate':20_268_333,'maxrate':92_128_788,'rate_scale':.22}))
            ident = self.e.enqueue_from_preview(sample['id'])
        fixed = next(j for j in self.e.jobs() if j['id']==ident)['settings']
        self.assertEqual(fixed['_automatic_bitrate'],20_268_333)
        self.assertEqual(fixed['_automatic_maxrate'],92_128_788)
        self.assertEqual(fixed['_automatic_rate_scale'],.22)
        self.assertEqual(fixed['limit_mode'],'none')
        self.assertFalse(fixed['perceptual'])

    def test_automatic_hevc_preview_can_apply_visual_comparison_below_quality_goal(self):
        info = {**INFO, 'duration': 60, 'codec': 'h264', 'width': 1920, 'height': 1080}
        with patch.object(media, 'probe', return_value=info):
            group = self.e.enqueue_comparison('movie.mkv', 20, 15, [DEFAULTS])
            sample = self.e.comparison(group)['jobs'][0]
            self.e.update(sample['id'], state='completed', output_size=80,
                          info=json.dumps({**info, 'preview_original': {'size': 100}}),
                          resolved=json.dumps({'value': 23, 'quality_measurement': {'selected': {'passed': False}}}))
            ident = self.e.enqueue_from_preview(sample['id'])
        fixed = next(j for j in self.e.jobs() if j['id'] == ident)['settings']
        self.assertEqual(fixed['_perceptual_value'], 23)
        self.assertFalse(fixed['perceptual_trial'])

    def test_apply_preview_when_perceptual_is_bypassed(self):
        profile = {**DEFAULTS, 'perceptual': True, 'perceptual_trial': True, 'quality_mode':'disabled', 'limit_mode':'none', 'resolution': 'auto', 'viewing_display':'uhd_living'}
        info = {**INFO, 'duration':60, 'codec':'h264', 'width':1920, 'height':1080}
        with patch.object(media, 'probe', return_value=info), patch('hwencoderx.perceptual.available', return_value=True):
            group = self.e.enqueue_comparison('movie.mkv', 20, 15, [profile])
            sample = self.e.comparison(group)['jobs'][0]
            self.e.update(sample['id'], state='completed', resolved=json.dumps({
                'value':24, 'perceptual_skipped': {'source_width':1920, 'source_height':1080, 'screen_width':3840, 'screen_height':2160}}))
            ident = self.e.enqueue_from_preview(sample['id'])
        applied = next(j['settings'] for j in self.e.jobs() if j['id']==ident)
        self.assertFalse(applied['perceptual'])
        self.assertFalse(applied['perceptual_trial'])
        self.assertEqual(applied['quality_mode'],'balanced')
        self.assertEqual(applied['resolution'],'original')

    def test_comparison_rejects_bad_second_variant_without_queuing_first(self):
        info = {**INFO, 'duration': 30, 'codec': 'h264'}
        with patch.object(media, 'probe', return_value=info):
            with self.assertRaises(ValueError):
                self.e.enqueue_comparison('movie.mkv', 5, 15, [DEFAULTS, {**DEFAULTS, 'codec': 'av1'}])
            self.assertEqual(self.e.jobs(), [])

    def run_size_check(self, options, output_size, *, sample=False, video_bytes=750000):
        info = {**INFO, 'codec': 'hevc', 'duration': 4, 'width': 1920, 'height': 1080,
                'bit_depth': 8, 'fps': 24, 'streams': [
                    {'codec_type': 'video', 'codec_name': 'hevc', 'index': 0}]}
        profile = {**DEFAULTS, 'operation': 'recompress', 'perceptual': False,
                   'quality_mode': 'quality', 'limit_mode': 'none', **options}

        def encode(args, **kwargs):
            Path(args[-1]).write_bytes(b'x' * output_size)
            return Mock(stdout=[], wait=Mock(return_value=0), poll=Mock(return_value=0))

        def plan_output(source, target, *args):
            return ['ffmpeg', '-hwaccel', 'cuda', '-vf', 'scale_cuda', '-progress', 'pipe:1',
                    str(target)], 'nvenc'

        packets = [{'sizes': {'0': 1000000}}, {'sizes': {'0': video_bytes}}]
        with patch.object(media, 'probe', return_value=info), \
                patch.object(media, 'compatible_engines', return_value=GPU['backends']), \
                patch.object(self.e, 'analyze_packets', side_effect=packets), \
                patch.object(media, 'measure_video_bitrate', return_value=2000000), \
                patch.object(media, 'plan_verified', side_effect=plan_output), \
                patch('hwencoderx.engine.subprocess.Popen', side_effect=encode), \
                patch.object(media, 'verify_output', return_value=info), \
                patch('hwencoderx.library.record') as record:
            ident = self.e.enqueue('movie.mkv', profile=profile, version=not sample, sample=sample)
            job = dict(self.e.db.execute('SELECT * FROM jobs WHERE id=?', (ident,)).fetchone())
            self.e.execute(job, GPU['backends'][0])
        result = next(j for j in self.e.jobs() if j['id'] == ident)
        if result['state'] == 'skipped':
            record.assert_not_called()
        return result

    def test_perceptual_hevc_copies_only_when_audio_filter_removes_tracks(self):
        video = {'index': 0, 'codec_type': 'video', 'codec_name': 'hevc'}
        spanish = {'index': 1, 'codec_type': 'audio', 'codec_name': 'aac', 'tags': {'language': 'spa'}}
        english = {**spanish, 'index': 2, 'tags': {'language': 'eng'}}
        info = {**INFO, 'codec': 'hevc', 'width': 1920, 'height': 1080, 'fps': 24, 'bit_depth': 8,
                'container': 'matroska', 'streams': [video, spanish, english]}
        profile = {**DEFAULTS, 'operation': 'recompress', 'perceptual': True, 'quality_mode': 'disabled',
                   'audio_mode': 'languages', 'audio_languages': ['spa']}
        before = {'sizes': {'0': 2, '1': 1, '2': 2}, 'hashes': {'0': 'video', '1': 'spa', '2': 'eng'},
                  'counts': {'0': 1, '1': 1, '2': 1}, 'timestamps': {'0': [0], '1': [0], '2': [0]}}
        after = {key: {k: v for k, v in values.items() if k != '2'} for key, values in before.items()}
        rejected = perceptual.NoCandidate({'selected': {'passed': False, 'worst_drop': 7.1}})

        def copy(args, **kwargs):
            Path(args[-1]).write_bytes(b'abc')
            return Mock(stdout=[], wait=Mock(return_value=0), poll=Mock(return_value=0))

        for options, expected in [({'audio_mode': 'all'}, 'skipped'),
                                  ({'audio_languages': ['spa', 'eng']}, 'skipped'),
                                  ({'operation': 'convert'}, 'skipped'), ({}, 'completed')]:
            with self.subTest(options=options), \
                    patch.object(media, 'probe', return_value=info) as probe, \
                    patch.object(media, 'compatible_engines', return_value=GPU['backends']), \
                    patch.object(perceptual, 'optimize', side_effect=rejected), \
                    patch.object(self.e, 'analyze_packets', side_effect=[before, after]) as packets, \
                    patch('hwencoderx.engine.subprocess.Popen', side_effect=copy) as process, \
                    patch('hwencoderx.library.record'):
                ident = self.e.enqueue('movie.mkv', profile={**profile, **options}, version=True)
                job = dict(self.e.db.execute('SELECT * FROM jobs WHERE id=?', (ident,)).fetchone())
                probe.return_value = {**info, 'streams': [video, spanish]}
                self.e.execute(job, GPU['backends'][0])
                result = next(j for j in self.e.jobs() if j['id'] == ident)
                self.assertEqual(result['state'], expected, result['detail'])
                self.assertEqual(self.file.read_bytes(), b'video')
                if expected == 'skipped':
                    process.assert_not_called()
                    self.assertIsNone(result['output'])
                    continue
                args = process.call_args.args[0]
                self.assertIn('copy', args)
                self.assertNotIn('0:2', args)
                self.assertIn('0:1', args)
                self.assertTrue(all(call.kwargs['hashes'] for call in packets.call_args_list))
                self.assertEqual(result['backend'], 'copy')
                self.assertTrue(result['resolved']['perceptual_audio_only'])
                self.assertEqual(result['info']['stream_savings']['video']['reduction'], 0)
                self.assertEqual(result['info']['stream_savings']['audio']['reduction'], 2)
                self.assertTrue(Path(result['output']).is_file())

    def test_the_result_names_the_announced_tracks_without_content(self):
        video = {'index': 0, 'codec_type': 'video', 'codec_name': 'mpeg2video', 'width': 1920}
        audio = {'index': 1, 'codec_type': 'audio', 'codec_name': 'mp2', 'sample_rate': '48000'}
        info = {**INFO, 'codec': 'mpeg2video', 'width': 1920, 'height': 1080, 'fps': 25, 'bit_depth': 8, 'container': 'mpegts',
                'deep_read': True, 'streams': [video, audio, {**audio, 'index': 2, 'sample_rate': '0'}]}
        stats = {'sizes': {'0': 2, '1': 1}, 'hashes': {'0': 'video', '1': 'audio'}, 'counts': {'0': 1, '1': 1},
                 'timestamps': {'0': [0], '1': [0]}}
        broadcast = self.file.with_name('broadcast.ts')
        broadcast.write_bytes(b'video')
        os.utime(broadcast, (1, 1))

        def copy(args, **kwargs):
            Path(args[-1]).write_bytes(b'abc')
            return Mock(stdout=[], wait=Mock(return_value=0), poll=Mock(return_value=0))

        for before, expected in ((stats, 'completed'), ({**stats, 'counts': {**stats['counts'], '2': 5}}, 'failed')):
            with self.subTest(expected), patch.object(media, 'probe', return_value=info) as probe, \
                    patch.object(self.e, 'analyze_packets', side_effect=[before, stats]) as packets, \
                    patch('hwencoderx.engine.subprocess.Popen', side_effect=copy), patch('hwencoderx.library.record'):
                ident = self.e.enqueue(broadcast.name, profile={**DEFAULTS, 'operation': 'copy'}, version=True)
                job = dict(self.e.db.execute('SELECT * FROM jobs WHERE id=?', (ident,)).fetchone())
                probe.return_value = {**info, 'container': 'matroska', 'streams': [video, audio]}
                self.e.execute(job, None)
                result = next(j for j in self.e.jobs() if j['id'] == ident)
                self.assertEqual(result['state'], expected, result['detail'])
                self.assertEqual(sum(call.args[2] != 'output_verification' for call in packets.call_args_list), 1)
                if expected == 'completed':
                    skipped = 'Pistas sin contenido en el original, no incluidas: 2.'
                    self.assertEqual(result['resolved']['skipped_tracks'], skipped)
                    self.assertTrue(result['detail'].endswith(' · ' + skipped))
                else:
                    self.assertIn('pista 2 no conserva', result['detail'])

    def test_hdr_film_is_read_in_full_only_after_the_analysis_accepts_it(self):
        info = {**INFO, 'codec': 'hevc', 'hdr': 'Dolby Vision', 'dv_profile': 8, 'dv_compatibility_id': 1, 'dv_el_present': False,
                'hdr10plus': False, 'width': 3840, 'height': 2160, 'fps': 24, 'bit_depth': 10, 'bit_rate': 90_000_000,
                'color_primaries': 'bt2020', 'color_space': 'bt2020nc', 'color_transfer': 'smpte2084', 'color_range': 'tv',
                'container': 'matroska', 'streams': [{'index': 0, 'codec_type': 'video', 'codec_name': 'hevc'}]}
        engine = {**GPU['backends'][0], 'hdr_repack_verified': True, 'pixel_formats': {'hevc': ['nv12', 'p010le']}}
        adaptive = {**engine, 'id': 'qsv', 'qsv_adaptive_bitrate_formats': {'hevc': ['p010le']}}
        profile = {**DEFAULTS, 'operation': 'recompress', 'perceptual': True, 'quality_mode': 'disabled', 'limit_mode': 'none'}
        stats = {'sizes': {'0': 5}, 'counts': {'0': 2}, 'hashes': {}, 'timestamps': {'0': [0, .04]}, 'durations': {'0': .08}}
        rejected = perceptual.NoCandidate({'selected': {'passed': False}})
        accepted = (['ffmpeg', '-hwaccel', 'cuda', '-vf', 'scale_cuda', '-progress', 'pipe:1', 'out'], 'nvenc', {**profile, 'color': 'preserve'})
        for card, outcome, expected in ((engine, rejected, ['analysis']), (engine, accepted, ['analysis', 'packets', 'metadata']),
                                        (adaptive, rejected, ['packets', 'metadata', 'analysis'])):
            steps = []
            def step(name, result):
                def call(*args, **kwargs):
                    steps.append(name)
                    if isinstance(result, Exception):
                        raise result
                    return result
                return call
            with self.subTest(card=card['id'], expected=expected), patch.object(media, 'probe', return_value=info), \
                    patch.object(media, 'compatible_engines', return_value=[card]), \
                    patch.object(perceptual, 'optimize', side_effect=step('analysis', outcome)), \
                    patch.object(self.e, 'analyze_packets', side_effect=step('packets', stats)), \
                    patch.object(hdr, 'extract', side_effect=step('metadata', {'rpu': None, 'hdr10plus': None})), \
                    patch('hwencoderx.engine.subprocess.Popen', side_effect=OSError('encoder reached')):
                ident = self.e.enqueue('movie.mkv', profile=profile, version=True)
                self.e.execute(dict(self.e.db.execute('SELECT * FROM jobs WHERE id=?', (ident,)).fetchone()), card)
                result = next(j for j in self.e.jobs() if j['id'] == ident)
                self.assertEqual(steps, expected, result['detail'])
                self.assertEqual(result['state'], 'skipped' if outcome is rejected else 'failed')

    def test_estimate_requires_consistent_growth_and_counts_only_retained_tracks(self):
        info = {**INFO, 'duration': 120, 'packet_sizes': {'1': 6000000, '2': 20000000},
                'streams': [{'index': 0, 'codec_type': 'video'},
                            {'index': 1, 'codec_type': 'audio', 'tags': {'language': 'spa'}},
                            {'index': 2, 'codec_type': 'audio', 'tags': {'language': 'eng'}}]}
        profile = {**DEFAULTS, 'audio_mode': 'languages', 'audio_languages': ['spa']}
        ident = self.e.enqueue('movie.mkv')
        for rates, skip in [([2000000]*3, True), ([2000000, 1000000, 2000000], False),
                            ([1200000]*3, False)]:
            with self.subTest(rates=rates), patch.object(media, 'probe_video_rates', return_value=rates):
                resolved = {}
                reason = self.e.estimate_growth(ident, [], info, profile, resolved, 25000000, None)
                self.assertEqual(bool(reason), skip)
                self.assertEqual(resolved['size_estimate']['retained_bytes'], 6000000)
        info['source_video_bitrate'] = 1000000
        with patch.object(media, 'probe_video_rates', return_value=[1100000]*3):
            reason = self.e.estimate_growth(ident, [], info, profile, {}, 25000000, None)
            self.assertIn('bitrate de vídeo mayor', reason)
        with patch.object(media, 'probe_video_rates', side_effect=ValueError('falló la muestra')):
            self.assertIsNone(self.e.estimate_growth(ident, [], info, profile, {}, 25000000, None))

    def test_early_estimate_skips_full_encode_without_publishing(self):
        info = {**INFO, 'codec': 'hevc', 'duration': 180, 'width': 1920, 'height': 1080,
                'bit_depth': 8, 'fps': 24, 'streams': [
                    {'codec_type': 'video', 'codec_name': 'hevc', 'index': 0}]}
        with patch.object(media, 'probe', return_value=info), \
                patch.object(media, 'compatible_engines', return_value=GPU['backends']), \
                patch.object(self.e, 'analyze_packets', return_value={'sizes': {'0': 1000000}}), \
                patch.object(media, 'plan_verified', return_value=([], 'nvenc')), \
                patch.object(media, 'probe_video_rates', return_value=[3000000]*3), \
                patch('hwencoderx.engine.subprocess.Popen') as encode:
            ident = self.e.enqueue('movie.mkv', profile={**DEFAULTS, 'operation': 'recompress'})
            job = dict(self.e.db.execute('SELECT * FROM jobs WHERE id=?', (ident,)).fetchone())
            self.e.execute(job, GPU['backends'][0])
        encode.assert_not_called()
        result = self.e.jobs()[0]
        self.assertEqual(result['state'], 'skipped', result['detail'])
        self.assertIn('3 muestras', result['detail'])
        self.assertFalse(list(self.e.destination.iterdir()))

    def test_larger_output_is_discarded_for_every_full_profile(self):
        for options in [
            {'operation': 'convert', 'quality_mode': 'balanced'},
            {'quality_mode': 'compression'}, {'quality_mode': 'quality'}, {'quality_mode': 'manual'},
            {'limit_mode': 'size_target', 'target_gb': 30},
            {'limit_mode': 'bitrate_target', 'target_mbps': 1},
            {'limit_mode': 'bitrate_percent', 'bitrate_reduction': 25},
        ]:
            with self.subTest(options=options):
                result = self.run_size_check(options, 6)
                self.assertEqual(result['state'], 'skipped', result['detail'])
                self.assertIn('20,00 % más', result['detail'])
                self.assertIsNone(result['output'])
                self.assertEqual(result['output_size'], 0)
                self.assertEqual(self.file.read_bytes(), b'video')
                self.assertFalse(list(self.e.destination.iterdir()))

    def test_smaller_file_published_when_bitrate_is_below_original_but_misses_target(self):
        for options, goal_met in [
            ({'quality_mode': 'balanced'}, None),
            ({'limit_mode': 'size_target', 'target_gb': 30}, True),
            ({'limit_mode': 'bitrate_target', 'target_mbps': 1}, False),
            ({'limit_mode': 'bitrate_percent', 'bitrate_reduction': 30}, False),
        ]:
            with self.subTest(options=options):
                result = self.run_size_check(options, 4)
                self.assertEqual(result['state'], 'completed', result['detail'])
                self.assertEqual(Path(result['output']).read_bytes(), b'xxxx')
                self.assertEqual(result['info']['stream_savings']['video']['reduction'], 250000)
                if goal_met is not None:
                    measured = result['resolved']['compression_limit']
                    self.assertEqual(measured['verified'], goal_met)
                    self.assertEqual(measured['actual_bitrate'], 1500000)
                    if not goal_met:
                        self.assertIn('objetivo de compresión no alcanzado', result['detail'])

    def test_larger_video_bitrate_is_discarded_even_if_file_is_smaller(self):
        result = self.run_size_check({'quality_mode': 'manual'}, 4, video_bytes=1500000)
        self.assertEqual(result['state'], 'skipped', result['detail'])
        self.assertIn('bitrate de vídeo supera al original', result['detail'])
        self.assertFalse(list(self.e.destination.iterdir()))

    def test_larger_sample_remains_available_for_comparison(self):
        result = self.run_size_check({'quality_mode': 'manual'}, 6, sample=True)
        self.assertEqual(result['state'], 'completed', result['detail'])
        self.assertTrue(Path(result['output']).is_file())

    def test_scans_ignore_previous_full_jobs_before_probing_including_skipped(self):
        ident = self.e.enqueue('movie.mkv')
        self.e.update(ident, state='skipped', detail='Omitido: la pista no reduce el tamaño')
        self.e.configure({'automatic': True})
        with patch.object(media, 'probe') as probe:
            self.assertEqual(self.e.scan(automatic=True)['added'], 0)
            self.assertEqual(self.e.scan()['added'], 0)
            probe.assert_not_called()
        self.assertEqual(self.e.jobs()[0]['state'], 'skipped')
        self.assertEqual(self.e.enqueue('movie.mkv', retry_existing=True), ident)

    def test_automatic_stop_during_probe_and_changed_input_prevent_enqueue(self):
        self.e.configure({'automatic': True})
        def disable(path):
            self.e.configure({'automatic': False})
            return INFO
        with patch.object(media, 'probe', side_effect=disable):
            self.assertEqual(self.e.scan(automatic=True)['added'], 0)
        self.e.db.execute('DELETE FROM analysis')
        def rewrite(path):
            path.write_bytes(b'changed while probing')
            return INFO
        with patch.object(media, 'probe', side_effect=rewrite):
            self.assertEqual(self.e.scan()['added'], 0)
        self.assertFalse(self.e.jobs())

    def test_scan_reports_bad_audio_and_dolby_vision_without_blocking_others(self):
        self.e.configure({'audio_mode': 'languages', 'audio_languages': ['spa'], 'color': 'preserve'})
        for name in ('dolby.mkv', 'audio.mkv'):
            path = self.source / name
            path.write_bytes(b'video')
            os.utime(path, (time.time()-60,)*2)
        def probe(path):
            if path.name == 'dolby.mkv':
                return {**INFO, 'hdr':'Dolby Vision', 'dv_profile':7, 'dv_el_present':True}
            if path.name == 'audio.mkv':
                return {**INFO, 'streams':[{'codec_type':'audio', 'tags':{'language':'eng'}}]}
            return INFO
        with patch.object(media, 'probe', side_effect=probe):
            result = self.e.scan()
        self.assertEqual(result['added'], 1)
        self.assertEqual(len(result['errors']), 2)
        self.assertEqual(self.e.scan_status['errors'], 2)
        self.assertFalse(self.e.scan_status['running'])

    def test_recent_and_ignored_discs_are_not_probed_and_scans_are_serialized(self):
        self.file.touch()
        (self.source/'disc.iso').write_bytes(b'disc')
        with patch.object(media, 'probe') as probe:
            self.assertEqual(self.e.scan()['added'], 0)
            probe.assert_not_called()
        with self.e.scan_lock, self.assertRaisesRegex(ValueError, 'escaneo en curso'):
            self.e.scan()

    def test_recent_file_ignored(self):
        self.file.touch()
        self.assertEqual(self.e.scan()['added'], 0)

    def test_traversal_and_symlink_rejected(self):
        outside = self.base/'outside.mkv'
        outside.write_bytes(b'x')
        (self.source/'link.mkv').symlink_to(outside)
        for value in ('../outside.mkv', str(outside), 'link.mkv'):
            with self.assertRaises(ValueError):
                self.e.resolve_source(value)

    def test_overlapping_folders_rejected(self):
        with self.assertRaises(ValueError):
            Engine(self.base/'other', self.source, self.source/'out')

    def test_changed_queued_file_fails_without_encoding(self):
        self.e.enqueue('movie.mkv')
        self.file.write_bytes(b'changed')
        job = dict(self.e.db.execute('SELECT * FROM jobs').fetchone())
        self.e.execute(job)
        self.assertEqual(self.e.jobs()[0]['state'], 'failed')
        self.assertIn('ha cambiado', self.e.jobs()[0]['detail'])

    def test_existing_output_preserved(self):
        self.e.enqueue('movie.mkv')
        self.e.destination.mkdir()
        output = self.e.destination/'movie_HEVC_SDR.mkv'
        output.write_bytes(b'keep me')
        job = dict(self.e.db.execute('SELECT * FROM jobs').fetchone())
        with patch.object(media, 'detect_gpu', return_value=GPU), patch.object(media, 'probe', return_value=INFO):
            self.e.execute(job)
        self.assertEqual(output.read_bytes(), b'keep me')
        self.assertEqual(self.file.read_bytes(), b'video')
        self.assertEqual(self.e.jobs()[0]['state'], 'failed')

    def test_config_and_interrupted_jobs_survive_restart(self):
        self.e.enqueue('movie.mkv')
        self.e.update(self.e.jobs()[0]['id'], state='running')
        self.e.configure({'codec': 'h264'})
        other = Engine(self.base/'config', self.source, self.base/'output')
        self.assertEqual(other.jobs()[0]['state'], 'interrupted')
        self.assertEqual(other.settings['codec'], 'h264')
        other.db.close()

    def test_automatic_mode_resumes_interrupted_jobs_twice_at_most(self):
        ident = self.e.enqueue('movie.mkv')
        sample = self.e.enqueue('movie.mkv', sample=True)
        self.e.configure({'automatic': True})
        for state in ('queued', 'queued', 'interrupted'):
            self.e.update(ident, state='running')
            self.e.update(sample, state='running')
            other = Engine(self.base/'config', self.source, self.base/'output')
            states = {job['id']: job['state'] for job in other.jobs()}
            other.db.close()
            self.assertEqual(states, {ident: state, sample: 'interrupted'})


class MediaTests(unittest.TestCase):
    def test_gpu_listing_without_operational_encoder_is_rejected(self):
        def fake_run(args, **kwargs):
            if '-filters' in args:
                return 'libplacebo'
            raise ValueError('driver missing')
        with patch.object(media, 'run', side_effect=fake_run):
            self.assertFalse(media.detect_gpu()['ready'])

    def test_decode_filters_and_encoder_are_gpu_validated_before_use(self):
        info = {**INFO, 'codec': 'h264', 'pixel_format': 'yuv420p', 'bit_depth': 8, 'width': 1920, 'height': 1080}
        settings = {**DEFAULTS, 'resolution': '1080'}
        engine = GPU['backends'][0]
        resolved = media.quality.resolve(settings, info, engine)
        args, _ = media.plan('input.mkv', 'output.mkv', info, settings, GPU)
        self.assertIn('-noauto_conversion_filters', args)
        self.assertEqual(args[args.index('-hwaccel')+1], 'cuda')
        self.assertEqual(args[args.index('-hwaccel_output_format')+1], 'cuda')
        self.assertIn('scale_cuda=', args[args.index('-vf')+1])
        self.assertEqual(args[args.index('-c:a')+1], 'copy')
        with patch.object(media.subprocess, 'run') as check:
            check.return_value.returncode = 0
            media.probe_gpu_plan(args, info, settings, engine, resolved)
        probe = check.call_args.args[0]
        self.assertIn('-frames:v', probe)
        self.assertIn('-noauto_conversion_filters', probe)
        self.assertEqual(probe[-3:], ['-f', 'null', '-'])
        self.assertNotIn('output.mkv', probe)
        with patch.object(media.subprocess, 'run') as check:
            check.return_value.returncode = 1
            check.return_value.stderr = 'unsupported decoder'
            with self.assertRaisesRegex(ValueError, 'ruta completa'):
                media.probe_gpu_plan(args, info, settings, engine, resolved)

    def test_native_cuda_tone_mapping_keeps_frames_on_gpu(self):
        info = {**INFO, 'hdr': 'Dolby Vision', 'dv_profile': 5, 'bit_depth': 10}
        settings = {**DEFAULTS, 'bit_depth': '10'}
        engine = {**GPU['backends'][0], 'cuda_tonemap_depths': [8, 10],
                  'pixel_formats': {'hevc': ['nv12', 'p010le']}}
        gpu = {**GPU, 'backends': [engine]}
        resolved = media.quality.resolve(settings, info, engine)
        args, _ = media.plan('a', 'b', info, settings, gpu)
        filters = args[args.index('-vf') + 1]
        self.assertIn('tonemap_cuda=format=p010le', filters)
        self.assertIn('apply_dovi=true', filters)
        self.assertNotIn('hwdownload', filters)
        self.assertNotIn('hwupload', filters)
        with patch.object(media.subprocess, 'run') as check:
            check.return_value.returncode = 0
            check.return_value.stderr = 'Dolby Vision Metadata'
            media.probe_gpu_plan(args, info, settings, engine, resolved)
        probe = check.call_args.args[0]
        self.assertIn('showinfo=checksum=0,tonemap_cuda=', probe[probe.index('-vf') + 1])
        with patch.object(media, 'probe_gpu_plan', side_effect=[ValueError('CUDA filter failed'), None]) as check:
            args, _ = media.plan_verified('a', 'b', info, settings, gpu, engine, resolved)
        self.assertEqual(check.call_count, 2)
        self.assertIn('libplacebo=', args[args.index('-vf') + 1])
        self.assertEqual(args[args.index('-hwaccel_output_format') + 1], 'cuda')

    def test_intel_opencl_maps_hardware_frames_and_preserves_dolby_metadata(self):
        info = {**INFO, 'hdr': 'Dolby Vision', 'dv_profile': 5, 'bit_depth': 10}
        settings = {**DEFAULTS, 'bit_depth': '10'}
        engine = {'id': 'qsv', 'device': '/dev/dri/renderD129', 'codecs': ['hevc'],
                  'pixel_formats': {'hevc': ['nv12', 'p010le']}, 'opencl_tonemap_depths': [8, 10]}
        gpu = {**GPU, 'backends': [engine]}
        resolved = media.quality.resolve(settings, info, engine)
        args, _ = media.plan('a', 'b', info, settings, gpu)
        filters = args[args.index('-vf') + 1]
        self.assertIn('vaapi=decode:/dev/dri/renderD129', args)
        self.assertIn('opencl=ocl@decode', args)
        self.assertEqual(args[args.index('-hwaccel_output_format') + 1], 'vaapi')
        self.assertIn('scale_vaapi=', filters)
        self.assertIn('tonemap_opencl=format=p010le', filters)
        self.assertIn('hwmap=derive_device=qsv', filters)
        self.assertNotIn('hwdownload', filters)
        self.assertNotIn('hwupload', filters)
        with patch.object(media.subprocess, 'run') as check:
            check.return_value.returncode = 0
            check.return_value.stderr = 'Dolby Vision Metadata'
            media.probe_gpu_plan(args, info, settings, engine, resolved)
        probe = check.call_args.args[0]
        self.assertIn('showinfo=checksum=0,tonemap_opencl=', probe[probe.index('-vf') + 1])
        with patch.object(media, 'probe_gpu_plan', side_effect=[ValueError('OpenCL failed'), None]) as check:
            args, _ = media.plan_verified('a', 'b', info, settings, gpu, engine, resolved)
        self.assertEqual(check.call_count, 2)
        self.assertIn('libplacebo=', args[args.index('-vf') + 1])

    def test_preview_duration_uses_next_keyframe_dts(self):
        info = {'duration':5401, 'video_index':0, 'start_time':0}
        packets = [{'dts_time':'1897.229','flags':'K_'},
                   {'dts_time':'1898.145','flags':'__'},
                   {'dts_time':'1898.230','flags':'K_'},
                   {'dts_time':'1899.231','flags':'K_'}]
        runner = Mock(return_value=json.dumps({'packets':packets}))
        self.assertEqual(media.preview_cut_duration('input.mkv',info,1883,15,runner),15.23)
        self.assertEqual(media.preview_cut_duration('input.mkv',info,1883,15,Mock(side_effect=ValueError('probe failed'))),15)

    def test_qsv_variable_cadence_uses_non_reordering_bitrate_path(self):
        self.assertFalse(hdr.variable_cadence([0,.042,.083,.125],23.976))
        self.assertTrue(hdr.variable_cadence([0,.042,.083,.250],23.976))
        card = {'id':'qsv','qsv_no_b_frames':True,'qsv_adaptive_bitrate_formats':{'hevc':['p010le']}}
        args = media.encoder_args('qsv','hevc',None,card,54_000_000,57_000_000,57_000_000,'vbr','p010le')
        self.assertEqual(args[args.index('-bf')+1],'0')
        ordinary = media.encoder_args('qsv','hevc',None,{**card,'qsv_no_b_frames':False},54_000_000,57_000_000,57_000_000,'vbr','p010le')
        self.assertNotIn('-bf',ordinary)
        qsv = {'id': 'qsv', 'codecs': ['hevc'], 'pixel_formats': {'hevc': ['p010le']}}
        for engine, clock in ((qsv, False), ({**qsv, 'qsv_no_b_frames': True}, True), ({**qsv, 'id': 'vaapi'}, True)):
            args, _ = media.plan('input.mkv', 'output.mkv', INFO, {**DEFAULTS, 'codec': 'hevc'}, {**GPU, 'backends': [engine]})
            self.assertEqual(args[args.index('-fps_mode') + 1], 'passthrough')
            self.assertEqual('-enc_time_base' in args, clock)
            self.assertEqual('-bf' in args, 'qsv_no_b_frames' in engine)

    def test_preview_plan_seeks_and_only_encodes_the_video(self):
        info = {**INFO, 'duration': 60, 'width': 3840, 'height': 2160}
        engine = {**GPU['backends'][0], 'scale_modes': ['fast', 'quality']}
        gpu = {**GPU, 'backends': [engine]}
        settings = {**DEFAULTS, 'resolution': '1080', 'preview_group': 'comparison', 'sample_start': 20, 'sample_seconds': 15}
        args, _ = media.plan('a', 'b', info, settings, gpu)
        self.assertEqual(args[args.index('-ss') + 1], '20')
        self.assertLess(args.index('-ss'), args.index('-i'))
        self.assertEqual(args[args.index('-t') + 1], '15')
        self.assertIn('interp_algo=lanczos', args[args.index('-vf') + 1])
        self.assertIn('-an', args)
        self.assertIn('-sn', args)
        self.assertEqual(args.count('-map'), 1)
        with self.assertRaisesRegex(ValueError, 'reescalado'):
            media.plan('a', 'b', info, {**settings, 'scale_mode': 'restore'}, gpu)

    def test_audio_and_subtitles_always_copied(self):
        args, _ = media.plan('input.mkv', 'output.mkv', INFO, DEFAULTS, GPU)
        self.assertEqual(args[args.index('-c:a')+1], 'copy')
        self.assertEqual(args[args.index('-c:s')+1], 'copy')
        self.assertEqual(args[args.index('-c:v')+1], 'hevc_nvenc')
        self.assertNotIn('-y', args)

    def test_unavailable_codec_never_falls_back_to_cpu(self):
        with self.assertRaisesRegex(ValueError, 'No se permite CPU'):
            media.plan('a', 'b', INFO, {**DEFAULTS, 'codec': 'av1'}, GPU)

    def test_dv_rpu_without_container_profile_is_not_mistaken_for_sdr(self):
        stream = {'codec_type': 'video', 'codec_name': 'hevc', 'index': 0, 'width': 1920, 'height': 1080}
        frames = {'frames': [{'side_data_list': [{'side_data_type': 'Dolby Vision RPU Data'}]}]}
        with patch.object(media, 'run', side_effect=[json.dumps({'streams': [stream], 'format': {'duration': '2'}}), json.dumps(frames)]):
            info = media.probe('broken-remux.mp4')
        self.assertEqual(info['hdr'], 'Dolby Vision')
        self.assertEqual(info['dv_profile'], -1)
        with self.assertRaisesRegex(ValueError, 'sin configuración'):
            media.plan('a', 'b', info, DEFAULTS, GPU)

    def test_dv7_is_blocked(self):
        with self.assertRaisesRegex(ValueError, 'capa de mejora'):
            media.plan('a', 'b', {**INFO, 'hdr': 'Dolby Vision', 'dv_profile': 7}, DEFAULTS, GPU)

    def test_hdr_requires_gpu_tonemapping(self):
        with self.assertRaisesRegex(ValueError, 'libplacebo'):
            media.plan('a', 'b', {**INFO, 'hdr': 'HDR10'}, DEFAULTS, {**GPU, 'libplacebo': False})
        args, _ = media.plan('a', 'b', {**INFO, 'hdr': 'HDR10'}, DEFAULTS, GPU)
        self.assertIn('libplacebo', args[args.index('-vf')+1])

    def test_missing_audio_or_wrong_duration_fails_verification(self):
        for result in ({**INFO, 'duration': 4}, {**INFO, 'streams': []}):
            with patch.object(media, 'probe', return_value=result):
                with self.assertRaises(ValueError):
                    media.verify_output(INFO, 'a')


class MetadataTests(unittest.TestCase):
    def test_nfo_escapes_xml_and_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/'film.mkv'
            value = {'title': 'A & B <C>', 'year': 2020, 'plot': '<script>', 'genres': ['Drama']}
            metadata.write_nfo(out, value)
            data = out.with_suffix('.nfo').read_text()
            self.assertIn('&amp;', data)
            self.assertIn('&lt;script&gt;', data)
            with self.assertRaises(FileExistsError):
                metadata.write_nfo(out, value)

    def test_invalid_ai_data_rejected(self):
        for value in ({'title': []}, {'title': 'Movie', 'year': 'wrong'}, {'title': 'Movie', 'genres': [5]}):
            with self.assertRaises(ValueError):
                metadata.validate(value)


if __name__ == '__main__':
    unittest.main()
