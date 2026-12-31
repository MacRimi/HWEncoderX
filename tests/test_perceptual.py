import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from hwencoderx import media, perceptual, quality, profiles
from hwencoderx.app import Settings
from hwencoderx.engine import DEFAULTS
from pydantic import ValidationError


class PerceptualTests(unittest.TestCase):
    def test_interlaced_reference_counts_both_fields_of_each_picture(self):
        def probe(args):
            return json.dumps({'packets': [{'pts_time': n / 50, 'size': 100} for n in range(10)]})
        packets = perceptual.video_packets('clip.mkv', 3, probe, picture_times=[.04, .08, .12])
        self.assertEqual([pts for pts, size in packets], [.04, .06, .08, .1, .12, .14])
        self.assertEqual(sum(size for pts, size in packets), 600)
        self.assertEqual(len(perceptual.video_packets('clip.mkv', 3, probe)), 3)

    def test_interlaced_sample_seeks_in_the_original_and_counts_only_that_interval(self):
        plan = ['ffmpeg', '-i', 'source', '-vf', 'scale_qsv', '-c:v', 'hevc_qsv', '-c:a', 'copy']
        args = perceptual.sample_args(plan, 'source', 'candidate.mkv', 3, seek=298.144)
        self.assertEqual(args[args.index('-i')-2:args.index('-i')+2], ['-ss', '298.144', '-i', 'source'])
        def probe(args):
            self.assertIn('298.144000%+5', args)
            return json.dumps({'packets': [{'pts_time': 298 + n / 50, 'size': 100} for n in range(20)]})
        packets = perceptual.video_packets('source', 3, probe, picture_times=[.016, .056, .096], offset=298.144)
        self.assertEqual([round(pts, 2) for pts, size in packets], [298.16, 298.18, 298.2, 298.22, 298.24, 298.26])

    def test_auto_resolution_requires_analysis_and_sdr(self):
        with self.assertRaises(ValidationError):
            Settings(resolution='auto')
        with self.assertRaises(ValidationError):
            Settings(resolution='auto', perceptual=True, color='preserve')
        self.assertEqual(Settings(resolution='auto', perceptual=True).resolution, 'auto')

    def test_screen_fit_and_original_resolution(self):
        info = {'width': 3840, 'height': 2160}
        p = {'resolution': 'auto', 'viewing_display': 'uhd_living'}
        self.assertEqual(perceptual.resolution_options(p, info, perceptual.display(p)), ('1440', 'original'))
        p['viewing_display'] = 'fhd'
        self.assertEqual(perceptual.resolution_options(p, info, perceptual.display(p)), ('1080', '1080'))
        p.update(viewing_display='custom', screen_inches=65, viewing_distance=3.1)
        self.assertEqual(perceptual.display(p)['candidate'], '1440')
        p['resolution'] = 'original'
        self.assertEqual(perceptual.resolution_options(p, info, perceptual.display(p)), ('original', 'original'))

    def test_short_clip_decodes_by_frame_index_instead_of_seeking(self):
        screen = perceptual.analysis_display({**DEFAULTS, 'viewing_display': 'uhd_living'}, {'width':3840, 'height':2160})
        plan = perceptual.decode_plan({'id':'nvenc','device':'/dev/dri/renderD129'}, 'p010le')
        raw = perceptual.raw_args(plan, Path('source'), Path('raw'), screen, 'p010le', 24, seek=3.1, frame_start=77)
        self.assertNotIn('-ss', raw)
        self.assertIn('select=gte(n\\,77)', raw[raw.index('-vf')+1])
        self.assertEqual(raw[raw.index('-frames:v')+1], '24')

    def test_analysis_is_capped_by_source_and_display(self):
        for screen_name in ('uhd_living', 'uhd_close', 'fhd'):
            for width, height in ((1280, 720), (1920, 1080)):
                settings = {**DEFAULTS, 'viewing_display': screen_name, 'resolution': 'auto'}
                info = {'width': width, 'height': height}
                screen = perceptual.analysis_display(settings, info)
                self.assertEqual(perceptual.analysis_raster(screen), (width, height))
                self.assertEqual(perceptual.resolution_options(settings, info, screen), ('original', 'original'))
                self.assertEqual(perceptual.model_path(screen, 24, False).name, 'vmaf_v1.0.16_3d0h.json')
                plan = perceptual.decode_plan({'id': 'nvenc', 'device': '/dev/dri/renderD129'}, 'nv12')
                raw = perceptual.raw_args(plan, Path('source'), Path('raw'), screen, 'nv12', 24)
                self.assertIn(f'scale=w={width}:h={height}', raw[raw.index('-vf')+1])
                metric = perceptual.metric_args(Path('ref'), Path('dist'), Path('result'), screen,
                                                perceptual.model_path(screen, 24, False), (width, height, 8), False, info)
                self.assertEqual(metric[metric.index('-w')+1], str(width))
                self.assertEqual(metric[metric.index('-h')+1], str(height))
        settings = {**DEFAULTS, 'viewing_display': 'uhd_living'}
        screen = perceptual.analysis_display(settings, {'width': 3840, 'height': 1608})
        self.assertEqual(perceptual.analysis_raster(screen), (3840, 2160))
        self.assertTrue(perceptual.model_path(screen, 24, True).name.endswith('_2160.json'))
        screen = perceptual.analysis_display({**settings, 'viewing_display': 'fhd'}, {'width': 3840, 'height': 2160})
        self.assertEqual(perceptual.analysis_raster(screen), (1920, 1080))

    def test_independent_perceptual_simulates_uhd_playback_without_upscaling_output(self):
        for width, height in ((1920,1080), (1920,960)):
            info = {'width':width, 'height':height}
            for choice, model, goal in (('uhd_living','3d0h',(6.0,9.0)), ('uhd_close','1d5h',(3.0,6.0))):
                settings = {**DEFAULTS,'quality_mode':'disabled','perceptual':True,'resolution':'auto','viewing_display':choice}
                screen = perceptual.analysis_display(settings, info)
                self.assertEqual(perceptual.analysis_raster(screen), (3840,2160))
                self.assertTrue(screen['analysis_upscaled'])
                self.assertTrue(perceptual.model_path(screen, 24, False).name.endswith(f'_{model}_2160.json'))
                self.assertEqual(perceptual.quality_targets(screen, False), goal)
                self.assertEqual(perceptual.resolution_options(settings, info, screen), ('original','original'))
                self.assertFalse(quality.resizing(settings,info))
                self.assertEqual(perceptual.analysis_raster(perceptual.analysis_display({**settings,'perceptual':False},info)), (1920,1080))
            screen = perceptual.analysis_display({**settings,'viewing_display':'fhd'},info)
            self.assertEqual(perceptual.analysis_raster(screen),(1920,1080))
            self.assertFalse(screen['analysis_upscaled'])

    def test_large_output_resolution_never_upscales_hd_sources(self):
        for width, height in ((1280, 720), (1920, 1080)):
            info = {'width': width, 'height': height}
            settings = {**DEFAULTS, 'resolution': '2160', 'scale_mode': 'restore'}
            self.assertFalse(quality.resizing(settings, info))
            self.assertEqual(quality.scaling_mode(settings, info, {'id': 'nvenc'}), 'original')
            self.assertEqual(perceptual.resolution_options(settings, info, perceptual.display(settings)), ('original', 'original'))
            self.assertFalse(quality.resizing({**settings, 'resolution': 'auto', 'viewing_display': 'uhd_living'}, info))

    def test_fixed_viewing_profile_is_deterministic_without_trial(self):
        settings = {**DEFAULTS, 'perceptual': True, 'resolution': 'auto', 'viewing_display': 'fhd'}
        info = {'width': 3840, 'height': 2160, 'hdr': 'SDR', 'fps': 24, 'bit_depth': 8, 'duration': 90}
        effective = profiles.effective(settings, info)
        self.assertEqual(effective['resolution'], '1080')
        self.assertFalse(perceptual.trial_enabled(effective))
        for backend, name, value in [('nvenc', 'Quadro P1000', 23), ('qsv', 'Alder Lake-P', 11), ('vaapi', 'Radeon 680M', 18)]:
            engine = {'id': backend, 'name': name}
            self.assertEqual(quality.resolve(effective, info, engine)['value'], value)
        trial = {**settings, 'perceptual_trial': True}
        self.assertEqual(profiles.effective(trial, info)['resolution'], 'auto')
        self.assertTrue(perceptual.trial_enabled(trial))

    def test_perceptual_is_bypassed_below_screen_resolution(self):
        card = {'id': 'nvenc', 'name': 'Quadro P1000'}
        for width, height, screen in ((1920,1080,'uhd_living'), (1280,720,'uhd_close'), (1280,720,'fhd')):
            info = {'width':width, 'height':height, 'fps':24, 'bit_depth':8, 'hdr':'SDR'}
            for trial in (False, True):
                settings = {**DEFAULTS, 'perceptual':True, 'perceptual_trial':trial,
                            'viewing_display':screen, 'resolution':'auto', 'quality_mode':'quality'}
                effective = profiles.effective(settings, info)
                self.assertFalse(perceptual.enabled(effective))
                self.assertFalse(perceptual.trial_enabled(effective))
                self.assertEqual(effective['resolution'], 'original')
                resolved = quality.resolve(settings, info, card)
                self.assertEqual(resolved['value'], 20 if height > 720 else 19)
                self.assertIn('perceptual_skipped', resolved)
                self.assertNotIn('perceptual_profile', resolved)
        settings = {**DEFAULTS, 'perceptual':True, 'perceptual_trial':True, 'viewing_display':'uhd_living'}
        self.assertTrue(perceptual.trial_enabled(profiles.effective(settings, {'width':3840, 'height':1608})))
        self.assertTrue(perceptual.trial_enabled(profiles.effective({**settings, 'viewing_display':'fhd'}, {'width':1920, 'height':804})))

    def test_saving_is_required_when_selecting_perceptual_candidate(self):
        saving = {'value': 24, 'resolution': 'original', 'bytes': 90, 'source_bytes': 100, 'passed': False, 'worst_drop': 4, 'worst_p95_drop': 5}
        growing = {'value': 20, 'resolution': 'original', 'bytes': 147, 'source_bytes': 100, 'passed': True, 'worst_drop': 2, 'worst_p95_drop': 4}
        other = {'value': 28, 'resolution': 'original', 'bytes': 70, 'source_bytes': 100, 'passed': False, 'worst_drop': 7, 'worst_p95_drop': 9}
        rows = [(c, {}, ()) for c in (saving, growing, other)]
        selected = perceptual.preferred_candidate(rows, 3, 7)
        self.assertEqual(selected[0], saving)
        self.assertEqual(perceptual.preferred_candidate(rows, 3, 7, require_encoding=True)[0], growing)
        self.assertEqual(perceptual.preferred_candidate([rows[0], rows[2]], 3, 7, require_encoding=True)[0], saving)
        larger_miss = {**growing, 'passed': False, 'worst_drop': 3.2}
        larger_row = (larger_miss, {}, ())
        self.assertEqual(perceptual.preferred_candidate([rows[0], larger_row], 3, 7, require_encoding=True)[0], saving)
        self.assertEqual(perceptual.preferred_candidate([larger_row], 3, 7, require_encoding=True)[0], larger_miss)
        self.assertGreater(perceptual.next_quality_value([growing], 'original', 20, 10, 3, 7), 20)
        self.assertGreaterEqual(perceptual.next_quality_value([growing, saving], 'original', 24, 10, 3, 7), 21)
        passing = {**other, 'passed': True, 'worst_drop': 2, 'worst_p95_drop': 4}
        self.assertEqual(perceptual.preferred_candidate([*rows, (passing, {}, ())], 3, 7)[0], passing)
        self.assertEqual(perceptual.preferred_candidate([*rows, (passing, {}, ())], 3, 7, require_encoding=True)[0], passing)
        self.assertIsNone(perceptual.preferred_candidate([(growing, {}, ())], 3, 7))
        growth = {**growing, 'value': 23}
        self.assertIsNone(perceptual.next_quality_value([saving, growth], 'original', 23, 10, 3, 7))

    def test_perceptual_target_compares_full_reference_at_every_display(self):
        info = {'width': 3840, 'height': 2160}
        for display, sdr, hdr in (
                ('fhd', (3.5, 7), (5, 9)),
                ('uhd_living', (6, 9), (7.5, 11)),
                ('uhd_close', (3, 6), (4, 8))):
            screen = perceptual.analysis_display({'viewing_display': display}, info)
            self.assertEqual(perceptual.quality_targets(screen, False), sdr)
            self.assertEqual(perceptual.quality_targets(screen, True), hdr)
        screen = perceptual.analysis_display({'viewing_display': 'uhd_living'}, info)
        targets = perceptual.quality_targets(screen, True)
        scores = perceptual.comparison({0:108,4:108,8:108},{0:98,4:98,8:98})
        self.assertEqual(scores['drop'], 10)
        self.assertFalse(perceptual.scene_passes(scores, *targets))
        acceptable = perceptual.comparison({0:108,4:108,8:108},{0:103,4:103,8:103})
        self.assertTrue(perceptual.scene_passes(acceptable, *targets))
        bad_frames = perceptual.comparison({0:108,4:108,8:108},{0:107,4:107,8:96})
        self.assertFalse(perceptual.scene_passes(bad_frames, *targets))

    def test_nvenc_cq_explicit_ceiling_respects_user_limit(self):
        engine = {'id':'nvenc','name':'Quadro P1000','capped_quality_formats':{}}
        info = {'width':3840,'height':2160,'bit_depth':10,'fps':24,'duration':16,'hdr':'HDR10','bit_rate':88000000}
        settings = {**DEFAULTS,'perceptual':True,'quality_mode':'quality','viewing_display':'uhd_living'}
        resolved = quality.resolve(settings, info, engine)
        self.assertEqual(resolved['cq_maxrate'],88000000)
        args = media.encoder_args('nvenc','hevc',24,engine,maxrate=resolved['cq_maxrate'],pixel_format='p010le')
        self.assertEqual(args[args.index('-maxrate')+1],'88000000')
        self.assertNotIn('cq_maxrate',quality.resolve({**settings,'_nvenc_cq_maxrate':0},info,engine))
        limited = quality.resolve({**settings,'limit_mode':'bitrate_target','target_mbps':20},info,engine)
        self.assertNotIn('cq_maxrate',limited)
        self.assertLess(limited['maxrate'],20_000_000)

    def test_quality_override_preserves_mode_and_limit(self):
        engine = {'id': 'nvenc', 'name': 'Quadro P1000', 'capped_quality_formats': {'hevc': ['nv12']}}
        info = {'width': 1920, 'height': 1080, 'duration': 100, 'fps': 24, 'bit_depth': 8, 'bit_rate': 8000000}
        settings = {**DEFAULTS, 'perceptual': True, 'quality_mode': 'balanced', 'limit_mode': 'bitrate_target', 'target_mbps': 5}
        normal = quality.resolve(settings, info, engine)
        measured = quality.resolve({**settings, '_perceptual_value': 24}, info, engine)
        self.assertEqual(measured['value'], 24)
        self.assertEqual(measured['mode'], 'balanced')
        self.assertEqual(measured['maxrate'], normal['maxrate'])
        self.assertEqual(measured['rate_control'], 'capped_quality')

    def test_scores_are_paired_and_penalize_bad_scene(self):
        values = {0: 108, 4: 107, 8: 109}
        summary = perceptual.comparison(values, {0: 106, 4: 106, 8: 89})
        self.assertEqual(summary['p95_drop'], 20)
        self.assertEqual(summary['drop'], 7.67)
        with self.assertRaises(ValueError):
            perceptual.comparison(values, {1: 106, 4: 106, 8: 89})

    def test_fourth_trial_requires_near_miss_and_savings(self):
        candidate = {'passed': False, 'worst_drop': 7.4, 'worst_p95_drop': 11.4, 'estimated_video_saving_percent': 50}
        self.assertTrue(perceptual.near_miss(candidate, 7, 12))
        self.assertFalse(perceptual.near_miss({**candidate, 'estimated_video_saving_percent': 0}, 7, 12))
        self.assertFalse(perceptual.near_miss({**candidate, 'worst_drop': 10}, 7, 12))

    def test_missing_temporary_space_is_not_a_gpu_failure(self):
        usage = shutil.disk_usage(tempfile.gettempdir())
        info = {'width': 1920, 'height': 1080, 'fps': 24, 'duration': 7200, 'codec': 'h264', 'hdr': 'SDR', 'bit_depth': 8, 'video_index': 0}
        with tempfile.NamedTemporaryFile() as source, patch.object(perceptual, 'available', return_value=True), \
                patch.object(perceptual.shutil, 'disk_usage', return_value=usage._replace(free=1024**3)):
            with self.assertRaises(perceptual.NoTemporarySpace) as failure:
                perceptual.optimize(Path(source.name), Path('out'), info, {**DEFAULTS, 'perceptual': True, 'quality_mode': 'disabled'},
                                    {}, {'id': 'nvenc'}, {}, None, lambda *_: None, lambda: False)
            self.assertIn(str(Path(tempfile.gettempdir())), str(failure.exception))
            self.assertRegex(str(failure.exception), r'necesita 2,8 GB y faltan 1,8 GB\.$')
        self.assertFalse(perceptual._ANALYSIS_SLOT.locked())

    def test_full_temporary_disk_during_the_analysis_has_the_same_reason(self):
        info = {'width': 1920, 'height': 1080, 'fps': 24, 'duration': 7200, 'codec': 'h264', 'hdr': 'SDR', 'bit_depth': 8, 'video_index': 0}
        def full(*args, **kwargs):
            raise ValueError('av_interleaved_write_frame(): No space left on device')
        with tempfile.NamedTemporaryFile() as source, patch.object(perceptual, 'available', return_value=True), \
                patch.object(perceptual, 'require_space'), patch.object(perceptual.media, 'plan', side_effect=full):
            with self.assertRaisesRegex(perceptual.NoTemporarySpace, 'Falta espacio en'):
                perceptual.optimize(Path(source.name), Path('out'), info, {**DEFAULTS, 'perceptual': True, 'quality_mode': 'disabled'},
                                    {}, {'id': 'nvenc'}, {}, None, lambda *_: None, lambda: False)

    def test_raw_timeline_requires_matching_frame_count(self):
        log = 'sample_pts=0.0\nsample_pts=0.042\nsample_pts=0.083\n'
        self.assertEqual(perceptual.raw_timeline(log, 3), [0, .042, .083])
        with self.assertRaises(ValueError):
            perceptual.raw_timeline(log, 4)

    def test_hdr_model_color_and_gpu_decode(self):
        screen = {'height': 2160, 'model': '3d0h'}
        model = perceptual.model_path(screen, 60, True)
        self.assertIn('hdr_vmaf_v1.1.8_hfr', model.name)
        args = perceptual.metric_args(Path('ref'), Path('dist'), Path('result'), screen, model,
                                     (3840, 2160, 10), True, {'color_transfer': 'smpte2084', 'color_range': 'tv'})
        self.assertEqual(args[args.index('--color_trc_ref') + 1], 'pq')
        self.assertEqual(args[args.index('--color_primaries_dist') + 1], 'bt2020')
        for backend in ('nvenc', 'qsv', 'vaapi'):
            plan = perceptual.decode_plan({'id': backend, 'device': '/dev/dri/renderD128'}, 'p010le')
            self.assertEqual(plan[plan.index('-hwaccel') + 1], 'cuda' if backend == 'nvenc' else backend)
            self.assertIn('-noauto_conversion_filters', plan)


if __name__ == '__main__':
    unittest.main()

class AdaptiveHierarchyTests(unittest.TestCase):
    def test_dense_dolby_vision_qsv_uses_validated_adaptive_rate_without_user_limit(self):
        profile = Settings(operation='recompress', quality_mode='disabled', perceptual=True).model_dump()
        info = {'codec':'hevc', 'width':3840, 'height':2160, 'duration':100, 'fps':24,
                'bit_depth':10, 'source_video_bitrate':88_000_000, 'hdr':'Dolby Vision'}
        engine = {'id':'qsv','name':'Alder Lake-P','qsv_adaptive_bitrate_formats':{'hevc':['p010le']}}
        initial = quality.resolve(profile, info, engine)
        self.assertEqual(initial['rate_control'], 'vbr')
        self.assertTrue(initial['native_perceptual_rate'])
        self.assertNotIn('compression_limit', initial)
        self.assertNotIn('value', initial)
        self.assertEqual(initial['bitrate'], int(88_000_000 * .74))
        reduced = quality.resolve({**profile,'_rate_scale':.75,'_perceptual_rate_search':True}, info, engine)
        self.assertEqual(reduced['bitrate'], 66_000_000)
        args = media.encoder_args('qsv','hevc',None,engine,reduced['bitrate'],reduced['maxrate'],reduced['bufsize'],'vbr','p010le')
        self.assertIn('-extbrc', args)
        self.assertNotIn('-global_quality', args)
        fixed = {**profile,'perceptual':False,'_fixed_perceptual':True,'_perceptual_rate_search':True,
                 '_perceptual_bitrate':reduced['bitrate'],'_perceptual_maxrate':reduced['maxrate'],'_rate_scale':.75}
        self.assertEqual(quality.resolve(fixed,{**info,'source_video_bitrate':90_000_000},engine)['bitrate'],66_000_000)
        self.assertIn('value',quality.resolve(profile,{**info,'source_video_bitrate':24_000_000},engine))
        self.assertIn('value',quality.resolve(profile,{**info,'hdr':'HDR10'},engine))
        self.assertIn('value',quality.resolve(profile,info,{**engine,'qsv_adaptive_bitrate_formats':{}}))
        with self.assertRaises(ValueError):
            quality.resolve(fixed,info,{**engine,'qsv_adaptive_bitrate_formats':{}})

    def test_native_uhd_perceptual_seed_uses_measured_recompression_profiles(self):
        profile = Settings(operation='recompress', quality_mode='disabled', perceptual=True).model_dump()
        info = {'codec':'hevc', 'width':3840, 'height':2160, 'duration':100, 'fps':24,
                'bit_depth':10, 'source_video_bitrate':88_000_000, 'hdr':'HDR10'}
        for backend, name in (('nvenc','Quadro P1000'), ('qsv','Alder Lake-P')):
            engine = {'id':backend, 'name':name}
            for hdr, mode in (('SDR','compression'), ('HDR10','compression'), ('Dolby Vision','quality')):
                source = {**info, 'hdr':hdr}
                initial = quality.resolve(profile, source, engine)
                measured = quality.resolve(profiles.effective({**profile, 'quality_mode':mode, 'perceptual':False}, source), source, engine)
                expected = 24 if backend == 'nvenc' and hdr == 'HDR10' else measured['value']
                self.assertEqual(initial['value'], expected)
                self.assertEqual(initial['mode'], 'disabled')
                self.assertEqual(quality.resolve({**profile,'_perceptual_value':17}, source, engine)['value'], 17)

    def test_quality_disabled_keeps_perceptual_enabled_below_screen_resolution(self):
        profile = Settings(quality_mode='disabled', perceptual=True).model_dump()
        engine = {'id': 'nvenc', 'name': 'Quadro P1000'}
        info = {'width':3840, 'height':2160, 'duration':100, 'fps':24, 'bit_depth':8}
        self.assertTrue(perceptual.enabled(profile))
        self.assertIsNotNone(quality.resolve({**profile, 'perceptual_trial':True}, info, engine)['value'])
        lower = profiles.effective(profile, {**info, 'width':1920, 'height':1080})
        self.assertEqual(lower['quality_mode'], 'disabled')
        self.assertTrue(perceptual.enabled(lower))
        self.assertTrue(perceptual.trial_enabled(profiles.effective({**profile, 'perceptual_trial': True}, {**info, 'width':1920, 'height':1080})))
        with self.assertRaises(ValidationError):
            Settings(quality_mode='disabled')

    def test_explicit_controls_override_perceptual(self):
        for profile in (Settings(quality_mode='manual', perceptual=True),
                        Settings(limit_mode='size_target', perceptual=True)):
            self.assertFalse(profile.perceptual)
            self.assertFalse(perceptual.eligible(profile.model_dump()))
        for mode in ('bitrate_target', 'bitrate_percent'):
            self.assertTrue(Settings(quality_mode='disabled', perceptual=True, limit_mode=mode).perceptual)

    def test_starting_quality_and_rate_cap(self):
        engine = {'id':'nvenc','name':'Quadro P1000','capped_quality_formats':{}}
        info = {'width':3840,'height':2160,'bit_depth':10,'fps':24,'duration':100,'hdr':'HDR10','bit_rate':88000000}
        base = {**DEFAULTS,'perceptual':True,'perceptual_trial':True}
        values = [quality.resolve({**base,'quality_mode':mode},info,engine)['value'] for mode in ('quality','balanced','compression')]
        self.assertEqual(values,[20,24,26])
        limited = {**base, 'quality_mode':'disabled','limit_mode':'bitrate_target','target_mbps':20}
        first = quality.resolve(limited,info,engine)
        lower = quality.resolve({**limited,'_perceptual_rate_search':True,'_rate_scale':.65},info,engine)
        self.assertEqual(lower['rate_control'],'vbr')
        self.assertLess(lower['maxrate'],first['maxrate'])
        self.assertLess(first['maxrate'],20_000_000)


class SceneCoverageTests(unittest.TestCase):
    def test_duration_controls_coverage_and_keeps_preview_unchanged(self):
        for minutes, expected in ((1, 2), (10, 3), (30, 4), (60, 5), (90, 6), (120, 6)):
            fractions = perceptual.scene_fractions(minutes * 60)
            self.assertEqual(len(fractions), expected)
            self.assertEqual(sorted(fractions), list(fractions))
            self.assertTrue(all(0 < fraction < 1 for fraction in fractions))
        self.assertEqual(perceptual.scene_fractions(7200, sample=True), (.20, .70))
        self.assertEqual(perceptual.scene_fractions(6), (.1,))

    def test_long_movie_samples_cover_each_twenty_minute_interval(self):
        duration = 7200
        self.assertEqual([round(x * duration / 60) for x in perceptual.scene_fractions(duration)], [10, 30, 50, 70, 90, 110])
        for fps in (24, 30, 60):
            frames = perceptual.scene_frame_count(fps, duration, 6)
            self.assertGreaterEqual(frames, 16)
            self.assertLessEqual(frames * 6, max(96, 3 * perceptual.scene_frame_count(fps, duration, 2)))


class AdaptiveScenePriorityTests(unittest.TestCase):
    def test_native_uhd_search_refines_neighbor_when_close_to_quality_limit(self):
        passing = {'resolution':'original','value':8,'bytes':998,'source_bytes':1000,
                   'passed':True,'worst_drop':6.88,'worst_p95_drop':10.03}
        self.assertEqual(perceptual.next_quality_value([passing],'original',8,1,7.5,11,fine_search=True),9)
        self.assertEqual(perceptual.next_quality_value([passing],'original',8,1,7.5,11),11)
        failed = {**passing,'value':9,'bytes':850,'passed':False,'worst_drop':8.44,'worst_p95_drop':11.3}
        self.assertIsNone(perceptual.next_quality_value([passing,failed],'original',9,1,7.5,11,fine_search=True))

    def test_partial_failure_bounds_search_but_cannot_be_chosen(self):
        passing = {'resolution':'original','value':25,'bytes':70,'source_bytes':100,
                   'passed':True,'worst_drop':3,'worst_p95_drop':4}
        partial = {'resolution':'original','value':31,'passed':False,'rejected_early':True,
                   'tested_scene_count':1,'worst_drop':6,'worst_p95_drop':8}
        self.assertEqual(perceptual.next_quality_value([passing,partial],'original',31,8,5,10),28)
        self.assertEqual(perceptual.next_quality_value([partial],'original',31,8,5,10),29)
        self.assertEqual(perceptual.preferred_candidate([(passing,{},()),(partial,{},())],5,10)[0],passing)
        refined = {**passing,'value':28,'bytes':65}
        self.assertEqual(perceptual.next_quality_value([passing,partial,refined],'original',28,8,5,10),29)

    def test_qsv_search_can_refine_below_eight_without_choosing_growth(self):
        failed = {'resolution':'original','value':9,'bytes':65,'source_bytes':100,
                  'passed':False,'worst_drop':10.31,'worst_p95_drop':13.72}
        larger = {**failed,'value':6,'bytes':101,'passed':True,'worst_drop':7.12,'worst_p95_drop':9.71}
        closer = {**failed,'value':7,'bytes':92,'worst_drop':8.04,'worst_p95_drop':11.07}
        self.assertEqual(perceptual.next_quality_value([failed],'original',9,1,7.5,11),6)
        self.assertEqual(perceptual.next_quality_value([failed,larger],'original',6,1,7.5,11),7)
        selected = perceptual.preferred_candidate([(v,{},()) for v in (failed,larger,closer)],7.5,11)
        self.assertEqual(selected[0],closer)
        self.assertFalse(selected[0]['passed'])

    def test_measured_difficulty_precedes_packet_size(self):
        scenes = [(None,None,None,16,[(0,100)],None,None),
                  (None,None,None,16,[(0,1000)],None,None)]
        self.assertEqual(perceptual.prioritize_scenes(scenes,[],'original',5,10),[1,0])
        candidates = [{'resolution':'original','scenes':[{'scene_index':0,'drop':6,'p95_drop':8},
                                                          {'scene_index':1,'drop':2,'p95_drop':4}]}]
        self.assertEqual(perceptual.prioritize_scenes(scenes,candidates,'original',5,10),[0,1])
