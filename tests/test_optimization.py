import io
from html.parser import HTMLParser
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from hwencoderx import hdr, media, profiles, quality, output, policy
from hwencoderx.engine import DEFAULTS


class OptimizationTests(unittest.TestCase):
    def setUp(self):
        self.info = {'codec':'hevc','video_index':0,'width':3840,'height':2160,'bit_depth':10,
                     'hdr':'Dolby Vision','dv_profile':8,'dv_compatibility_id':1,'dv_el_present':False,
                     'hdr10plus':True,'color_space':'bt2020nc','color_range':'tv',
                     'color_primaries':'bt2020','color_transfer':'smpte2084','duration':10,
                     'streams':[{'index':0,'codec_type':'video','codec_name':'hevc'},
                                {'index':1,'codec_type':'audio','codec_name':'eac3','tags':{'language':'spa'}},
                                {'index':2,'codec_type':'audio','codec_name':'truehd','tags':{'language':'eng'}}],
                     'packet_sizes':{'0':20000000,'1':1000000,'2':3000000}}
        self.settings = {**DEFAULTS,'audio_mode':'languages','audio_languages':['spa']}

    def test_copy_bypasses_conversion_controls_and_preserves_video(self):
        s = {**self.settings,'operation':'copy','codec':'av1','color':'sdr','resolution':'720','sharpen':'medium'}
        self.assertEqual(output.color(self.info,s),'Dolby Vision')
        args = media.plan_copy('a','b',self.info,s)
        self.assertNotIn('-hwaccel',args)
        self.assertNotIn('-vf',args)
        self.assertEqual(args[args.index('-c')+1],'copy')
        self.assertIn('0:1',args)
        self.assertNotIn('0:2',args)

    def test_recompress_uses_actual_codec_and_original_signal(self):
        s = profiles.effective({**DEFAULTS,'operation':'recompress','codec':'h264','resolution':'720','color':'sdr'},self.info)
        self.assertEqual(s['codec'],'hevc')
        self.assertEqual(s['color'],'preserve')
        self.assertEqual(s['resolution'],'original')
        self.assertEqual(quality.depth(s,self.info),10)

    def test_bitrate_previews_do_not_need_full_file_packet_statistics(self):
        for mode in ('bitrate_target','bitrate_percent','size_target'):
            settings = {**self.settings,'operation':'recompress','limit_mode':mode}
            self.assertTrue(profiles.needs_packet_stats(settings))
            self.assertEqual(profiles.needs_packet_stats(settings,sample=True),mode=='size_target')
        self.assertTrue(profiles.needs_packet_stats({**self.settings,'operation':'copy'}))

    def test_video_reduction_uses_video_bytes_not_total_file_size(self):
        s = {**self.settings,'quality_mode':'bitrate_percent','bitrate_reduction':40}
        r = quality.resolve(s,self.info,{'id':'nvenc'})
        self.assertEqual(r['compression_limit']['max_bitrate'],9600000)
        self.assertEqual(r['source_bitrate'],16000000)
        self.assertLess(r['bitrate'],r['maxrate']); self.assertLess(r['maxrate'],9600000)
        for engine in ('nvenc','qsv','vaapi'):
            args = media.encoder_args(engine,'hevc',None,bitrate=r['bitrate'],maxrate=r['maxrate'],bufsize=r['bufsize'])
            self.assertEqual(args[args.index('-b:v')+1], str(r['bitrate']))
            self.assertEqual(args[args.index('-maxrate')+1], str(r['maxrate']))
            self.assertNotIn('-cq',args)
            self.assertNotIn('-global_quality',args)

    def test_calibrated_hdr_profiles_respect_quality_and_source_budget(self):
        info = {**self.info,'source_video_bitrate':90_000_000}
        settings = {**self.settings,'operation':'recompress','color':'preserve','perceptual':False,'limit_mode':'none'}
        for backend,name,expected in (
                ('nvenc','Quadro P1000',(18,19,20)),
                ('qsv','Alder Lake-P GT1',(8,9,10)),
                ('vaapi','Alder Lake-P GT1',(16,18,20)),
                ('vaapi','Radeon 680M',(15,16,17))):
            engine = {'id':backend,'name':name}
            for mode,value in zip(('quality','balanced','compression'),expected):
                resolved = quality.resolve({**settings,'quality_mode':mode},info,engine)
                self.assertEqual(resolved['value'],value)
                if backend == 'nvenc':
                    self.assertEqual(resolved['cq_maxrate'],90_000_000)
            manual = quality.resolve({**settings,'quality_mode':'manual','quality':24},info,engine)
            self.assertEqual(manual['value'],24)
            disabled = quality.resolve({**settings,'quality_mode':'disabled','limit_mode':'bitrate_target','target_mbps':40},info,engine)
            self.assertEqual(disabled['rate_control'],'vbr')
            self.assertNotIn('value',disabled)
            self.assertNotIn('cq_maxrate',disabled)
        hdr10 = {**info, 'hdr':'HDR10', 'source_video_bitrate':64_195_260, 'fps':23.976}
        engine = {'id':'nvenc','name':'Quadro P1000'}
        self.assertEqual([quality.resolve({**settings,'quality_mode':mode},hdr10,engine)['value']
                          for mode in profiles.AUTOMATIC_QUALITY], [18,19,21])
        estimate = {**info, 'source_video_bitrate':0, 'packet_sizes':{}, 'bit_rate':0, 'container_bitrate':95_000_000}
        resolved = quality.resolve({**settings,'quality_mode':'quality'},estimate,{'id':'nvenc','name':'Quadro P1000'})
        self.assertEqual(resolved['cq_maxrate'],95_000_000)

    def test_regular_sdr_calibration_and_unknown_gpu_defaults(self):
        info = {**self.info, 'hdr':'SDR', 'width':1920, 'height':1080, 'fps':24,
                'bit_depth':8, 'source_video_bitrate':34_000_000}
        settings = {**self.settings, 'operation':'convert', 'codec':'hevc', 'color':'sdr',
                    'perceptual':False, 'limit_mode':'none'}
        for backend,name,expected in (
                ('nvenc','Quadro P1000',(20,23,26)),
                ('nvenc','GeForce RTX 4070',(20,23,26)),
                ('nvenc','NVIDIA GPU',(20,23,26)),
                ('qsv','Alder Lake-P GT1',(8,11,12)),
                ('vaapi','Alder Lake-P GT1',(14,17,20)),
                ('vaapi','Radeon 680M',(17,18,22))):
            engine = {'id':backend,'name':name}
            for mode,value in zip(profiles.AUTOMATIC_QUALITY,expected):
                resolved = quality.resolve({**settings,'quality_mode':mode},info,engine)
                self.assertEqual(resolved['value'],value)
                if backend == 'nvenc':
                    self.assertEqual(resolved['cq_maxrate'],34_000_000)
            self.assertEqual(quality.resolve({**settings,'quality_mode':'manual','quality':31},info,engine)['value'],31)
            limited = quality.resolve({**settings,'quality_mode':'disabled','limit_mode':'bitrate_target','target_mbps':6},info,engine)
            self.assertEqual(limited['rate_control'],'vbr')
            self.assertNotIn('cq_maxrate',limited)
        engine = {'id':'nvenc','name':'Quadro P1000'}
        low = {**info,'source_video_bitrate':4_000_000}
        self.assertEqual(quality.resolve(settings,low,engine)['cq_maxrate'],12_000_000)
        self.assertNotIn('cq_maxrate',quality.resolve({**settings,'_nvenc_cq_maxrate':0},low,engine))

    def test_rembrandt_avc_conversion_retains_conservative_quantizers(self):
        info = {**self.info, 'codec':'h264', 'hdr':'SDR', 'width':1920, 'height':1080,
                'fps':23.976, 'bit_depth':8, 'source_video_bitrate':7_819_686}
        settings = {**self.settings, 'operation':'convert', 'codec':'hevc', 'color':'sdr',
                    'perceptual':False, 'limit_mode':'none'}
        engine = {'id':'vaapi','name':'Rembrandt [Radeon 680M]'}
        self.assertEqual([quality.resolve({**settings,'quality_mode':mode},info,engine)['value']
                          for mode in profiles.AUTOMATIC_QUALITY], [17,18,20])

    def test_nvenc_motion_options_require_validated_codec_depth_and_rate_mode(self):
        gpu = {'id': 'nvenc', 'nvenc_motion_formats': {'hevc': ['p010le']},
               'nvenc_motion_bitrate_formats': {'vbr': {'hevc': ['p010le']}, 'capped_quality': {}}}
        args = media.encoder_args('nvenc', 'hevc', 24, gpu, pixel_format='p010le')
        self.assertEqual(args[args.index('-preset')+1], 'p6')
        self.assertEqual(args[args.index('-rc-lookahead')+1], '16')
        self.assertEqual(args[args.index('-spatial-aq')+1], '1')
        self.assertNotIn('-temporal-aq', args)
        args = media.encoder_args('nvenc', 'hevc', None, gpu, 1000000, 1200000, 1200000, 'vbr', 'p010le')
        self.assertIn('p6', args)
        self.assertEqual(args[args.index('-maxrate')+1], '1200000')
        capped = media.encoder_args('nvenc', 'hevc', 24, gpu, 1000000, 1200000, 1200000, 'capped_quality', 'p010le')
        self.assertIn('p5', capped)
        self.assertNotIn('-rc-lookahead', capped)
        self.assertIn('p5', media.encoder_args('nvenc', 'hevc', 24, gpu, pixel_format='nv12'))
        self.assertNotIn('-spatial-aq', media.encoder_args('qsv', 'hevc', 24, gpu, pixel_format='p010le'))

    def test_qsv_adaptive_options_require_validated_vbr_and_depth(self):
        engine = {'id': 'qsv', 'qsv_adaptive_bitrate_formats': {'hevc': ['p010le']}}
        args = media.encoder_args('qsv', 'hevc', None, engine, 1000000, 1200000, 1200000, 'vbr', 'p010le')
        self.assertEqual(args[args.index('-look_ahead_depth') + 1], '24')
        self.assertIn('-extbrc', args)
        self.assertNotIn('-global_quality', args)
        for mode, depth in [('vbr', 'nv12'), ('capped_quality', 'p010le')]:
            args = media.encoder_args('qsv', 'hevc', 24, engine, 1000000, 1200000, 1200000, mode, depth)
            self.assertNotIn('-extbrc', args)
        self.assertNotIn('-extbrc', media.encoder_args('qsv', 'hevc', 24, engine, pixel_format='p010le'))

    def test_dense_uhd_qsv_automatic_profiles_use_ordered_adaptive_bitrates(self):
        settings = {**self.settings, 'operation':'recompress', 'perceptual':False,
                    'color':'preserve', 'limit_mode':'none'}
        engine = {'id':'qsv','name':'Alder Lake-P GT1','qsv_adaptive_bitrate_formats':{'hevc':['p010le']}}
        for hdr, rate, scales in (('SDR',92_128_788,(.33,.22,.18)),
                                 ('HDR10',64_195_260,(.68,.60,.40)),
                                 ('Dolby Vision',87_457_253,(.91,.85,.80))):
            info = {**self.info,'hdr':hdr,'fps':23.976,'source_video_bitrate':rate}
            for mode, scale in zip(profiles.AUTOMATIC_QUALITY, scales):
                result = quality.resolve({**settings,'quality_mode':mode},info,engine)
                self.assertEqual(result['bitrate'],int(rate*scale))
                self.assertEqual(result['mode'],mode)
                self.assertTrue(result['native_automatic_rate'])
                self.assertNotIn('compression_limit',result)
                self.assertNotIn('value',result)
                args = media.encoder_args('qsv','hevc',None,engine,result['bitrate'],result['maxrate'],result['bufsize'],'vbr','p010le')
                self.assertIn('-extbrc',args)
        profile = {**settings,'quality_mode':'balanced'}
        info = {**self.info,'source_video_bitrate':87_457_253,'fps':23.976}
        self.assertIn('value',quality.resolve({**profile,'_perceptual_value':9},info,engine))
        self.assertIn('value',quality.resolve(profile,{**info,'source_video_bitrate':24_000_000},engine))
        self.assertIn('value',quality.resolve(profile,info,{**engine,'qsv_adaptive_bitrate_formats':{}}))
        self.assertIn('value',quality.resolve(profile,info,{**engine,'name':'Other Intel GPU'}))
        self.assertIn('value',quality.resolve({**profile,'quality_mode':'manual','quality':17},info,engine))
        self.assertIn('value',quality.resolve({**profile,'perceptual':True},info,engine))
        pinned = {**profile,'_automatic_bitrate':69_965_802,'_automatic_maxrate':87_457_253,'_automatic_rate_scale':.8}
        self.assertEqual(quality.resolve(pinned,{**info,'source_video_bitrate':88_000_000},engine)['bitrate'],69_965_802)

    def test_rembrandt_native_uhd_profiles_select_measured_rate_control(self):
        profile = {**self.settings,'operation':'recompress','color':'preserve','perceptual':False,'limit_mode':'none'}
        engine = {'id':'vaapi','name':'Rembrandt [Radeon 680M]','bitrate_formats':{'hevc':['p010le']}}
        info = {**self.info,'fps':23.976,'source_video_bitrate':87_457_253}
        for mode,scale in zip(profiles.AUTOMATIC_QUALITY,(.96,.90,.80)):
            resolved = quality.resolve({**profile,'quality_mode':mode},info,engine)
            self.assertTrue(resolved['native_automatic_rate'])
            self.assertEqual(resolved['bitrate'],int(info['source_video_bitrate']*scale))
            self.assertNotIn('compression_limit',resolved)
            args = media.encoder_args('vaapi','hevc',None,engine,resolved['bitrate'],resolved['maxrate'],resolved['bufsize'],'vbr','p010le')
            self.assertEqual(args[args.index('-rc_mode')+1],'VBR')
        self.assertIn('value',quality.resolve(profile,info,{**engine,'bitrate_formats':{}}))
        for hdr,values,rate in (('SDR',(15,18,22),92_128_788),('HDR10',(8,10,11),64_195_260)):
            source = {**info,'hdr':hdr,'source_video_bitrate':rate}
            self.assertEqual([quality.resolve({**profile,'quality_mode':m},source,engine)['value'] for m in profiles.AUTOMATIC_QUALITY],list(values))
        adaptive = quality.resolve({**profile,'quality_mode':'disabled','perceptual':True},info,engine)
        self.assertTrue(adaptive['native_perceptual_rate'])
        self.assertEqual(adaptive['bitrate'],int(info['source_video_bitrate']*.88))
        self.assertNotIn('compression_limit',adaptive)

    def test_automatic_qsv_fallback_clears_adaptive_bitrate_metadata(self):
        info = {**self.info,'hdr':'SDR','dv_profile':None,'hdr10plus':False,
                'source_video_bitrate':92_128_788,'fps':23.976}
        settings = {**self.settings,'backend':'qsv','operation':'recompress','quality_mode':'balanced',
                    'color':'preserve','perceptual':False}
        engine = {'id':'qsv','name':'Alder Lake-P','codecs':['hevc'],'pixel_formats':{'hevc':['p010le']},
                  'qsv_adaptive_bitrate_formats':{'hevc':['p010le']}}
        gpu = {'backends':[engine],'libplacebo':False}
        resolved = quality.resolve(settings,info,engine)
        with patch.object(media,'probe_gpu_plan',side_effect=[ValueError('VBR no disponible'),None]):
            args, _ = media.plan_verified('input','output',info,settings,gpu,engine,resolved)
        self.assertIn('-global_quality',args)
        self.assertNotIn('native_automatic_rate',resolved)
        self.assertNotIn('bitrate',resolved)
        self.assertNotIn('rate_control',resolved)
        self.assertIn('value',resolved)

    def test_nvenc_motion_preserves_timestamps_and_retests_base_if_needed(self):
        info = {**self.info, 'hdr':'SDR', 'dv_profile':None, 'hdr10plus':False}
        settings = {**self.settings, 'backend':'nvenc', 'operation':'convert', 'resolution':'original'}
        engine = {'id':'nvenc','codecs':['hevc'],'pixel_formats':{'hevc':['p010le']},
                  'nvenc_motion_formats':{'hevc':['p010le']}}
        gpu = {'backends':[engine], 'libplacebo':False}
        args, _ = media.plan('input', 'output', info, settings, gpu)
        self.assertIn('p6', args)
        self.assertEqual(args[args.index('-fps_mode')+1], 'passthrough')
        self.assertEqual(args[args.index('-enc_time_base')+1], 'demux')
        resolved = quality.resolve(settings, info, engine)
        with patch.object(media, 'probe_gpu_plan', side_effect=[ValueError('not enough surfaces'), None]) as check:
            args, _ = media.plan_verified('input', 'output', info, settings, gpu, engine, resolved)
        self.assertEqual(check.call_count, 2)
        self.assertIn('p5', args)
        self.assertEqual(resolved['nvenc_preset'], 'p5')

    def test_disabled_quality_uses_only_validated_vbr_even_if_capped_quality_available(self):
        engine = {'id':'nvenc','capped_quality_formats':{'hevc':['p010le']}}
        s = {**self.settings,'quality_mode':'disabled','limit_mode':'bitrate_target','target_mbps':4}
        r = quality.resolve(s,self.info,engine)
        self.assertEqual(r['rate_control'],'vbr')
        self.assertNotIn('value',r)
        self.assertLess(r['maxrate'],4_000_000)
        self.assertNotIn('-cq',media.encoder_args('nvenc','hevc',None,engine,r['bitrate'],r['maxrate'],r['bufsize'],r['rate_control']))
        size = quality.resolve({**s,'limit_mode':'size_target','target_gb':.1},self.info,engine)
        self.assertEqual(size['rate_control'],'vbr')
        self.assertNotIn('value',size)
        with self.assertRaisesRegex(ValueError,'Activa un objetivo de compresión'):
            quality.resolve({**s,'limit_mode':'none'},self.info,engine)

    def test_size_target_reserves_selected_audio(self):
        s = {**self.settings,'quality_mode':'size_target','target_gb':.1}
        r = quality.resolve(s,self.info,{'id':'qsv'})
        limit = r['compression_limit']['budget_bitrate']
        self.assertAlmostEqual(limit,round((.1*1024**3*.99-1000000)*8/10),delta=1)
        self.assertLess(r['maxrate'],limit)

    def test_quality_and_limit_are_planned_from_first_frame(self):
        s = {**self.settings, 'quality_mode':'quality','limit_mode':'bitrate_target','target_mbps':4}
        gpu = {'id':'nvenc','capped_quality_formats':{'hevc':['p010le']}}
        r = quality.resolve(s,self.info,gpu)
        self.assertEqual(r['mode'],'quality')
        self.assertEqual(r['value'],20)
        self.assertEqual(r['rate_control'],'capped_quality')
        self.assertLess(r['bitrate'], r['maxrate']);self.assertLess(r['maxrate'],4_000_000)
        args = media.encoder_args('nvenc','hevc',r['value'],gpu,r['bitrate'],r['maxrate'],r['bufsize'],r['rate_control'])
        self.assertEqual(args[args.index('-cq')+1],'20')
        vbr = quality.resolve(s,self.info,{'id':'vaapi'})
        self.assertEqual(vbr['rate_control'],'vbr');self.assertNotIn('value',vbr)
        compressed = quality.resolve({**s,'quality_mode':'compression'},self.info,{'id':'vaapi'})
        self.assertLess(compressed['bitrate'],vbr['bitrate'])
        with self.assertRaisesRegex(ValueError,'calidad manual'):
            quality.resolve({**s,'quality_mode':'manual'},self.info,{'id':'vaapi'})
        adjusted = quality.resolve({**s,'_rate_scale':.8,'_metadata_bitrate':200000},self.info,gpu)
        self.assertLess(adjusted['maxrate'], r['maxrate'])

    def test_rate_probe_above_target_keeps_adjusted_plan(self):
        profile = {**self.settings, 'quality_mode': 'disabled', 'limit_mode': 'bitrate_target',
                   'target_mbps': 4, 'perceptual': False}
        gpu = {'id': 'nvenc'}
        resolved = {}
        with patch.object(media, 'plan', return_value=(['-preset', 'p5'], 'nvenc')), \
                patch.object(media, 'probe_gpu_plan'), \
                patch.object(media, 'probe_limited_rate', side_effect=[[6000000], [5000000], [4500000]]):
            media.plan_verified('input', 'output', self.info, profile, {}, gpu, resolved)
        self.assertEqual(resolved['rate_probe_bitrates'], [4500000])
        self.assertLess(resolved['rate_scale'], 1)
        self.assertEqual(resolved['compression_limit']['max_bitrate'], 4000000)

    def test_size_target_below_retained_audio_uses_encoder_floor(self):
        info = {**self.info, 'packet_sizes': {**self.info['packet_sizes'], '1': 12000000}}
        profile = {**self.settings, 'quality_mode': 'disabled', 'limit_mode': 'size_target', 'target_gb': .01}
        resolved = quality.resolve(profile, info, {'id': 'nvenc'})
        self.assertEqual(resolved['maxrate'], 100000)
        self.assertEqual(resolved['compression_limit']['max_bytes'], int(.01 * 1024**3))

    def test_size_cap_is_checked_after_muxing_and_limits_only_video(self):
        limit = quality.compression_limit({**self.settings,'limit_mode':'size_target','target_gb':.01},self.info)
        self.assertEqual(limit['max_bytes'],int(.01*1024**3))
        excess = limit['max_bytes'] + 100_000
        self.assertFalse(quality.check_compression_limit(limit,6_500_000,excess,8_000_000)['verified'])
        self.assertTrue(quality.check_compression_limit(limit,7_000_000,limit['max_bytes'],8_000_000)['verified'])
        sample = quality.compression_limit({**self.settings,'limit_mode':'size_target','target_gb':.01},self.info,sample=True)
        self.assertNotIn('max_bytes',sample)
        self.assertEqual(sample['max_bitrate'],limit['budget_bitrate'])

    def test_percent_uses_scene_and_legacy_profiles_remain_valid(self):
        s = {**self.settings,'quality_mode':'manual','limit_mode':'bitrate_percent','bitrate_reduction':30}
        self.assertEqual(quality.compression_limit(s,self.info,sample=True,scene_bitrate=10_000_000)['max_bitrate'],7_000_000)
        legacy = {**self.settings,'quality_mode':'bitrate_percent','bitrate_reduction':30}
        self.assertEqual(profiles.limit_mode(legacy),'bitrate_percent')
        self.assertIn('bitrate',quality.resolve(legacy,self.info,{'id':'nvenc'}))

    def test_legacy_saving_thresholds_do_not_affect_processing(self):
        base = {**self.settings, 'min_video_mbps': 50, 'min_saving_percent': 40}
        for operation in ('convert', 'recompress'):
            for mode in ('balanced', 'quality', 'compression', 'manual', 'bitrate_percent', 'bitrate_target', 'size_target'):
                with self.subTest(operation=operation, mode=mode):
                    settings = {**base, 'operation': operation, 'quality_mode': mode}
                    effective = profiles.effective(settings, self.info)
                    self.assertEqual(effective['min_video_mbps'], 0)
                    self.assertEqual(effective['min_saving_percent'], 0)
                    self.assertIsNone(policy.exclusion('video.mkv', settings, self.info))
                    self.assertEqual(settings['min_saving_percent'], 40)
        copy = profiles.effective({**base, 'operation': 'copy', 'quality_mode': 'size_target'}, self.info)
        self.assertEqual(copy['min_video_mbps'], 0)
        self.assertEqual(copy['min_saving_percent'], 0)

    def test_copy_no_changes_is_skipped(self):
        s = {**DEFAULTS,'operation':'copy'}
        self.assertIn('ya conserva',policy.exclusion(Path('movie.mkv'),s,self.info))

    def test_timeline_rejects_misaligned_metadata(self):
        hdr.verify_timeline([0,.04,.08],[1,1.04,1.08])
        with self.assertRaises(ValueError):hdr.verify_timeline([0,.04,.08],[0,.04])
        with self.assertRaises(ValueError):hdr.verify_timeline([0,.04,.08],[0,.04,.12])

    def test_hdr_rebuild_reuses_verified_source_times_but_still_checks_the_encode(self):
        with patch.object(media, 'probe', return_value=self.info), \
                patch.object(hdr, 'frame_times', return_value=[0, .04]) as read:
            with self.assertRaisesRegex(ValueError, 'número de fotogramas'):
                hdr.rebuild('source', 'encoded', 'out', self.info, {}, Path('.'), source_times=[0, .04, .08])
            self.assertEqual(read.call_count, 1)
            self.assertEqual(read.call_args.args[0], 'encoded')

    def test_interlaced_avc_preview_compares_pictures_instead_of_fields(self):
        info = {'codec': 'h264', 'video_index': 0, 'streams': [{'index': 0, 'field_order': 'tt'}]}
        def probe(args):
            if '-show_frames' in args:
                return '0.000000\n0.040000\n0.080000\n'
            return '0.000000\n0.020000\n0.040000\n0.060000\n0.080000\n0.100000\n'
        points = hdr.preview_frame_times('clip.mkv', info, probe)
        self.assertEqual(points, [0, .04, .08])
        hdr.verify_timeline(points, [0, .04, .08], .003)
        with self.assertRaises(ValueError):
            hdr.verify_timeline(points, [0, .04], .003)
        self.assertEqual(len(hdr.preview_frame_times('clip.mkv', {**info, 'codec': 'hevc'}, probe)), 6)

    def test_timeline_preserves_exact_microsecond_tolerance(self):
        self.assertTrue(hdr.timeline_matches([2500.0, 10000.003], [2499.997, 10000.0], 0, 0, .003))
        self.assertTrue(hdr.timeline_matches([2500.0], [2501.003], 0, 1, .003))
        self.assertFalse(hdr.timeline_matches([2500.0], [2499.996999], 0, 0, .003))
        self.assertFalse(hdr.timeline_matches([2500.0], [2500.0], 0, .004, .003))
        self.assertFalse(hdr.timeline_matches([0], [], 0, 0, .003))
        hdr.verify_timeline([0, 2500.0], [0, 2499.997], .003)
        with self.assertRaises(ValueError):
            hdr.verify_timeline([0, 2500.0], [0, 2499.996999], .003)

    def test_static_sei_replaces_only_mastering_and_light(self):
        info={'content_light':{'max_content':1000,'max_average':100}}
        old=hdr.sei_nal([(144,b'\x00\x01\x00\x01'),(4,b'\xb5\x00\x3c\x00\x01')])
        with tempfile.TemporaryDirectory() as tmp:
            src,dst=Path(tmp)/'old.hevc',Path(tmp)/'new.hevc'
            src.write_bytes(b'\x00\x00\x00\x01'+old+b'\x00\x00\x00\x01\x26\x01\x80')
            hdr.restore_static(src,dst,info)
            units=list(hdr.nal_units(io.BytesIO(dst.read_bytes())))
            messages=[m for nal in units if (nal[0]>>1)&63==39 for m in hdr.sei_messages(nal)]
            self.assertIn((4,b'\xb5\x00\x3c\x00\x01'),messages)
            self.assertIn((144,b'\x03\xe8\x00\x64'),messages)
            self.assertEqual(sum(m[0]==144 for m in messages),1)


    def test_profile_controls_are_inside_the_actual_form(self):
        class Structure(HTMLParser):
            void = {'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'}

            def __init__(self):
                super().__init__()
                self.stack = []
                self.parents = {}

            def handle_starttag(self, tag, attrs):
                ident = dict(attrs).get('id')
                if ident:
                    self.parents[ident] = [i for _, i in self.stack if i]
                if tag not in self.void:
                    self.stack.append((tag, ident))

            def handle_endtag(self, tag):
                for index in range(len(self.stack)-1, -1, -1):
                    if self.stack[index][0] == tag:
                        del self.stack[index:]
                        break

        parser = Structure()
        parser.feed((Path(media.__file__).parent / 'static' / 'index.html').read_text())
        for ident in ('operation', 'conversion-codec', 'encoding-quality', 'conversion-geometry',
                      'bitrate_reduction', 'target_mbps', 'target_gb', 'profile-color-column',
                      'color', 'audio_mode', 'subtitle_mode', 'profile-dirty'):
            self.assertIn('profile-form', parser.parents[ident], ident)
            self.assertIn('view-profile', parser.parents[ident], ident)


if __name__ == '__main__':
    unittest.main()
