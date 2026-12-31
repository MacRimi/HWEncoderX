"""Preserve original HEVC HDR metadata without decoding or filtering pixels.

Encoding remains in the assigned hardware encoder. dovi_tool and hdr10plus_tool
reinsert the metadata in display-frame order; MKVToolNix restores timestamps.
"""
import hashlib
import math
import json
import re
import shutil
import struct
import statistics
import subprocess
from fractions import Fraction
from pathlib import Path

START_CODE = re.compile(b'\x00\x00(?:\x00)?\x01')
STATIC_TYPES = {137, 144}


def available():
    return all(shutil.which(name) for name in ('dovi_tool', 'hdr10plus_tool', 'mkvmerge', 'mkvextract', 'mkvpropedit'))


def tool_run(args, timeout=7200):
    result = subprocess.run([str(a) for a in args], capture_output=True, text=True, timeout=timeout)
    if result.returncode:
        raise ValueError((result.stderr or result.stdout)[-2000:] or 'Falló la operación de metadatos HDR.')
    return result.stdout


def frame_times(path, stream_index, runner=tool_run, *, decoded=False):
    from .media import FFPROBE
    entries = ['-show_frames', '-show_entries', 'frame=best_effort_timestamp_time'] if decoded else [
        '-show_packets', '-show_entries', 'packet=pts_time']
    output = runner([FFPROBE, '-v', 'error', '-select_streams', str(stream_index), *entries,
                     '-of', 'csv=p=0', str(path)])
    values = []
    for line in output.splitlines():
        if line.strip():
            try:
                value = float(line.split(',')[0])
                if not math.isfinite(value):
                    raise ValueError('Marca de tiempo no finita')
                values.append(value)
            except ValueError:
                raise ValueError('Hay fotogramas HEVC sin marca de tiempo verificable.') from None
    return sorted(values)


def interlaced_avc(info):
    index = info['video_index']
    video = next((s for s in info.get('streams', []) if s.get('index') == index), {})
    return info.get('codec') == 'h264' and video.get('field_order') in ('tt', 'bb', 'tb', 'bt')


def preview_frame_times(path, info, runner=tool_run):
    """Interlaced AVC can carry separate top and bottom fields in two packets."""
    return frame_times(path, info['video_index'], runner, decoded=interlaced_avc(info))


def validate_source_timeline(points):
    if not points or any(b <= a for a, b in zip(points, points[1:])):
        raise ValueError('El original contiene marcas temporales duplicadas o sin orden inequívoco.')


def variable_cadence(points, fps):
    if not points or not fps or not math.isfinite(fps) or fps <= 0:
        return False
    step = 1 / fps
    tolerance = max(.002, step * .05)
    return any(abs(b - a - step) > tolerance for a, b in zip(points, points[1:]))


def timeline_matches(before, after, before_anchor, after_anchor, tolerance):
    """Compare packet timestamps at ffprobe's microsecond precision."""
    if len(before) != len(after):
        return False
    limit = round(tolerance * 1_000_000)
    source_origin = round(before_anchor * 1_000_000)
    target_origin = round(after_anchor * 1_000_000)
    return all(abs((round(a * 1_000_000) - source_origin) -
                   (round(b * 1_000_000) - target_origin)) <= limit
               for a, b in zip(before, after))


def verify_timeline(before, after, tolerance=.002):
    if not before or len(before) != len(after):
        raise ValueError('La recompresión ha cambiado el número de fotogramas; no se pueden conservar los metadatos dinámicos.')
    if not timeline_matches(before, after, before[0], after[0], tolerance):
        raise ValueError('La recompresión ha cambiado la secuencia temporal de los fotogramas.')


def digest(path):
    checksum = hashlib.sha256()
    with Path(path).open('rb') as file:
        for chunk in iter(lambda: file.read(1024**2), b''):
            checksum.update(chunk)
    return checksum.hexdigest()


def hdr10plus_sections(path):
    """Count and hash the entries of each section, reading the file in small parts.

    The metadata of a film exceeds 100 MB and takes several times that once loaded.
    """
    decoder = json.JSONDecoder()
    with Path(path).open(encoding='utf-8') as file:
        buffer, position, finished = '', 0, False

        def refill():
            nonlocal buffer, position, finished
            chunk = file.read(1024**2)
            finished = not chunk
            buffer, position = buffer[position:] + chunk, 0

        def character():
            nonlocal position
            while True:
                while position < len(buffer) and buffer[position].isspace():
                    position += 1
                if position < len(buffer):
                    return buffer[position]
                if finished:
                    raise ValueError('Los metadatos HDR10+ están incompletos.')
                refill()

        def expect(allowed):
            nonlocal position
            value = character()
            if value not in allowed:
                raise ValueError('Los metadatos HDR10+ no son válidos.')
            position += 1
            return value

        def element():
            nonlocal position
            character()
            while True:
                try:
                    value, end = decoder.raw_decode(buffer, position)
                    # A number may continue in the next part.
                    if finished or buffer[end:end + 1] in (',', ':', ']', '}', ' ', '\t', '\r', '\n'):
                        position = end
                        return value
                except ValueError:
                    if finished:
                        raise ValueError('Los metadatos HDR10+ no son válidos.') from None
                refill()

        sections = {}
        expect('{')
        while character() != '}':
            key = element()
            expect(':')
            checksum, count = hashlib.sha256(), 0
            if character() == '[':
                expect('[')
                while character() != ']':
                    checksum.update(json.dumps(element(), sort_keys=True).encode() + b'\n')
                    count += 1
                    if character() != ']':
                        expect(',')
                expect(']')
            else:
                checksum.update(json.dumps(element(), sort_keys=True).encode())
                count = 1
            sections[key] = (count, checksum.hexdigest())
            if character() != '}':
                expect(',')
        return sections


def extract(source, info, folder, runner=tool_run):
    """Extract full-stream dynamic metadata; only an explicit absence is accepted."""
    from .media import FFMPEG
    if not available():
        raise ValueError('Faltan las herramientas de conservación HDR.')
    if len([s for s in info['streams'] if s['codec_type'] == 'video' and not s.get('disposition', {}).get('attached_pic')]) != 1:
        raise ValueError('La conservación HDR al recomprimir requiere una única pista de vídeo. Usa copia directa para capas separadas.')
    source = Path(source)
    raw = None
    metadata_source = source
    if 'matroska' not in (info.get('container') or ''):
        raw = folder / 'source.hevc'
        runner([FFMPEG, '-nostdin', '-v', 'error', '-n', '-i', str(source), '-map',
                f"0:{info['video_index']}", '-c:v', 'copy', '-bsf:v', 'hevc_mp4toannexb', '-f', 'hevc', str(raw)])
        metadata_source = raw
    rpu = folder / 'original.rpu'
    dynamic = folder / 'original.json'
    if info.get('dv_profile') is not None:
        runner(['dovi_tool', 'extract-rpu', str(metadata_source), '-o', str(rpu)])
        if not rpu.is_file() or not rpu.stat().st_size:
            raise ValueError('No se pudieron extraer los RPU Dolby Vision originales.')
    try:
        runner(['hdr10plus_tool', 'extract', str(metadata_source), '-o', str(dynamic)])
    except ValueError as exc:
        if "File doesn't contain dynamic metadata" not in str(exc) or info.get('hdr10plus'):
            raise
    if raw:
        raw.unlink()
    if dynamic.is_file():
        if not hdr10plus_sections(dynamic).get('SceneInfo', (0,))[0]:
            raise ValueError('Los metadatos HDR10+ originales están vacíos.')
    return {'rpu': rpu if rpu.is_file() else None,
            'hdr10plus': dynamic if dynamic.is_file() else None}


def static_values(info):
    mastering = info.get('mastering_display')
    light = info.get('content_light')
    result = {}
    if mastering:
        result[137] = struct.pack('>8H2I',
            *(round(Fraction(mastering[f'{color}_{axis}'])*50000)
              for color in ('green', 'blue', 'red', 'white_point') for axis in ('x', 'y')),
            round(Fraction(mastering['max_luminance'])*10000), round(Fraction(mastering['min_luminance'])*10000))
    if light:
        result[144] = struct.pack('>2H', light['max_content'], light['max_average'])
    return result


def unescape_rbsp(data):
    return re.sub(b'\x00\x00\x03(?=[\x00-\x03])', b'\x00\x00', data)


def escape_rbsp(data):
    output = bytearray()
    zeros = 0
    for value in data:
        if zeros >= 2 and value <= 3:
            output.append(3)
            zeros = 0
        output.append(value)
        zeros = zeros + 1 if value == 0 else 0
    return bytes(output)


def sei_messages(nal):
    data = unescape_rbsp(nal[2:]).rstrip(b"\x00")
    index = 0
    messages = []
    while index < len(data) and data[index:] != b'\x80' and any(data[index:]):
        fields = []
        for _ in range(2):
            value = 0
            while index < len(data) and data[index] == 255:
                value += 255
                index += 1
            if index >= len(data):
                raise ValueError('Mensaje SEI HDR incompleto.')
            fields.append(value + data[index])
            index += 1
        kind, length = fields
        if index + length > len(data):
            raise ValueError('Longitud SEI HDR inválida.')
        messages.append((kind, data[index:index+length]))
        index += length
    return messages


def sei_nal(messages, header=b'\x4e\x01'):
    def field(value):
        return b'\xff'*(value//255) + bytes([value%255])
    data = b''.join(field(kind) + field(len(payload)) + payload for kind, payload in messages)
    return header + escape_rbsp(data + b'\x80')


def nal_units(file):
    """Read Annex B NAL units in bounded memory, including large 4K slices."""
    carry = b''
    for chunk in iter(lambda: file.read(4*1024**2), b''):
        data = carry + chunk
        delimiters = list(START_CODE.finditer(data))
        if not delimiters:
            carry = data
            if len(carry) > 128*1024**2:
                raise ValueError('No se puede identificar la estructura HEVC Annex B.')
            continue
        for first, second in zip(delimiters, delimiters[1:]):
            yield data[first.end():second.start()]
        carry = data[delimiters[-1].start():]
        if len(carry) > 128*1024**2:
            raise ValueError('Unidad NAL HEVC demasiado grande para validar.')
    if carry:
        match = START_CODE.match(carry)
        if match:
            yield carry[match.end():]


def restore_static(source, target, info, cancelled=None):
    """Fix missing or reordered mastering metadata at the bitstream level."""
    values = list(static_values(info).items())
    added = False
    with Path(source).open('rb') as inp, Path(target).open('wb') as out:
        for nal in nal_units(inp):
            if cancelled and cancelled():
                raise ValueError('Trabajo cancelado')
            if len(nal) < 2:
                continue
            kind = (nal[0] >> 1) & 63
            if kind in (39, 40):
                messages = [(key, data) for key, data in sei_messages(nal) if key not in STATIC_TYPES]
                if not messages:
                    continue
                nal = sei_nal(messages, nal[:2])
            if kind <= 31 and len(nal) > 2 and nal[2] & 128 and (not added or 16 <= kind <= 23):
                if values:
                    out.write(b'\x00\x00\x00\x01' + sei_nal(values))
                added = True
            out.write(b'\x00\x00\x00\x01' + nal)
    if not added:
        raise ValueError('No se encontraron fotogramas HEVC para restaurar HDR.')


def container_options(info, track):
    """Duplicate the verified static signal in Matroska for player discovery."""
    options = []
    mastering = info.get('mastering_display')
    light = info.get('content_light')
    if mastering:
        values = ','.join(format(float(Fraction(mastering[f'{color}_{axis}'])), '.8f')
                          for color in ('red', 'green', 'blue') for axis in ('x', 'y'))
        white = ','.join(format(float(Fraction(mastering[f'white_point_{axis}'])), '.8f') for axis in ('x', 'y'))
        options += ['--chromaticity-coordinates', f'{track}:{values}', '--white-color-coordinates', f'{track}:{white}',
                    '--max-luminance', f'{track}:{float(Fraction(mastering["max_luminance"])):.4f}',
                    '--min-luminance', f'{track}:{float(Fraction(mastering["min_luminance"])):.4f}']
    if light:
        options += ['--max-content-light', f'{track}:{light["max_content"]}',
                    '--max-frame-light', f'{track}:{light["max_average"]}']
    return options


def rebuild(source, encoded, target, info, metadata, folder, runner=tool_run, cancelled=None, *, source_times=None):
    """Reinsert matching RPU / HDR10+ and restore exact quantized HDR10 SEI.

    The output is published only after comparing the complete extracted metadata
    and packet timelines. No decoder or encoder is invoked in these stages.
    """
    from .media import FFMPEG, probe
    enc_info = probe(encoded)
    # Full jobs already scanned every source packet to verify the retained tracks.
    # Samples and device probes still need the timeline of their own clip.
    before = source_times if source_times is not None else frame_times(source, info['video_index'], runner)
    after = frame_times(encoded, enc_info['video_index'], runner)
    # A hardware encoder can quantize timestamps to its frame clock.
    # Require one input/output packet per frame and strictly increasing source
    # timestamps. A coarse QSV clock can assign adjacent encoded packets the
    # same timestamp; the HEVC picture order is retained by passthrough encoding
    # and parsed by the metadata tools and the raw-stream muxer.
    validate_source_timeline(before)
    interval = statistics.median(b-a for a,b in zip(before,before[1:])) if len(before)>1 else .04
    verify_timeline(before, after, min(.05, interval/2) + .002)
    raw = folder / 'encoded.hevc'
    runner([FFMPEG, '-nostdin', '-v', 'error', '-n', '-i', str(encoded), '-map', '0:v:0',
            '-c:v', 'copy', '-bsf:v', 'hevc_mp4toannexb', '-f', 'hevc', str(raw)])
    fixed = folder / 'static.hevc'
    restore_static(raw, fixed, info, cancelled)
    raw.unlink()
    current = fixed
    if metadata.get('rpu'):
        next_file = folder / 'dv.hevc'
        runner(['dovi_tool', 'inject-rpu', '-i', str(current), '--rpu-in', str(metadata['rpu']), '-o', str(next_file)])
        current.unlink()
        current = next_file
    if metadata.get('hdr10plus'):
        next_file = folder / 'dynamic.hevc'
        runner(['hdr10plus_tool', 'inject', '-i', str(current), '-j', str(metadata['hdr10plus']), '-o', str(next_file)])
        current.unlink()
        current = next_file
    timestamps = folder / 'timestamps.txt'
    timestamps.write_text('# timestamp format v2\n' +
                          ''.join(f'{(pts-before[0]+after[0])*1000:.6f}\n' for pts in before))
    # Timestamp files encode the actual presentation times. Set the nominal
    # duration too for frame-rate reporting; timestamps take precedence.
    fps = info.get('fps', 0)
    rate_options = ['--default-duration', f'0:{Fraction(fps).limit_denominator(1001)}fps'] if fps else []
    video = next((stream for stream in enc_info['streams'] if stream['index'] == enc_info['video_index']), {})
    tags = video.get('tags') or {}
    track_options = []
    for key, option in (('language', '--language'), ('title', '--track-name')):
        value = next((v for k, v in tags.items() if k.lower() == key), None)
        if value:
            track_options += [option, f'0:{value}']
    disposition = video.get('disposition') or {}
    track_options += ['--default-track-flag', f'0:{int(bool(disposition.get("default")))}',
                      '--forced-display-flag', f'0:{int(bool(disposition.get("forced")))}']
    runner(['mkvmerge', '-o', str(target), '--timestamps', f'0:{timestamps}', *rate_options,
            *track_options, *container_options(info, 0), str(current), '--no-video', str(encoded)])
    current.unlink()
    if fps:
        runner(['mkvpropedit', str(target), '--edit', 'track:v1', '--set', f'default-duration={round(1_000_000_000/fps)}'])
    result = probe(target)
    verify_timeline(before, frame_times(target, result['video_index'], runner))
    if metadata.get('rpu'):
        verified = folder / 'verified.rpu'
        runner(['dovi_tool', 'extract-rpu', str(target), '-o', str(verified)])
        if digest(verified) != digest(metadata['rpu']):
            raise ValueError('Los RPU Dolby Vision de salida difieren de los originales.')
    if metadata.get('hdr10plus'):
        verified = folder / 'verified.json'
        runner(['hdr10plus_tool', 'extract', str(target), '-o', str(verified)])
        original, actual = hdr10plus_sections(metadata['hdr10plus']), hdr10plus_sections(verified)
        if any(original.get(key) != actual.get(key) for key in ('SceneInfo', 'JSONInfo')):
            raise ValueError('Los metadatos HDR10+ de salida difieren de los originales.')
    if static_values(info) != static_values(result):
        raise ValueError('Los metadatos HDR10 estáticos de salida difieren de los originales.')
    return result
