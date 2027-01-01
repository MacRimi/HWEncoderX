import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from hwencoderx import hardware
from hwencoderx.engine import progress_metrics, video_progress


class PerformanceTests(unittest.TestCase):
    def test_ffmpeg_progress_parses_numeric_fps_speed_and_frames(self):
        self.assertEqual(progress_metrics({'fps': '135.2', 'speed': '5.4x', 'frame': '324'}),
                         {'fps': 135.2, 'speed': 5.4, 'frames': 324})
        self.assertEqual(progress_metrics({'fps': 'N/A', 'speed': 'nan', 'frame': '-2'}), {})
        self.assertEqual(progress_metrics({'fps': '0.0', 'speed': '0x', 'frame': '0'}),
                         {'fps': 0.0, 'speed': 0.0, 'frames': 0})

    def test_container_metrics_use_cpu_quota_and_memory_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'cpu.max').write_text('200000 100000')
            (root/'cpu.stat').write_text('usage_usec 1000000\n')
            (root/'memory.current').write_text(str(512*1024**2))
            (root/'memory.max').write_text(str(2048*1024**2))
            with patch.object(hardware, '_system_cache', None), patch.object(hardware, '_system_previous', None), patch.object(hardware.time, 'monotonic', side_effect=[10, 13]):
                first = hardware.system_snapshot(root)
                self.assertIsNone(first['cpu_percent'])
                (root/'cpu.stat').write_text('usage_usec 4000000\n')
                second = hardware.system_snapshot(root)
                self.assertEqual(second['cpu_percent'], 50)
                self.assertEqual(second['memory_used_mib'], 512)
                self.assertEqual(second['memory_limit_mib'], 2048)

    def test_lxcfs_exposes_memory_quota_hidden_from_cgroup(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'self').mkdir()
            (root/'memory.max').write_text('max')
            (root/'meminfo').write_text('MemTotal:        2097152 kB\n')
            mountinfo = root/'self/mountinfo'
            mountinfo.write_text('1 2 0:1 / /proc rw - proc proc rw')
            self.assertIsNone(hardware.container_memory_limit_mib(root, root))
            mountinfo.write_text('1 2 0:1 /proc/meminfo /proc/meminfo rw - fuse.lxcfs lxcfs rw')
            self.assertEqual(hardware.container_memory_limit_mib(root, root), 2048)
            (root/'memory.max').write_text(str(512 * 1024**2))
            self.assertEqual(hardware.container_memory_limit_mib(root, root), 512)

    def test_docker_ram_uses_own_cgroup_and_inherited_limit(self):
        for legacy in (False, True):
            with self.subTest(legacy=legacy), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                mount = root/'memory' if legacy else root
                group = mount/'docker'/'container'
                group.mkdir(parents=True)
                (root/'self').mkdir()
                (root/'self/cgroup').write_text(('7:memory:' if legacy else '0::') + '/docker/container')
                usage = 'memory.usage_in_bytes' if legacy else 'memory.current'
                quota = 'memory.limit_in_bytes' if legacy else 'memory.max'
                (mount/usage).write_text(str(1024**3))
                (group/usage).write_text(str(64 * 1024**2))
                (group/'memory.stat').write_text(('total_inactive_file ' if legacy else 'inactive_file ') +
                                                 str(16 * 1024**2))
                (group/quota).write_text('9223372036854771712' if legacy else 'max')
                (group.parent/quota).write_text(str(768 * 1024**2))
                with patch.object(hardware, '_system_cache', None):
                    values = hardware.system_snapshot(root, root)
                self.assertEqual(values['memory_used_mib'], 48)
                self.assertEqual(values['memory_limit_mib'], 768)

    def test_ram_excludes_inactive_file_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'memory.current').write_text(str(2048 * 1024**2))
            (root/'memory.max').write_text(str(2048 * 1024**2))
            (root/'memory.stat').write_text(f'anon {256 * 1024**2}\ninactive_file {1536 * 1024**2}\n')
            with patch.object(hardware, '_system_cache', None), patch.object(hardware, '_system_previous', None):
                values = hardware.system_snapshot(root)
            self.assertEqual(values['memory_used_mib'], 512)
            self.assertEqual(values['memory_current_mib'], 2048)
            self.assertEqual(values['memory_cache_mib'], 1536)
            self.assertEqual(values['memory_limit_mib'], 2048)

    def test_video_progress_ignores_sparse_subtitle_timestamp(self):
        fields = {'frame':'3717','fps':'21.12','speed':'0.232x','out_time_us':'40915000'}
        metrics, progress = video_progress(fields,145.8,176.9,8834.056)
        self.assertAlmostEqual(progress,1.6504,places=3)
        self.assertEqual(metrics['video_seconds'],145.8)
        self.assertAlmostEqual(metrics['speed'],0.824,places=3)
        metrics, progress = video_progress(fields,None,176.9,8834.056)
        self.assertAlmostEqual(progress,0.46315,places=4)
        self.assertEqual(metrics['speed'],0.232)
