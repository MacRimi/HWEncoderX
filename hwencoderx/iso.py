"""Read unencrypted Blu-ray/UHD images without mounting them or running disc menus."""
import ctypes as c
import json
import os
import re
import subprocess
import sys
import shutil
import tempfile
from collections import Counter
from contextlib import contextmanager
from pathlib import Path

from . import media, tracks

# libbluray 1.x public ABI (libbluray/bluray.h). Keep native parsing outside
# the API process. The library owns the structures until bd_free_title_info.
U8, U16, U32, U64 = c.c_uint8, c.c_uint16, c.c_uint32, c.c_uint64
PTR = c.c_void_p
STREAMS = ('video', 'audio', 'pg', 'ig', 'sec_audio', 'sec_video')


class DiscInfo(c.Structure):
    _fields_ = [
        ('detected', U8), ('name', c.c_char_p), ('volume', c.c_char_p), ('disc_id', U8 * 20),
        ('menus', U8 * 3), ('num_titles', U32), ('titles', PTR), ('first_play', PTR),
        ('top_menu', PTR), ('title_counts', U32 * 3), ('bdj', U8 * 4),
        ('org_id', c.c_char * 9), ('bdj_id', c.c_char * 33), ('application', U8 * 36),
        ('aacs', U8), ('aacs_library', U8), ('aacs_handled', U8),
        ('aacs_error', c.c_int), ('aacs_version', c.c_int), ('bdplus', U8),
        ('bdplus_library', U8), ('bdplus_handled', U8), ('generation', U8),
        ('date', U32), ('dynamic_range', U8)]


class Stream(c.Structure):
    _fields_ = [('coding', U8), ('format', U8), ('rate', U8), ('charset', U8),
                ('language', c.c_char * 4), ('pid', U16), ('aspect', U8), ('subpath', U8)]


class Clip(c.Structure):
    _fields_ = [('packets', U32), ('still', U8), ('still_time', U16)] + [
        (name + '_count', U8) for name in STREAMS] + [
        (name, c.POINTER(Stream)) for name in STREAMS] + [
        ('start', U64), ('begin', U64), ('end', U64), ('clip_id', c.c_char * 6)]


class Chapter(c.Structure):
    _fields_ = [('index', U32), ('start', U64), ('duration', U64), ('offset', U64), ('clip', U32)]


class Title(c.Structure):
    _fields_ = [('index', U32), ('playlist', U32), ('duration', U64), ('clip_count', U32),
                ('angles', U8), ('chapter_count', U32), ('mark_count', U32),
                ('clips', c.POINTER(Clip)), ('chapters', c.POINTER(Chapter)),
                ('marks', PTR), ('mvc', U8)]


CODECS = {2: 'mpeg2video', 0x1b: 'h264', 0x24: 'hevc', 0xea: 'vc1', 0x80: 'pcm_bluray',
          0x81: 'ac3', 0x82: 'dts', 0x83: 'truehd', 0x84: 'eac3', 0x85: 'dts',
          0x86: 'dts', 0x90: 'hdmv_pgs_subtitle', 0x92: 'text'}
DIMENSIONS = {1: (720, 480), 2: (720, 576), 3: (720, 480), 4: (1920, 1080),
              5: (1280, 720), 6: (1920, 1080), 7: (720, 576), 8: (3840, 2160)}


@contextmanager
def open_disc(path):
    try:
        lib = c.CDLL('libbluray.so.2')
    except OSError as exc:
        raise ValueError('El servidor necesita libbluray para leer imágenes Blu-ray.') from exc
    for name, result, args in (
        ('bd_open', PTR, [c.c_char_p, c.c_char_p]), ('bd_close', None, [PTR]),
        ('bd_get_disc_info', c.POINTER(DiscInfo), [PTR]),
        ('bd_get_titles', U32, [PTR, U8, U32]),
        ('bd_get_title_info', c.POINTER(Title), [PTR, U32, U32]),
        ('bd_free_title_info', None, [c.POINTER(Title)]),
        ('bd_select_playlist', c.c_int, [PTR, U32]),
        ('bd_read', c.c_int, [PTR, PTR, c.c_int])):
        function = getattr(lib, name)
        function.restype, function.argtypes = result, args
    handle = lib.bd_open(os.fsencode(path), None)
    if not handle:
        raise ValueError('La ISO no contiene una estructura Blu-ray legible.')
    try:
        info = lib.bd_get_disc_info(handle)
        if not info or not info.contents.detected:
            raise ValueError('Solo se admiten imágenes Blu-ray y UHD Blu-ray.')
        if info.contents.aacs or info.contents.bdplus:
            raise ValueError('La imagen está cifrada. Selecciona una ISO sin cifrar.')
        yield lib, handle
    finally:
        lib.bd_close(handle)


def describe(title):
    if not title.clip_count or not title.duration:
        return None
    clip = title.clips[0]
    if not clip.video_count:
        return None
    video = clip.video[0]
    width, height = DIMENSIONS.get(video.format, (0, 0))

    def tracks(kind):
        streams = getattr(clip, kind)
        return [{'pid': item.pid, 'codec': CODECS.get(item.coding, 'other'),
                 'language': item.language.decode('ascii', 'replace') or 'und'}
                for item in streams[:getattr(clip, kind + '_count')]]

    return {'playlist': title.playlist, 'duration': round(title.duration / 90000, 3),
            'width': width, 'height': height, 'codec': CODECS.get(video.coding, 'other'), 'video_pid': video.pid,
            'chapters': [title.chapters[idx].start for idx in range(title.chapter_count)],
            'audio': tracks('audio'), 'subtitle': tracks('pg'),
            'clips': [title.clips[idx].clip_id.decode('ascii', 'replace') for idx in range(title.clip_count)],
            'size': sum(title.clips[idx].packets for idx in range(title.clip_count)) * 192}


def titles(lib, handle):
    count = lib.bd_get_titles(handle, 1, 0)  # Suppress duplicate playlists, retain short episodes.
    if count > 4096:
        raise ValueError('La imagen tiene demasiadas listas de reproducción para analizarla.')
    result = []
    info = lib.bd_get_disc_info(handle).contents
    label = (info.name or info.volume or b'').decode('utf-8', 'replace')[:250]
    for index in range(count):
        ref = lib.bd_get_title_info(handle, index, 0)
        if not ref:
            continue
        try:
            title = describe(ref.contents)
            if title:
                title['label'] = label
                result.append(title)
        finally:
            lib.bd_free_title_info(ref)
    if not result:
        raise ValueError('No se encontraron títulos de vídeo en la ISO.')
    return suggest(result)


def looping_playlist(item):
    clips = item['clips']
    if len(clips) < 3 or len(item['chapters']) > 2:
        return False
    return max(Counter(clips).values()) * 10 >= len(clips) * 9


def suggest(items):
    # A season disc usually has several independent playlists with similar
    # durations. Do not equate playlist numbers to episode numbers.
    # A looping menu can repeat a single clip for longer than the feature.
    # Keep it available for manual selection, but prefer independent titles.
    candidates = [item for item in items if not looping_playlist(item)]
    if not candidates:
        candidates = items
    longest = max(candidates, key=lambda item: (item['duration'], len(item['chapters']), -item['playlist']))
    selected = [longest]
    used = set(longest['clips'])
    for item in sorted(candidates, key=lambda x: -x['duration']):
        if (item['duration'] >= max(900, longest['duration'] * .65)
                and item['height'] == longest['height'] and item['audio']
                and not used.intersection(item['clips'])):
            selected.append(item)
            used.update(item['clips'])
    for item in items:
        item['suggested'] = item in selected
    return sorted(items, key=lambda item: (not item['suggested'], item['playlist']))


def inspect(path):
    # A malformed image cannot take down the API or occupy an encoder slot.
    try:
        result = subprocess.run([sys.executable, '-m', 'hwencoderx.iso', 'inspect', str(path)],
                                capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired as exc:
        raise ValueError('El análisis de la ISO ha superado el tiempo de espera.') from exc
    if result.returncode:
        raise ValueError(result.stderr.strip().splitlines()[-1] if result.stderr else 'No se pudo leer la ISO.')
    return json.loads(result.stdout)


def stream_title(lib, handle, output, limit=None):
    buffer = c.create_string_buffer(192 * 4096)
    while limit is None or output.tell() < limit:
        count = lib.bd_read(handle, buffer, len(buffer))
        if count < 0:
            raise ValueError('Error leyendo los bloques del título.')
        if not count:
            return
        output.write(buffer.raw[:count])


def remux_with_mkvmerge(lib, handle, title, target):
    # A missing presentation timestamp prevents FFmpeg stream copy. MKVToolNix
    # can recover the display order from the original elementary stream.
    if shutil.disk_usage(target.parent).free < title['size'] * 2 + 100 * 1024**2:
        raise ValueError('Falta espacio para recuperar las marcas de tiempo de la ISO.')
    if not lib.bd_select_playlist(handle, title['playlist']):
        raise ValueError('No se pudo volver a abrir el título.')
    target.unlink(missing_ok=True)
    stream = target.with_suffix('.m2ts')
    with stream.open('xb') as output:
        stream_title(lib, handle, output)
    data = json.loads(media.run(['mkvmerge', '-J', str(stream)], timeout=120))
    by_pid = {t['properties'].get('number'): t['id'] for t in data['tracks']}
    if title['video_pid'] not in by_pid:
        raise ValueError('No se reconoce la pista principal de vídeo.')
    args = ['mkvmerge', '-o', str(target), '--video-tracks', str(by_pid[title['video_pid']])]
    for kind in ('audio', 'subtitle'):
        ids = []
        for track in title[kind]:
            if track['pid'] not in by_pid:
                raise ValueError('No se han encontrado todas las pistas del título.')
            number = str(by_pid[track['pid']])
            ids.append(number)
            args.extend(['--language', number + ':' + track['language']])
        args.extend([f'--{kind}-tracks', ','.join(ids)] if ids else ['--no-audio' if kind == 'audio' else '--no-subtitles'])
    if title['chapters']:
        chapters = target.with_suffix('.txt')
        with chapters.open('w') as text:
            for number, ticks in enumerate(title['chapters'], 1):
                seconds, ms = divmod(round(ticks / 90), 1000)
                h, rest = divmod(seconds, 3600)
                m, sec = divmod(rest, 60)
                text.write(f'CHAPTER{number:02d}={h:02d}:{m:02d}:{sec:02d}.{ms:03d}\n')
                text.write(f'CHAPTER{number:02d}NAME=Capítulo {number}\n')
        args.extend(['--chapters', str(chapters)])
    media.run([*args, str(stream)], timeout=7200)
    stream.unlink()


def only_mpeg2_startup_warning(errors):
    # A Blu-ray may start before the first MPEG-2 sequence header. FFmpeg
    # reports unknown dimensions during probing, even after a successful remux.
    errors.seek(0)
    message = errors.read(4096).strip()
    return bool(re.fullmatch(
        rb'\[mpeg2video @ 0x[0-9a-fA-F]+\] Invalid frame dimensions 0x0\.'
        rb'(?:\s+Last message repeated \d+ times)?', message)) and not errors.read(1)


def lpcm_codecs(lib, handle, title, work):
    """Matroska needs disc PCM with its samples reordered. Keep the bit depth found in the title."""
    if not any(track['codec'] in tracks.LPCM for track in title['audio']):
        return {}
    start = Path(work) / 'start.m2ts'
    with start.open('wb') as output:
        stream_title(lib, handle, output, limit=32 * 1024**2)
    if not lib.bd_select_playlist(handle, title['playlist']):
        raise ValueError('No se pudo volver a abrir el título.')
    streams = json.loads(media.run([media.FFPROBE, '-v', 'error', '-f', 'mpegts', '-probesize', '32M', '-analyzeduration', '20000000',
                                    '-select_streams', 'a', '-show_entries', 'stream=id,codec_name,sample_fmt', '-of', 'json', str(start)]))['streams']
    start.unlink()
    return {int(stream['id'], 16): tracks.output_codec(stream) for stream in streams if tracks.converted(stream)}


def extract(lib, handle, title, target):
    if not lib.bd_select_playlist(handle, title['playlist']):
        raise ValueError('No se pudo abrir el título seleccionado.')
    # Stream the actual playlist, including clip boundaries. FFmpeg's bluray
    # protocol applies a minimum duration and can reject short discs entirely.
    with tempfile.TemporaryDirectory() as work, tempfile.TemporaryFile() as errors:
        lpcm = lpcm_codecs(lib, handle, title, work)
        metadata = Path(work) / 'chapters.ffmeta'
        chapters = title['chapters']
        end = round(title['duration'] * 90000)
        with metadata.open('w') as stream:
            stream.write(';FFMETADATA1\n')
            for start, stop in zip(chapters, chapters[1:] + [end]):
                if start < stop:
                    stream.write(f'[CHAPTER]\nTIMEBASE=1/90000\nSTART={start}\nEND={stop}\n')
        args = [media.FFMPEG, '-nostdin', '-v', 'error', '-n', '-f', 'mpegts',
                '-probesize', '100M', '-analyzeduration', '20000000', '-i', 'pipe:0',
                '-f', 'ffmetadata', '-i', str(metadata), '-map', f"0:i:{title['video_pid']}",
                '-map_chapters', '1', '-c', 'copy']
        for kind, stream_type in (('audio', 'a'), ('subtitle', 's')):
            for index, track in enumerate(title[kind]):
                args.extend(['-map', f"0:i:{track['pid']}",
                             f'-metadata:s:{stream_type}:{index}', 'language=' + track['language']])
                if track['codec'] in tracks.LPCM:
                    args.extend([f'-c:{stream_type}:{index}', lpcm.get(track['pid'], 'pcm_s24le')])
        args.extend(['-f', 'matroska', str(target)])
        with subprocess.Popen(args, stdin=subprocess.PIPE, stderr=errors) as mux:
            try:
                stream_title(lib, handle, mux.stdin)
                mux.stdin.close()
                if mux.wait():
                    raise ValueError('No se pudo crear el MKV.')
                if errors.tell() and not (title['codec'] == 'mpeg2video' and only_mpeg2_startup_warning(errors)):
                    raise ValueError('No se pudo crear el MKV.')
            except (BrokenPipeError, ValueError) as exc:
                mux.kill()
                mux.wait()
                errors.seek(0)
                message = errors.read().decode(errors='replace')[-1000:]
                if 'unknown timestamp' not in message:
                    raise ValueError(message or str(exc)) from exc
                remux_with_mkvmerge(lib, handle, title, target)

    info = media.probe(target)
    if abs(info['duration'] - title['duration']) > max(1, title['duration'] * .001):
        raise ValueError('El título extraído tiene una duración distinta de la lista de reproducción.')
    for kind in ('audio', 'subtitle'):
        actual = [s for s in info['streams'] if s['codec_type'] == kind]
        if len(actual) != len(title[kind]):
            raise ValueError(f'El MKV no conserva todas las pistas de {kind}.')
    if info['codec'] != title['codec'] and title['codec'] != 'other':
        raise ValueError('El códec de vídeo no coincide con el título original.')
    if title['width'] and (info['width'], info['height']) != (title['width'], title['height']):
        raise ValueError('La resolución extraída difiere de la indicada en la ISO.')


def main():
    operation, path = sys.argv[1:3]
    with open_disc(path) as (lib, handle):
        items = titles(lib, handle)
        if operation == 'inspect':
            print(json.dumps(items))
        elif operation == 'extract':
            title = next((item for item in items if item['playlist'] == int(sys.argv[3])), None)
            if title is None:
                raise ValueError('El título seleccionado no existe en la ISO.')
            extract(lib, handle, title, Path(sys.argv[4]))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
        sys.exit(str(exc))
