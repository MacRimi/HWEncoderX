import errno
import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
import threading
import time
import unittest
from collections import namedtuple
from pathlib import Path
from unittest.mock import Mock, patch
from hwencoderx import hardware, hdr, library, media, perceptual, storage, telegram
from hwencoderx.engine import DEFAULTS, NEW_INSTALL, Engine

GB = 1024**3
Usage = namedtuple('Usage', 'total used free')
CARDS = [{'id': 'nvenc', 'gpu_id': f'pci:0000:0{n}:00.0', 'gpu_index': n, 'name': f'Card {n}', 'codecs': ['hevc', 'h264']}
         for n in range(4)]
IDS = [card['gpu_id'] for card in CARDS]
INFO = {'duration': 100, 'video_index': 0, 'hdr': 'SDR', 'codec': 'h264', 'bit_depth': 8, 'width': 1920, 'height': 1080,
        'dv_profile': None, 'streams': [{'index': 0, 'codec_type': 'video', 'codec_name': 'h264'}]}
OUTPUT = {**INFO, 'codec': 'hevc'}


def packets(seconds, count, size=1000):
    return {'sizes': {'0': size}, 'counts': {'0': count}, 'durations': {'0': seconds}, 'hashes': {}, 'timestamps': {}}


class EngineCase(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        self.source, self.output = self.base / 'input', self.base / 'output'
        self.source.mkdir()
        self.output.mkdir()
        self.e = self.engine()
        self.probe = patch.object(media, 'probe', return_value=INFO).start()
        self.addCleanup(patch.stopall)

    def engine(self, cards=2):
        e = Engine(self.base / 'config', self.source, self.output)
        self.addCleanup(e.db.close)
        e.gpu = {'ready': True, 'backends': CARDS[:cards], 'error': ''}
        return e

    def file(self, name, content=b'original video', age=60):
        path = self.source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        os.utime(path, (time.time() - age,) * 2)
        return path

    def add(self, *names, **options):
        for name in names:
            self.file(name)
        return [self.e.enqueue(name, **options) for name in names]

    def job(self, ident):
        return next(job for job in self.e.jobs(limit=10000) if job['id'] == ident)

    def states(self):
        return {job['source']: job['state'] for job in self.e.jobs(limit=10000)}

    def running(self):
        """Card of every active job after dispatching, without running the encodes."""
        with patch.object(threading.Thread, 'start'):
            self.e.dispatch_once()
        return {self.job(ident)['source']: value['engine'] and value['engine']['gpu_id']
                for ident, value in self.e.active.items()}

    def finish(self, ident, state='completed'):
        self.e.active.pop(ident)
        self.e.reservations.pop(ident, None)
        self.e.update(ident, state=state)

    def disc(self, name, cards=(), **state):
        """Queue a title of an ISO whose job was bound to these cards."""
        path = self.file(name)
        stat = path.stat()
        ident = hashlib.md5(name.encode()).hexdigest()
        settings = {**DEFAULTS, 'gpus': list(cards), '_iso': {'playlist': 1, 'action': 'convert', 'size': 100, 'multiple': False}}
        original = hashlib.sha256(f'{path.resolve()}:{stat.st_size}:{stat.st_mtime_ns}'.encode()).hexdigest()
        self.e.db.execute('INSERT INTO jobs(id,fingerprint,source,state,created,settings,input_size,kind,source_fingerprint,info) '
                          'VALUES(?,?,?,?,?,?,?,?,?,?)', (ident, ident, name, 'queued', time.time(), json.dumps(settings), 100,
                                                          'full', original, json.dumps({'codec': 'h264'})))
        self.e.db.commit()
        if state:
            self.e.update(ident, **state)
        return ident

    def execute(self, ident, engine=CARDS[0], after=None, written=b'encoded', code=0, plan=None, before=None):
        """Run a whole job with a simulated encoder that writes to the real output folder."""
        def encode(args, **kwargs):
            if Path(args[-1]).exists():
                raise AssertionError('The encoder found an earlier partial')
            Path(args[-1]).write_bytes(written)
            return Mock(stdout=[], wait=Mock(return_value=code), poll=Mock(return_value=code))
        def planned(source, target, *args):
            args[-1]['bit_depth'] = 8
            return ['ffmpeg', '-hwaccel', 'cuda', '-vf', 'scale_cuda=1920:1080', '-progress', 'pipe:1', str(target)], 'nvenc'
        job = dict(self.e.db.execute('SELECT * FROM jobs WHERE id=?', (ident,)).fetchone())
        with patch.object(media, 'plan_verified', side_effect=plan or planned), \
                patch.object(media, 'verify_output', return_value=OUTPUT), \
                patch.object(media, 'packet_stats', side_effect=[before or packets(100, 2400), after or packets(100, 2400, 500)]), \
                patch.object(library, 'record'), \
                patch('hwencoderx.engine.subprocess.Popen', side_effect=encode):
            self.e.execute(job, engine)
        return self.job(ident)


class SchedulerTests(EngineCase):
    def test_every_enabled_card_works_by_default(self):
        self.e = self.engine(cards=4)
        self.assertEqual(self.e.settings['max_parallel'], 0)
        self.add(*[f'{n}.mkv' for n in range(6)])
        self.assertEqual(set(self.running().values()), set(IDS))
        self.assertEqual(len(self.running()), 4)

    def test_a_pinned_job_does_not_hold_back_the_jobs_behind_it(self):
        self.e.configure({'gpus': [IDS[0]]})
        first, *_ = self.add('a.mkv', 'b.mkv', 'c.mkv')
        self.e.configure({'gpus': []})
        self.add('d.mkv')
        self.assertEqual(self.running(), {'a.mkv': IDS[0], 'd.mkv': IDS[1]})
        self.finish(first)
        self.assertEqual(self.running(), {'b.mkv': IDS[0], 'd.mkv': IDS[1]})

    def test_a_flexible_job_moves_to_leave_room_for_a_pinned_one(self):
        self.add('any.mkv')
        self.e.configure({'gpus': [IDS[0]]})
        self.add('pinned.mkv')
        self.assertEqual(self.running(), {'any.mkv': IDS[1], 'pinned.mkv': IDS[0]})

    def test_limit_counts_cards_in_use(self):
        self.e = self.engine(cards=4)
        self.e.configure({'max_parallel': 3})
        self.add(*[f'{n}.mkv' for n in range(5)])
        self.assertEqual(len(self.running()), 3)

    def test_a_disabled_card_gets_no_new_job_and_the_current_one_continues(self):
        first, _ = self.add('a.mkv', 'b.mkv')
        self.running()
        self.add('c.mkv')
        self.assertEqual(self.e.enable_gpu(IDS[0], False), [IDS[0]])
        self.assertIn(first, self.e.active)
        self.finish(first)
        self.assertEqual(self.running(), {'b.mkv': IDS[1]})
        slots = {slot['gpu_id']: slot for slot in self.e.gpu_slots()}
        self.assertEqual((slots[IDS[0]]['state'], slots[IDS[1]]['state']), ('disabled', 'busy'))
        self.assertTrue(slots[IDS[0]]['reason'])
        self.assertEqual(self.e.enable_gpu(IDS[0], True), [])
        self.assertEqual(self.running()['c.mkv'], IDS[0])

    def test_jobs_wait_with_a_reason_when_their_cards_are_disabled(self):
        self.e.configure({'gpus': [IDS[0]]})
        self.add('pinned.mkv')
        self.e.enable_gpu(IDS[0], False)
        self.assertEqual(self.running(), {})
        self.assertIn('compatibles', self.e.queue_snapshot()['waiting'])
        self.e.enable_gpu(IDS[1], False)
        self.assertEqual(self.running(), {})
        self.assertIn('Todas las GPU', self.e.queue_snapshot()['waiting'])
        self.assertEqual(self.states(), {'pinned.mkv': 'queued'})
        self.assertEqual(self.engine().control['disabled_gpus'], IDS[:2])

    def test_calibration_leaves_disabled_cards_alone(self):
        self.e.enable_gpu(IDS[0], False)
        with patch('hwencoderx.engine.perceptual.available', return_value=True), patch.object(threading.Thread, 'start'):
            with self.assertRaisesRegex(ValueError, 'no está disponible'):
                self.e.start_calibration(IDS[0])
            with patch.object(self.e, 'run_calibration') as run:
                self.e.start_calibration()
                thread = next(t for t in self.e.worker_threads if t.name == 'gpu-calibration')
                thread.run()
        run.assert_called_once_with([CARDS[1]])

    def test_each_rule_uses_its_own_cards(self):
        self.e.configure_rules({'fallback': 'default', 'rules': [
            {'id': 'a', 'name': 'a', 'enabled': True, 'settings': {'input_extensions': ['.mp4'], 'gpus': [IDS[1]]}}]})
        self.add('one.mp4', 'two.mkv', 'three.mp4')
        self.assertEqual(self.running(), {'one.mp4': IDS[1], 'two.mkv': IDS[0]})

    def test_a_long_queue_is_dispatched_quickly(self):
        self.e = self.engine(cards=4)
        self.file('0.mkv')
        settings = json.dumps({**DEFAULTS, 'gpus': IDS[:1]})
        rows = [(f'{n:032x}', str(n), f'{n}.mkv', 'queued', n, settings, json.dumps(INFO), 100) for n in range(3000)]
        self.e.db.executemany('INSERT INTO jobs(id,fingerprint,source,state,created,settings,info,input_size) '
                              'VALUES(?,?,?,?,?,?,?,?)', rows)
        self.e.db.commit()
        with patch('hwencoderx.engine.json.loads', side_effect=json.loads) as loads:
            self.assertEqual(self.running(), {'0.mkv': IDS[0]})
            parsed = loads.call_count
            with patch.object(threading.Thread, 'start'):
                self.e.dispatch_once()
            self.assertLess(loads.call_count - parsed, 10)

    def test_copies_do_not_need_a_card(self):
        self.e.configure({'operation': 'copy'})
        self.e.gpu = {'ready': False, 'backends': [], 'error': 'Sin GPU'}
        self.add('a.mp4')
        self.assertEqual(self.running(), {'a.mp4': None})

    def test_iso_extraction_leaves_the_cards_to_other_jobs(self):
        self.add('a.mkv')
        disc = {'playlist': 1, 'action': 'convert', 'size': 100, 'multiple': False}
        self.e.db.execute('INSERT INTO jobs(id,fingerprint,source,state,created,settings,input_size,kind) VALUES(?,?,?,?,?,?,?,?)',
                          ('b' * 32, 'disc', 'disc.iso', 'queued', 0, json.dumps({**DEFAULTS, '_iso': disc}), 100, 'full'))
        self.e.db.commit()
        self.add('c.mkv', 'd.mkv')
        self.assertEqual(self.running(), {'disc.iso': None, 'a.mkv': IDS[0], 'c.mkv': IDS[1]})
        # Once extracted, the title takes the first card that is released.
        self.e.active['b' * 32]['wants'] = (DEFAULTS, INFO)
        self.finish(next(i for i, v in self.e.active.items() if v['engine'] == CARDS[1]))
        self.assertEqual(self.running(), {'disc.iso': IDS[1], 'a.mkv': IDS[0]})

    def test_settings_of_an_earlier_version_are_moved_once(self):
        for saved, limit, gpus in (({'max_parallel': 2, 'gpu': IDS[0]}, 0, [IDS[0]]), ({'max_parallel': 3}, 3, [])):
            with self.subTest(saved=saved):
                self.e.db.execute('INSERT OR REPLACE INTO config VALUES (1,?)', (json.dumps(saved),))
                self.e.db.execute('INSERT OR REPLACE INTO config VALUES (2,?)', (json.dumps(
                    {'fallback': 'default', 'rules': [{'id': 'a', 'name': 'a', 'enabled': True, 'settings': {'gpu': IDS[1]}}]}),))
                self.e.db.execute('DELETE FROM config WHERE id=4')
                self.e.db.commit()
                other = self.engine()
                self.assertEqual((other.settings['max_parallel'], other.settings['gpus']), (limit, gpus))
                # The general card used to apply to the rules, whatever they had stored.
                self.assertEqual(other.routing['rules'][0]['settings']['gpus'], gpus)
                other.configure({'max_parallel': 2})
                self.assertEqual(self.engine().settings['max_parallel'], 2)

    def test_single_and_multiple_selection_stay_consistent(self):
        for values, gpus, gpu in (({'gpus': IDS[:2]}, IDS[:2], 'auto'), ({'gpus': [IDS[0], IDS[0]]}, [IDS[0]], IDS[0]),
                                  ({'gpu': IDS[1]}, [IDS[1]], IDS[1]), ({'gpu': 'auto'}, [], 'auto')):
            settings = self.e.configure(values)
            self.assertEqual((settings['gpus'], settings['gpu']), (gpus, gpu))


class QueueControlTests(EngineCase):
    def test_a_retry_reads_the_file_again(self):
        ident, = self.add('a.mkv')
        self.e.update(ident, state='failed', info=json.dumps({**INFO, 'codec': 'wrong'}))
        self.e.retry(ident)
        self.assertNotEqual(self.job(ident)['info'].get('codec'), 'wrong')

    def test_pause_survives_a_restart_and_resume_starts_the_jobs(self):
        self.add('a.mkv')
        self.e.pause(True)
        self.assertEqual(self.running(), {})
        self.assertTrue(self.engine().queue_snapshot()['paused'])
        self.e.pause(False)
        self.assertEqual(self.running(), {'a.mkv': IDS[0]})

    def test_cancelling_the_queue_keeps_running_jobs_and_sends_no_messages(self):
        self.e.providers['telegram'] = {'enabled': True, 'incidents': True, 'token': 'x', 'chat': '1'}
        self.e.configure({'max_parallel': 1})
        self.add('a.mkv', 'b.mkv', 'c.mkv')
        self.running()
        self.assertEqual(self.e.cancel_queued(), 2)
        self.assertEqual(self.states(), {'a.mkv': 'running', 'b.mkv': 'cancelled', 'c.mkv': 'cancelled'})
        with patch.object(telegram, 'deliver') as deliver:
            telegram.process(self.e)
        deliver.assert_not_called()
        self.assertEqual(self.e.retry_failed(), 0)

    def test_cancelled_videos_can_return_to_the_queue(self):
        ids = self.add('a.mkv', 'b.mkv', 'failed.mkv', 'changed.mkv')
        self.e.update(ids[2], state='failed')
        self.assertEqual(self.e.cancel_queued(), 3)
        self.file('changed.mkv', b'another film')
        self.assertEqual(self.e.restore_cancelled(), 2)
        self.assertEqual(self.states(), {'a.mkv': 'queued', 'b.mkv': 'queued', 'failed.mkv': 'failed',
                                         'changed.mkv': 'cancelled'})
        self.assertEqual(self.e.restore_cancelled(), 0)
        self.assertEqual(self.running(), {'a.mkv': IDS[0], 'b.mkv': IDS[1]})

    def test_comparisons_are_generated_while_the_queue_is_paused(self):
        self.add('a.mkv')
        self.add('sample.mkv', sample=True)
        self.e.pause(True)
        self.assertEqual(self.running(), {'sample.mkv': IDS[0]})
        self.assertEqual(self.states()['a.mkv'], 'queued')

    def test_a_comparison_that_cannot_start_gives_its_reason_while_paused(self):
        self.add('a.mkv')
        self.e.pause(True)
        for card in self.e.physical_cards():
            self.e.enable_gpu(card, False)
        self.running()
        self.assertEqual(self.e.queue_snapshot()['waiting'], '')
        self.add('sample.mkv', sample=True)
        self.running()
        self.assertEqual(self.e.queue_snapshot()['waiting'], 'Todas las GPU están reservadas.')

    def test_retry_skips_what_cannot_be_converted_again(self):
        ids = self.add('ok.mkv', 'gone.mkv', 'changed.mkv', 'cancelled.mkv')
        for ident, state in zip(ids, ('failed', 'interrupted', 'failed', 'cancelled')):
            self.e.update(ident, state=state)
        self.e.update(self.add('sample.mkv', sample=True)[0], state='failed')
        (self.source / 'gone.mkv').unlink()
        self.file('changed.mkv', b'another film')
        self.assertEqual(self.e.retry_failed(), 1)
        self.assertEqual(self.states(), {'ok.mkv': 'queued', 'gone.mkv': 'interrupted', 'changed.mkv': 'failed',
                                         'cancelled.mkv': 'cancelled', 'sample.mkv': 'failed'})


class WorkerTests(EngineCase):
    def test_the_queue_continues_after_an_unexpected_error(self):
        self.e.gpu = {'ready': False, 'backends': [], 'error': ''}
        calls = []
        def dispatch():
            calls.append(1)
            if len(calls) == 1:
                raise sqlite3.OperationalError('database or disk is full')
            self.e.stop.set()
        waits = Mock(side_effect=lambda *_: self.e.stop.is_set())
        with patch.object(self.e, 'dispatch_once', side_effect=dispatch), patch.object(self.e, 'start_work'), \
                patch.object(self.e.stop, 'wait', waits), self.assertLogs('hwencoderx', 'ERROR'):
            self.e.work()
        self.assertEqual(len(calls), 2)

    def test_each_pass_checks_lost_cards_and_releases_orphaned_jobs(self):
        ident, = self.add('a.mkv')
        self.e.update(ident, state='running')
        with patch.object(self.e, 'recheck_cards') as recheck, patch.object(self.e, 'dispatch_once') as dispatch:
            self.e.work_once({'cleanup': time.monotonic() - 100, 'scan': None})
        recheck.assert_called_once()
        dispatch.assert_called_once()
        self.assertEqual(self.job(ident)['state'], 'interrupted')

    def test_automatic_mode_copies_without_a_card(self):
        self.e.gpu = {'ready': False, 'backends': [], 'error': 'Sin GPU'}
        with patch.object(self.e, 'automatic_scan') as scan:
            for operation, expected in (('convert', 0), ('copy', 1)):
                self.e.configure({'automatic': True, 'operation': operation})
                self.e.work_once({'cleanup': time.monotonic(), 'scan': None})
                for thread in list(self.e.worker_threads):
                    thread.join(5)
                self.assertEqual(scan.call_count, expected)

    def test_notifications_continue_after_an_unexpected_error(self):
        def process(engine):
            if not failed:
                failed.append(1)
                raise sqlite3.OperationalError('locked')
            engine.stop.set()
        failed = []
        with patch.object(telegram, 'process', side_effect=process), \
                patch.object(self.e.stop, 'wait', side_effect=lambda *_: self.e.stop.is_set()), self.assertLogs('hwencoderx', 'ERROR'):
            telegram.work(self.e)
        self.assertTrue(self.e.stop.is_set())

    def test_a_job_that_cannot_start_returns_its_slot(self):
        ident, = self.add('a.mkv')
        with patch.object(threading.Thread, 'start', side_effect=RuntimeError("can't start new thread")):
            with self.assertRaises(RuntimeError):
                self.e.dispatch_once()
        self.assertEqual((self.e.active, self.e.reservations, self.job(ident)['state']), ({}, {}, 'queued'))
        self.assertEqual(self.running(), {'a.mkv': IDS[0]})

    def test_health_follows_both_threads(self):
        self.assertFalse(self.e.alive())
        alive, dead = Mock(is_alive=lambda: True), Mock(is_alive=lambda: False)
        for worker, notifier, expected in ((alive, alive, True), (dead, alive, False), (alive, dead, False)):
            self.e.thread, self.e.notification_thread = worker, notifier
            self.assertEqual(self.e.alive(), expected)

    def test_new_installations_skip_compliant_videos_and_earlier_ones_keep_their_choice(self):
        with patch.object(threading.Thread, 'start'):
            self.assertFalse(self.e.settings['skip_compliant'])
            self.e.start()
            self.assertTrue(NEW_INSTALL['skip_compliant'] and self.e.settings['skip_compliant'])
            self.e.configure({'skip_compliant': False})
            other = self.engine()
            other.start()
            self.assertFalse(other.settings['skip_compliant'])


class SpaceTests(EngineCase):
    def disk(self, free, total=1000 * GB):
        return patch.object(storage, 'disk_usage', return_value=Usage(total, total - free, free))

    def size(self, ident, size):
        self.e.db.execute('UPDATE jobs SET input_size=? WHERE id=?', (size, ident))

    def test_a_job_without_space_waits_and_a_smaller_one_runs(self):
        big, small = self.add('big.mkv', 'small.mkv')
        self.size(big, 50 * GB)
        self.size(small, GB)
        with self.disk(10 * GB):
            self.assertEqual(self.running(), {'small.mkv': IDS[0]})
        waiting = self.e.queue_snapshot()['waiting']
        self.assertIn('60', waiting)
        self.assertIn('10', waiting)
        with self.disk(100 * GB):
            self.assertIn('big.mkv', self.running())
        self.assertEqual(self.e.queue_snapshot()['waiting'], '')

    def test_a_job_larger_than_the_disk_fails_with_both_sizes(self):
        ident, = self.add('huge.mkv')
        self.size(ident, 100 * GB)
        with self.disk(10 * GB, total=50 * GB):
            self.running()
        job = self.job(ident)
        self.assertEqual(job['state'], 'failed')
        self.assertIn('120', job['detail'])
        self.assertIn('50', job['detail'])

    def test_bytes_already_written_are_not_reserved_twice(self):
        first, second = self.add('a.mkv', 'b.mkv')
        (self.output / f'.{first}.partial.mkv').write_bytes(b'x' * 6_000_000)
        self.e.active[first] = {'engine': CARDS[0], 'process': None, 'folders': {self.output}}
        self.e.reservations[first] = 10_000_000
        with self.disk(500_000_000):
            self.assertEqual(self.e.free_space()[1], 496_000_000)

    def test_a_full_disk_during_the_encode_returns_the_job_to_the_queue(self):
        ident, = self.add('a.mkv')
        progress = Mock(stdout=['out_time_us=1\n', 'progress=continue\n'], poll=Mock(return_value=0))
        def full(folder):
            return Usage(1000 * GB, 0, 0 if progress.kill.called or started else 900 * GB)
        started = []
        def encode(args, **kwargs):
            started.append(1)
            Path(args[-1]).write_bytes(b'x')
            return progress
        job = dict(self.e.db.execute('SELECT * FROM jobs').fetchone())
        def planned(source, target, *args):
            args[-1]['bit_depth'] = 8
            return ['ffmpeg', '-hwaccel', 'cuda', '-vf', 'null', '-progress', 'pipe:1', str(target)], 'nvenc'
        with patch.object(storage, 'disk_usage', side_effect=full), patch.object(media, 'plan_verified', side_effect=planned), \
                patch('hwencoderx.engine.subprocess.Popen', side_effect=encode):
            self.e.execute(job, CARDS[0])
        progress.kill.assert_called()
        self.assertEqual(self.job(ident)['state'], 'queued')
        self.assertIn('espacio', self.job(ident)['detail'])
        self.assertEqual(list(self.output.iterdir()), [])

    def test_a_full_analysis_folder_is_not_blamed_on_the_card(self):
        ident, = self.add('a.mkv')
        self.running()
        full = patch.object(shutil, 'disk_usage', return_value=Usage(100 * GB, 99 * GB, GB))
        with full:
            job = self.execute(ident, plan=perceptual.NoTemporarySpace('Falta espacio', 3 * GB))
            self.assertEqual(job['state'], 'queued', job['detail'])
            self.assertNotIn(ident, self.e.route_failures)
            self.assertEqual(self.running(), {})
            self.assertIn('análisis perceptual', self.e.queue_snapshot()['waiting'])
        self.assertEqual(self.running(), {'a.mkv': IDS[0]})

    def test_an_analysis_that_never_fits_fails_with_its_own_reason(self):
        ident, = self.add('a.mkv')
        self.running()
        for required in (0, 101 * GB):
            with patch.object(shutil, 'disk_usage', return_value=Usage(100 * GB, 0, 100 * GB)):
                job = self.execute(ident, plan=perceptual.NoTemporarySpace('Falta espacio', required))
            self.assertEqual((job['state'], job['detail']), ('failed', 'Falta espacio'))


class LostCardTests(EngineCase):
    def test_a_card_that_stops_answering_does_not_fail_the_queue(self):
        self.e.providers['telegram'] = {'enabled': True, 'incidents': True}
        self.e.configure({'gpus': [IDS[0]]})
        ids = self.add('a.mkv', 'b.mkv')
        with patch.object(media, 'probe_engine', side_effect=ValueError('device lost')), self.assertLogs('hwencoderx', 'WARNING'):
            job = self.execute(ids[0], plan=ValueError('device lost'))
        self.assertEqual(job['state'], 'queued')
        self.assertEqual(self.running(), {})
        self.assertIn('no responde', self.e.queue_snapshot()['waiting'])
        self.assertEqual({slot['gpu_id']: slot['state'] for slot in self.e.gpu_slots()}, {IDS[0]: 'unavailable', IDS[1]: 'idle'})
        message = self.e.db.execute('SELECT message FROM telegram_outbox WHERE message IS NOT NULL').fetchall()
        self.assertEqual(len(message), 1)
        self.assertIn('Card 0', message[0][0])
        # The periodic check returns the card to the queue once it encodes again.
        self.e.unavailable[IDS[0]]['retry'] = 0
        with patch.object(media, 'probe_engine'):
            self.e.recheck_cards()
            for thread in list(self.e.worker_threads):
                thread.join(5)
        self.assertEqual(self.e.unavailable, {})
        self.assertEqual(self.running(), {'a.mkv': IDS[0]})

    def test_other_cards_continue_with_the_jobs_of_a_lost_one(self):
        ident, = self.add('a.mkv')
        with patch.object(media, 'probe_engine', side_effect=ValueError('device lost')), self.assertLogs('hwencoderx', 'WARNING'):
            self.execute(ident, code=1)
        self.assertEqual(self.running(), {'a.mkv': IDS[1]})

    def test_a_file_the_card_cannot_process_still_fails(self):
        ident, = self.add('a.mkv')
        with patch.object(media, 'probe_engine'):
            self.assertEqual(self.execute(ident, code=1)['state'], 'failed')
        self.assertEqual(self.e.unavailable, {})


class UnavailableFolderTests(EngineCase):
    def stale(self, *args, **kwargs):
        raise OSError(errno.ESTALE, 'Stale file handle')

    def test_the_card_is_released_when_the_output_folder_stops_answering(self):
        first, second = self.add('a.mkv', 'b.mkv')
        self.e.configure({'max_parallel': 1})
        self.running()
        encoder = Mock(stdout=['progress=continue\n'], poll=Mock(return_value=None), wait=Mock(return_value=1))
        def planned(source, target, *args):
            args[-1]['bit_depth'] = 8
            return ['ffmpeg', '-hwaccel', 'cuda', '-vf', 'null', '-progress', 'pipe:1', str(target)], 'nvenc'
        def start(args, **kwargs):
            # The share goes away once the encoder has started.
            patch.object(storage, 'disk_usage', self.stale).start()
            patch.object(Path, 'unlink', self.stale).start()
            return encoder
        job = dict(self.e.db.execute('SELECT * FROM jobs WHERE id=?', (first,)).fetchone())
        with patch.object(media, 'plan_verified', side_effect=planned), patch.object(media, 'probe_engine'), \
                patch('hwencoderx.engine.subprocess.Popen', side_effect=start), self.assertLogs('hwencoderx', 'WARNING'):
            self.e.execute(job, CARDS[0])
        encoder.kill.assert_called()
        self.assertEqual((self.e.active, self.e.reservations), ({}, {}))
        self.assertEqual(self.running(), {})
        self.assertEqual(self.states(), {'a.mkv': 'queued', 'b.mkv': 'queued'})
        self.assertIn('salida', self.e.queue_snapshot()['waiting'])
        patch.stopall()
        self.assertEqual(self.running(), {'a.mkv': IDS[0]})

    def test_the_card_is_released_when_a_partial_cannot_be_deleted(self):
        first, second = self.add('a.mkv', 'b.mkv')
        self.e.configure({'max_parallel': 1})
        self.running()
        with patch.object(media, 'probe_engine'), patch.object(Path, 'unlink', side_effect=[None, OSError(errno.EIO, 'I/O error')]), \
                self.assertLogs('hwencoderx', 'WARNING'):
            self.assertEqual(self.execute(first, code=1)['state'], 'failed')
        self.assertEqual(self.running(), {'b.mkv': IDS[0]})
        self.e.retry(first)

    def test_a_published_result_counts_although_its_partial_stays(self):
        ident, = self.add('a.mkv')
        unlink = Path.unlink
        def published(path, **options):
            if '.partial.' in path.name and path.exists():
                raise OSError(errno.EIO, 'I/O error')
            unlink(path, **options)
        with patch.object(Path, 'unlink', published), self.assertLogs('hwencoderx', 'WARNING'):
            job = self.execute(ident)
        self.assertEqual(job['state'], 'completed', job['detail'])
        self.assertEqual(Path(job['output']).read_bytes(), b'encoded')

    def test_the_queue_waits_for_an_input_folder_that_is_not_mounted(self):
        self.e.providers['telegram'] = {'enabled': True, 'incidents': True, 'token': 'x', 'chat': '1'}
        first, *_ = self.add('a.mkv', 'b.mkv', 'c.mkv')
        away = self.base / 'away'
        self.source.rename(away)
        for mounted in (False, True):
            with self.subTest(mount_point=mounted):
                if mounted:
                    self.source.mkdir()
                self.assertEqual(self.running(), {})
                self.assertIn('entrada', self.e.queue_snapshot()['waiting'])
                # A job that had already started returns to the queue.
                self.assertEqual(self.execute(first)['state'], 'queued')
        with patch.object(telegram, 'deliver') as deliver:
            telegram.process(self.e)
        deliver.assert_not_called()
        self.source.rmdir()
        away.rename(self.source)
        self.assertEqual(self.running(), {'a.mkv': IDS[0], 'b.mkv': IDS[1]})
        self.assertEqual(self.e.queue_snapshot()['waiting'], '')

    def test_a_missing_original_in_an_available_folder_fails(self):
        ident, _ = self.add('a.mkv', 'b.mkv')
        (self.source / 'a.mkv').unlink()
        job = self.execute(ident)
        self.assertEqual(job['state'], 'failed')
        self.assertIn('Archivo no permitido', job['detail'])

    def test_a_share_lost_during_the_encode_does_not_blame_the_card_or_the_file(self):
        ident, = self.add('a.mkv')
        self.e.db.execute("UPDATE jobs SET info='{}'")
        away = self.base / 'away'
        def lost(*args):
            self.source.rename(away)
            raise ValueError('Input/output error')
        with patch.object(media, 'probe_engine') as probe:
            self.assertEqual(self.execute(ident, plan=lost)['state'], 'queued')
        probe.assert_not_called()
        self.assertEqual(self.e.route_failures, {})
        away.rename(self.source)
        self.e.db.execute('DELETE FROM analysis')
        self.probe.side_effect = lost
        with self.assertRaises(ValueError):
            self.e.inspect(self.source / 'a.mkv')
        # The failed read is not remembered once the share is back.
        away.rename(self.source)
        self.probe.side_effect = None
        self.assertEqual(self.e.inspect(self.source / 'a.mkv'), INFO)

    def test_an_output_that_does_not_answer_does_not_stop_the_start(self):
        ident, = self.add('a.mkv')
        self.e.update(ident, state='running', output=str(self.output / 'a.mkv'), output_size=7)
        with patch.object(Path, 'is_file', self.stale):
            self.e = self.engine()
        self.assertEqual(self.states(), {'a.mkv': 'interrupted'})

    def test_one_leftover_that_cannot_be_deleted_does_not_keep_the_others(self):
        known = {'1' * 32, '2' * 32}
        for ident in known:
            (self.output / f'.{ident}.partial.mkv').touch()
        unlink = Path.unlink
        def once(path, **options):
            if not failed:
                failed.append(path)
                raise OSError(errno.EIO, 'I/O error')
            unlink(path, **options)
        failed = []
        with patch.object(Path, 'unlink', once):
            storage.clean_output(self.output, known, {}, threading.RLock())
        self.assertEqual(list(self.output.iterdir()), failed)


class IsoCardTests(EngineCase):
    ABSENT = 'pci:0000:09:00.0'

    def waiting(self, ident, settings):
        """An extracted title that asks for a card. It must answer without waiting."""
        self.e.active[ident] = {'engine': None, 'process': None, 'iso': True}
        with patch.object(self.e.stop, 'wait', side_effect=AssertionError('The title keeps its slot')):
            engine = self.e.wait_for_card(ident, settings, INFO)
        self.e.active.pop(ident)
        return engine

    def rules(self, *cards):
        self.e.configure_rules({'fallback': 'skip', 'rules': [
            {'id': str(n), 'name': str(n), 'enabled': True, 'settings': {'input_extensions': ['.iso'], 'gpus': list(chosen)}}
            for n, chosen in enumerate(cards)]})

    def test_a_title_is_not_extracted_for_an_absent_or_reserved_card(self):
        self.disc('a.iso')
        self.rules([self.ABSENT])
        self.assertEqual(self.running(), {})
        self.assertIn('No se detectan', self.e.queue_snapshot()['waiting'])
        self.assertEqual(self.e.missing_cards, {self.ABSENT})
        self.rules([IDS[0]])
        self.e.enable_gpu(IDS[0], False)
        self.assertEqual(self.running(), {})
        self.assertIn('reservadas', self.e.queue_snapshot()['waiting'])
        self.e.enable_gpu(IDS[0], True)
        self.assertEqual(self.running(), {'a.iso': None})

    def test_an_extracted_title_without_its_card_leaves_the_slot_to_others(self):
        # Two rules accept the disc, so its card is only known after the extraction.
        for cards, prepare, reason in (([self.ABSENT], lambda: None, 'No se detectan'),
                                       ([IDS[1]], lambda: self.e.enable_gpu(IDS[1], False), 'reservadas')):
            with self.subTest(reason):
                self.e.active.clear()
                self.e.db.execute('DELETE FROM jobs')
                self.rules(cards, [IDS[0]])
                bound, other = self.disc('a.iso'), self.disc('b.iso')
                prepare()
                self.assertEqual(self.running(), {'a.iso': None})
                self.assertIsNone(self.waiting(bound, {**DEFAULTS, 'gpus': cards}))
                self.assertEqual(self.job(bound)['state'], 'queued')
                self.assertEqual(self.running(), {'b.iso': None})
                self.e.active.clear()
                self.e.update(other, state='completed')
                # It is not extracted again until the card is there.
                self.assertEqual(self.running(), {})
                self.assertIn(reason, self.e.queue_snapshot()['waiting'])
        self.e.enable_gpu(IDS[1], True)
        self.assertEqual(self.running(), {'a.iso': None})

    def test_an_extracted_title_keeps_waiting_for_a_busy_card(self):
        ident = self.disc('a.iso')
        self.e.active = {'other': {'engine': CARDS[0]}, ident: {'engine': None, 'process': None}}
        def release(_):
            self.e.active.pop('other', None)
        with patch.object(self.e.stop, 'wait', side_effect=release) as wait:
            self.assertEqual(self.e.wait_for_card(ident, {**DEFAULTS, 'gpus': IDS[:1]}, INFO), CARDS[0])
        wait.assert_called_once()

    def test_hdr10plus_found_late_is_kept_for_the_next_extraction(self):
        ident = self.disc('a.iso', info=json.dumps({'codec': 'hevc', 'hdr10plus': True}))
        job = dict(self.e.db.execute('SELECT * FROM jobs').fetchone())
        target = self.output / 'title.mkv'
        target.write_bytes(b'title')
        with patch.object(self.e, 'run_aux'):
            info = self.e.extract_iso(job, self.source / 'a.iso', target, {'playlist': 1})
        self.assertTrue(info['hdr10plus'] and self.job(ident)['info']['hdr10plus'])


class DetectionTests(EngineCase):
    def pass_once(self, found, present=()):
        """One pass of the worker once a detection is due. Returns how many complete checks it made."""
        self.e.last_detection = time.monotonic() - 1000
        devices = [{'pci_bus': card[4:], 'device': card} for card in present]
        with patch.object(media, 'detect_gpu', return_value=found) as detect, patch.object(hardware, 'inventory', return_value={'devices': devices}), \
                patch.object(hardware, 'nvidia_cards', side_effect=lambda devices: devices), \
                patch.object(self.e, 'automatic_scan'), patch.object(self.e, 'execute'):
            self.e.work_once({'cleanup': time.monotonic(), 'scan': None})
            for thread in list(self.e.worker_threads):
                if thread.ident:
                    thread.join(5)
        return detect.call_count

    def found(self, cards):
        return {'ready': True, 'backends': cards, 'diagnostics': cards, 'error': ''}

    def test_automatic_mode_looks_for_a_card_with_an_empty_queue(self):
        self.e.gpu = {'ready': False, 'backends': [], 'error': 'Sin GPU'}
        self.assertEqual(self.pass_once(self.found(CARDS[:1])), 0)
        self.e.configure({'automatic': True})
        self.assertEqual(self.pass_once(self.found(CARDS[:1])), 1)
        self.assertEqual(self.e.gpu['backends'], CARDS[:1])

    def test_a_missing_card_is_added_while_the_others_work(self):
        self.e.configure({'gpus': [IDS[2]]})
        self.add('bound.mkv')
        tested = {**CARDS[0], 'hdr_enabled': True}
        self.e.gpu = {**self.e.gpu, 'backends': [tested, CARDS[1]]}
        self.e.active = {'one': {'engine': tested}, 'two': {'engine': CARDS[1]}}
        self.assertEqual(self.running(), {})
        # The card is not connected, so the busy ones are left alone.
        self.assertEqual(self.pass_once(self.found(CARDS[:3]), IDS[:2]), 0)
        self.running()
        # Busy cards may fail the new check. They keep their earlier results and take the new position.
        moved = [{**CARDS[2], 'gpu_index': 0}, {**CARDS[0], 'codecs': [], 'gpu_index': 1}, {**CARDS[1], 'gpu_index': 2}]
        self.assertEqual(self.pass_once({**self.found(moved), 'backends': [moved[0], moved[2]]}, IDS[:3]), 1)
        self.assertEqual(self.e.gpu['backends'], [moved[0], {**tested, 'gpu_index': 1}, moved[2]])
        self.assertEqual(self.job(self.e.jobs()[0]['id'])['gpu_id'], IDS[2])
        self.assertFalse(self.e.checking_gpu)

    def running(self):
        with patch.object(threading.Thread, 'start'):
            self.e.dispatch_once()
        return {ident: value for ident, value in self.e.active.items() if ident not in ('one', 'two')}

    def test_a_card_that_fails_its_check_is_tested_alone(self):
        broken = {**CARDS[2], 'codecs': []}
        self.e.gpu = {**self.e.gpu, 'diagnostics': [*CARDS[:2], broken]}
        self.e.configure({'gpus': [IDS[2]]})
        self.add('bound.mkv')
        for works, checks in ((False, 0), (True, 1)):
            self.running()
            with patch.object(media, 'probe_engine', side_effect=None if works else ValueError('no encoder')) as probe:
                self.assertEqual(self.pass_once(self.found(CARDS[:3]), IDS[:3]), checks)
            self.assertTrue(probe.called and all(call.args[0] == broken for call in probe.call_args_list))


class RepeatedJobTests(EngineCase):
    def test_a_job_replaced_by_a_later_one_is_not_repeated(self):
        for state in ('completed', 'queued'):
            for extra in ({}, {'finished': time.time() + 10}):
                with self.subTest(state=state, extra=extra):
                    self.e.db.execute('DELETE FROM jobs')
                    old = self.disc('a.iso', state='failed')
                    self.e.db.execute("INSERT INTO jobs(id,fingerprint,source,state,created,settings,kind,source_fingerprint,finished) "
                                      "SELECT 'new','new',source,?,created+1,settings,kind,source_fingerprint,? FROM jobs",
                                      (state, extra.get('finished')))
                    self.e.db.commit()
                    self.assertEqual(self.e.retry_failed(), 0)
                    # Another title of the same disc, and an earlier result, do not replace it.
                    self.e.db.execute("UPDATE jobs SET settings=json_set(settings,'$._iso.playlist',2) WHERE id='new'")
                    self.assertEqual(self.e.retry_failed(), 1)
                    self.assertEqual(self.job(old)['state'], 'queued')

    def test_a_failed_reconversion_can_be_repeated(self):
        first, = self.add('a.mkv')
        self.e.update(first, state='completed', finished=time.time())
        second = self.e.reconvert(first)
        self.e.update(second, state='failed')
        self.assertEqual(self.e.retry_failed(), 1)

    def test_only_the_jobs_of_the_last_stop_are_resumed(self):
        names = ('old.mkv', 'stopped.mkv', 'changed.mkv', 'gone.mkv', 'replaced.mkv')
        ids = dict(zip(names, self.add(*names)))
        self.e.configure({'automatic': True})
        self.e.update(ids['old.mkv'], state='interrupted')
        for name in names[1:]:
            self.e.update(ids[name], state='running')
        self.e.update(self.e.enqueue('replaced.mkv', version=True), state='completed', finished=time.time() + 1)
        self.file('changed.mkv', b'another film')
        (self.source / 'gone.mkv').unlink()
        self.e = self.engine()
        states = {name: self.job(ident)['state'] for name, ident in ids.items()}
        self.assertEqual(states, {**dict.fromkeys(names, 'interrupted'), 'stopped.mkv': 'queued'})

    def test_a_clean_stop_and_a_late_share_do_not_lose_the_queue(self):
        ident, = self.add('a.mkv')
        self.e.configure({'automatic': True})
        def stop(*args):
            self.e.stop.set()
            raise ValueError('terminated')
        self.execute(ident, plan=stop)
        self.assertEqual(self.e.active, {})
        self.source.rename(self.base / 'away')
        self.e = self.engine()
        self.assertEqual(self.states(), {'a.mkv': 'queued'})
        self.assertEqual(self.running(), {})


class CancelledJobTests(EngineCase):
    def test_a_cancelled_job_does_not_return_to_the_queue(self):
        def compatible(settings, gpu, info=None):
            self.e.cancel(ident)
            return []
        def full(*args):
            self.e.cancel(ident)
            raise perceptual.NoTemporarySpace('Falta espacio', GB)
        def excluded(*args):
            self.e.cancel(ident)
            return 'Omitido: ya cumple el perfil de salida'
        for name, change in (('route.mkv', patch.object(media, 'compatible_engines', side_effect=compatible)),
                             ('skipped.mkv', patch('hwencoderx.policy.exclusion', side_effect=excluded)),
                             ('space.mkv', patch.object(shutil, 'disk_usage', return_value=Usage(100 * GB, 0, 100 * GB)))):
            with self.subTest(name):
                ident, = self.add(name)
                with change:
                    self.assertEqual(self.execute(ident, plan=full)['state'], 'cancelled')
                self.assertEqual(self.running(), {})

    def test_a_job_queued_again_after_a_cancellation_runs(self):
        ident, = self.add('a.mkv')
        self.e.cancelled.add(ident)
        self.running()
        self.assertEqual(self.execute(ident)['state'], 'completed')


class MemoryTests(EngineCase):
    def test_a_video_that_never_fits_in_the_card_fails(self):
        card = {**CARDS[0], 'pci_bus': '0000:00:00.0', 'hdr_enabled': True, 'pixel_formats': {'hevc': ['nv12', 'p010le']}}
        self.e.gpu = {**self.e.gpu, 'backends': [card]}
        ident, = self.add('a.mkv')
        self.e.update(ident, info=json.dumps({**INFO, 'hdr': 'HDR10', 'bit_depth': 10, 'width': 7680, 'height': 4320}))
        for total, used, state, text in ((8192, 8000, 'queued', 'memoria libre'), (4096, 0, 'failed', 'más memoria')):
            device = {'pci_bus': card['pci_bus'], 'memory_total_mib': total, 'memory_used_mib': used}
            with patch.object(hardware, 'snapshot', return_value={'devices': [device]}):
                self.assertEqual(self.running(), {})
            job = self.job(ident)
            self.assertEqual(job['state'], state)
            self.assertIn(text, self.e.queue_snapshot()['waiting'] or job['detail'])

    def test_a_video_without_memory_for_the_analysis_lets_others_start(self):
        card = {**CARDS[0], 'pci_bus': '0000:00:00.0'}
        self.e.gpu = {**self.e.gpu, 'backends': [card]}
        self.e.configure({'perceptual': True, 'resolution': 'auto', 'operation': 'convert'})
        large, small = self.add('large.mkv', 'small.mkv')
        self.e.update(large, info=json.dumps({**INFO, 'width': 3840, 'height': 2160}))
        self.e.update(small, info=json.dumps({**INFO, 'width': 1280, 'height': 720}))
        # Enough for a conversion to 1440p, but the analysis works at the size of the original.
        device = {'pci_bus': card['pci_bus'], 'memory_total_mib': 4000, 'memory_used_mib': 3760}
        with patch.object(hardware, 'snapshot', return_value={'devices': [device]}):
            self.assertEqual(self.running(), {'small.mkv': IDS[0]})
        self.assertIn('memoria libre', self.e.queue_snapshot()['waiting'])


class ResultTests(EngineCase):
    def test_the_result_is_on_the_disk_before_the_job_is_complete(self):
        ident, = self.add('a.mkv')
        states, fsync = [], os.fsync
        def record(descriptor):
            states.append((os.fstat(descriptor).st_mode & 0o170000 == 0o040000, self.job(ident)['state']))
            fsync(descriptor)
        with patch.object(os, 'fsync', side_effect=record):
            self.assertEqual(self.execute(ident)['state'], 'completed')
        self.assertEqual([folder for folder, _ in states], [False, True])
        self.assertNotIn('completed', [state for _, state in states])

    def test_a_result_that_does_not_reach_the_disk_is_not_published(self):
        ident, = self.add('a.mkv')
        with patch.object(os, 'fsync', side_effect=OSError(errno.EIO, 'Input/output error')):
            self.assertEqual(self.execute(ident)['state'], 'failed')
        self.assertEqual([path for path in self.output.rglob('*') if path.is_file()], [])

    def test_shares_without_this_operation_keep_working(self):
        ident, = self.add('a.mkv')
        with patch.object(os, 'fsync', side_effect=OSError(errno.EINVAL, 'Invalid argument')):
            self.assertEqual(self.execute(ident)['state'], 'completed')

    def test_an_earlier_partial_is_never_published(self):
        ident, = self.add('a.mkv')
        (self.output / f'.{ident}.partial.mkv').write_bytes(b'half a film')
        job = self.execute(ident)
        self.assertEqual(job['state'], 'completed', job['detail'])
        self.assertEqual(Path(job['output']).read_bytes(), b'encoded')
        self.assertEqual([path.name for path in self.output.iterdir()], ['a_HEVC_SDR.mkv'])

    def test_a_short_video_is_rejected(self):
        for name, stats, expected in (('end.mkv', packets(60, 2400), '60 s de 100 s'), ('count.mkv', packets(100, 1500), '1500 de 2400')):
            with self.subTest(name), patch.object(media, 'decoded_times', return_value=range(2400)):
                job = self.execute(self.add(name)[0], after=stats)
                self.assertEqual(job['state'], 'failed')
                self.assertIn(expected, job['detail'])
        self.assertEqual(list(self.output.iterdir()), [])

    def test_quick_sync_knows_the_rate_before_encoding(self):
        cards = []
        def plan(source, target, info, settings, gpu, engine, resolved):
            cards.append(engine)
            return ['ffmpeg', '-hwaccel', 'qsv', '-vf', 'scale_qsv=1920:1080', '-progress', 'pipe:1', str(target)], 'qsv'
        constant = [n / 24 for n in range(2400)]
        mixed = [n / 24 for n in range(1200)] + [50 + n / 48 for n in range(1200)]
        for name, times in (('constant.mkv', constant), ('mixed.mkv', mixed)):
            stats = {**packets(100, 2400), 'timestamps': {'0': times}}
            with patch.dict(INFO, fps=24):
                job = self.execute(self.add(name)[0], {**CARDS[0], 'id': 'qsv'}, plan=plan, before=stats, after=stats)
            self.assertEqual(job['state'], 'completed', job['detail'])
        self.assertEqual([card.get('qsv_no_b_frames', False) for card in cards], [False, True])

    def test_dynamic_metadata_of_a_cut_original_is_refused_before_encoding(self):
        times = [n / 24 for n in range(2400)]
        self.e.configure({'color': 'preserve', 'codec': 'hevc', 'quality_mode': 'balanced', 'perceptual': False})
        source = {'hdr': 'HDR10', 'codec': 'hevc', 'fps': 24, 'bit_depth': 10, 'hdr10plus': True,
                  'color_space': 'bt2020nc', 'color_primaries': 'bt2020', 'color_transfer': 'smpte2084'}
        card = {**CARDS[0], 'hdr_repack_verified': True, 'pixel_formats': {'hevc': ['p010le']}}
        plan = Mock(side_effect=ValueError('planned'))
        for name, hidden, planned in (('whole.mkv', set(), True), ('cut.mkv', set(times[:50]), False)):
            stats = {**packets(100, 2400), 'timestamps': {'0': times}, 'hidden': {'0': hidden}}
            with self.subTest(name), patch.dict(INFO, source), patch.object(self.e, 'card_lost', return_value=False), \
                    patch.object(hdr, 'extract', return_value={'rpu': None, 'hdr10plus': self.file('data.json')}):
                plan.reset_mock()
                job = self.execute(self.add(name)[0], card, plan=plan, before=stats)
                self.assertEqual(plan.called, planned, job['detail'])
        self.assertEqual(job['state'], 'failed')
        self.assertIn('empieza cortado u oculta fotogramas', job['detail'])

    def test_originals_that_share_a_name_are_numbered(self):
        for name in ('film.mkv', 'film.mp4', 'film.avi'):
            job = self.execute(self.add(name)[0])
            self.assertEqual(job['state'], 'completed', job['detail'])
        self.assertEqual(sorted(path.name for path in self.output.iterdir()),
                         ['film_HEVC_SDR.mkv', 'film_HEVC_SDR_2.mkv', 'film_HEVC_SDR_3.mkv'])

    def test_two_cards_never_choose_the_same_name(self):
        target = self.output / 'film_HEVC_SDR.mkv'
        self.e.active = {'one': {}, 'two': {}}
        self.assertFalse(self.e.name_taken('one', target, 'first'))
        self.assertTrue(self.e.name_taken('two', target, 'second'))

    def test_a_result_published_just_before_a_stop_is_kept(self):
        ident, lost = self.add('a.mkv', 'b.mkv')
        done, empty = self.output / 'a.mkv', self.output / 'b.mkv'
        done.write_bytes(b'encoded')
        empty.touch()
        self.e.update(ident, state='running', output=str(done), output_size=7)
        self.e.update(lost, state='running', output=str(empty), output_size=7)
        self.e = self.engine()
        self.assertEqual(self.states(), {'a.mkv': 'completed', 'b.mkv': 'interrupted'})
        self.assertFalse(empty.exists())

    def test_logs_are_kept_only_for_jobs_with_problems(self):
        good, bad = self.add('good.mkv', 'bad.mkv')
        with patch.object(media, 'probe_engine'):
            self.execute(good)
            self.execute(bad, code=1)
        self.assertEqual([path.stem for path in self.e.data.glob('*.log')], [bad])
        old = self.e.data / f'{good}.log'
        old.touch()
        self.e.clean_leftovers({good, bad})
        self.assertEqual([path.stem for path in self.e.data.glob('*.log')], [bad])


class AnalysisCacheTests(EngineCase):
    def test_analyses_survive_a_restart_and_follow_the_file(self):
        path = self.file('a.mkv').resolve()
        with patch.object(media, 'measure_video_bitrate', return_value=5_000_000) as measure:
            self.e.inspect(path, measure_bitrate=True)
            self.e = self.engine()
            self.assertEqual(self.e.inspect(path, measure_bitrate=True)['source_video_bitrate'], 5_000_000)
            measure.assert_called_once()
        self.probe.assert_called_once()
        self.file('a.mkv', b'replaced by another file')
        self.e.inspect(path)
        self.assertEqual(self.probe.call_count, 2)
        self.e.prune_analysis([self.file('b.mkv')])
        self.assertEqual(self.e.db.execute('SELECT COUNT(*) FROM analysis').fetchone()[0], 0)

    def test_an_unreadable_file_is_not_read_in_every_scan(self):
        self.file('bad.mkv')
        self.probe.side_effect = ValueError('no video')
        for _ in range(3):
            self.assertEqual(len(self.e.scan()['errors']), 1)
        self.probe.assert_called_once()
        self.probe.side_effect = None
        with patch.object(self.e, 'require_gpu'):
            self.assertIsNotNone(self.e.enqueue('bad.mkv'))

    def test_a_date_in_the_future_needs_two_equal_observations(self):
        path = self.file('future.mkv', age=-86400)
        with patch('hwencoderx.engine.time.monotonic', return_value=100):
            self.assertFalse(self.e.settled(path, path.stat()))
            self.assertFalse(self.e.settled(path, path.stat()))
        with patch('hwencoderx.engine.time.monotonic', return_value=120):
            self.assertTrue(self.e.settled(path, path.stat()))
            path.write_bytes(b'still being copied')
            os.utime(path, (time.time() + 86400,) * 2)
            self.assertFalse(self.e.settled(path, path.stat()))


class StorageTests(EngineCase):
    def unsupported(self):
        return patch.object(storage.os, 'link', side_effect=PermissionError(1, 'Operation not permitted'))

    def test_results_are_published_on_disks_without_hard_links(self):
        self.e.configure({'container': 'mkv'})
        with self.unsupported():
            for name in ('film.mkv', 'film.mp4'):
                job = self.execute(self.add(name)[0])
                self.assertEqual(job['state'], 'completed', job['detail'])
        self.assertEqual({path.name: path.read_bytes() for path in self.output.iterdir()},
                         {'film_HEVC_SDR.mkv': b'encoded', 'film_HEVC_SDR_2.mkv': b'encoded'})

    def test_the_fallback_never_replaces_a_file(self):
        first, second = self.output / 'a', self.output / 'b'
        first.write_bytes(b'new')
        second.write_bytes(b'keep')
        with self.unsupported(), self.assertRaises(FileExistsError):
            storage.place(first, second)
        self.assertEqual((first.read_bytes(), second.read_bytes()), (b'new', b'keep'))
        with self.unsupported(), patch.object(storage.os, 'replace', side_effect=OSError), self.assertRaises(OSError):
            storage.place(first, self.output / 'c')
        self.assertFalse((self.output / 'c').exists())

    def test_the_library_is_organized_on_disks_without_hard_links(self):
        first, second = self.add('Film (2020).mkv', 'other.mkv')
        path = self.output / 'Film (2020)_HEVC_SDR.mkv'
        path.write_bytes(b'encoded')
        for ident in (first, second):
            self.e.update(ident, state='completed', output=str(path), output_size=7)
        with self.unsupported():
            with patch.object(self.e, 'update', side_effect=sqlite3.OperationalError('full')), self.assertRaises(sqlite3.Error):
                library.organize(self.e, self.job(first))
            self.e.db.rollback()
            self.assertEqual(path.read_bytes(), b'encoded')
            library.organize(self.e, self.job(first))
        self.assertFalse(path.exists())
        target = Path(self.job(first)['output'])
        self.assertEqual(target.read_bytes(), b'encoded')
        self.assertEqual(self.job(second)['output'], str(target))

    def test_leftovers_of_known_jobs_are_removed(self):
        known, active, other = '1' * 32, '2' * 32, '3' * 32
        nested = self.output / 'Series'
        nested.mkdir()
        gone = [nested / f'.{known}.partial.mkv', nested / f'.{known}.hdr-abcd1234', self.output / f'.iso-{known}-abcd1234']
        kept = [nested / f'.{active}.partial.mkv', nested / f'.{other}.partial.mkv', self.output / '.iso-notes', nested / 'film.partial.mkv']
        for path in gone + kept:
            if path.suffix == '.mkv':
                path.write_bytes(b'x')
            else:
                path.mkdir()
                (path / 'title.mkv').write_bytes(b'x')
        storage.clean_output(self.output, {known, active}, {active: {}}, threading.RLock())
        self.assertEqual([path.exists() for path in gone + kept], [False] * 3 + [True] * 4)

    def test_temporary_analysis_folders_of_earlier_runs_are_removed(self):
        folder = self.base / 'tmp'
        old, new, foreign = (folder / name for name in ('hx-perceptual-abcd1234', 'hx-calibrate-abcd1234', 'hx-notes'))
        for path in (old, new, foreign):
            path.mkdir(parents=True)
        os.utime(old, (1, 1))
        os.utime(foreign, (1, 1))
        with patch.object(storage.tempfile, 'gettempdir', return_value=str(folder)):
            storage.clean_temporary(time.time() - 60)
        self.assertEqual([path.exists() for path in (old, new, foreign)], [False, True, True])


if __name__ == '__main__':
    unittest.main()
