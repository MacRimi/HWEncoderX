import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from pydantic import ValidationError
from hwencoderx.app import RoutingSettings
from hwencoderx.engine import DEFAULTS, Engine
from hwencoderx import media


def rule(ident, **settings):
    return {'id': ident.replace(' ', '-'), 'name': ident, 'enabled': True, 'settings': {**DEFAULTS, **settings}}


class ConversionRulesTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        base = Path(self.temp.name)
        self.e = Engine(base/'data', base/'input', base/'output')
        self.e.source.mkdir()
        self.e.gpu = {'ready': True, 'backends': []}
        self.infos = {
            'avc.mkv': {'codec': 'h264', 'hdr': 'SDR'},
            'hevc.mkv': {'codec': 'hevc', 'hdr': 'SDR'},
            'hdr.mkv': {'codec': 'hevc', 'hdr': 'Dolby Vision', 'hdr10plus': True, 'dv_profile': 8,
                        'dv_compatibility_id': 1, 'bit_depth': 10, 'color_transfer': 'smpte2084',
                        'color_primaries': 'bt2020', 'color_space': 'bt2020nc'},
            'vp9.webm': {'codec': 'vp9', 'hdr': 'SDR'},
        }
        for name, info in self.infos.items():
            info.update(duration=20, width=1920, height=1080, streams=[{'codec_type':'video'}, {'codec_type':'audio', 'tags':{'language':'spa'}}, {'codec_type':'audio', 'tags':{'language':'eng'}}])
            path = self.e.source/name
            path.write_bytes(b'video')
            os.utime(path, (time.time()-60,)*2)
        self.probe = patch.object(media, 'probe', side_effect=lambda path: self.infos[path.name])
        self.probe.start()
        self.addCleanup(self.probe.stop)

    def tearDown(self):
        self.e.db.close()
        self.temp.cleanup()

    def configure(self, rules, fallback='default'):
        value = RoutingSettings(rules=rules, fallback=fallback).model_dump()
        self.e.configure_rules(value)

    def test_perceptual_profiles_are_fixed_and_keep_independent_screens(self):
        self.e.configure({'perceptual': True, 'resolution': 'auto', 'viewing_display': 'fhd'})
        self.configure([rule('AVC', input_codecs=['h264'], perceptual=True, viewing_display='uhd_close', resolution='auto')])
        profile, _ = self.e.route_profile(self.e.source/'avc.mkv')
        self.assertTrue(profile['perceptual'])
        self.assertFalse(profile['perceptual_trial'])
        self.assertEqual(profile['viewing_display'], 'uhd_close')
        self.assertEqual(self.e.routing['rules'][0]['settings']['viewing_display'], 'uhd_close')
        ident = self.e.enqueue('hevc.mkv')
        job = next(j for j in self.e.jobs() if j['id']==ident)
        self.assertTrue(job['settings']['perceptual'])
        self.assertFalse(job['settings']['perceptual_trial'])
        self.assertEqual(job['settings']['viewing_display'], 'fhd')
        selected = self.e.enqueue('avc.mkv')
        job = next(j for j in self.e.jobs() if j['id']==selected)
        self.assertTrue(job['settings']['perceptual'])
        self.assertFalse(job['settings']['perceptual_trial'])
        self.assertEqual(job['settings']['viewing_display'], 'uhd_close')

    def test_legacy_persisted_analysis_does_not_run_on_ordinary_queue(self):
        saved = {**DEFAULTS, 'perceptual': True, 'perceptual_trial': True, 'resolution': 'auto', 'viewing_display': 'fhd'}
        ident = self.e.enqueue('avc.mkv', profile=saved)
        self.e.db.execute('INSERT OR REPLACE INTO config VALUES (1,?)', (json.dumps(saved),))
        self.e.db.commit()
        other = Engine(self.e.data, self.e.source, self.e.destination)
        try:
            self.assertTrue(other.settings['perceptual'])
            self.assertFalse(other.settings['perceptual_trial'])
            self.assertEqual(other.settings['viewing_display'], 'fhd')
            self.assertEqual(other.settings['resolution'], 'auto')
            snapshot = next(j for j in other.jobs() if j['id']==ident)['settings']
            self.assertTrue(snapshot['perceptual'])
            self.assertFalse(snapshot['perceptual_trial'])
        finally:
            other.db.close()

    def test_priority_and_resolution_are_shared_by_scan_manual_and_preview(self):
        self.configure([
            rule('DV', input_codecs=['hevc'], input_ranges=['Dolby Vision'], operation='recompress', quality_mode='size_target', target_gb=30),
            rule('HEVC audio', input_codecs=['hevc'], operation='copy', audio_mode='languages', audio_languages=['spa']),
            rule('AVC to HEVC', input_codecs=['h264'], codec='hevc', quality_mode='quality'),
        ], 'skip')
        files = {f['path']: f for f in self.e.files()}
        self.assertEqual(files['hdr.mkv']['rule_name'], 'DV')
        self.assertEqual(files['hevc.mkv']['operation'], 'copy')
        self.assertTrue(files['vp9.webm']['excluded'])
        self.assertEqual(self.e.preview_source('hdr.mkv')['profile']['target_gb'], 30)
        with self.assertRaisesRegex(ValueError, 'ninguna regla'):
            self.e.enqueue('vp9.webm')
        self.e.enqueue('avc.mkv', retry_existing=True)
        self.assertEqual(self.e.scan()['added'], 2)
        jobs = {j['source']: j['settings'] for j in self.e.jobs()}
        self.assertEqual(jobs['avc.mkv']['quality_mode'], 'quality')
        self.assertEqual(jobs['hdr.mkv']['_rule_name'], 'DV')
        self.assertEqual(jobs['hevc.mkv']['audio_languages'], ['spa'])
        self.assertEqual(self.e.scan()['added'], 0)

    def test_recompression_omits_codecs_that_no_selected_card_encodes(self):
        def card(ident, *codecs, backend='vaapi'):
            return {'id': backend, 'gpu_id': ident, 'name': ident, 'codecs': list(codecs)}
        reason = 'Recomprimir vídeo no está disponible'
        self.infos['av1.mkv'] = {**self.infos['hevc.mkv'], 'codec': 'av1'}
        path = self.e.source/'av1.mkv'
        path.write_bytes(b'video')
        os.utime(path, (time.time()-60,)*2)
        self.e.gpu = {'ready': True, 'error': '', 'backends': [card('pci:01', 'h264', 'hevc')]}
        self.configure([rule('All', operation='recompress')], 'skip')
        files = {f['path']: f for f in self.e.files()}
        self.assertEqual({name for name, f in files.items() if f['excluded']}, {'av1.mkv', 'vp9.webm'})
        self.assertIn(reason, files['av1.mkv']['reason'])
        with self.assertRaisesRegex(ValueError, reason):
            self.e.enqueue('av1.mkv')
        result = self.e.scan()
        self.assertEqual((result['added'], result['skipped'], result['errors']), (3, 2, []))
        # A card that encodes the codec makes the same file available, unless the rule uses another card.
        self.e.gpu['backends'].append(card('pci:02', 'h264', 'hevc', 'av1'))
        self.assertFalse({f['path']: f for f in self.e.files()}['av1.mkv']['excluded'])
        self.configure([rule('Old', operation='recompress', gpus=['pci:01'])], 'skip')
        self.assertTrue({f['path']: f for f in self.e.files()}['av1.mkv']['excluded'])
        # A missing card and a check in progress are not final, and a conversion has its own output codec.
        for settings, ready in [({'operation': 'recompress', 'gpus': ['pci:03']}, True),
                                ({'operation': 'recompress', 'gpus': ['pci:01']}, False), ({'operation': 'convert'}, True)]:
            self.assertFalse(media.cannot_recompress({**DEFAULTS, **settings}, {**self.e.gpu, 'ready': ready}, 'av1'))

    def test_unsupported_recompression_codec_moves_to_the_next_rule(self):
        self.infos['hevc.mkv']['codec'] = 'av1'
        self.e.gpu = {'ready': True, 'error': '', 'backends': [
            {'id': 'vaapi', 'gpu_id': 'pci:01', 'name': 'card', 'codecs': ['h264', 'hevc']}]}
        recompress, convert = rule('Recompress', operation='recompress'), rule('Convert', codec='hevc')
        def routed(name):
            return self.e.route_profile(self.e.source/name)[0]['_rule_name']
        self.configure([recompress, convert], 'skip')
        self.assertEqual([routed(name) for name in ('avc.mkv', 'hevc.mkv', 'vp9.webm')], ['Recompress', 'Convert', 'Convert'])
        self.e.gpu['backends'][0]['codecs'].append('av1')
        self.assertEqual(routed('hevc.mkv'), 'Recompress')
        self.e.gpu['backends'][0]['codecs'].remove('av1')
        self.configure([recompress], 'default')
        self.assertEqual(routed('hevc.mkv'), 'Perfil predeterminado')
        # A rule whose cards do not work with the general engine cannot recompress anything.
        self.e.gpu['backends'].append({'id': 'nvenc', 'gpu_id': 'pci:02', 'name': 'other', 'codecs': ['h264', 'hevc']})
        self.e.configure({'backend': 'nvenc'})
        self.configure([rule('Recompress', operation='recompress', gpus=['pci:01']), convert], 'skip')
        self.assertEqual(routed('avc.mkv'), 'Convert')
        self.e.configure({'backend': 'auto'})
        # Without another rule the omitted file still opens the comparison with its own profile.
        self.configure([recompress], 'skip')
        self.assertEqual(self.e.preview_source('hevc.mkv')['rule_name'], 'Recompress')

    def test_queued_recompression_recovers_when_its_card_returns(self):
        def card(ident, *codecs):
            return {'id': 'vaapi', 'gpu_id': ident, 'name': ident, 'codecs': list(codecs)}
        def queue():
            with patch.object(self.e, 'launch') as launch:
                self.e.dispatch_once()
            launch.assert_not_called()
            return next(j for j in self.e.jobs() if j['source'] == 'hevc.mkv')
        self.infos['hevc.mkv']['codec'] = 'av1'
        old, new = card('pci:01', 'hevc'), card('pci:02', 'hevc', 'av1')
        self.e.gpu = {'ready': True, 'error': '', 'backends': [old]}
        self.configure([rule('AV1', operation='recompress', input_codecs=['av1'], gpus=['pci:01', 'pci:02'])], 'skip')
        # The chosen card that encodes the codec is missing: the job waits and the card is searched for.
        self.assertEqual(self.e.scan()['added'], 1)
        job = queue()
        self.assertEqual(job['state'], 'queued')
        self.assertEqual(self.e.missing_cards, {'pci:02'})
        # Every chosen card is present and none encodes it: a failure that can be retried.
        self.e.gpu['backends'] = [old, card('pci:02', 'hevc')]
        job = queue()
        self.assertEqual((job['state'], job['detail']),
                         ('failed', 'Recomprimir vídeo no está disponible para este códec con la GPU seleccionada. Usa Convertir vídeo.'))
        # Retrying too early keeps the failure, also when the default profile excludes the file.
        for fallback in ('skip', 'default'):
            self.e.configure({'input_codecs': ['h264']})
            self.configure(self.e.routing['rules'], fallback)
            self.assertEqual(self.e.retry_failed(), 0)
            self.assertEqual(self.e.route_profile(self.e.source/'hevc.mkv')[0]['_rule_name'], 'AV1')
        self.e.gpu['backends'] = [old, new]
        self.assertEqual(self.e.retry_failed(), 1)

    def test_running_gpu_check_does_not_omit_recompression(self):
        self.infos['hevc.mkv']['codec'] = 'av1'
        self.e.gpu = {'ready': True, 'error': '', 'backends': [
            {'id': 'vaapi', 'gpu_id': 'pci:01', 'name': 'card', 'codecs': ['hevc']}]}
        profile = {**DEFAULTS, 'operation': 'recompress'}
        self.e.checking_gpu = True
        self.assertTrue(self.e.enqueue('hevc.mkv', profile=profile))
        # The application has no VP9 encoder, whatever the check finds.
        with self.assertRaisesRegex(ValueError, 'Recomprimir vídeo no está disponible'):
            self.e.enqueue('vp9.webm', profile=profile)

    def test_reorder_disable_fallback_and_retry_keep_queue_snapshot(self):
        first = rule('One', input_codecs=['hevc'], quality=21)
        second = rule('Two', input_codecs=['hevc'], quality=31)
        self.configure([first, second])
        ident = self.e.enqueue('hdr.mkv')
        self.assertEqual(self.e.jobs()[0]['settings']['quality'], 21)
        self.configure([second, first])
        self.assertEqual(self.e.jobs()[0]['settings']['quality'], 21)
        self.e.cancel(ident)
        self.e.retry(ident)
        self.assertEqual(self.e.jobs()[0]['settings']['quality'], 31)
        self.assertEqual(self.e.preview_source('avc.mkv')['rule_name'], 'Perfil predeterminado')
        self.configure([{**second, 'enabled': False}, first])
        self.assertEqual(self.e.preview_source('hdr.mkv')['rule_name'], 'One')
        other = Engine(self.e.data, self.e.source, self.e.destination)
        try:
            self.assertEqual(other.routing, self.e.routing)
        finally:
            other.db.close()

    def test_matched_rule_exclusion_does_not_fall_through(self):
        self.configure([rule('Already HEVC', input_codecs=['hevc'], skip_compliant=True), rule('All')])
        with self.assertRaisesRegex(ValueError, 'ya cumple'):
            self.e.enqueue('hevc.mkv')
        self.assertEqual(next(f for f in self.e.files() if f['path']=='hevc.mkv')['rule_name'], 'Already HEVC')
        self.assertFalse(self.e.jobs())

    def test_blu_ray_and_mkv_rules_are_independent_of_output_codec_and_audio(self):
        tracks = {'audio_mode': 'languages', 'audio_languages': ['spa']}
        convert = rule('AVC', input_extensions=['.mkv'], input_codecs=['h264'],
                       operation='convert', codec='hevc', resolution='1080')
        recompress = rule('Recompress', input_extensions=['.iso', '.mkv'], input_codecs=['hevc'],
                          operation='recompress', **tracks)
        self.configure([convert, recompress], 'skip')
        path = self.e.source / 'avc.mkv'
        avc = self.infos['avc.mkv']
        hevc = {**avc, 'codec': 'hevc', 'width': 3840, 'height': 2160}
        for info, disc, name in [(avc, None, 'AVC'), (hevc, None, 'Recompress'),
                                 (hevc, {'playlist': 1}, 'Recompress')]:
            profile, _ = self.e.route_profile(path, info, disc=disc)
            self.assertEqual(profile['_rule_name'], name)
            if name == 'Recompress':
                self.assertEqual(profile['audio_languages'], ['spa'])
                self.assertEqual(profile['operation'], 'recompress')
        self.assertEqual(self.e.route_profile(path, avc)[0]['codec'], 'hevc')

        self.configure([rule('Blu-ray', input_extensions=['.iso'], input_codecs=['h264'],
                             codec='hevc', **tracks)], 'skip')
        for width in (1920, 3840):
            info = {**avc, 'width': width}
            profile, _ = self.e.route_profile(path, info, disc={'playlist': 1})
            self.assertEqual(profile['codec'], 'hevc')
            with self.assertRaisesRegex(ValueError, 'ninguna regla'):
                self.e.route_profile(path, {**info, 'codec': 'hevc'}, disc={'playlist': 1})
        self.configure([rule('ISO HEVC', input_extensions=['.iso'], input_codecs=['hevc'],
                             operation='recompress', **tracks)], 'skip')
        for width in (1920, 3840):
            profile, _ = self.e.route_profile(path, {**avc, 'codec': 'hevc', 'width': width}, disc={'playlist': 1})
            self.assertEqual(profile['operation'], 'recompress')
            self.assertEqual(profile['audio_languages'], ['spa'])

    def test_output_resolution_only_applies_to_conversion(self):
        path = self.e.source / 'hevc.mkv'
        for operation, expected in [('convert', '1080'), ('recompress', 'original'), ('copy', 'original')]:
            self.configure([rule('HEVC', input_resolution='4k', operation=operation, resolution='1080')], 'skip')
            for width, height in [(1920, 1080), (3840, 1608)]:
                info = {**self.infos['hevc.mkv'], 'width': width, 'height': height}
                profile, _ = self.e.route_profile(path, info)
                self.assertEqual(profile['_rule_name'], 'HEVC')
                self.assertNotIn('input_resolution', profile)
                self.assertEqual(profile['resolution'], expected)

    def test_input_size_and_bitrate_conditions_choose_complementary_rules(self):
        path = self.e.source/'hevc.mkv'
        boundary = round(.01*1024**3)
        with path.open('r+b') as handle:
            handle.truncate(boundary)
        os.utime(path, (time.time()-60,)*2)
        self.infos['hevc.mkv']['bit_rate'] = 10_000_000
        above = rule('Large', input_codecs=['hevc'], input_size_mode='above',
                     input_size_gb=.01, input_bitrate_mode='above', input_bitrate_mbps=10,
                     operation='recompress')
        below = rule('At most', input_codecs=['hevc'], input_size_mode='at_most',
                     input_size_gb=.01, input_bitrate_mode='at_most', input_bitrate_mbps=10,
                     operation='copy', audio_mode='languages', audio_languages=['spa'])
        self.configure([above, below], 'skip')
        file = next(f for f in self.e.files() if f['path']=='hevc.mkv')
        self.assertEqual(file['rule_name'], 'At most')
        self.assertEqual(file['video_bitrate'], 10_000_000)
        self.assertEqual(file['video_bitrate_source'], 'metadata')
        with path.open('r+b') as handle:
            handle.truncate(boundary + 1)
        os.utime(path, (time.time()-60,)*2)
        self.infos['hevc.mkv']['bit_rate'] = 10_000_001
        self.assertEqual(self.e.preview_source('hevc.mkv')['rule_name'], 'Large')
        ident = self.e.enqueue('hevc.mkv')
        self.assertEqual(next(j for j in self.e.jobs() if j['id']==ident)['settings']['operation'], 'recompress')

    def test_missing_bitrate_is_measured_only_for_relevant_rule_and_cached(self):
        a = rule('AVC only', input_codecs=['h264'], input_bitrate_mode='above', input_bitrate_mbps=10)
        b = rule('HEVC rate', input_codecs=['hevc'], input_bitrate_mode='above', input_bitrate_mbps=10)
        self.configure([a, b], 'skip')
        path = self.e.source/'hevc.mkv'
        with patch.object(media, 'measure_video_bitrate', return_value=12_000_000) as measure:
            listing = next(f for f in self.e.files() if f['path']=='hevc.mkv')
            self.assertTrue(listing['excluded'])
            self.assertIsNone(listing['video_bitrate'])
            self.assertIn('pendiente de medir', listing['reason'])
            measure.assert_not_called()
            profile, info = self.e.route_profile(path)
            self.assertEqual(profile['_rule_name'], 'HEVC rate')
            self.assertEqual(info['source_video_bitrate'],12_000_000)
            self.e.route_profile(path)
            measure.assert_called_once()
            self.assertEqual(self.e.inspect(path, measure_bitrate=True)['source_video_bitrate'], 12_000_000)
            measure.assert_called_once()

    def test_declared_bitrate_reads_video_track_tags(self):
        self.assertEqual(media.declared_video_bitrate({'bit_rate':None, 'tags':{'BPS-eng':'24656339'}}), 24656339)
        self.assertEqual(media.declared_video_bitrate({'bit_rate':'8000000','tags':{'BPS':'9000000'}}), 8000000)
        self.assertEqual(media.declared_video_bitrate({'bit_rate':'N/A','tags':{'BPS':'0'}}), 0)

    def test_inventory_shows_completed_versions_and_current_job(self):
        self.configure([rule('HEVC', input_codecs=['hevc'])], 'skip')
        first = self.e.enqueue('hevc.mkv')
        self.e.update(first, state='completed', output_size=500, finished=time.time())
        item = next(f for f in self.e.files() if f['path']=='hevc.mkv')
        self.assertEqual(item['job']['state'],'completed')
        self.assertEqual(item['result']['id'],first)
        self.assertEqual(item['completed_count'],1)
        self.assertEqual(item['details']['codec'],'hevc')
        self.assertEqual(item['details']['width'],1920)
        self.assertEqual(item['details']['audio'][0]['language'],'spa')
        second = self.e.enqueue('hevc.mkv', retry_existing=True)
        self.assertNotEqual(first,second)
        item = next(f for f in self.e.files() if f['path']=='hevc.mkv')
        self.assertEqual(item['job']['id'],second)
        self.assertEqual(item['job']['state'],'queued')
        self.assertEqual(item['result']['id'],first)
        self.assertEqual(item['completed_count'],1)
        self.assertIsNone(self.e.enqueue('hevc.mkv', retry_existing=True))
        self.e.update(second, state='completed', output_size=400, finished=time.time())
        item = next(f for f in self.e.files() if f['path']=='hevc.mkv')
        self.assertEqual(item['completed_count'],2)
        self.assertEqual(item['result']['id'],second)

    def test_inventory_reports_progress_and_reuses_file_list(self):
        events = iter(self.e.file_inventory())
        first = next(events)
        self.assertEqual(first, {'processed':0,'total':4,'file':None})
        rest = list(events)
        self.assertEqual([e['processed'] for e in rest], [1,2,3,4])
        self.assertTrue(all(e['total']==4 for e in rest))
        self.assertEqual([e['file'] for e in rest], self.e.files())

    def test_validation(self):
        with self.assertRaises(ValidationError):
            RoutingSettings(rules=[rule('Missing limit', quality_mode='disabled', limit_mode='none')])

        with self.assertRaises(ValidationError):
            RoutingSettings(rules=[rule('duplicate'), rule('duplicate')])
        with self.assertRaises(ValidationError):
            RoutingSettings(rules=[rule('empty', input_codecs=[])])
