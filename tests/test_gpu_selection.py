"""Every step of a job stays on its own card, also with several identical GPUs."""
import os
import re
import subprocess
import tempfile
import unittest
from itertools import product
from pathlib import Path
from unittest.mock import patch

from hwencoderx import calibration, hardware, media, perceptual, quality
from hwencoderx.engine import DEFAULTS


def card(vendor, bus, node, name, cuda_index=None):
    device = {'vendor': vendor, 'pci_bus': bus, 'device': f'/dev/dri/renderD{node}', 'name': name}
    return device if cuda_index is None else {**device, 'cuda_index': cuda_index}


CARDS = [card('Intel', '0000:00:02.0', 128, 'UHD Graphics 770'), card('NVIDIA', '0000:01:00.0', 129, 'RTX 4000', 0),
         card('Intel', '0000:03:00.0', 130, 'UHD Graphics 770'), card('NVIDIA', '0000:04:00.0', 131, 'RTX 4000', 1),
         card('AMD', '0000:0a:00.0', 132, 'Radeon 680M')]
SDR = {'hdr': 'SDR', 'dv_profile': None, 'bit_depth': 8, 'width': 3840, 'height': 2160, 'duration': 60, 'fps': 24,
       'codec': 'h264', 'video_index': 0, 'streams': []}
HDR = {**SDR, 'hdr': 'HDR10', 'bit_depth': 10, 'codec': 'hevc'}
BOTH = {'hevc': ['nv12', 'p010le']}


class CardRoutingTests(unittest.TestCase):
    def assert_own_card(self, args, engine):
        text = ' '.join(map(str, args))
        nodes = set(re.findall(r'/dev/dri/renderD\d+', text))
        self.assertLessEqual(nodes, {engine['device']}, text)
        indexes = set(re.findall(r'cuda=\w+:(\d+)', text)) | set(re.findall(r'-gpu (\d+)', text))
        self.assertLessEqual(indexes, {str(engine.get('gpu_index'))}, text)
        self.assertTrue(nodes or indexes, text)
        opened = set()
        for option, value in zip(args, args[1:]):
            if option != '-init_hw_device':
                continue
            kind, name, separator, origin = re.match(r'(\w+)=(\w+)([:@])(.*)', value).groups()
            if separator == '@':
                self.assertIn(origin, opened, text)
            else:
                self.assertNotIn(kind, ('vulkan', 'opencl'), text)
            opened.add(name)

    def detect(self, cards, fail=lambda args: False):
        commands = []
        def run(args, **kwargs):
            if '-filters' in args:
                return 'libplacebo tonemap_cuda tonemap_opencl'
            commands.append(list(args))
            if fail(args):
                raise ValueError('not supported')
            return '{}'
        with patch.object(media.hardware, 'inventory', return_value={'devices': cards}), \
                patch.object(media.hardware, 'nvidia_cards', side_effect=lambda devices: devices), \
                patch.object(media, 'run', side_effect=run), \
                patch.object(media, 'probe_hdr', return_value={'state': 'supported', 'reason': 'ok'}), \
                patch.object(media.subprocess, 'run', side_effect=OSError('no GPU')):
            return media.detect_gpu(), commands

    def test_identical_cards_keep_vulkan_filters_and_their_own_devices(self):
        gpu, commands = self.detect(CARDS)
        self.assertEqual(gpu['device_count'], 5)
        self.assertEqual({e['gpu_index'] for e in gpu['backends'] if e['id'] == 'nvenc'}, {0, 1})
        for engine in gpu['backends']:
            if engine['id'] != 'vaapi':
                self.assertEqual(engine['vulkan_route'], 'derived')
            self.assertIn('restore', engine['scale_modes'])
        by_node = {device['device']: device for device in CARDS}
        for args in commands:
            text = ' '.join(args)
            nodes, indexes = re.findall(r'/dev/dri/renderD\d+', text), re.findall(r'cuda=\w+:(\d+)', text)
            if nodes:
                self.assert_own_card(args, by_node[nodes[0]])
            elif indexes:
                self.assert_own_card(args, {'device': '', 'gpu_index': indexes[0]})

    def test_name_is_a_fallback_only_when_it_identifies_one_card(self):
        def derived(args):
            return any('vulkan=tone@' in str(arg) for arg in args)
        one, _ = self.detect([CARDS[1]], fail=derived)
        self.assertEqual(one['backends'][0]['vulkan_route'], 'name')
        self.assertIn('vulkan=tone:RTX 4000', media.vulkan_device_args(one['backends'][0]))
        two, _ = self.detect([CARDS[1], CARDS[3]], fail=derived)
        self.assertEqual([e['vulkan_route'] for e in two['backends']], ['none', 'none'])
        self.assertNotIn('restore', two['backends'][0]['scale_modes'])
        with self.assertRaisesRegex(ValueError, 'requiere Vulkan'):
            media.vulkan_device_args(two['backends'][0])
        larger = {**CARDS[3], 'name': 'RTX 4000 Ti'}
        mixed, _ = self.detect([CARDS[1], larger], fail=derived)
        self.assertEqual({e['name']: e['vulkan_route'] for e in mixed['backends']}, {'RTX 4000': 'none', 'RTX 4000 Ti': 'name'})

    def test_a_vulkan_name_in_the_environment_does_not_move_jobs_to_another_card(self):
        with patch.dict(os.environ, {'VULKAN_DEVICE': 'RTX 4000'}):
            gpu, _ = self.detect(CARDS)
            for engine in gpu['backends']:
                if engine['id'] != 'vaapi':
                    self.assertTrue(any('vulkan=tone@' in value for value in media.vulkan_device_args(engine)))

    def test_complete_plans_samples_and_references_use_one_card(self):
        filters = [{}, {'sharpen': 'light'}, {'denoise': True}, {'deinterlace': True}, {'gamma': 1.1}, {'brightness': .1},
                   {'resolution': '1080', 'scale_mode': 'restore'}, {'resolution': '1080', 'scale_mode': 'quality'}]
        plans = 0
        for device, optimized in product(CARDS, (True, False)):
            physical = {'gpu_id': 'pci:' + device['pci_bus'], 'name': device['name'], 'vendor': device['vendor'],
                        'device': device['device'], 'codecs': ['hevc'], 'pixel_formats': BOTH, 'hdr_enabled': True,
                        'optimized_filters': optimized, 'scale_modes': ['fast', 'quality', 'restore']}
            engines = {'NVIDIA': [{'id': 'nvenc', 'gpu_index': device.get('cuda_index')}],
                       'Intel': [{'id': 'qsv'}, {'id': 'vaapi'}], 'AMD': [{'id': 'vaapi', 'drm_vulkan_depths': [8, 10]}]}[device['vendor']]
            native = {'cuda_tonemap_depths': [8, 10], 'opencl_tonemap_depths': [8, 10]} if optimized else {}
            for backend, info, extra in product(engines, (SDR, HDR), filters):
                engine = {**physical, **native, **backend}
                settings = {**DEFAULTS, 'quality_mode': 'manual', 'quality': 23, 'limit_mode': 'none', **extra}
                try:
                    args, _ = media.plan('input.mkv', 'output.mkv', info, settings, {'libplacebo': True, 'backends': [engine]})
                except ValueError as error:
                    self.assertEqual((device['vendor'], engine['id']), ('Intel', 'vaapi'), error)
                    continue
                plans += 1
                resolved = quality.resolve(settings, info, engine)
                screen = perceptual.analysis_display(settings, info)
                commands = [args, perceptual.sample_args(args, 'clip.mkv', 'sample.mkv', 24),
                            perceptual.raw_args(args, 'clip.mkv', 'raw.yuv', screen, 'nv12', 24),
                            perceptual.raw_args(perceptual.decode_plan(engine, 'nv12'), 'sample.mkv', 'raw.yuv', screen, 'nv12', 24)]
                with patch.object(media.subprocess, 'run') as probe:
                    probe.return_value.returncode = 0
                    media.probe_gpu_plan(args, info, settings, engine, resolved)
                commands.append(probe.call_args.args[0])
                with patch.object(media, 'run', side_effect=ValueError('stop')) as still, tempfile.TemporaryDirectory() as folder:
                    with self.assertRaises(ValueError):
                        media.preview_stills('sample.mkv', Path(folder), SDR, engine)
                commands.append(still.call_args.args[0])
                for command in commands:
                    self.assert_own_card(command, engine)
        self.assertGreater(plans, 100)

    def test_profile_accepts_a_list_of_cards_and_the_former_single_card(self):
        gpu = {'backends': [{'id': 'nvenc' if device['vendor'] == 'NVIDIA' else 'vaapi', 'gpu_id': 'pci:' + device['pci_bus'],
                             'codecs': ['hevc']} for device in CARDS]}
        ids = [engine['gpu_id'] for engine in gpu['backends']]
        def chosen(**options):
            return [engine['gpu_id'] for engine in media.compatible_engines({**DEFAULTS, **options}, gpu)]
        self.assertEqual(chosen(), ids)
        self.assertEqual(chosen(gpus=[]), ids)
        self.assertEqual(chosen(gpus=[ids[3], ids[0]]), [ids[0], ids[3]])
        self.assertEqual(chosen(gpu=ids[2]), [ids[2]])
        self.assertEqual(chosen(gpu=ids[2], gpus=[ids[1]]), [ids[1]])
        self.assertIn('dispositivo y motor', media.incompatibility_reason({**DEFAULTS, 'gpus': ['pci:0000:ff:00.0']}, gpu))

    def test_calibration_ignores_the_cards_of_the_profile(self):
        engine = {'id': 'nvenc', 'gpu_id': 'pci:0000:04:00.0', 'codecs': ['hevc'], 'pixel_formats': BOTH}
        source = (Path('film.mkv'), {**SDR, 'width': 1920, 'height': 1080, 'bit_rate': 8_000_000})
        cases = calibration.choose_cases([source], engine, {**DEFAULTS, 'gpus': ['pci:0000:00:02.0']})
        self.assertEqual([item[3]['gpus'] for item in cases], [['pci:0000:04:00.0']] * len(cases))
        self.assertTrue(cases)

    def test_decoding_check_reports_each_source_format(self):
        engine = {'id': 'nvenc', 'gpu_index': 1}
        samples = [('h264', 8, Path('h264.mkv')), ('hevc', 10, Path('hevc.mkv')), ('av1', 8, Path('av1.mkv'))]
        def run(args, **kwargs):
            self.assertIn('cuda=enc:1', args)
            if 'av1.mkv' in args:
                raise ValueError('unsupported')
        with patch.object(media, 'run', side_effect=run):
            check = media.probe_decoding(engine, samples)
        self.assertEqual(engine['decode_formats'], {'h264': [8], 'hevc': [10]})
        self.assertEqual(check['reason'], 'Decodifica H.264 8 bits, HEVC 10 bits. No decodifica AV1 8 bits.')
        with patch.object(media, 'run', side_effect=ValueError('unsupported')):
            self.assertEqual(media.probe_decoding({'id': 'nvenc'}, samples)['state'], 'failed')


class NvidiaIdentityTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.dev, self.proc = self.root / 'dev', self.root / 'proc'
        self.dev.mkdir()

    def driver(self, *cards, visible):
        for minor, bus in enumerate(cards):
            folder = self.proc / 'gpus' / bus
            folder.mkdir(parents=True)
            (folder / 'information').write_text(f'Model: \t\t RTX 4000\nBus Location: \t {bus}\nDevice Minor: \t {minor}\n')
        (self.proc / 'version').write_text('NVRM version: NVIDIA UNIX x86_64 Kernel Module  580.173.02  Tue\n')
        for minor in visible:
            (self.dev / f'nvidia{minor}').touch()

    def cards(self, devices, cuda=()):
        with patch.object(hardware, 'cuda_devices', return_value=list(cuda)):
            return hardware.nvidia_cards(devices, self.dev, self.proc)

    def test_detection_waits_longer_than_the_live_panel_and_explains_failures(self):
        errors = []
        with patch.object(hardware.subprocess, 'run', side_effect=subprocess.TimeoutExpired('nvidia-smi', 20)) as run:
            self.assertEqual(hardware.nvidia_readings(hardware.DETECTION_TIMEOUT, errors), [])
            hardware.nvidia_readings()
        self.assertEqual([call.kwargs['timeout'] for call in run.call_args_list], [20, 2])
        self.assertEqual(errors, ['nvidia-smi no ha respondido en 20 segundos.'])

    def test_failed_utility_keeps_the_identity_of_the_visible_card(self):
        self.driver('0000:01:00.0', '0000:04:00.0', visible=[1])
        intel = CARDS[0]
        found = self.cards([intel])
        self.assertEqual(found[0], intel)
        self.assertEqual((found[1]['pci_bus'], found[1]['cuda_index'], found[1]['driver_version']), ('0000:04:00.0', 0, '580.173.02'))

    def test_cuda_decides_the_index_when_only_some_cards_are_visible(self):
        self.driver('0000:01:00.0', '0000:04:00.0', visible=[0, 1])
        found = self.cards([CARDS[1], CARDS[3]], cuda=[{'cuda_index': 0, 'pci_bus': '0000:04:00.0', 'name': 'RTX 4000'}])
        self.assertEqual([(d['pci_bus'], d.get('cuda_index')) for d in found], [('0000:01:00.0', None), ('0000:04:00.0', 0)])

    def test_hosts_without_nvidia_do_not_start_cuda(self):
        with patch.object(hardware, 'cuda_devices') as cuda:
            self.assertEqual(hardware.nvidia_cards([CARDS[0]], self.dev, self.proc), [CARDS[0]])
        cuda.assert_not_called()

    def test_nvenc_is_probed_and_the_reason_shown_without_nvidia_smi(self):
        events = []
        def inventory(*, timeout, errors):
            self.assertEqual(timeout, 20)
            errors.append('nvidia-smi no ha respondido en 20 segundos.')
            return {'devices': [CARDS[0]]}
        with patch.object(media.hardware, 'inventory', side_effect=inventory), \
                patch.object(media.hardware, 'nvidia_cards', side_effect=lambda devices: [*devices, CARDS[3]]), \
                patch.object(media, 'run', return_value=''), patch.object(media.subprocess, 'run', side_effect=OSError):
            gpu = media.detect_gpu(report=events.append)
        self.assertIn('pci:0000:04:00.0', [e['gpu_id'] for e in gpu['backends'] if e['id'] == 'nvenc'])
        reason = [e for e in events if e.get('id') == 'inventory'][-1]['reason']
        self.assertIn('nvidia-smi no ha respondido', reason)
        steps = {e['id'] for e in events if 'id' in e}
        self.assertEqual(len(steps), next(e['total'] for e in events if 'total' in e))

    def test_every_ffmpeg_process_numbers_the_cards_by_pci_order(self):
        self.assertEqual(os.environ['CUDA_DEVICE_ORDER'], 'PCI_BUS_ID')

    def test_renamed_node_is_identified_by_its_device_number(self):
        nodes, drm, char = self.root / 'dri', self.root / 'drm', self.root / 'char'
        nodes.mkdir()
        (nodes / 'renderD128').touch()
        for path, vendor in ((drm / 'renderD128', '0x8086'), (char / '226:129', '0x1002')):
            (path / 'device').mkdir(parents=True)
            (path / 'device/vendor').write_text(vendor)
        with patch.object(hardware, 'nvidia_readings', return_value=[]), patch.object(hardware, 'nvidia_metrics', return_value={}):
            by_name = hardware.inventory(drm, nodes, char)['devices']
            with patch.object(hardware, 'device_number', return_value='226:129'):
                by_number = hardware.inventory(drm, nodes, char)['devices']
        self.assertEqual([d['vendor'] for d in by_name + by_number], ['Intel', 'AMD'])


if __name__ == '__main__':
    unittest.main()
