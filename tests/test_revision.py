import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from pydantic import ValidationError
from hwencoderx import hardware, media
from hwencoderx.app import Settings
from hwencoderx.engine import DEFAULTS, Engine

GPU={'ready':True,'backends':[{'id':'qsv','codecs':['hevc','h264']}],'libplacebo':True}
INFO={'hdr':'SDR','dv_profile':None,'video_index':0}


class FilterTests(unittest.TestCase):
    def test_neutral_profile_does_not_change_image(self):
        args,_=media.plan('a','b',INFO,DEFAULTS,GPU)
        filters=args[args.index('-vf')+1]
        for name in ('eq=', 'unsharp=', 'hqdn3d=', 'bwdif=', 'scale='):
            self.assertNotIn(name,filters)

    def test_combined_filters_have_safe_order_and_audio_still_copied(self):
        settings={**DEFAULTS,'denoise':True,'denoise_strength':'medium','sharpen':'light',
                  'deinterlace':True,'deinterlace_mode':'all','resolution':'720',
                  'brightness':.02,'contrast':1.05,'saturation':.9,'gamma':1.02}
        args,_=media.plan('a','b',INFO,settings,GPU)
        filters=args[args.index('-vf')+1]
        self.assertIn('vpp_qsv=denoise=24', filters)
        self.assertIn('bwdif_vulkan=', filters)
        self.assertIn('deint=all', filters)
        self.assertIn('libplacebo=', filters)
        self.assertIn('custom_shader_path=', filters)
        self.assertIn('brightness=0.02', filters)
        self.assertIn('-noauto_conversion_filters', args)
        for cpu_filter in ('hqdn3d=', 'bwdif=', 'unsharp=', 'eq=', 'scale='):
            self.assertNotIn(cpu_filter, filters)
        self.assertEqual(args[args.index('-c:a')+1],'copy')

    def test_tone_mapping_applies_only_to_hdr(self):
        s={**DEFAULTS,'tone_mapping':'mobius'}
        for hdr in ('HDR10','SDR'):
            args,_=media.plan('a','b',{**INFO,'hdr':hdr},s,GPU)
            filters=args[args.index('-vf')+1]
            self.assertEqual('tonemapping=mobius' in filters,hdr=='HDR10')

    def test_settings_reject_out_of_range_and_nonfinite_image_values(self):
        for field,value in (('brightness',.5),('gamma',float('nan')),('contrast',float('inf')),
                            ('saturation',2),('denoise_strength','extreme'),('sharpen','malicious'),
                            ('tone_mapping','other'),('resolution','9999')):
            with self.subTest(field=field,value=value),self.assertRaises(ValidationError):
                Settings(**{field:value})

    def test_existing_config_and_jobs_gain_neutral_defaults(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            e=Engine(root/'data',root/'input',root/'output')
            e.db.execute('INSERT INTO config VALUES (1,?)',(json.dumps({'denoise':True,'codec':'h264'}),))
            e.db.commit()
            other=Engine(root/'data',root/'input',root/'output')
            self.assertTrue(other.settings['denoise'])
            self.assertEqual(other.settings['denoise_strength'],'light')
            self.assertEqual(other.settings['gamma'],1)
            e.db.close();other.db.close()


class HardwareTests(unittest.TestCase):
    def test_missing_sensor_is_null_and_zero_is_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            self.assertIsNone(hardware.number(root/'absent'))
            (root/'zero').write_text('0')
            self.assertEqual(hardware.number(root/'zero'),0)
            (root/'bad').write_text('N/A')
            self.assertIsNone(hardware.number(root/'bad'))

    def test_intel_identity_frequency_and_shared_memory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);drm=root/'drm';dev=root/'dev';sysdev=drm/'renderD128/device'
            sysdev.mkdir(parents=True);dev.mkdir();(dev/'renderD128').touch()
            (sysdev/'vendor').write_text('0x8086');(sysdev/'device').write_text('0x46a3')
            (sysdev/'uevent').write_text('PCI_SLOT_NAME=0000:00:02.0\n')
            driver=root/'i915';driver.mkdir();(sysdev/'driver').symlink_to(driver)
            (sysdev/'drm/card0').mkdir(parents=True);(drm/'card0').mkdir()
            (drm/'card0/gt_cur_freq_mhz').write_text('850')
            (drm/'card0/gt_max_freq_mhz').write_text('1200')
            with patch.object(hardware,'pci_model',return_value='UHD Graphics'),patch.object(hardware,'nvidia_readings',return_value=[]):
                gpu=hardware.inventory(drm,dev)['devices'][0]
            self.assertEqual(gpu['name'],'UHD Graphics')
            self.assertEqual(gpu['driver'],'i915')
            self.assertEqual(gpu['frequency_mhz'],850)
            self.assertEqual(gpu['memory_type'],'Compartida con el sistema')
            self.assertIsNone(gpu['memory_used_mib'])
            self.assertIsNone(gpu['temperature_c'])

    def test_nvidia_unavailable_values_and_pci_domain(self):
        output='00000000:02:00.0, Quadro P1000, 570.1, 4096, 10, 0, [N/A], [N/A]\n'
        with patch.object(hardware.subprocess,'run') as run:
            run.return_value.stdout=output
            gpu=hardware.nvidia_readings()[0]
        self.assertEqual(gpu['pci_bus'],'0000:02:00.0')
        self.assertEqual(gpu['utilization_percent'],0)
        self.assertIsNone(gpu['temperature_c'])
        self.assertIsNone(gpu['power_watts'])
