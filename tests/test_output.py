import unittest
from unittest.mock import patch
from pydantic import ValidationError
from hwencoderx import media, output, quality
from hwencoderx.app import Settings
from hwencoderx.engine import DEFAULTS

HDR={'duration':5,'video_index':0,'codec':'hevc','hdr':'HDR10','bit_depth':10,'width':3840,'height':2160,'dv_profile':None,'color_space':'bt2020nc','color_range':'tv','color_primaries':'bt2020','color_transfer':'smpte2084','streams':[]}
GPU={'libplacebo':True,'backends':[{'id':'qsv','codecs':['hevc'],'pixel_formats':{'hevc':['nv12','p010le']},'hdr_enabled':True}]}

class OutputTests(unittest.TestCase):
    def test_preserve_hdr_never_tone_maps_or_forces_eight_bits(self):
        s={**DEFAULTS,'color':'preserve'}
        args,_=media.plan('a','b',HDR,s,GPU)
        vf=args[args.index('-vf')+1]
        self.assertNotIn('libplacebo',vf);self.assertIn('format=p010le',vf)
        self.assertEqual(args[args.index('-color_trc')+1],'smpte2084')
        self.assertEqual(args[args.index('-c:a')+1],'copy')
    def test_resolution_policy_is_enforced_by_api_and_engine(self):
        with self.assertRaises(ValidationError):Settings(color='preserve',resolution='1080')
        with self.assertRaisesRegex(ValueError,'resolución'):output.color(HDR,{**DEFAULTS,'color':'preserve','resolution':'1080'})
    def test_preserve_sdr_is_still_sdr(self):
        self.assertEqual(output.color({'hdr':'SDR'},{**DEFAULTS,'color':'preserve'}),'SDR')
    def test_hdr_preserve_rejects_eight_bits_and_sdr_image_filters(self):
        for extra in [{'bit_depth':'8'},{'codec':'h264'},{'denoise':True},{'gamma':1.1}]:
            with self.subTest(extra=extra),self.assertRaises(ValueError):output.color(HDR,{**DEFAULTS,'color':'preserve',**extra})
    def test_dv_and_hdr10plus_are_not_silently_lost(self):
        for info in [{**HDR,'hdr':'Dolby Vision','dv_profile':8,'dv_compatibility_id':1},{**HDR,'hdr10plus':True}]:
            settings={**DEFAULTS,'color':'preserve'}
            with self.assertRaises(ValueError):media.plan('a','b',info,settings,GPU)
            engine={**GPU['backends'][0],'hdr_repack_verified':True}
            args,_=media.plan('a','b',info,settings,{**GPU,'backends':[engine]})
            self.assertIn('-fps_mode',args)
        with self.assertRaises(ValueError):
            output.color({**HDR,'hdr':'Dolby Vision','dv_profile':7,'dv_el_present':True},
                         {**DEFAULTS,'color':'preserve'})
    def test_explicit_dv_to_hdr10_only_accepts_compatible_81_base(self):
        dv={**HDR,'hdr':'Dolby Vision','dv_profile':8,'dv_compatibility_id':1}
        self.assertEqual(output.color(dv,{**DEFAULTS,'color':'hdr10'}),'HDR10')
        for extra in [{'dv_profile':5},{'dv_compatibility_id':4},{'dv_el_present':True}]:
            with self.assertRaises(ValueError):output.color({**dv,**extra},{**DEFAULTS,'color':'hdr10'})
    def test_mp4_accepts_aac_but_never_transcodes_dts_or_subrip(self):
        self.assertEqual(output.validate_container({'streams':[{'codec_type':'audio','codec_name':'aac'}]},{'container':'mp4'}),'mp4')
        for kind,codec in [('audio','dts'),('subtitle','subrip')]:
            with self.assertRaisesRegex(ValueError,'MKV'):output.validate_container({'streams':[{'codec_type':kind,'codec_name':codec}]},{'container':'mp4'})
    def test_preserve_full_range_hdr_does_not_relabel_it_as_limited(self):
        args,_=media.plan('a','b',{**HDR,'color_range':'pc'},{**DEFAULTS,'color':'preserve'},GPU)
        self.assertEqual(args[args.index('-color_range')+1],'pc')
        self.assertIn('video_full_range_flag=1',args[args.index('-bsf:v')+1])

    def test_mp4_plan_has_real_mp4_muxer_and_hevc_tag(self):
        args,_=media.plan('a','b.mp4',{**HDR,'hdr':'SDR'}, {**DEFAULTS,'container':'mp4'},GPU)
        self.assertEqual(args[-2],'mp4');self.assertIn('hvc1',args)
    def test_hdr_verification_rejects_lost_static_metadata(self):
        info={**HDR,'mastering_display':{'max_luminance':'10000000/10000'}}
        with patch.object(media,'probe',return_value={**HDR,'container':'matroska,webm'}):
            with self.assertRaisesRegex(ValueError,'metadatos HDR'):media.verify_output(info,'a','hevc',{**DEFAULTS,'color':'preserve'})
    def test_vram_admission_skips_4k_ten_bit_on_busy_nvidia(self):
        e={'id':'nvenc','pci_bus':'0000:02:00.0'}
        with patch.object(media.hardware,'snapshot',return_value={'devices':[{'pci_bus':e['pci_bus'],'memory_total_mib':4096,'memory_used_mib':3840}]}):
            self.assertFalse(media.has_vram(e,{**DEFAULTS,'color':'preserve'},HDR))
            self.assertTrue(media.has_vram(e,DEFAULTS,{**HDR,'width':1920,'height':1080,'bit_depth':8,'hdr':'SDR'}))

    def test_auto_hdr_preserve_avoids_nvenc_when_static_metadata_would_be_lost(self):
        info={**HDR,'mastering_display':{'max_luminance':'10000000/10000'}}
        nv={**GPU['backends'][0],'id':'nvenc','hdr_static_metadata':False}
        choices=media.compatible_engines({**DEFAULTS,'color':'preserve'},{'backends':[nv,*GPU['backends']]},info)
        self.assertEqual([e['id'] for e in choices],['qsv'])

    def test_project_catalogue_key_works_without_personal_credentials(self):
        import os
        from hwencoderx import catalog
        with patch.dict(os.environ,{'TMDB_PROJECT_API_KEY':'project-credential'},clear=True):
            self.assertTrue(catalog.configured())

    def test_runtime_secret_uses_project_token_and_accepts_override(self):
        import os
        import tempfile
        from pathlib import Path
        from hwencoderx import catalog
        with tempfile.TemporaryDirectory() as tmp:
            token=Path(tmp)/'token'
            token.write_text('fixture-project-token')
            with patch.object(catalog,'PROJECT_TOKEN_FILE',token),patch.dict(os.environ,{},clear=True):
                self.assertTrue(catalog.configured())
                self.assertEqual(catalog.credentials(),('fixture-project-token',None))
                with patch.dict(os.environ,{'TMDB_API_KEY':'fixture-personal-key'}):
                    self.assertEqual(catalog.credentials(),(None,'fixture-personal-key'))
                with patch.dict(os.environ,{'TMDB_ACCESS_TOKEN':'fixture-personal-token'}):
                    self.assertEqual(catalog.credentials(),('fixture-personal-token',None))
            token.unlink()
            with patch.object(catalog,'PROJECT_TOKEN_FILE',token),patch.dict(os.environ,{},clear=True):
                self.assertFalse(catalog.configured())

    def test_application_key_works_without_a_personal_account(self):
        import os
        import tempfile
        from pathlib import Path
        from hwencoderx import catalog
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {}, clear=True):
            key = Path(tmp) / 'app-key'
            key.write_text('fixture-app-key\n')
            with patch.object(catalog, 'APPLICATION_KEY_FILE', key), patch.object(catalog, 'PROJECT_TOKEN_FILE', Path(tmp) / 'token'):
                self.assertTrue(catalog.configured())
                self.assertEqual(catalog.credentials(), (None, 'fixture-app-key'))
                with patch.dict(os.environ, {'TMDB_API_KEY': 'fixture-admin-key'}):
                    self.assertEqual(catalog.credentials(), (None, 'fixture-admin-key'))

    def test_hlg_signal_is_retained(self):
        info={**HDR,'hdr':'HLG','color_transfer':'arib-std-b67'}
        args,_=media.plan('a','b',info,{**DEFAULTS,'color':'preserve'},GPU)
        self.assertEqual(args[args.index('-color_trc')+1],'arib-std-b67')
    def test_retained_hdr_can_use_nvenc_without_vulkan_tonemapping(self):
        engine={**GPU['backends'][0],'id':'nvenc','hdr_enabled':False}
        self.assertTrue(media.compatible_engines({**DEFAULTS,'color':'preserve'},{'backends':[engine]},HDR))
        self.assertFalse(media.compatible_engines(DEFAULTS,{'backends':[engine]},HDR))

if __name__=='__main__':unittest.main()
