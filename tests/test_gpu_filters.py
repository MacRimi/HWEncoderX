import unittest
from unittest.mock import patch

from hwencoderx import media
from hwencoderx.engine import DEFAULTS


class GpuFilterTests(unittest.TestCase):
    def setUp(self):
        self.info = {'hdr': 'Dolby Vision', 'dv_profile': 8, 'bit_depth': 10,
                     'width': 3840, 'height': 2160, 'duration': 10, 'fps': 24,
                     'video_index': 0, 'streams': []}
        self.settings = {**DEFAULTS, 'sharpen': 'light', 'bit_depth': '10'}
        self.engine = {'id': 'nvenc', 'name': 'GPU', 'codecs': ['hevc'],
                       'optimized_filters': True,
                       'pixel_formats': {'hevc': ['nv12', 'p010le']}}
        self.gpu = {'libplacebo': True}

    def plan(self, engine, settings=None):
        args, _ = media.plan('input', 'output', self.info, settings or self.settings,
                             {**self.gpu, 'backends': [engine]})
        self.assertIn('-noauto_conversion_filters', args)
        return args, args[args.index('-vf') + 1]

    def test_cuda_retains_native_tone_and_uses_luminance_shader(self):
        engine = {**self.engine, 'cuda_tonemap_depths': [8, 10]}
        args, graph = self.plan(engine)
        self.assertIn('tonemap_cuda=', graph)
        self.assertIn('sharpen-light-luma.hook', graph)
        self.assertLess(graph.index('tonemap_cuda='), graph.index('hwdownload'))
        self.assertEqual(args[args.index('-hwaccel_output_format') + 1], 'cuda')
        self.assertEqual(args[args.index('-c:a') + 1], 'copy')

    def test_cuda_deinterlacing_stays_native_at_ten_bits(self):
        engine = {**self.engine, 'cuda_tonemap_depths': [8, 10]}
        _, graph = self.plan(engine, {**self.settings, 'sharpen': 'off', 'deinterlace': True})
        self.assertIn('bwdif_cuda=', graph)
        self.assertNotIn('hwdownload', graph)

    def test_cuda_ten_bit_denoise_uses_edge_aware_shader(self):
        engine = {**self.engine, 'cuda_tonemap_depths': [8, 10]}
        _, graph = self.plan(engine, {**self.settings, 'denoise': True, 'denoise_strength': 'medium'})
        self.assertIn('tonemap_cuda=', graph)
        self.assertIn('denoise-medium.hook', graph)
        self.assertLess(graph.index('denoise-medium.hook'), graph.index('sharpen-light-luma.hook'))

    def test_intel_interlaced_avc_preserves_first_frame_with_bob(self):
        engine = {**self.engine, 'id': 'qsv'}
        self.info.update(hdr='SDR', dv_profile=None, codec='h264', bit_depth=8, width=1920, height=1080,
                         fps=25, streams=[{'index': 0, 'codec_type': 'video', 'field_order': 'tt'}])
        settings = {**DEFAULTS, 'deinterlace': True, 'color': 'sdr'}
        _, graph = self.plan(engine, settings)
        self.assertIn('deinterlace_vaapi=mode=bob:rate=frame:auto=1', graph)
        _, graph = self.plan(engine, {**settings, 'deinterlace': False})
        self.assertNotIn('deinterlace_vaapi', graph)
        self.info['streams'][0]['field_order'] = 'progressive'
        _, graph = self.plan(engine, settings)
        self.assertIn('deinterlace_vaapi=mode=motion_adaptive', graph)

    def test_intel_keeps_native_tone_and_filters_on_gpu(self):
        engine = {**self.engine, 'id': 'qsv', 'opencl_tonemap_depths': [8, 10]}
        _, graph = self.plan(engine, {**self.settings, 'denoise': True, 'brightness': 0.02})
        self.assertIn('denoise_vaapi=', graph)
        self.assertIn('tonemap_opencl=', graph)
        self.assertIn('unsharp_opencl=', graph)
        self.assertIn('procamp_vaapi=', graph)
        self.assertNotIn('hwdownload', graph)

    def test_amd_shares_drm_surfaces_and_probes_dolby_metadata(self):
        engine = {**self.engine, 'id': 'vaapi', 'device': '/dev/dri/renderD129',
                  'hdr_enabled': True, 'drm_vulkan_depths': [8, 10]}
        args, graph = self.plan(engine)
        self.assertIn('drm=dr:/dev/dri/renderD129', args)
        self.assertIn('hwmap=derive_device=drm,format=drm_prime', graph)
        self.assertIn('hwmap=derive_device=vaapi', graph)
        self.assertNotIn('hwdownload', graph)
        with patch.object(media.subprocess, 'run') as check:
            check.return_value.returncode = 0
            check.return_value.stderr = 'Dolby Vision Metadata'
            media.probe_gpu_plan(args, self.info, self.settings, engine,
                                media.quality.resolve(self.settings, self.info, engine))
        probe = check.call_args.args[0]
        self.assertIn('showinfo=checksum=0,libplacebo=', probe[probe.index('-vf') + 1])

    def test_amd_depth_support_is_checked(self):
        engine = {**self.engine, 'id': 'vaapi', 'hdr_enabled': True, 'drm_vulkan_depths': [8]}
        self.assertFalse(media.compatible_engines(
            self.settings, {**self.gpu, 'backends': [engine]}, self.info))

    def test_amd_vulkan_denoise_fallback_preserves_filter_and_device(self):
        engine = {**self.engine, 'id': 'vaapi', 'hdr_enabled': True, 'drm_vulkan_depths': [8, 10]}
        settings = {**self.settings, 'denoise': True}
        gpu = {**self.gpu, 'backends': [engine]}
        resolved = media.quality.resolve(settings, self.info, engine)
        with patch.object(media, 'probe_gpu_plan', side_effect=[ValueError('VPP unsupported'), None]):
            args, _ = media.plan_verified('input', 'output', self.info, settings, gpu, engine, resolved)
        graph = args[args.index('-vf') + 1]
        self.assertIn('denoise-light.hook', graph)
        self.assertIn('sharpen-light.hook', graph)
        self.assertNotIn('hwdownload', graph)


if __name__ == '__main__':
    unittest.main()
