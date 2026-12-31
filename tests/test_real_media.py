"""Containers and tracks checked with the installed FFmpeg. Only the GPU steps are replaced."""
import ctypes
import io
import re
import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from hwencoderx import hdr, iso, media, output, tracks
from hwencoderx.engine import DEFAULTS

ENGINE = {'id': 'qsv', 'codecs': ['hevc', 'h264'], 'device': '/dev/dri/renderD128'}
GPU = {'libplacebo': True, 'backends': [ENGINE]}
SUBTITLES = '1\n00:00:01,000 --> 00:00:02,000\nHola\n\n2\n00:00:03,000 --> 00:00:03,500\nAdiós\n'


def ffmpeg(*args):
    subprocess.run([media.FFMPEG, '-v', 'error', '-nostdin', '-y', *map(str, args)], check=True, capture_output=True)


def software(args):
    """Swap the GPU decoder, filters and encoder of a plan for their CPU equivalents."""
    args = list(args)
    start = args.index('-noauto_conversion_filters')
    deep = min(args.index(option) for option in ('-probesize', '-bsf:v:0', '-ss', '-i') if option in args)
    args[start:deep] = []
    filters = args.index('-vf') + 1
    args[filters] = media.FRAME_CLOCK if media.FRAME_CLOCK in args[filters] else 'null'
    start = args.index('-c:v')
    args[start:args.index('-c:a')] = ['-c:v', 'libx264', '-preset', 'ultrafast']
    return args


def field_coded(path, pictures):
    """Write H.264 with uncompressed blocks at 25 pictures per second. A true item is stored as two fields."""
    def golomb(*values):
        return ''.join('0' * ((value + 1).bit_length() - 1) + f'{value + 1:b}' for value in values)

    def nal(kind, bits):
        bits += '1'
        bits += '0' * (-len(bits) % 8)
        data = int(bits, 2).to_bytes(len(bits) // 8, 'big')
        return b'\0\0\0\1' + bytes([kind]) + re.sub(b'\0\0(?=[\0-\3])', b'\0\0\3', data)

    def picture(number, field, bottom=0):
        key = number == 0 and not bottom
        bits = golomb(0, 7, 0) + f'{number:04b}' + (f'1{bottom}' if field else '0') + (golomb(0) if key else '')
        bits += f'{2 * number + bottom:08b}' + ('00' if key else '0') + golomb(0, 1)
        for _ in range(4 if field else 8):
            bits += golomb(25)
            bits += '0' * (-len(bits) % 8) + '01010000' * 384
        return nal(0x65 if key else 0x41, bits)
    header = (nal(0x67, f'{77:08b}{0:08b}{30:08b}' + golomb(0, 0, 0, 4, 1) + '0' + golomb(3, 0) + '00101' + '00001'
                  + f'{1:032b}{50:032b}' + '1000' + '11' + golomb(0, 0, 8, 8, 0, 1))
              + nal(0x68, golomb(0, 0) + '00' + golomb(0, 0, 0) + '000' + golomb(0, 0, 0) + '100'))
    data = b''
    for index, field in enumerate(pictures):
        number = index % 10
        data += (b'' if number else header) + picture(number, field) + (picture(number, 1, 1) if field else b'')
    raw = path.with_suffix('.h264')
    raw.write_bytes(data)
    ffmpeg('-framerate', 25, '-i', raw, '-c', 'copy', path)


@unittest.skipUnless(shutil.which(media.FFMPEG) and shutil.which(media.FFPROBE), 'FFmpeg is not installed')
class RealMediaTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.target = self.work / 'output.mkv'

    def convert(self, source, **options):
        settings = {**DEFAULTS, 'codec': 'h264', **options}
        info = media.probe(source)
        args, _ = media.plan(source, self.target, info, settings, GPU)
        media.run(software(args))
        return settings, info, media.verify_output(info, self.target, 'h264', settings)

    def film(self, name, *options, seconds=8, encoder='libx264'):
        source = self.work / name
        ffmpeg('-f', 'lavfi', '-i', f'testsrc2=size=128x72:rate=25:duration={seconds}', '-f', 'lavfi', '-i',
               f'sine=duration={seconds}', '-c:v', encoder, '-preset', 'ultrafast', '-c:a', 'ac3', *options, source)
        return source

    def cut_recording(self, name, encoder='libx264'):
        """A broadcast that starts just after a keyframe."""
        options = (['-x265-params', 'keyint=100:min-keyint=100:open-gop=1:b-adapt=0:log-level=error'] if encoder == 'libx265'
                   else ['-g', 100, '-sc_threshold', 0, '-bf', 2])
        source = self.film(name, *options, encoder=encoder)
        data = source.read_bytes()
        source.write_bytes(data[len(data) // 188 // 16 * 188:])
        return source

    def check_encode(self, source, pictures, *, decoded=False, cards=('qsv', 'vaapi', 'nvenc'), **options):
        """Encode on each kind of card, with the checks of a complete job."""
        results = {}
        for card in ({**ENGINE, 'id': name} for name in cards):
            for operation in ('convert', 'recompress') if media.probe(source)['codec'] == 'h264' else ('convert',):
                self.target.unlink(missing_ok=True)
                settings = {**DEFAULTS, 'codec': 'h264', 'operation': operation, **options}
                info = media.probe(source)
                before = media.packet_stats(source, hashes=True, info=info)
                if media.program_avc(info):
                    info = media.frame_clock(info, before)
                args, _ = media.plan(source, self.target, info, settings, {**GPU, 'backends': [card]})
                media.run(software(args))
                result = media.verify_output(info, self.target, 'h264', settings, lambda: before)
                after = media.packet_stats(self.target, hashes=True)
                self.assertEqual(after['counts'][str(result['video_index'])], pictures)
                decode = Mock(side_effect=lambda: media.decoded_times(source, info, media.run))
                media.verify_frames(info, result, before, after, decode)
                media.verify_length(info, result, before, after, decode)
                media.verify_tracks(info, result, settings, before, after, decode)
                self.assertEqual(decode.called, decoded)
                if not info.get('frame_clock'):
                    media.verify_tracks(info, result, settings, before, after)
                results[card['id'], operation] = info, result, before, after
        return results

    def assert_incomplete(self, info, result, before, after, keep, decode=None):
        """The same output without its last pictures is rejected."""
        index = str(result['video_index'])
        times = sorted(after['timestamps'][index])[:keep]
        short = {**after, 'timestamps': {**after['timestamps'], index: times}, 'counts': {**after['counts'], index: keep}}
        with self.assertRaisesRegex(ValueError, 'vídeo de salida está incompleto'):
            media.verify_length(info, result, before, short, decode)
        with self.assertRaisesRegex(ValueError, 'todos los fotogramas'):
            media.verify_frames(info, result, before, short, decode)

    def copy(self, source, **options):
        settings = {**DEFAULTS, 'operation': 'copy', **options}
        info = media.probe(source)
        self.target.unlink(missing_ok=True)
        media.run(media.plan_copy(source, self.target, info, settings))
        before = media.packet_stats(source, hashes=True, info=info)
        result = media.verify_output(info, self.target, None, settings, lambda: before)
        stats = [before, media.packet_stats(self.target, hashes=True, info=result)]
        if reframed := media.reframed_video(info):
            media.verify_avc_payload(source, self.target, media.run, info['codec'], info)
        media.verify_copy(info, result, settings, *stats, video_payload_verified=reframed)
        return settings, info, result, stats

    def assert_cut_refused(self, info, settings, before, message, seconds=4):
        """The same result ending earlier is rejected."""
        short = self.work / f'short{self.target.suffix}'
        ffmpeg('-i', self.target, '-map', 0, '-c', 'copy', '-t', seconds, short)
        with self.assertRaisesRegex(ValueError, message):
            result = media.verify_output(info, short, None, settings, lambda: before)
            after = media.packet_stats(short, hashes=True)
            if settings['operation'] == 'copy':
                media.verify_copy(info, result, settings, before, after, video_payload_verified=True)
            else:
                media.verify_length(info, result, before, after)
                media.verify_frames(info, result, before, after)

    def clip(self, source, offset=3, scene=False):
        """The reference clip of the preview."""
        info, clip = media.probe(source), self.work / 'clip.mkv'
        clip.unlink(missing_ok=True)
        seek, seconds = media.clip_range(source, info, offset, 2)
        ffmpeg(*seek, *media.packet_args(info), '-i', source, '-map', '0:v:0', '-c', 'copy', *media.clip_start(source, info),
               '-t', seconds, '-avoid_negative_ts', 'make_zero', clip)
        self.assert_shown(clip)
        if scene:
            self.assert_scene(source, clip, offset)
        clip.unlink()
        media.run(media.scene_args(source, info, offset, 2, clip))
        self.assert_shown(clip)
        if scene:
            self.assert_scene(source, clip, offset)

    def pictures(self, path):
        lines = media.run([media.FFMPEG, '-v', 'error', '-i', str(path), '-map', '0:v:0', '-fps_mode', 'passthrough', '-f', 'framemd5', '-'])
        return [line.rpartition(',')[2].strip() for line in lines.splitlines() if not line.startswith('#')]

    def assert_scene(self, source, clip, offset):
        """The clip holds the requested seconds, without gaps."""
        source, clip = self.pictures(source), self.pictures(clip)
        first = source.index(clip[0])
        self.assertLessEqual(first, 25 * offset + 1)
        self.assertGreaterEqual(first + len(clip), 25 * (offset + 2) - 6)
        self.assertEqual(clip[:-4], source[first:first + len(clip) - 4])

    def assert_shown(self, clip):
        result = media.probe(clip)
        shown = media.run([media.FFPROBE, '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'frame=pts_time',
                           '-of', 'default=nk=1:nw=1', str(clip)]).split()
        self.assertGreater(len(shown), 24)
        # The decoder outputs the pictures at increasing times.
        self.assertEqual(hdr.preview_frame_times(clip, result, media.run), [float(time) for time in shown])

    def movie_with_text(self):
        source = self.work / 'movie.mp4'
        subtitles = self.work / 'text.srt'
        subtitles.write_text(SUBTITLES, encoding='utf-8')
        chapters = self.work / 'chapters.txt'
        chapters.write_text(';FFMETADATA1\n[CHAPTER]\nTIMEBASE=1/1\nSTART=0\nEND=4\ntitle=Uno\n')
        ffmpeg('-f', 'lavfi', '-i', 'testsrc2=size=128x72:rate=25', '-f', 'lavfi', '-i', 'sine', '-i', subtitles,
               '-i', chapters, '-t', 4, '-map', 0, '-map', 1, '-map', 2, '-map', 2, '-map_chapters', 3,
               '-c:v', 'libx264', '-c:a', 'aac', '-c:s', 'mov_text', '-metadata:s:s:0', 'language=spa',
               '-metadata:s:s:1', 'language=eng', source)
        return source

    def text(self):
        return subprocess.run([media.FFMPEG, '-v', 'error', '-i', str(self.target), '-map', '0:s:0', '-f', 'srt', '-'],
                              check=True, capture_output=True).stdout.decode()

    def test_mp4_text_subtitles_are_kept_in_matroska(self):
        source = self.movie_with_text()
        _, _, result = self.convert(source)
        self.assertEqual([s['codec_name'] for s in result['streams']], ['h264', 'aac', 'subrip', 'subrip'])
        self.assertIn('Hola', self.text())
        self.assertIn('Adiós', self.text())

    def test_mp4_text_subtitles_follow_the_language_selection(self):
        source = self.movie_with_text()
        self.target.unlink(missing_ok=True)
        _, _, result = self.convert(source, subtitle_mode='languages', subtitle_languages=['eng'])
        self.assertEqual([tracks.stream_language(s) for s in result['streams'] if s['codec_type'] == 'subtitle'], ['eng'])

    def test_copy_rewrites_only_the_text_tracks_of_an_mp4_with_chapters(self):
        source = self.movie_with_text()
        settings, info, result, (before, after) = self.copy(source)
        self.assertEqual([s['codec_name'] for s in result['streams']], ['h264', 'aac', 'subrip', 'subrip'])
        self.assertIn('Adiós', self.text())
        for lines in (0, 1):
            lost = {**after, 'counts': {**after['counts'], '2': lines}}
            with self.assertRaisesRegex(ValueError, 'ha perdido contenido'):
                media.verify_copy(info, result, settings, before, lost)
        with self.assertRaisesRegex(ValueError, 'paquetes originales'):
            media.verify_copy(info, result, settings, before, {**after, 'hashes': {**after['hashes'], '1': 'other'}})

    def test_mp4_copy_keeps_its_own_text_format_and_chapters(self):
        self.target = self.work / 'output.mp4'
        _, _, result, _ = self.copy(self.movie_with_text(), container='mp4')
        self.assertEqual([s['codec_name'] for s in result['streams'] if s['codec_type'] == 'subtitle'], ['mov_text'] * 2)

    def lossless_audio(self, source, codec, sample_format, *container):
        ffmpeg('-f', 'lavfi', '-i', 'testsrc2=size=128x72:rate=25', '-f', 'lavfi', '-i',
               'anoisesrc=sample_rate=48000:seed=1,aformat=channel_layouts=stereo', '-t', 2,
               '-c:v', 'libx264', '-c:a', codec, '-sample_fmt', sample_format, *container, source)
        return source

    def audio_hash(self, path):
        return subprocess.run([media.FFMPEG, '-v', 'error', '-i', str(path), '-map', '0:a:0', '-c:a', 'pcm_s32le',
                               '-f', 'md5', '-'], check=True, capture_output=True).stdout

    def test_disc_pcm_audio_is_converted_without_loss(self):
        for codec, sample_format, expected, container in (
                ('pcm_bluray', 's16', 'pcm_s16le', ('-f', 'mpegts', '-mpegts_m2ts_mode', '1')),
                ('pcm_bluray', 's32', 'pcm_s24le', ('-f', 'mpegts', '-mpegts_m2ts_mode', '1')),
                ('pcm_dvd', 's16', 'pcm_s16le', ('-f', 'dvd'))):
            with self.subTest(codec=codec, sample_format=sample_format):
                source = self.lossless_audio(self.work / 'disc.m2ts', codec, sample_format, *container)
                self.target.unlink(missing_ok=True)
                _, _, result = self.convert(source)
                self.assertEqual(result['streams'][1]['codec_name'], expected)
                self.assertEqual(self.audio_hash(source), self.audio_hash(self.target))
                if codec == 'pcm_dvd':
                    continue
                settings, info, result, (before, after) = self.copy(source)
                self.assertEqual(self.audio_hash(source), self.audio_hash(self.target))
                short = {**after, 'durations': {**after['durations'], '1': 1}}
                with self.assertRaisesRegex(ValueError, 'toda su duración'):
                    media.verify_copy(info, result, settings, before, short, video_payload_verified=True)

    def test_transport_stream_copy_accepts_only_the_new_packet_layout(self):
        def segment(pts, kind, data=b''):
            return b'PG' + struct.pack('>IIBH', pts, 0, kind, len(data)) + data
        image = self.work / 'image.sup'
        rle = bytes([1] * 8 + [0, 0]) * 2
        image.write_bytes(
            segment(90000, 0x16, struct.pack('>HHBHBBBB', 128, 72, 16, 0, 128, 0, 0, 1) + struct.pack('>HBBHH', 0, 0, 0, 10, 10))
            + segment(90000, 0x17, struct.pack('>BBHHHH', 1, 0, 10, 10, 8, 2)) + segment(90000, 0x14, bytes([0, 0, 1, 235, 128, 128, 255]))
            + segment(90000, 0x15, struct.pack('>HBBBHHH', 0, 0, 0xc0, 0, len(rle) + 4, 8, 2) + rle) + segment(90000, 0x80))
        for encoder in ('libx264', 'libx265'):
            source = self.work / f'{encoder}.m2ts'
            ffmpeg('-f', 'lavfi', '-i', 'testsrc2=size=128x72:rate=25', '-f', 'lavfi', '-i', 'sine', '-i', image, '-t', 3,
                   '-map', 0, '-map', 1, '-map', 2, '-c:v', encoder, '-c:a', 'aac', '-c:s', 'copy',
                   '-mpegts_m2ts_mode', 1, '-f', 'mpegts', source)
            settings, info, result, (before, after) = self.copy(source)
            self.assertEqual([s['codec_name'] for s in result['streams'][1:]], ['aac', 'hdmv_pgs_subtitle'])
            for index, message in (('1', 'pista 1 no conserva'), ('2', 'ha perdido contenido')):
                damaged = {**after, 'sizes': {**after['sizes'], index: after['sizes'][index] - 5}}
                damaged['sizes']['1'] -= 500 * (index == '1')
                with self.assertRaisesRegex(ValueError, message):
                    media.verify_copy(info, result, settings, before, damaged, video_payload_verified=True)
            other = self.work / 'other.mkv'
            ffmpeg('-i', source, '-c:v', encoder, '-an', '-sn', other)
            with self.assertRaisesRegex(ValueError, 'contenido del vídeo'):
                media.verify_avc_payload(source, other, media.run, info['codec'])

    def test_iso_title_with_disc_pcm_is_extracted(self):
        source = self.lossless_audio(self.work / 'title.m2ts', 'pcm_bluray', 's16', '-f', 'mpegts', '-mpegts_m2ts_mode', '1')

        class Disc:
            def bd_select_playlist(self, handle, playlist):
                self.data = io.BytesIO(source.read_bytes())
                return 1

            def bd_read(self, handle, buffer, size):
                block = self.data.read(size)
                ctypes.memmove(buffer, block, len(block))
                return len(block)

        info = media.probe(source)
        pids = {s['codec_type']: int(s['id'], 16) for s in info['streams']}
        title = {'playlist': 1, 'duration': info['duration'], 'width': 128, 'height': 72, 'codec': 'h264',
                 'video_pid': pids['video'], 'chapters': [0], 'size': source.stat().st_size, 'subtitle': [],
                 'audio': [{'pid': pids['audio'], 'codec': 'pcm_bluray', 'language': 'spa'}]}
        iso.extract(Disc(), None, title, self.target)
        audio = media.probe(self.target)['streams'][1]
        self.assertEqual((audio['codec_name'], tracks.stream_language(audio)), ('pcm_s16le', 'spa'))
        self.assertEqual(self.audio_hash(source), self.audio_hash(self.target))

    def test_recompression_accepts_a_variable_frame_rate(self):
        source = self.work / 'phone.mp4'
        ffmpeg('-f', 'lavfi', '-i', 'testsrc2=size=128x72:rate=30', '-t', 6, '-vf', "select='not(eq(mod(n,37),5))'",
               '-fps_mode', 'vfr', '-c:v', 'libx264', source)
        settings, info, result = self.convert(source, operation='recompress')
        self.assertGreater(abs(info['fps'] - result['fps']), .002)
        before, after = (media.packet_stats(path) for path in (source, self.target))
        media.verify_frames(info, result, before, after)
        shorter = self.work / 'shorter.mkv'
        ffmpeg('-i', source, '-vf', "select='not(eq(n,60))'", '-fps_mode', 'passthrough', '-c:v', 'libx264', shorter)
        with self.assertRaisesRegex(ValueError, 'todos los fotogramas'):
            media.verify_frames(info, media.probe(shorter), before, media.packet_stats(shorter))

    def test_a_few_damaged_pictures_do_not_discard_a_long_recompression(self):
        info = {'video_index': 0, 'fps': 25, 'codec': 'hevc', 'streams': []}
        times = [n / 25 for n in range(5000)]
        def check(target):
            packets = [{'timestamps': {'0': value}, 'counts': {'0': len(value)}} for value in (times, target)]
            media.verify_frames(info, info, *packets)
        check([time for n, time in enumerate(times) if n not in (900, 2400)])
        # Some decoders also output a few pictures before the first complete one of a cut recording.
        cut = {'timestamps': {'0': times}, 'counts': {'0': 5000}, 'early': {'0': set(times[:20])}}
        media.verify_frames(info, info, cut, {'timestamps': {'0': times[10:]}, 'counts': {'0': 4990}})
        for wrong in (times[:-100], [time for n, time in enumerate(times) if not 1000 <= n < 1010], [time * 1.01 for time in times], []):
            with self.assertRaisesRegex(ValueError, 'todos los fotogramas'):
                check(wrong)

    def test_recompression_still_rejects_a_changed_constant_rate(self):
        source = self.work / 'film.mkv'
        ffmpeg('-f', 'lavfi', '-i', 'testsrc2=size=128x72:rate=25', '-t', 4, '-c:v', 'libx264', source)
        ffmpeg('-f', 'lavfi', '-i', 'testsrc2=size=128x72:rate=30', '-t', 4, '-c:v', 'libx264', self.target)
        with self.assertRaisesRegex(ValueError, 'frecuencia de fotogramas'):
            media.verify_output(media.probe(source), self.target, 'h264', {**DEFAULTS, 'operation': 'recompress'})

    def test_audio_that_starts_late_in_a_broadcast_is_kept(self):
        video, sound, source = self.work / 'video.mkv', self.work / 'sound.mka', self.work / 'broadcast.ts'
        ffmpeg('-f', 'lavfi', '-i', 'nullsrc=size=640x360:rate=25,geq=random(1)*255:128:128', '-t', 3,
               '-c:v', 'libx264', '-preset', 'ultrafast', '-qp', 4, video)
        ffmpeg('-f', 'lavfi', '-i', 'sine', '-t', 1, '-c:a', 'aac', sound)
        ffmpeg('-i', video, '-itsoffset', 2, '-i', sound, '-map', 0, '-map', 1, '-c', 'copy', source)
        _, info, result = self.convert(source)
        self.assertTrue(info['deep_read'])
        self.assertEqual([s['codec_name'] for s in result['streams']], ['h264', 'aac'])
        self.copy(source)

    def test_pictures_hidden_by_a_cut_without_encoding_are_not_missing(self):
        whole, source = self.film('whole.mp4', '-g', 200, '-sc_threshold', 0), self.work / 'cut.mp4'
        ffmpeg('-ss', 5, '-i', whole, '-c', 'copy', source)
        results = self.check_encode(source, 75)
        info, _, before, _ = results['qsv', 'convert']
        self.assertEqual(before['counts']['0'], 200)
        self.assertEqual(len(media.shown_times(source, info, before, media.run)), 75)
        self.assert_incomplete(*results['vaapi', 'recompress'], 20)
        # The length of the edit list hides the end instead.
        data = bytearray(whole.read_bytes())
        for name, skip in ((b'elst', 12), (b'mvhd', 20), (b'tkhd', 24)):
            position = data.find(name)
            while position >= 0:
                data[position + skip:position + skip + 4] = struct.pack('>I', 3000)
                position = data.find(name, position + 4)
        source.write_bytes(data)
        self.check_encode(source, 75)

    def test_a_recording_is_measured_from_its_first_keyframe(self):
        for encoder in ('libx264', 'libx265'):
            with self.subTest(encoder):
                source = self.cut_recording('recording.ts', encoder)
                results = self.check_encode(source, 100)
                info, _, before, _ = results['qsv', 'convert']
                self.assertGreater(len(before['early']['0']), 50)
                self.assertEqual(before['counts']['0'], 100 if encoder == 'libx264' else 103)
                self.assertEqual(len(media.shown_times(source, info, before, media.run)), 100)
                self.assert_incomplete(*results['nvenc', 'convert'], 40)
                self.copy(source)

    def test_every_card_keeps_the_pictures_of_a_mixed_rate(self):
        source = self.work / 'mixed.mkv'
        ffmpeg('-f', 'lavfi', '-i', 'testsrc2=size=128x72:rate=25:duration=12', '-vf',
               "settb=1/1000,setpts='if(lt(N,100),40*N,2000+20*N)'", '-fps_mode', 'passthrough', '-enc_time_base', '1/1000',
               '-c:v', 'libx264', source)
        variable = {**ENGINE, 'qsv_no_b_frames': True}
        with patch.dict(ENGINE, variable):
            results = self.check_encode(source, 300)
        info, _, before, _ = results['qsv', 'convert']
        self.assertTrue(hdr.variable_cadence(media.picture_times(before, 0), info['fps']))

    def test_pictures_stored_as_two_fields_are_counted_once(self):
        source = self.work / 'fields.mkv'
        field_coded(source, [0] * 40 + [1] * 160)
        # The first pair of fields is only decoded cleanly in a single thread.
        with patch(f'{__name__}.software', lambda args, original=software: [args[0], '-threads', '1', *original(args)[1:]]):
            results = self.check_encode(source, 200, decoded=True)
        info, result, before, after = results['qsv', 'recompress']
        self.assertEqual((before['counts']['0'], info['streams'][0]['field_order']), (360, 'progressive'))
        self.assert_incomplete(info, result, before, after, 100, lambda: media.decoded_times(source, info, media.run))

    def test_a_clip_starts_with_pictures_that_can_be_decoded(self):
        source, clip = self.film('film.mkv', '-x265-params', 'keyint=50:min-keyint=50:open-gop=1:b-adapt=0:log-level=error',
                                 encoder='libx265'), self.work / 'clip.mkv'
        ffmpeg('-ss', 5, '-i', source, '-map', '0:v', '-c', 'copy', *media.CLIP_START, '-t', 2, clip)
        info = media.probe(clip)
        self.assertEqual(hdr.preview_frame_times(clip, info, media.run), media.decoded_times(clip, info, media.run))

    def test_constant_rates_keep_their_declared_value(self):
        for rate in ('24000/1001', '25', '30000/1001', '60000/1001'):
            source = self.work / 'rate.mkv'
            ffmpeg('-f', 'lavfi', '-i', f'testsrc2=size=128x72:rate={rate}:duration=1.5', '-c:v', 'libx264', source)
            for self.target in (self.work / 'output.mkv', self.work / 'output.mp4'):
                for (card, _), (info, result, *_) in self.check_encode(source, round(1.5 * media.frame_rate(rate)),
                                                                       cards=('qsv', 'vaapi'), container=self.target.suffix[1:]).items():
                    with self.subTest(rate=rate, target=self.target.suffix, card=card):
                        self.assertAlmostEqual(result['nominal_fps'], info['nominal_fps'], delta=.001)
                        self.assertAlmostEqual(result['fps'], info['fps'], delta=.03)

    def test_copy_keeps_the_cover(self):
        cover = self.work / 'cover.jpg'
        ffmpeg('-f', 'lavfi', '-i', 'color=red:size=64x64', '-frames:v', 1, cover)
        film = self.film('film.mp4', seconds=1)
        for name, options in (('cover.mp4', ('-i', cover, '-map', 0, '-map', 1, '-disposition:v:1', 'attached_pic')),
                              ('cover.mkv', ('-attach', cover, '-metadata:s:t', 'mimetype=image/jpeg'))):
            source = self.work / name
            ffmpeg('-i', film, *options, '-c', 'copy', source)
            for self.target in (self.work / 'output.mkv', *([self.work / 'output.mp4'] if name == 'cover.mp4' else [])):
                with self.subTest(name, target=self.target.suffix):
                    _, _, result, _ = self.copy(source, container=self.target.suffix[1:])
                    self.assertEqual([s['codec_name'] for s in result['streams']], ['h264', 'ac3', 'mjpeg'])

    def test_a_video_without_times_is_still_measured(self):
        source = self.film('old.avi', '-bf', 2)
        stats = media.packet_stats(source)
        self.assertEqual(media.picture_times(stats, 0), [])
        self.assertAlmostEqual(stats['durations']['0'], 8, delta=.2)
        info, result = media.probe(source), {'video_index': 0}
        with self.assertRaisesRegex(ValueError, 'termina en 3 s de 8 s'):
            media.verify_length(info, result, stats, {'counts': {'0': 75}, 'timestamps': {'0': [n / 25 for n in range(76)]}})

    def test_an_original_without_a_declared_duration_is_measured(self):
        whole, source = self.film('whole.mkv'), self.work / 'live.mkv'
        ffmpeg('-i', whole, '-c', 'copy', '-live', 1, source)
        declared = media.run([media.FFPROBE, '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(source)])
        self.assertEqual(declared.strip(), 'N/A')
        self.assertAlmostEqual(media.probe(source)['duration'], 8, delta=.1)
        settings, info, _, (before, _) = self.copy(source)
        self.assert_cut_refused(info, settings, before, 'duración de salida')
        self.check_encode(source, 200, cards=('vaapi',))
        # An analysis stored without the duration uses the packets.
        media.verify_output({**info, 'duration': 0}, self.target, None, settings, lambda: before)
        self.assert_cut_refused({**info, 'duration': 0}, settings, before, 'duración de salida')

    def test_the_end_of_a_long_unfinished_file_is_read_without_the_rest(self):
        source = self.work / 'live.mkv'
        ffmpeg('-f', 'lavfi', '-i', 'nullsrc=size=640x360:rate=25,geq=random(1)*255:128:128', '-t', 6, '-c:v', 'mjpeg', '-q:v', 2,
               '-cluster_time_limit', 500, '-live', 1, source)
        with patch.object(media, 'TAIL_BYTES', (100_000, 2_000_000)), \
                patch.object(media, 'packet_stats', wraps=media.packet_stats) as read:
            self.assertAlmostEqual(media.tail_duration(source), 6, delta=.05)
        self.assertNotEqual(read.call_args.args[0], str(source))
        self.assertGreater(source.stat().st_size, 5_000_000)

    def test_a_longer_removed_track_does_not_count(self):
        source = self.work / 'dub.mkv'
        ffmpeg('-f', 'lavfi', '-i', 'testsrc2=size=128x72:rate=25:duration=8', '-f', 'lavfi', '-i', 'sine=duration=8',
               '-f', 'lavfi', '-i', 'sine=duration=14', '-map', 0, '-map', 1, '-map', 2, '-c:v', 'libx264', '-c:a', 'ac3',
               '-metadata:s:a:0', 'language=spa', '-metadata:s:a:1', 'language=eng', source)
        spanish = {'audio_mode': 'languages', 'audio_languages': ['spa']}
        settings, info, _, (before, _) = self.copy(source, **spanish)
        self.assert_cut_refused(info, settings, before, 'duración de salida')
        # An original that ends before what it declares is not complete.
        with self.assertRaisesRegex(ValueError, 'duración de salida'):
            media.verify_output({**info, 'duration': 60}, self.target, None, settings, lambda: before)
        with self.assertRaisesRegex(ValueError, 'duración de salida'):
            media.verify_output(info, self.target, None, settings)
        self.check_encode(source, 200, cards=('vaapi',), **spanish)

    def test_recompression_to_mp4_accepts_the_rate_that_matroska_does_not_declare(self):
        source, self.target = self.work / 'phone.mkv', self.work / 'output.mp4'
        ffmpeg('-f', 'lavfi', '-i', 'testsrc2=size=128x72:rate=25:duration=8', '-vf', "select='not(eq(mod(n,7),5))'",
               '-fps_mode', 'passthrough', '-c:v', 'libx264', source)
        results = self.check_encode(source, 172, cards=('vaapi',), container='mp4')
        info, result, before, after = results['vaapi', 'recompress']
        self.assertGreater(info['fps'] - result['fps'], 1)
        settings = {**DEFAULTS, 'codec': 'h264', 'operation': 'recompress', 'container': 'mp4'}
        self.assert_cut_refused(info, settings, before, 'vídeo de salida está incompleto', seconds=5.4)
        times = list(after['timestamps']['0'])
        lost = {**after, 'timestamps': {'0': times[:60] + times[62:]}, 'counts': {'0': 170}}
        with self.assertRaisesRegex(ValueError, 'todos los fotogramas'):
            media.verify_frames(info, result, before, lost)

    def test_a_result_that_does_not_declare_its_range_has_the_limited_one(self):
        ffmpeg('-i', self.film('film.mkv', seconds=1), '-c', 'copy', '-bsf:v', 'h264_metadata=video_full_range_flag=1', self.work / 'full.mkv')
        settings = {**DEFAULTS, 'operation': 'recompress'}
        info, full = media.probe(self.work / 'film.mkv'), media.probe(self.work / 'full.mkv')
        self.assertEqual(full['color_range'], 'pc')
        result = {**info, 'color_range': None}
        with patch.object(media, 'probe', return_value=result):
            media.verify_output({**info, 'color_range': 'tv'}, self.work / 'film.mkv', 'h264', settings)
            with self.assertRaisesRegex(ValueError, 'color_range'):
                media.verify_output({**full, 'color_range': 'pc'}, self.work / 'film.mkv', 'h264', settings)

    def test_quick_sync_gets_the_times_that_an_avi_does_not_declare(self):
        plain, reordered, film = (self.film(name, '-bf', frames, seconds=1) for name, frames in (('plain.avi', 0), ('b.avi', 2), ('film.mkv', 0)))
        for source, card, timed in ((plain, 'qsv', True), (plain, 'nvenc', False), (reordered, 'qsv', False), (film, 'qsv', False)):
            with self.subTest(source.name, card=card):
                args, _ = media.plan(source, self.target, media.probe(source), {**DEFAULTS, 'codec': 'h264'},
                                     {**GPU, 'backends': [{**ENGINE, 'id': card}]})
                self.assertEqual(args[:args.index('-i')][-2:] == ['-bsf:v:0', 'dts2pts'], timed)

    def test_a_trial_scene_without_pictures_is_replaced_by_the_start(self):
        source = self.film('film.mkv', seconds=12)
        info = media.probe(source)
        args = [media.FFMPEG, '-v', 'error', '-i', str(source), '-vf', 'null', '-c:v', 'libx264', '-preset', 'ultrafast', '-c:a', 'copy']
        empty, starts = [], []

        def runner(command, timeout):
            starts.append(command[command.index('-ss') + 1] if '-ss' in command else 0)
            if starts[-1] in empty:
                command = [*command[:-1], '-frames:v', '0', command[-1]]
            return media.run(command)
        self.assertEqual(len(media.probe_video_rates(args, info, (.25,), runner)), 1)
        empty.append(starts[0])
        self.assertEqual(len(media.probe_video_rates(args, info, (.25,), runner)), 1)
        self.assertEqual(starts[1:], [starts[0], 0])
        empty.append(0)
        with self.assertRaises(media.NoScene):
            media.probe_video_rates(args, info, (.25,), runner)
        with patch.object(media, 'probe_video_rates', side_effect=media.NoScene):
            self.assertEqual(media.probe_limited_rate(args, info, DEFAULTS, ENGINE, {'maxrate': 1}), [])
        with patch.object(media, 'probe_video_rates', side_effect=ValueError('FFmpeg')), self.assertRaises(ValueError):
            media.probe_limited_rate(args, info, DEFAULTS, ENGINE, {'maxrate': 1})

    def test_a_constant_rate_is_measured_before_refusing_a_change(self):
        source = self.film('film.mkv')
        info, before = media.probe(source), media.packet_stats(source)
        settings = {**DEFAULTS, 'operation': 'recompress'}
        ffmpeg('-i', source, '-c:v', 'libx264', '-vf', 'setpts=PTS*1.02', '-fps_mode', 'passthrough', '-c:a', 'copy', self.work / 'slow.mp4')
        with self.assertRaisesRegex(ValueError, 'frecuencia de fotogramas'):
            media.verify_output(info, self.work / 'slow.mp4', 'h264', {**settings, 'container': 'mp4'}, lambda: before)

    def test_avi_and_program_streams_are_copied_with_their_times(self):
        for name, encoder, options, pictures in (
                ('xvid.avi', 'mpeg4', ('-bf', 2), 200), ('plain.avi', 'libx264', ('-bf', 0), 200),
                ('gap.avi', 'libx264', ('-bf', 0, '-vf', "select='not(between(n,80,110))'", '-fps_mode', 'passthrough'), 169),
                ('disc.mpg', 'mpeg2video', ('-bf', 2, '-f', 'vob'), 200)):
            source = self.film(name, *options, encoder=encoder)
            with self.subTest(name):
                settings, info, result, (before, after) = self.copy(source)
                times = media.picture_times(before, info['video_index'])
                self.assertEqual(len(times), pictures)
                decoded, copied = (media.decoded_times(path, value, media.run) for path, value in ((source, info), (self.target, result)))
                shift = times[0] - copied[0]
                for expected, actual in zip(decoded, copied):
                    self.assertAlmostEqual(expected - shift, actual, delta=.002)
                self.assert_cut_refused(info, settings, before, 'duración de salida')
                lost = {**after, 'counts': {**after['counts'], '0': pictures - 1}}
                with self.assertRaisesRegex(ValueError, 'paquetes originales'):
                    media.verify_copy(info, result, settings, before, lost, video_payload_verified=True)
                late = {**after, 'timestamps': {**after['timestamps'], '0': [time + .04 * (n == 90) for n, time in enumerate(after['timestamps']['0'])]}}
                with self.assertRaisesRegex(ValueError, 'sincronización'):
                    media.verify_copy(info, result, settings, before, late, video_payload_verified=True)
                self.clip(source)
        self.target = self.work / 'output.mp4'
        self.check_encode(self.work / 'gap.avi', 169, cards=('vaapi',), container='mp4')

    def test_avi_without_the_order_of_its_pictures_is_only_converted(self):
        source = self.film('reordered.avi', '-bf', 2, '-g', 40)
        with self.assertRaisesRegex(ValueError, 'orden de los fotogramas'):
            output.validate_container(media.probe(source), {**DEFAULTS, 'operation': 'copy'})
        self.assertEqual(output.validate_container(media.probe(source), DEFAULTS), 'mkv')
        self.clip(source)
        # A stream that hides its B-frames is still refused by the times of the copy.
        info = media.probe(source)
        info['streams'][0]['has_b_frames'] = 0
        ffmpeg('-i', source, '-map', 0, '-c', 'copy', '-t', 6, '-bsf:v', media.clip_start(source, info)[1], self.target)
        before, after = media.packet_stats(source, hashes=True, info=info), media.packet_stats(self.target, hashes=True)
        with self.assertRaisesRegex(ValueError, 'paquetes originales|sincronización'):
            media.verify_copy(info, media.probe(self.target), {**DEFAULTS, 'operation': 'copy'}, before, after, video_payload_verified=True)
        packed = self.film('packed.avi', '-bf', 1, encoder='mpeg4', seconds=1)
        packed.write_bytes(packed.read_bytes().replace(b'movi', b'moviDivX503b1393p', 1))
        for refused in (lambda info: media.plan_copy(packed, self.target, info, {**DEFAULTS, 'operation': 'copy'}),
                        lambda info: media.clip_start(packed, info)):
            with self.assertRaisesRegex(ValueError, 'orden de los fotogramas'):
                refused({**info, 'codec': 'mpeg4', 'streams': []})
        with self.assertRaisesRegex(ValueError, 'Desactiva el modo perceptual'):
            media.scene_args(packed, {**info, 'codec': 'mpeg4'}, 0, 1, self.target)

    def test_a_clip_holds_the_requested_scene_whatever_the_distance_between_keyframes(self):
        for name, encoder, options in (('xvid.avi', 'mpeg4', ('-bf', 2)), ('x264.avi', 'libx264', ('-bf', 2)),
                                       ('long.ts', 'libx264', ('-keyint_min', 250)),
                                       ('open.ts', 'libx265', ('-x265-params', 'keyint=50:log-level=error')),
                                       ('long.mpg', 'mpeg2video', ('-bf', 2, '-sc_threshold', 1000000000, '-f', 'vob'))):
            source = self.film(name, '-g', 250, *options, encoder=encoder, seconds=17)
            for offset in (0, .1, 3, 14):
                with self.subTest(name, offset=offset):
                    self.clip(source, offset, scene=True)
        args, _ = media.plan(self.work / 'xvid.avi', self.target, media.probe(self.work / 'xvid.avi'),
                             {**DEFAULTS, 'codec': 'h264', 'sample_start': .1, 'sample_seconds': 2}, GPU)
        media.run(software(args))
        self.assertGreater(len(self.pictures(self.target)), 40)

    def drop(self, frames):
        """The last output without some of its pictures."""
        damaged = self.work / f'damaged{self.target.suffix}'
        ffmpeg('-i', self.target, '-map', 0, '-c', 'copy', '-bsf:v', f'noise=drop=gte(n\\,{frames.start})*lt(n\\,{frames.stop})', damaged)
        return media.probe(damaged), media.packet_stats(damaged)

    def test_quick_sync_gives_each_picture_a_tick_of_its_own(self):
        # The delay of AAC places the video between two ticks of 24 pictures per second.
        for rate, pictures in (('24', 144), ('24000/1001', 144), ('120', 720)):
            source = self.work / 'film.mkv'
            ffmpeg('-f', 'lavfi', '-i', f'testsrc2=size=128x72:rate={rate}:duration=6', '-f', 'lavfi', '-i',
                   'sine=duration=6:sample_rate=48000', '-c:v', 'libx264', '-c:a', 'aac', source)
            for self.target in (self.work / 'output.mkv', self.work / 'output.mp4'):
                with self.subTest(rate=rate, target=self.target.suffix):
                    for *_, after in self.check_encode(source, pictures, cards=('qsv',), container=self.target.suffix[1:]).values():
                        times = media.picture_times(after, 0)
                        for number, time in enumerate(times):
                            self.assertAlmostEqual(time - times[0], number / media.frame_rate(rate), delta=.002)

    def test_a_program_stream_with_every_time_is_copied(self):
        source = self.work / 'big.mpg'
        ffmpeg('-f', 'lavfi', '-i', 'nullsrc=size=640x360:rate=25,geq=random(1)*255:128:128', '-f', 'lavfi', '-i', 'sine', '-t', 2,
               '-c:v', 'libx264', '-preset', 'ultrafast', '-bf', 2, '-qp', 20, '-c:a', 'mp2', '-f', 'vob', source)
        _, _, result, _ = self.copy(source)
        self.assertEqual(result['codec'], 'h264')

    def test_a_long_hole_is_refused_even_with_few_pictures(self):
        source = self.film('film.mkv', seconds=60)
        _, info, result = self.convert(source)
        before, after = media.packet_stats(source), media.packet_stats(self.target)
        media.verify_length(info, result, before, after)
        damaged = self.drop(range(700, 725))
        with self.assertRaisesRegex(ValueError, 'seguidos'):
            media.verify_length(info, damaged[0], before, damaged[1], lambda: media.picture_times(before, 0))
        # The original cannot be decoded there either.
        media.verify_length(info, damaged[0], before, damaged[1], lambda: media.picture_times(damaged[1], 0))

    def test_a_program_stream_that_does_not_state_every_time_follows_its_rate(self):
        for encoder, options in (('libx264', ('-bf', 2)), ('libx265', ('-x265-params', 'log-level=error'))):
            source = self.film('small.mpg', *options, '-f', 'vob', encoder=encoder)
            with self.subTest(encoder):
                results = self.check_encode(source, 200, decoded=True, cards=('vaapi',))
                info, _, before, after = results['vaapi', 'convert']
                self.assertTrue(info['frame_clock'])
                self.assertLess(len(before['timestamps']['0']), 120)
                times = media.picture_times(after, 0)
                for number, time in enumerate(times):
                    self.assertAlmostEqual(time - times[0], number / 25, delta=.002)
        source = self.film('gap.mpg', '-vf', "select='not(between(n,80,86))'", '-fps_mode', 'passthrough', '-f', 'vob')
        info = media.probe(source)
        with self.assertRaisesRegex(ValueError, 'cadencia no es constante'):
            media.frame_clock(info, media.packet_stats(source, info=info))

    def test_lost_pictures_are_refused_in_every_kind_of_original(self):
        field = ('-flags', '+ilme+ildct', '-x264-params', 'tff=1')
        for name, encoder, options, decoded in (
                ('fields.ts', 'libx264', field, False), ('fields.mkv', 'libx264', field, False), ('b.avi', 'libx264', ('-bf', 2), True),
                ('disc.mpg', 'mpeg2video', ('-bf', 2, '-f', 'vob'), False), ('xvid.avi', 'mpeg4', ('-bf', 2), False),
                ('web.webm', 'libvpx', ('-deadline', 'realtime', '-c:a', 'libopus'), False)):
            source = self.film(name, *options, encoder=encoder)
            with self.subTest(name):
                settings = {**DEFAULTS, 'codec': 'h264', 'operation': 'recompress' if encoder == 'libx264' else 'convert'}
                self.target.unlink(missing_ok=True)
                info, before = media.probe(source), media.packet_stats(source, info=media.probe(source))
                args, _ = media.plan(source, self.target, info, settings, GPU)
                media.run(software(args))
                decode = Mock(side_effect=lambda: media.decoded_times(source, info, media.run))
                result, after = media.probe(self.target), media.packet_stats(self.target)
                if encoder == 'libx264':
                    media.verify_frames(info, result, before, after, decode)
                media.verify_length(info, result, before, after, decode)
                self.assertEqual(decode.called, decoded)
                damaged = self.drop(range(60, 100))
                with self.assertRaisesRegex(ValueError, 'vídeo de salida está incompleto'):
                    media.verify_length(info, damaged[0], before, damaged[1], decode)
                if encoder == 'libx264':
                    damaged = self.drop(range(60, 63))
                    with self.assertRaisesRegex(ValueError, 'todos los fotogramas'):
                        media.verify_frames(info, damaged[0], before, damaged[1], decode)

    def test_a_short_result_is_compared_in_proportion(self):
        for seconds in (1, 2):
            source = self.film('short.mkv', seconds=seconds)
            _, info, result = self.convert(source)
            before = media.packet_stats(source)
            media.verify_length(info, result, before, media.packet_stats(self.target))
            damaged = self.drop(range(25 * seconds // 2, 25 * seconds))
            with self.assertRaisesRegex(ValueError, 'termina en'):
                media.verify_length(info, damaged[0], before, damaged[1])
            # The end of the original cannot be decoded either.
            media.verify_length(info, damaged[0], before, damaged[1], lambda: media.picture_times(damaged[1], 0))
            self.target.unlink()

    def test_incomplete_or_moved_audio_is_refused_in_every_encode(self):
        late = self.work / 'late.mp4'
        ffmpeg('-f', 'lavfi', '-i', 'testsrc2=size=128x72:rate=25:duration=8', '-itsoffset', 1.3, '-f', 'lavfi', '-i',
               'sine=duration=9', '-map', 0, '-map', 1, '-c:v', 'libx264', '-c:a', 'aac', late)
        for source in (late, self.film('film.mkv', '-c:a', 'flac'), self.film('cast.ts', '-c:a', 'aac'), self.film('b.avi', '-bf', 2),
                       self.lossless_audio(self.work / 'disc.m2ts', 'pcm_bluray', 's16', '-f', 'mpegts', '-mpegts_m2ts_mode', '1')):
            for container in ('mkv', 'mp4') if source == late else ('mkv',):
                self.target = self.work / f'{source.stem}.output.{container}'
                settings, info, result = self.convert(source, container=container)
                before = media.packet_stats(source, info=info)
                decode = Mock(side_effect=lambda: media.decoded_times(source, info, media.run))
                media.verify_tracks(info, result, settings, before, media.packet_stats(self.target), decode)
                decode.assert_not_called()
                for options, message in ((('-itsoffset', .5, '-i', self.target), 'sincronización'), (('-itsoffset', -.5, '-i', self.target), 'sincronización'),
                                         (('-t', 1.6, '-i', self.target), 'pista .*1')):
                    with self.subTest(source.name, container=container, options=options[:2]):
                        damaged = self.work / f'damaged.{container}'
                        ffmpeg('-i', self.target, *options, '-map', '0:v', '-map', '1:a', '-c', 'copy', damaged)
                        with self.assertRaisesRegex(ValueError, message):
                            media.verify_tracks(info, media.probe(damaged), settings, before, media.packet_stats(damaged), decode)

    def test_moved_or_lost_subtitles_are_refused_in_every_encode(self):
        subtitles, source = self.work / 'text.srt', self.work / 'text.mkv'
        subtitles.write_text(SUBTITLES, encoding='utf-8')
        ffmpeg('-i', self.film('film.mkv'), '-i', subtitles, '-c', 'copy', '-c:s', 'srt', source)
        settings, info, result = self.convert(source)
        before, after = media.packet_stats(source), media.packet_stats(self.target)
        media.verify_tracks(info, result, settings, before, after)
        moved = {**after, 'starts': {**after['starts'], '2': after['starts']['2'] + .5}}
        lost = {**after, 'sizes': {**after['sizes'], '2': after['sizes']['2'] - 1}}
        for wrong, message in ((moved, 'sincronización'), (lost, 'paquetes originales')):
            with self.assertRaisesRegex(ValueError, message):
                media.verify_tracks(info, result, settings, before, wrong)

    def test_a_file_that_starts_late_has_the_duration_of_its_content(self):
        whole = self.film('whole.mkv')
        for name, options in (('late.mkv', ()), ('live.mkv', ('-live', 1)), ('late.ts', ())):
            source = self.work / name
            ffmpeg('-i', whole, '-c', 'copy', '-output_ts_offset', 10, *options, source)
            with self.subTest(name):
                self.assertAlmostEqual(media.probe(source)['duration'], 8, delta=.1)
                self.check_encode(source, 200, cards=('vaapi',))
                self.copy(source)

    def test_every_video_of_a_broadcast_is_copied_and_checked(self):
        source = self.work / 'two.ts'
        ffmpeg('-f', 'lavfi', '-i', 'testsrc2=size=128x72:rate=25:duration=3', '-f', 'lavfi', '-i', 'testsrc=size=160x96:rate=25:duration=3',
               '-f', 'lavfi', '-i', 'sine=duration=3', '-map', 0, '-map', 1, '-map', 2, '-c:v', 'libx264', '-c:a', 'mp2', source)
        settings, info, result, (before, after) = self.copy(source)
        self.assertEqual([s['codec_type'] for s in result['streams']], ['video', 'video', 'audio'])
        other = self.work / 'other.mkv'
        ffmpeg('-i', self.target, '-map', 0, '-c', 'copy', '-c:v:1', 'libx264', other)
        with self.assertRaisesRegex(ValueError, 'contenido del vídeo'):
            media.verify_avc_payload(source, other, media.run, info['codec'], info)
        lost = {**after, 'counts': {**after['counts'], '1': 74}}
        with self.assertRaisesRegex(ValueError, 'pista 1 no conserva'):
            media.verify_copy(info, result, settings, before, lost, video_payload_verified=True)

    def test_large_attachments_do_not_hide_the_end_of_an_unfinished_file(self):
        font, source = self.work / 'font.ttf', self.work / 'live.mkv'
        font.write_bytes(bytes(3_000_000))
        ffmpeg('-i', self.film('film.mkv'), '-attach', font, '-metadata:s:t', 'mimetype=font/ttf', '-c', 'copy', '-live', 1, source)
        for lengths in ((1_500_000, 10_000_000), (1_000_000, 1_500_000)):
            with self.subTest(lengths), patch.object(media, 'TAIL_BYTES', lengths):
                self.assertAlmostEqual(media.probe(source)['duration'], 8, delta=.1)

    def announced(self, *packets):
        """A broadcast with two audio tracks that keeps only the given packets of the second one."""
        source = self.work / 'broadcast.ts'
        ffmpeg('-f', 'lavfi', '-i', 'testsrc2=size=128x72:rate=25:duration=8', '-f', 'lavfi', '-i', 'sine=duration=8', '-map', 0,
               '-map', 1, '-map', 1, '-c:v', 'libx264', '-c:a', 'mp2', source)
        data, seen = source.read_bytes(), 0
        kept = []
        for position in range(0, len(data), 188):
            packet = data[position:position + 188]
            if (packet[1] & 0x1f) << 8 | packet[2] == 0x102:
                seen += 1
                if seen not in packets:
                    continue
            kept.append(packet)
        source.write_bytes(b''.join(kept))
        return source

    def test_an_announced_track_without_packets_is_skipped(self):
        source = self.announced()
        settings, info, result, (before, after) = self.copy(source)
        self.assertEqual([s['codec_type'] for s in info['streams']], ['video', 'audio', 'audio'])
        self.assertEqual([s['codec_type'] for s in result['streams']], ['video', 'audio'])
        self.assertIn('no incluidas: 2.', media.verify_empty_tracks(info, before))
        self.assert_cut_refused(info, settings, before, 'duración de salida')
        self.check_encode(source, 200, cards=('vaapi',))
        # The track that is missing from the result had content.
        with self.assertRaisesRegex(ValueError, 'pista 2 no conserva'):
            media.verify_empty_tracks(info, {**before, 'counts': {**before['counts'], '2': 3}})
        lost = {**result, 'streams': result['streams'][:1]}
        with self.assertRaisesRegex(ValueError, 'cantidad de pistas'):
            media.verify_copy(info, lost, settings, before, after, video_payload_verified=True)

    def test_damaged_file_has_its_own_explanation(self):
        source = self.work / 'broken.mkv'
        source.write_bytes(b'\x1a\x45\xdf\xa3' + b'broken' * 200)
        with self.assertRaises(ValueError) as failure:
            media.probe(source)
        first, _, detail = str(failure.exception).partition('\n')
        self.assertEqual(first, 'El archivo está dañado o no es un vídeo válido.')
        self.assertIn('Invalid data found', detail)
        with self.assertRaisesRegex(ValueError, '^No se encuentra el archivo'):
            media.probe(self.work / 'missing.mkv')

    def test_decode_samples_are_generated_for_the_common_formats(self):
        samples = media.generate_decode_samples(self.work)
        self.assertIn(('h264', 8), [(codec, bits) for codec, bits, _ in samples])
        for codec, bits, path in samples:
            info = media.probe(path)
            self.assertEqual((info['codec'], info['bit_depth']), (codec, bits))


class TrackFormatTests(unittest.TestCase):
    def test_subtitles_that_matroska_cannot_hold_are_explained(self):
        info = {'streams': [{'index': 3, 'codec_type': 'subtitle', 'codec_name': 'dvb_teletext', 'tags': {'language': 'spa'}}]}
        with self.assertRaisesRegex(ValueError, r'MKV no admite.*pista 3 \(teletexto\)'):
            output.validate_container(info, DEFAULTS)
        self.assertEqual(output.validate_container(info, {**DEFAULTS, 'subtitle_mode': 'languages',
                                                          'subtitle_languages': ['eng']}), 'mkv')

    def test_hdr_rebuild_accepts_only_the_expected_track_changes(self):
        info = {'video_index': 0, 'streams': [
            {'index': 0, 'codec_type': 'video', 'codec_name': 'hevc'},
            {'index': 1, 'codec_type': 'audio', 'codec_name': 'eac3'},
            {'index': 2, 'codec_type': 'subtitle', 'codec_name': 'mov_text'}]}
        result = {'video_index': 0, 'streams': [*info['streams'][:2], {**info['streams'][2], 'codec_name': 'subrip'}]}
        before = {'sizes': {'2': 40}, 'counts': {'2': 4}, 'empty': {'2': 2}, 'hashes': {'1': 'a', '2': 'b'}, 'timestamps': {'0': [0], '1': [0]}}
        after = {'sizes': {'2': 30}, 'counts': {'2': 2}, 'hashes': {'1': 'a', '2': 'c'}, 'timestamps': {'0': [0], '1': [0]}}
        media.verify_retained_tracks(info, result, DEFAULTS, before, after)
        with self.assertRaisesRegex(ValueError, 'pista audio'):
            media.verify_retained_tracks(info, result, DEFAULTS, before, {**after, 'hashes': {'1': 'x'}})
        with self.assertRaisesRegex(ValueError, 'sincronización'):
            media.verify_retained_tracks(info, result, DEFAULTS, before, {**after, 'timestamps': {'0': [0], '1': [1]}})

    def test_packet_times_stay_exact_in_a_few_bytes(self):
        times = media.Timestamps()
        expected = [round(95000 + index / 1200, 6) for index in range(50000)]
        for value in expected:
            times.append(value)
        self.assertEqual(list(times), expected)
        self.assertEqual(times.steps.itemsize, 2)
        for value in (97000.5, 1.25, 100000):
            times.append(value)
        self.assertEqual(list(times)[-3:], [97000.5, 1.25, 100000])
        self.assertEqual(len(times), 50003)

    def test_video_times_are_available_without_hashing(self):
        class Process:
            stdout = iter(['codec_type=video|stream_index=0|pts_time=0.040000|size=10',
                           'codec_type=audio|stream_index=1|pts_time=0.000000|size=10'])
            returncode = 0
            def wait(self): return 0
            def poll(self): return 0
        with patch.object(media.subprocess, 'Popen', return_value=Process()):
            stats = media.packet_stats('film.mkv')
        self.assertEqual({key: list(value) for key, value in stats['timestamps'].items()}, {'0': [.04]})


if __name__ == '__main__':
    unittest.main()
