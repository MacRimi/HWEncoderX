import unittest
from unittest.mock import patch
from hwencoderx import media, capabilities

class CapabilityTests(unittest.TestCase):
    def detect(self,vendor,state):
        dev={'vendor':vendor,'name':'Test GPU','device':'/dev/dri/renderD128','pci_bus':'0000:01:00.0','cuda_index':0}
        def run(args,**kwargs):return 'test FFmpeg' if '-version' in args else 'libplacebo'
        result={'state':state,'reason':'probe result'}
        with patch.object(media.hardware,'inventory',return_value={'devices':[dev]}),patch.object(media,'run',side_effect=run),patch.object(media,'probe_engine'),patch.object(media,'probe_hdr',return_value=result):
            return media.detect_gpu()
    def test_verified_nvidia_metadata_is_enabled_without_brand_restriction(self):
        result=self.detect('NVIDIA','supported')
        self.assertTrue(result['backends'][0]['hdr_static_metadata'])
        self.assertTrue(result['backends'][0]['hdr_enabled'])
        self.assertEqual(result['backends'][0]['checks']['tone_mapping']['state'],'supported')
        self.assertEqual(result['backends'][0]['checks']['hdr_static']['state'],'supported')
    def test_cuda_tone_mapping_verified_at_each_output_depth(self):
        engine = {'id': 'nvenc'}
        with patch.object(media, 'probe_hdr', return_value=capabilities.supported('verified')) as probe:
            result = media.probe_tone_mapping(engine, True, False)
        self.assertEqual(engine['cuda_tonemap_depths'], [8, 10])
        self.assertEqual(result['state'], 'supported')
        self.assertEqual([call.kwargs['output_depth'] for call in probe.call_args_list], [8, 10])

    def test_intel_probes_opencl_at_each_output_depth(self):
        engine = {'id': 'qsv'}
        with patch.object(media, 'probe_hdr', return_value=capabilities.supported('verified')) as probe:
            result = media.probe_tone_mapping(engine, False, False, True)
        self.assertEqual(engine['opencl_tonemap_depths'], [8, 10])
        self.assertEqual(result['state'], 'supported')
        self.assertEqual([call.kwargs['output_depth'] for call in probe.call_args_list], [8, 10])

    def test_intel_is_not_assumed_to_preserve_metadata_if_its_probe_fails(self):
        result=self.detect('Intel','failed')
        self.assertFalse(any(e['hdr_static_metadata'] for e in result['backends']))
        self.assertFalse(any(e['hdr_enabled'] for e in result['backends']))
    def test_detection_reports_each_step_and_skipped_prerequisites(self):
        dev = {'vendor': 'NVIDIA', 'name': 'Test GPU', 'device': '/dev/dri/renderD128', 'pci_bus': '0000:01:00.0', 'cuda_index': 0}
        events = []
        def encode(engine, codec, pixel_format='nv12'):
            if codec == 'av1':
                raise ValueError('unsupported codec')
        with patch.object(media.hardware, 'inventory', return_value={'devices': [dev]}), patch.object(media, 'run', return_value='libplacebo'), patch.object(media, 'probe_engine', side_effect=encode), patch.object(media, 'probe_hdr', return_value=capabilities.supported('HDR verified')):
            result = media.detect_gpu(report=events.append)
        self.assertTrue(result['ready'])
        total = next(item['total'] for item in events if 'total' in item)
        steps = {item['id']: item for item in events if 'id' in item}
        self.assertEqual(len(steps), total)
        self.assertEqual(total, 14)
        self.assertTrue(all(item['state'] != 'running' for item in steps.values()))
        self.assertEqual(steps['pci:0000:01:00.0:nvenc:encode_av1']['state'], 'failed')
        self.assertEqual(steps['pci:0000:01:00.0:nvenc:depth10_av1']['state'], 'not_tested')
        self.assertEqual(steps['pci:0000:01:00.0:nvenc:dv_preserve']['state'], 'not_implemented')
        self.assertTrue(any(item.get('state') == 'running' for item in events))

    def test_memory_failure_is_temporary_not_hardware_incompatibility(self):
        self.assertEqual(capabilities.failure(ValueError('CreateInputBuffer failed: out of memory'))['state'],'unavailable')
    def test_missing_asset_is_not_blame_on_gpu(self):
        self.assertEqual(capabilities.failure(ValueError('Falta el patrón HDR'))['state'],'not_tested')
    def test_driver_error_and_metadata_loss_have_distinct_reasons(self):
        a=capabilities.failure(ValueError('Driver does not support the API'))
        b=capabilities.failure(ValueError('No se han conservado los metadatos HDR estáticos: mastering_display'))
        self.assertIn('controlador',a['reason'].lower());self.assertIn('metadatos',b['reason'])
    def test_hdr_probe_refuses_a_mislabeled_fixture_before_testing_gpu(self):
        invalid={'hdr':'SDR','bit_depth':10,'mastering_display':{'test':1},'content_light':{'test':1}}
        with patch.object(media,'probe',return_value=invalid),patch.object(media,'plan') as plan:
            with self.assertRaisesRegex(ValueError,'Patrón HDR'):media.probe_hdr({'id':'qsv'})
            plan.assert_not_called()

    def test_hdr_tone_mapping_accounts_for_source_sized_vulkan_textures(self):
        e={'id':'nvenc','pci_bus':'0000:02:00.0'}
        info={'hdr':'HDR10','bit_depth':10,'width':3840,'height':2160}
        settings={'codec':'hevc','color':'sdr','resolution':'1080','bit_depth':'8'}
        with patch.object(media.hardware,'snapshot',return_value={'devices':[{'pci_bus':e['pci_bus'],'memory_total_mib':4096,'memory_used_mib':3840}]}):
            self.assertFalse(media.has_vram(e,settings,info))
            self.assertTrue(media.has_vram(e,settings,{**info,'hdr':'SDR'}))
        with patch.object(media.hardware,'snapshot',return_value={'devices':[{'pci_bus':e['pci_bus'],'memory_total_mib':4096,'memory_used_mib':2}]}):
            self.assertTrue(media.has_vram(e,settings,info))

    def test_generated_fixture_is_packaged_and_bounded(self):
        from pathlib import Path
        asset=Path(media.__file__).parent/'probes/hdr10.mkv'
        self.assertTrue(asset.is_file());self.assertLess(asset.stat().st_size,4096)

if __name__=='__main__':unittest.main()
