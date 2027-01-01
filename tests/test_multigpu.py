import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from hwencoderx.engine import Engine, DEFAULTS
from hwencoderx import hardware, media, quality

INTEL={'id':'qsv','gpu_id':'pci:0000:00:02.0','device':'/dev/dri/renderD128','name':'Intel','codecs':['hevc','h264']}
VAAPI={**INTEL,'id':'vaapi'}
NVIDIA={'id':'nvenc','gpu_id':'pci:0000:02:00.0','gpu_index':0,'name':'Quadro P1000','codecs':['hevc','h264']}


class SchedulerTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();root=Path(self.temp.name)
        source=root/'input';source.mkdir()
        self.e=Engine(root/'data',source,root/'output')
        self.e.gpu={'ready':True,'backends':[NVIDIA,INTEL,VAAPI],'error':''}
        for i in range(3):
            p=source/f'{i}.mkv';p.write_bytes(b'video');os.utime(p,(time.time()-60,time.time()-60));self.e.enqueue(p.name)
        self.release=threading.Event();self.started=[];self.threads=[]
        def fake_execute(job,engine):
            self.started.append((job['id'],engine))
            self.release.wait(2)
            with self.e.lock:
                self.e.active.pop(job['id'],None)
                self.e.worker_threads.discard(threading.current_thread())
        self.patch=patch.object(self.e,'execute',side_effect=fake_execute);self.patch.start()

    def tearDown(self):
        self.release.set()
        for thread in list(self.e.worker_threads):thread.join(3)
        self.patch.stop();self.e.db.close();self.temp.cleanup()

    def test_two_physical_gpus_run_two_jobs_not_three_api_routes(self):
        self.e.dispatch_once()
        self.assertEqual(len(self.e.active),2)
        self.assertEqual({media.gpu_id(x['engine']) for x in self.e.active.values()}, {INTEL['gpu_id'],NVIDIA['gpu_id']})
        self.assertEqual(sum(j['state']=='queued' for j in self.e.jobs()),1)
        self.e.dispatch_once()
        self.assertEqual(len(self.e.active),2)

    def test_automatic_routes_skip_failed_gpu_backend(self):
        job = self.e.jobs()[-1]
        self.e.route_failures[job['id']] = {(NVIDIA['gpu_id'], 'nvenc'): 'NVDEC rejected source'}
        self.e.dispatch_once()
        self.assertEqual(self.e.active[job['id']]['engine']['id'], 'qsv')
        self.assertEqual(self.e.active[job['id']]['engine']['gpu_id'], INTEL['gpu_id'])

    def test_qsv_and_vaapi_are_one_physical_slot(self):
        self.e.gpu['backends']=[INTEL,VAAPI]
        self.e.dispatch_once()
        self.assertEqual(len(self.e.active),1)
        self.assertEqual(sum(j['state']=='queued' for j in self.e.jobs()),2)

    def test_global_limit_one_serializes_even_with_two_cards(self):
        self.e.configure({'max_parallel':1})
        self.e.dispatch_once()
        self.assertEqual(len(self.e.active),1)

    def test_backend_and_device_pins_are_respected(self):
        s={**DEFAULTS,'gpu':INTEL['gpu_id']}
        choices=media.compatible_engines(s,self.e.gpu)
        self.assertEqual({e['id'] for e in choices},{'qsv','vaapi'})
        self.assertEqual(media.compatible_engines({**s,'backend':'nvenc'},self.e.gpu),[])

    def test_cancel_only_terminates_selected_job_and_retry_waits_for_exit(self):
        jobs=self.e.jobs();one,two=jobs[0]['id'],jobs[1]['id']
        process1=Mock();process1.poll.side_effect=[None,0];process2=Mock()
        self.e.active={one:{'process':process1,'engine':INTEL},two:{'process':process2,'engine':NVIDIA}}
        self.e.update(one,state='running')
        self.e.cancel(one)
        process1.terminate.assert_called_once();process2.terminate.assert_not_called()
        with self.assertRaisesRegex(ValueError,'liberar'):
            self.e.retry(one)
        self.e.active.clear()

    def test_hdr_uses_an_enabled_route_and_does_not_override_manual_pin(self):
        gpu={'backends':[{**NVIDIA,'hdr_enabled':False},{**INTEL,'hdr_enabled':True},VAAPI]}
        choices=media.compatible_engines(DEFAULTS,gpu,{'hdr':'Dolby Vision'})
        self.assertEqual([e['id'] for e in choices],['qsv'])
        self.assertEqual(media.compatible_engines({**DEFAULTS,'backend':'nvenc'},gpu,{'hdr':'HDR10'}),[])
        self.assertEqual(len(media.compatible_engines(DEFAULTS,gpu,{'hdr':'SDR'})),3)

    def test_alder_lake_dolby_vision_perceptual_prefers_validated_vaapi(self):
        intel = {**INTEL, 'name': 'Alder Lake-P GT1 [UHD Graphics]',
                 'pixel_formats': {'hevc': ['nv12', 'p010le']}, 'hdr_repack_verified': True}
        vaapi = {**intel, 'id': 'vaapi'}
        nvidia = {**NVIDIA, 'pixel_formats': {'hevc': ['nv12', 'p010le']}, 'hdr_repack_verified': True}
        gpu = {'backends': [nvidia, intel, vaapi]}
        source = {'codec':'hevc','hdr':'Dolby Vision','dv_profile':8,'dv_compatibility_id':1,
                  'dv_el_present':False,'width':3840,'height':2160,'bit_depth':10}
        profile = {**DEFAULTS, 'operation':'recompress', 'perceptual':True, 'backend':'auto',
                   'gpu':'auto','container':'mkv','viewing_display':'uhd_living'}
        self.assertEqual([e['id'] for e in media.compatible_engines(profile,gpu,source)], ['nvenc','vaapi','qsv'])
        resolved = quality.resolve({**profile, 'perceptual_trial': True, 'quality_mode': 'disabled'},source,vaapi)
        self.assertEqual(resolved['value'],18)
        for mode, value in [('balanced',19),('quality',16),('compression',21)]:
            self.assertEqual(quality.resolve({**profile,'perceptual_trial':True,'quality_mode':mode},source,vaapi)['value'],value)
        self.assertEqual([e['id'] for e in media.compatible_engines({**profile,'backend':'qsv'},gpu,source)], ['qsv'])
        self.assertEqual([e['id'] for e in media.compatible_engines({**profile,'perceptual':False},gpu,source)], ['nvenc','vaapi','qsv'])
        self.assertEqual([e['id'] for e in media.compatible_engines({**profile,'perceptual':False,'quality_mode':'manual'},gpu,source)], ['nvenc','qsv','vaapi'])
        self.assertEqual([e['id'] for e in media.compatible_engines({**profile,'limit_mode':'bitrate_target','target_mbps':20},gpu,source)], ['nvenc','qsv','vaapi'])
        self.assertEqual([e['id'] for e in media.compatible_engines(profile,{'backends':[nvidia,intel]},source)], ['nvenc','qsv'])

    def test_explicit_nvenc_device_is_in_command(self):
        e={**NVIDIA,'gpu_index':1}
        args=media.encoder_args('nvenc','hevc',23,e)
        self.assertEqual(args[args.index('-gpu')+1],'1')
        self.assertIn('/dev/dri/renderD129',media.device_args('vaapi',{**INTEL,'device':'/dev/dri/renderD129'}))


class ProcessTelemetryTests(unittest.TestCase):
    def test_fdinfo_deduplication_rates_and_memory(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);info=root/'100/fdinfo';info.mkdir(parents=True)
            (root/'100/status').write_text('Name:\tffmpeg\nVmRSS:\t2048 kB\n')
            def write(counter):
                text=f'drm-client-id:\t1\ndrm-pdev:\t0000:00:02.0\ndrm-engine-video:\t{counter} ns\ndrm-resident-system:\t1024 KiB\n'
                (info/'5').write_text(text);(info/'6').write_text(text)
            write(0)
            active=[{'job_id':'test-fdinfo','pid':100,'gpu_id':INTEL['gpu_id'],'backend':'qsv'}]
            with patch.object(hardware.time,'monotonic',return_value=100):hardware.sample_processes(active,root)
            write(1_000_000_000)
            with patch.object(hardware.time,'monotonic',return_value=102):result=hardware.sample_processes(active,root)[0]
            self.assertEqual(result['engines']['Video'],50)
            self.assertEqual(result['gpu_memory_mib'],1)
            self.assertEqual(result['ram_mib'],2)

    def test_real_i915_numbered_memory_regions_use_resident_memory(self):
        sample='drm-client-id: 12\ndrm-total-system0: 115220 KiB\ndrm-resident-system0: 47504 KiB\n'
        parsed=hardware.parse_fdinfo(sample)
        self.assertEqual(parsed['memory_mib'],47504/1024)

    def test_amd_selected_clock_memory_and_sensors(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);drm=root/'drm';dev=root/'dev';card=drm/'renderD128/device'
            card.mkdir(parents=True);dev.mkdir();(dev/'renderD128').touch()
            (card/'vendor').write_text('0x1002');(card/'device').write_text('0x73df')
            (card/'pp_dpm_sclk').write_text('0: 500Mhz\n1: 1200Mhz *\n')
            (card/'gpu_busy_percent').write_text('24')
            (card/'mem_info_vram_total').write_text(str(8*1024**3))
            (card/'mem_info_gtt_total').write_text(str(7682*1024**2))
            (card/'mem_info_gtt_used').write_text(str(12*1024**2))
            sensor=card/'hwmon/hwmon0';sensor.mkdir(parents=True)
            (sensor/'temp1_input').write_text('45000');(sensor/'power1_average').write_text('18500000')
            with patch.object(hardware,'pci_model',return_value='AMD GPU'),patch.object(hardware,'nvidia_readings',return_value=[]),patch.object(hardware,'nvidia_metrics',return_value={}):
                info=hardware.inventory(drm,dev)['devices'][0]
            self.assertEqual(info['frequency_mhz'],1200)
            self.assertEqual(info['temperature_c'],45)
            self.assertEqual(info['power_watts'],18.5)
            self.assertEqual(info['memory_total_mib'],8192)
            self.assertEqual((info['gtt_used_mib'], info['gtt_total_mib']), (12, 7682))
            self.assertEqual(info['memory_type'], 'VRAM')
            self.assertEqual(info['engines']['GPU general'],24)

    def test_nvidia_cuda_indices_follow_pci_order_not_utility_list_order(self):
        records=[{'pci_bus':'0000:04:00.0','name':'Second','driver_version':'580','memory_total_mib':4096},
                 {'pci_bus':'0000:02:00.0','name':'First','driver_version':'580','memory_total_mib':4096}]
        with tempfile.TemporaryDirectory() as temp,patch.object(hardware,'nvidia_readings',return_value=records),patch.object(hardware,'nvidia_metrics',return_value={}):
            result=hardware.inventory(Path(temp)/'sys',Path(temp)/'dev')['devices']
        self.assertEqual([(d['pci_bus'],d['cuda_index']) for d in result],[('0000:02:00.0',0),('0000:04:00.0',1)])

    def test_cpu_package_temperature_is_not_gpu_temperature(self):
        with tempfile.TemporaryDirectory() as temp:
            chip=Path(temp)/'hwmon0';chip.mkdir();(chip/'name').write_text('coretemp')
            (chip/'temp1_label').write_text('Package id 0');(chip/'temp1_input').write_text('52000')
            self.assertEqual(hardware.package_temperature(Path(temp)),52)
            (chip/'temp1_input').write_text('not a sensor')
            self.assertIsNone(hardware.package_temperature(Path(temp)))
