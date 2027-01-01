"""Explicit GPU encoding plans; never substitute a software encoder."""
import json
import math
import hashlib
import os
import re
import statistics
import subprocess
import time
import tempfile
from array import array
from fractions import Fraction
from pathlib import Path
from . import hardware, quality, output, capabilities, tracks, profiles, hdr

FFMPEG = os.getenv('FFMPEG', 'ffmpeg')
FFPROBE = os.getenv('FFPROBE', 'ffprobe')
DEEP_READ = ['-probesize', '200M', '-analyzeduration', '30000000']
# Enough for the last cluster of a file closed without its duration.
TAIL_BYTES = (8 * 1024**2, 64 * 1024**2)
# A clip cut without encoding can start with pictures that depend on the previous keyframe.
CLIP_START = ['-bsf:v', r'noise=drop=lt(pts\,startpts)*not(eq(pts\,nopts))']
# Quick Sync rounds each time to the frame clock. When the video starts between two ticks, the milliseconds of
# Matroska would send neighbouring pictures to the same one.
FRAME_CLOCK = ("settb=AVTB,setpts='if(isnan(T)+isnan(STARTT)+not(between(FR,1,1000)),PTS,"
               "(round(STARTT*FR)+round((T-STARTT)*FR))/FR/TB)'")
DEVICE = os.getenv('GPU_DEVICE', '/dev/dri/renderD128')
EXTENSIONS = {'.mkv', '.mp4', '.avi', '.mov', '.mpeg', '.mpg', '.m4v', '.ts', '.m2ts', '.webm'}
SOURCE_NAMES = {'h264': 'H.264', 'hevc': 'HEVC', 'av1': 'AV1', 'vp9': 'VP9', 'mpeg2video': 'MPEG-2'}
CODECS = {'hevc': 'HEVC / H.265', 'h264': 'H.264 / AVC', 'av1': 'AV1'}


def run(args, timeout=30):
    result = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    if result.returncode:
        raise ValueError(result.stderr[-2000:] or 'FFmpeg no pudo completar la operación')
    return result.stdout


def read_failure(message):
    """Explain why a file cannot be analyzed, keeping the technical reason below."""
    lower = message.lower()
    if 'permission denied' in lower:
        reason = 'No hay permiso para leer el archivo.'
    elif 'no such file' in lower:
        reason = 'No se encuentra el archivo.'
    elif any(text in lower for text in ('input/output error', 'stale file handle', 'host is down')):
        reason = 'Error de lectura del disco o de la red.'
    else:
        reason = 'El archivo está dañado o no es un vídeo válido.'
    return ValueError(f'{reason}\n{message}'.strip())


def declared_video_bitrate(video):
    # Matroska often stores stream statistics in BPS instead of bit_rate.
    tags = video.get('tags') or {}
    candidates = [video.get('bit_rate'), *(value for key, value in tags.items()
                  if key.upper() == 'BPS' or key.upper().startswith('BPS-'))]
    for value in candidates:
        try:
            bitrate = int(value)
            if bitrate > 0:
                return bitrate
        except (TypeError, ValueError):
            continue
    return 0


def frame_rate(value):
    return float(Fraction(value)) if value not in (None, '0/0') else 0.0


def incomplete_tracks(data):
    """In a transport stream the first audio packet can be beyond what FFmpeg reads to identify the tracks."""
    return data.get('format', {}).get('format_name') in ('mpegts', 'mpeg') and any(
        stream.get('codec_type') == 'audio' and int(stream.get('sample_rate') or 0) == 0
        or stream.get('codec_type') == 'video' and not stream.get('width') for stream in data['streams'])


def input_args(info):
    """Options placed before the source so FFmpeg identifies every track that probe() found."""
    return DEEP_READ if info.get('deep_read') else []


def program_avc(info):
    """A program stream only states the time of the first H.264 or HEVC picture of each block."""
    return info.get('container') == 'mpeg' and info.get('codec') in ('h264', 'hevc')


def frame_clock(info, stats):
    """Mark an original whose pictures without a time follow from its constant rate, or refuse it."""
    index = str(info['video_index'])
    count, places = stats['counts'].get(index, 0), stats['places'].get(index)
    untimed = count - len(stats['timestamps'].get(index, ()))
    if not untimed:
        return info
    # Interlaced pictures can take two packets.
    for rate in (info['fps'], *([info['fps'] * 2] if hdr.interlaced_avc(info) else [])):
        # A block can give its time to the next picture.
        if rate and places and all(abs((time - places[0][1]) * rate - number + places[0][0]) < 1.5 for number, time in places):
            return {**info, 'frame_clock': True}
    if untimed > count * .1:
        raise ValueError(output.UNTIMED)
    return info


def packet_args(info):
    """Options placed before a source that is read without decoding."""
    # AVI and program streams leave pictures without a time. FFmpeg cannot calculate it for H.264 and HEVC.
    untimed = info.get('container') in ('avi', 'mpeg') and info.get('codec') not in ('h264', 'hevc')
    return [*input_args(info), *(['-fflags', '+genpts'] if untimed else [])]


def avi_h264(info):
    return info.get('container') == 'avi' and info.get('codec') == 'h264'


def check_order(source, info, message=output.UNORDERED):
    """DivX and Xvid can store two pictures in one AVI packet and sign the video with a final 'p'."""
    if info.get('container') == 'avi' and info.get('codec') == 'mpeg4':
        with Path(source).open('rb') as file:
            if re.search(rb'DivX\d+(?:b|Build)\d+p', file.read(4 * 1024**2)):
                raise ValueError(message)


def clip_start(source, info, message=output.UNORDERED):
    """Filter of a clip cut without encoding, which starts and ends with pictures that can be decoded."""
    check_order(source, info, message)
    if not avi_h264(info):
        return CLIP_START
    # The last pictures get their time from packets beyond the cut. End the clip before the first one without it.
    return ['-bsf:v', r'dts2pts,noise=drop=st(0\,gt(ld(0)+lt(pts\,dts)+eq(pts\,nopts)\,0))+lt(pts\,startpts)']


def seek_args(info, offset):
    # In an AVI, FFmpeg looks a few pictures before the offset. Before the first keyframe it goes to the second one.
    return [] if info.get('container') == 'avi' and offset < .15 else ['-ss', str(offset)]


def previous_keyframe(source, info, offset, runner=run):
    """Offset to seek to the last keyframe up to the one given, or None if it is not found."""
    origin = info.get('start_time') or 0
    for seconds in (5, 20, 80):
        start = f'{origin + offset - seconds:.6f}' if offset > seconds else ''
        try:
            packets = runner([FFPROBE, '-v', 'error', '-select_streams', str(info['video_index']), '-read_intervals',
                              f'{start}%{origin + offset + .001:.6f}', '-show_packets', '-show_entries', 'packet=pts_time,dts_time,flags',
                              '-of', 'csv=p=0', str(source)], timeout=60)
            # FFmpeg looks for the decoding time, which comes before the picture is shown.
            times = [tuple(float(value) - origin for value in line.split(',')[:2]) for line in packets.splitlines()
                     if 'K' in line and 'N/A' not in line]
        except (OSError, ValueError, subprocess.TimeoutExpired):
            break
        if times := [time for time in times if time[0] <= offset + .001]:
            return min(max(times))
        if not start:
            break
    return None


def clip_range(source, info, offset, seconds, runner=run):
    """Options to start a clip cut without encoding, and its duration. It starts at the previous keyframe."""
    if offset and info.get('container') in ('mpegts', 'mpeg'):
        # Without an index, FFmpeg would drop everything up to the next keyframe.
        start = previous_keyframe(source, info, offset, runner)
        if start is not None:
            seconds = round(seconds + offset - max(0, start), 6)
            if start < .15:
                return [], seconds
            # FFmpeg forgets the start of the file when only its video is mapped.
            return ['-seek_timestamp', '1', '-ss', f"{(info.get('start_time') or 0) + start:.6f}"], seconds
    options = seek_args(info, offset)
    return options, seconds if options else round(seconds + offset, 6)


def scene_args(source, info, offset, seconds, target, runner=run):
    """Cut a scene to analyze, without encoding it."""
    start = clip_start(source, info, output.UNORDERED_SCENE)
    seek, seconds = clip_range(source, info, offset, seconds, runner)
    return [FFMPEG, '-nostdin', '-v', 'error', '-n', *seek, *packet_args(info), '-i', str(source),
            '-map', f"0:{info['video_index']}", '-c:v', 'copy', *start, '-an', '-sn', '-dn', '-map_chapters', '-1',
            '-t', str(seconds), '-avoid_negative_ts', 'make_zero', '-f', 'matroska', str(target)]


def tail_duration(path):
    """End of a Matroska file closed without its duration, read from its header and its last clusters."""
    size = Path(path).stat().st_size
    for length in TAIL_BYTES:
        with Path(path).open('rb') as source:
            head = source.read(1024**2)
            source.seek(max(len(head), size - length))
            tail = source.read()
        # Times are relative to the start of a cluster.
        if tail and b'\x1f\x43\xb6\x75' not in tail:
            continue
        with tempfile.NamedTemporaryFile(suffix='.mkv') as sample:
            sample.write(head + tail)
            sample.flush()
            try:
                ends = packet_stats(sample.name)['ends']
            except ValueError:
                continue
        # Large attachments before the video take the place of the tail.
        if ends:
            return max(ends.values())
    try:
        return max(packet_stats(path)['ends'].values(), default=0)
    except ValueError:
        return 0


def probe(path):
    def read(*options):
        return json.loads(run([FFPROBE, '-v', 'error', *options, '-show_format', '-show_streams', '-show_data_hash', 'sha256', '-of', 'json', str(path)]))
    try:
        data = read()
        deep = incomplete_tracks(data)
        if deep:
            data = read(*DEEP_READ)
    except ValueError as exc:
        raise read_failure(str(exc)) from exc
    video = next((s for s in data['streams'] if s['codec_type'] == 'video' and not s.get('disposition', {}).get('attached_pic')), None)
    if video is None:
        raise ValueError('El archivo no contiene vídeo')
    if not video.get('codec_name') or not video.get('width') or not video.get('height'):
        raise ValueError('El archivo está dañado o utiliza un códec de vídeo no reconocido.')
    side = video.get('side_data_list', [])
    dv = next((s for s in side if 'DOVI' in s.get('side_data_type', '').upper()), None)
    frames = {'frames': []}
    if video['codec_name'] in ('hevc', 'av1'):
        # Remuxers can lose dvcC while keeping DV RPU packets. Never call
        # those inputs SDR: IPT-based profile 5 would otherwise turn green.
        try:
            frames = json.loads(run([FFPROBE, '-v', 'error', '-read_intervals', '%+#16',
                                     '-select_streams', str(video['index']), '-show_frames',
                                     '-show_entries', 'frame=side_data_list', '-of', 'json', str(path)]))
        except ValueError as exc:
            raise read_failure(str(exc)) from exc
        has_rpu = any('Dolby Vision' in item.get('side_data_type', '')
                      for frame in frames.get('frames', []) for item in frame.get('side_data_list', []))
        if has_rpu and dv is None:
            dv = {'dv_profile': -1}
    frame_side = [item for frame in frames.get('frames', []) for item in frame.get('side_data_list', [])]
    duration = float(data.get('format', {}).get('duration', 0))
    start_time = float(data.get('format', {}).get('start_time') or 0)
    if 'matroska' in data.get('format', {}).get('format_name', '') and (not duration or start_time >= 1):
        # The declared duration of a file that starts late can include the time before its start.
        duration = max(0, tail_duration(path) - start_time) or duration
    mastering = next((item for item in frame_side if item.get('side_data_type') == 'Mastering display metadata'), None)
    light = next((item for item in frame_side if item.get('side_data_type') == 'Content light level metadata'), None)
    transfer = video.get('color_transfer', '')
    hdr = 'Dolby Vision' if dv else 'HDR10' if transfer == 'smpte2084' else 'HLG' if transfer == 'arib-std-b67' else 'SDR'
    return {'duration': duration, 'codec': video['codec_name'],
            'width': video['width'], 'height': video['height'], 'hdr': hdr,
            'dv_profile': dv.get('dv_profile') if dv else None,
            'dv_compatibility_id': dv.get('dv_bl_signal_compatibility_id') if dv else None,
            'dv_el_present': bool(dv.get('el_present_flag')) if dv else False,
            'hdr10plus': any('2094-40' in item.get('side_data_type', '') for item in frame_side),
            'mastering_display': mastering, 'content_light': light,
            'container': data.get('format', {}).get('format_name'),
            'color_space': video.get('color_space'), 'color_range': video.get('color_range'),
            'color_primaries': video.get('color_primaries'), 'color_transfer': transfer,
            'pixel_format': video.get('pix_fmt'),
            'bit_depth': 10 if any(x in video.get('pix_fmt', '') for x in ('10', 'p010')) else 12 if '12' in video.get('pix_fmt', '') else 8,
            'fps': frame_rate(video.get('avg_frame_rate')), 'nominal_fps': frame_rate(video.get('r_frame_rate')),
            'bit_rate': declared_video_bitrate(video),
            'container_bitrate': declared_video_bitrate(data.get('format', {})),
            'video_index': video['index'], 'streams': data['streams'],
            'start_time': start_time, **({'deep_read': True} if deep else {})}


def preview_cut_duration(source, info, start, duration, runner=run):
    """Finish on a GOP boundary in decode order, keeping the source packets."""
    origin = info.get('start_time') or 0
    end = origin + start + duration
    file_end = origin + info.get('duration', start + duration)
    search_end = min(file_end, end + 5)
    if search_end <= end:
        return duration
    try:
        data = json.loads(runner([FFPROBE, '-v', 'error', '-select_streams', str(info['video_index']),
                                  '-read_intervals', f'{max(0, end):.6f}%{search_end:.6f}', '-show_packets',
                                  '-show_entries', 'packet=dts_time,flags', '-of', 'json', str(source)], timeout=15))
        boundaries = [float(p['dts_time']) for p in data['packets']
                      if 'K' in p.get('flags', '') and p.get('dts_time') not in (None, 'N/A')]
        boundary = min((value for value in boundaries if end <= value <= search_end), default=None)
        if boundary is not None:
            return round(boundary - origin - start, 6)
        if search_end == file_end:
            return round(file_end - origin - start, 6)
    except (OSError, ValueError, TypeError, KeyError, subprocess.TimeoutExpired):
        pass
    return duration


def nvenc_motion_enabled(engine, codec, pixel_format='nv12', bitrate=None, rate_control=None):
    engine = engine or {}
    formats = engine.get('nvenc_motion_formats', {})
    if bitrate is not None and 'nvenc_motion_bitrate_formats' in engine:
        formats = engine['nvenc_motion_bitrate_formats'].get(rate_control or 'vbr', {})
    return pixel_format in formats.get(codec, [])


def encoder_args(backend, codec, quality, engine=None, bitrate=None, maxrate=None, bufsize=None, rate_control=None, pixel_format='nv12'):
    encoder = f'{codec}_{backend}'
    if backend == 'nvenc':
        motion = nvenc_motion_enabled(engine, codec, pixel_format, bitrate, rate_control)
        options = ['-preset', 'p6', '-rc-lookahead', '16', '-spatial-aq', '1'] if motion else ['-preset', 'p5']
        args = ['-c:v', encoder, '-gpu', str((engine or {}).get('gpu_index', 0)), *options, '-rc', 'vbr']
        if bitrate is not None:
            if rate_control == 'capped_quality':
                args += ['-cq', str(quality)]
            return [*args, '-b:v', str(bitrate), '-maxrate', str(maxrate or bitrate * 2), '-bufsize', str(bufsize or bitrate * 2)]
        return [*args, '-cq', str(quality), '-b:v', '0', *(['-maxrate', str(maxrate)] if maxrate else [])]
    if bitrate is not None:
        rate = ['-b:v', str(bitrate), '-maxrate', str(maxrate or bitrate * 2), '-bufsize', str(bufsize or bitrate * 2)]
        capped = rate_control == 'capped_quality'
        if backend == 'vaapi':
            return ['-c:v', encoder, '-rc_mode', 'QVBR' if capped else 'VBR', *(['-global_quality', str(quality)] if capped else []), *rate]
        adaptive = (backend == 'qsv' and not capped and pixel_format in
                    (engine or {}).get('qsv_adaptive_bitrate_formats', {}).get(codec, []))
        options = ['-extbrc', '1', '-look_ahead_depth', '24', '-mbbrc', '1',
                   '-adaptive_i', '1', '-adaptive_b', '1', '-rdo', '1'] if adaptive else []
        if backend == 'qsv' and (engine or {}).get('qsv_no_b_frames'):
            options += ['-bf', '0']
        return ['-c:v', encoder, *options, *(['-global_quality', str(quality)] if capped else []), *rate]
    if backend == 'qsv':
        return ['-c:v', encoder, '-global_quality', str(quality), *(['-bf', '0'] if (engine or {}).get('qsv_no_b_frames') else [])]
    return ['-c:v', encoder, '-qp', str(quality)]


def device_args(backend, engine=None):
    device = (engine or {}).get('device', DEVICE)
    if backend == 'nvenc':
        return ['-init_hw_device', f"cuda=enc:{(engine or {}).get('gpu_index', 0)}"]
    if backend == 'vaapi':
        return ['-vaapi_device', device]
    if backend == 'qsv':
        return ['-init_hw_device', f'qsv=enc:hw,child_device={device}']
    return []


def gpu_id(engine):
    return engine.get('gpu_id') or ('cuda:' + str(engine.get('gpu_index', 0)) if engine['id'] == 'nvenc' else 'drm:' + engine.get('device', DEVICE))


def selected_gpus(settings):
    """Physical cards allowed by the profile. An empty list means all of them."""
    legacy = settings.get('gpu', 'auto')
    return settings.get('gpus') or ([] if legacy == 'auto' else [legacy])


def has_vram(engine, settings, info):
    """Best-effort admission estimate; never stop other GPU workloads."""
    if engine['id'] != 'nvenc' or not info or not engine.get('pci_bus'):
        return True
    devices = hardware.snapshot().get('devices', [])
    device = next((d for d in devices if d.get('pci_bus') == engine['pci_bus']), {})
    total, used = device.get('memory_total_mib'), 0 if engine.get('memory_free') else device.get('memory_used_mib')
    if total is None or used is None:
        return True
    width, height = info.get('width', 1920), info.get('height', 1080)
    limits = {'720': (1280, 720), '1080': (1920, 1080), '1440': (2560, 1440), '2160': (3840, 2160)}
    if settings.get('resolution') in limits:
        w,h = limits[settings['resolution']]
        scale = min(1, w/width, h/height)
        width,height = width*scale,height*scale
    bytes_per_pixel = 3 if quality.depth(settings, info) > 8 else 1.5
    estimate_mib = width*height*bytes_per_pixel*16/(1024**2) + 96
    if info.get('hdr', 'SDR') != 'SDR' and settings.get('color', 'sdr') == 'sdr':
        # Vulkan tone mapping allocates intermediate textures at source resolution.
        estimate_mib += info.get('width', 1920)*info.get('height', 1080)*8*12/(1024**2)
    return total-used >= estimate_mib


def compatible_engines(settings, gpu, info=None):
    if info:
        settings = profiles.effective(settings, info)
        try:
            quality.depth(settings, info)
        except ValueError:
            return []
    cards = selected_gpus(settings)
    engines = [engine for engine in gpu['backends'] if settings['codec'] in engine['codecs']
            and has_vram(engine, settings, info)
            and (not quality.resizing(settings, info) or settings.get('scale_mode', 'auto') in ('auto', 'fast') or settings.get('scale_mode') in engine.get('scale_modes', []))
            and (not info or settings.get('color', 'sdr') == 'sdr' or engine['id'] != 'nvenc' or not (info.get('mastering_display') or info.get('content_light')) or (engine.get('hdr_static_metadata', False) or engine.get('hdr_repack_verified', False) and settings.get('container', 'mkv') == 'mkv' and info.get('hdr') != 'HLG'))
            and (not profiles.bitrate_mode(settings) or 'bitrate_formats' not in engine or
                 (not info and settings['codec'] in engine['bitrate_formats']) or
                 (info and ('p010le' if quality.depth(settings, info) == 10 else 'nv12') in engine['bitrate_formats'].get(settings['codec'], [])))
            and (not profiles.bitrate_mode(settings) or settings.get('quality_mode') != 'manual' or
                 (not info and settings['codec'] in engine.get('capped_quality_formats', {})) or
                 (info and ('p010le' if quality.depth(settings, info) == 10 else 'nv12') in engine.get('capped_quality_formats', {}).get(settings['codec'], [])))
            and settings.get('backend', 'auto') in ('auto', engine['id'])
            and (not cards or gpu_id(engine) in cards)
            and (not info or quality.depth(settings, info) == 8 or 'p010le' in engine.get('pixel_formats', {}).get(settings['codec'], []))
            and (not info or info.get('hdr', 'SDR') == 'SDR' or settings.get('color', 'sdr') != 'sdr' or engine.get('hdr_enabled', engine['id'] != 'vaapi'))
            and (not info or info.get('hdr', 'SDR') == 'SDR' or settings.get('color', 'sdr') != 'sdr' or engine['id'] != 'vaapi' or quality.depth(settings, info) in engine.get('drm_vulkan_depths', []))
            and (not info or not output.dynamic_preservation(info, settings) or engine.get('hdr_repack_verified', False) and settings.get('container', 'mkv') == 'mkv')]
    # Real Dolby Vision trials on Alder Lake-P found VAAPI CQP reaches the
    # perceptual goal with less video data than QSV ICQ. Prefer the tested
    # VAAPI route for automatic, unconstrained HDR quality on the same GPU.
    if (info and info.get('hdr') == 'Dolby Vision' and settings.get('codec') == 'hevc'
            and settings.get('color') == 'preserve' and settings.get('backend', 'auto') == 'auto'
            and (profiles.perceptual_enabled(settings) or settings.get('quality_mode') in ('quality', 'balanced', 'compression'))
            and not profiles.bitrate_mode(settings)):
        for index, engine in enumerate(engines):
            if engine['id'] == 'qsv' and 'alder lake-p' in engine.get('name', '').lower():
                alternative = next((i for i in range(index + 1, len(engines))
                                    if gpu_id(engines[i]) == gpu_id(engine) and quality.calibrated_intel_dolby_vision(engines[i], info, settings)), None)
                if alternative is not None:
                    engines[index], engines[alternative] = engines[alternative], engines[index]
    return engines


def output_codec(settings, codec):
    """Recompression keeps the source codec."""
    return codec if profiles.operation(settings) == 'recompress' else settings.get('codec')


def profile_engines(settings, gpu):
    cards = selected_gpus(settings)
    return [e for e in gpu['backends'] if settings.get('backend', 'auto') in ('auto', e['id']) and (not cards or gpu_id(e) in cards)]


def absent_encoders(settings, gpu, codec):
    """Chosen cards worth waiting for: none of the present ones encodes the output codec."""
    codec = output_codec(settings, codec)
    if codec and codec not in CODECS or any(codec in e['codecs'] for e in profile_engines(settings, gpu)):
        return set()
    return set(selected_gpus(settings)) - {gpu_id(e) for e in gpu['backends']}


def cannot_recompress(settings, gpu, codec):
    """Whether the codec of the original has no encoder, now or when a missing card returns."""
    if profiles.operation(settings) != 'recompress' or not codec:
        return False
    if codec not in CODECS:
        return True
    return bool(gpu['ready'] and gpu['backends'] and not absent_encoders(settings, gpu, codec)
                and not any(codec in e['codecs'] for e in profile_engines(settings, gpu)))


def incompatibility_reason(settings, gpu, info=None):
    if info:
        settings = profiles.effective(settings, info)
        try:
            output.color(info, settings)
            quality.depth(settings, info)
        except ValueError as exc:
            return str(exc)
    cards = selected_gpus(settings)
    pool = [e for e in gpu['backends'] if settings.get('backend', 'auto') in ('auto', e['id']) and (not cards or gpu_id(e) in cards)]
    if not pool:
        return 'No hay una GPU operativa que coincida con el dispositivo y motor seleccionados.'
    pool = [e for e in pool if settings['codec'] in e['codecs']]
    if not pool and profiles.operation(settings) == 'recompress':
        return 'Recomprimir vídeo no está disponible para este códec con la GPU seleccionada. Usa Convertir vídeo.'
    if not pool:
        return 'El códec elegido no supera la codificación con esta selección de GPU, motor y controlador.'
    if profiles.bitrate_mode(settings) and not any('bitrate_formats' not in e or
            (not info and settings['codec'] in e['bitrate_formats']) or
            (info and ('p010le' if quality.depth(settings, info) == 10 else 'nv12') in e['bitrate_formats'].get(settings['codec'], [])) for e in pool):
        return 'El control de bitrate VBR no está validado para el códec y profundidad de esta GPU.'
    if profiles.bitrate_mode(settings) and settings.get('quality_mode') == 'manual' and not any(settings['codec'] in e.get('capped_quality_formats', {}) for e in pool):
        return 'Calidad manual con límite de bitrate no validada para esta GPU. Selecciona calidad automática.'
    if quality.resizing(settings, info) and settings.get('scale_mode', 'auto') in ('quality', 'restore') and not any(settings['scale_mode'] in e.get('scale_modes', []) for e in pool):
        return 'El modo de reescalado seleccionado no está validado en estas GPU.'
    if info:
        if quality.depth(settings, info) == 10:
            pool = [e for e in pool if 'p010le' in e.get('pixel_formats', {}).get(settings['codec'], [])]
            if not pool:
                return 'No hay codificación de 10 bits comprobada para este códec en la selección actual.'
        if info.get('hdr', 'SDR') != 'SDR':
            if settings.get('color', 'sdr') == 'sdr':
                if not any(e.get('hdr_enabled', e['id'] != 'vaapi') for e in pool):
                    return 'La ruta HDR → SDR no está habilitada o validada en la selección actual. Revisa las capacidades por GPU.'
            elif output.dynamic_preservation(info, settings) and not any(e.get('hdr_repack_verified', False) for e in pool):
                return 'No hay una ruta de conservación HDR10+/Dolby Vision comprobada para la GPU seleccionada.'
            elif info.get('mastering_display') or info.get('content_light'):
                if not any(e.get('hdr_static_metadata', False) or e.get('hdr_repack_verified', False) and settings.get('container', 'mkv') == 'mkv' for e in pool):
                    reasons = [e.get('checks', {}).get('hdr_static', {}).get('reason') for e in pool]
                    return 'No hay conservación de metadatos HDR estáticos verificada en esta selección. ' + next((r for r in reasons if r), 'Repite la comprobación de GPU o elige otra ruta.')
        if not any(has_vram(e, settings, info) for e in pool):
            return 'La GPU admite el perfil, pero no dispone de la VRAM estimada para este archivo. Espera o selecciona otra GPU.'
    return 'No hay una ruta GPU validada para la combinación de códec, profundidad, color y recursos del archivo.'


def probe_engine(engine, codec, pixel_format="nv12"):
    backend = engine['id']
    vf = f'format={pixel_format},hwupload' if backend == 'vaapi' else f'format={pixel_format}'
    run([FFMPEG, '-hide_banner', '-v', 'error', *device_args(backend, engine), '-f', 'lavfi',
         '-i', 'color=size=256x256:rate=25', '-vf', vf, '-frames:v', '2',
         *encoder_args(backend, codec, 23, engine), '-f', 'null', '-'], timeout=15)


# Common source formats: codec, bit depth and the software encoder that generates the test clip.
DECODE_SAMPLES = (('h264', 8, 'libx264'), ('hevc', 8, 'libx265'), ('hevc', 10, 'libx265'),
                  ('av1', 8, 'libsvtav1'), ('av1', 10, 'libsvtav1'), ('vp9', 8, 'libvpx-vp9'),
                  ('mpeg2video', 8, 'mpeg2video'))


def generate_decode_samples(directory):
    samples = []
    for codec, bits, encoder in DECODE_SAMPLES:
        target = Path(directory) / f'{codec}-{bits}.mkv'
        try:
            run([FFMPEG, '-hide_banner', '-v', 'error', '-nostdin', '-y', '-f', 'lavfi', '-i', 'testsrc2=size=256x256:rate=25',
                 '-frames:v', '4', '-pix_fmt', 'yuv420p10le' if bits == 10 else 'yuv420p', '-c:v', encoder,
                 '-f', 'matroska', str(target)], timeout=20)
        except (OSError, ValueError, subprocess.TimeoutExpired):
            continue
        samples.append((codec, bits, target))
    return samples


def probe_decoding(engine, samples):
    """List the source formats this card decodes. Other formats need another card."""
    if not samples:
        raise ValueError('Falta el patrón de decodificación')
    backend = engine['id']
    accel = 'cuda' if backend == 'nvenc' else backend
    devices = ['-init_hw_device', f"vaapi=enc:{engine.get('device', DEVICE)}"] if backend == 'vaapi' else device_args(backend, engine)
    supported, missing = [], []
    for codec, bits, path in samples:
        name = f'{SOURCE_NAMES[codec]} {bits} bits'
        try:
            # A software frame cannot go through hwdownload, so a silent fallback fails here.
            run([FFMPEG, '-hide_banner', '-v', 'error', '-xerror', '-nostdin', '-noauto_conversion_filters', *devices,
                 '-hwaccel', accel, '-hwaccel_device', 'enc', '-hwaccel_output_format', accel, '-i', str(path),
                 '-vf', f'hwdownload,format={"p010le" if bits == 10 else "nv12"}', '-f', 'null', '-'], timeout=15)
            supported.append(name)
            engine.setdefault('decode_formats', {}).setdefault(codec, []).append(bits)
        except (OSError, ValueError, subprocess.TimeoutExpired):
            missing.append(name)
    if not supported:
        return {'state': 'failed', 'reason': 'La GPU no decodifica ninguno de los formatos de prueba.'}
    return capabilities.supported('Decodifica ' + ', '.join(supported) + '.' + (' No decodifica ' + ', '.join(missing) + '.' if missing else ''))


def probe_nvenc_motion(engine):
    """Check P6, spatial AQ and lookahead on each supported codec and depth."""
    formats = {}
    if not engine['pixel_formats']:
        engine['nvenc_motion_formats'] = formats
        return {'state': 'not_tested', 'reason': 'Requiere un codificador NVENC operativo.'}
    frames = 40
    with tempfile.TemporaryDirectory(prefix='hx-nvenc-motion-') as tmp:
        target = Path(tmp)/'motion.mkv'
        for codec, supported_formats in engine['pixel_formats'].items():
            for pixel_format in supported_formats:
                candidate = {**engine, 'nvenc_motion_formats': {codec: [pixel_format]}}
                try:
                    run([FFMPEG, '-hide_banner', '-v', 'error', '-xerror', '-nostdin', '-y',
                         *device_args('nvenc', engine), '-f', 'lavfi', '-i', 'testsrc2=size=1280x720:rate=25',
                         '-vf', f'format={pixel_format}', '-frames:v', str(frames),
                         *encoder_args('nvenc', codec, 24, candidate, pixel_format=pixel_format),
                         '-f', 'matroska', str(target)], timeout=25)
                    timestamps = hdr.frame_times(target, 0)
                    hdr.verify_timeline([i/25 for i in range(frames)], timestamps)
                except (OSError, ValueError, subprocess.TimeoutExpired):
                    continue
                formats.setdefault(codec, []).append(pixel_format)
    engine['nvenc_motion_formats'] = formats
    if not formats:
        return {'state': 'failed', 'reason': 'P6 con análisis anticipado y AQ espacial no supera la prueba. Se mantiene la configuración compatible P5.'}
    desc = ', '.join(f'{codec.upper()} ({"/".join(values)})' for codec, values in formats.items())
    return capabilities.supported('P6, análisis de 16 fotogramas y AQ espacial verificados: ' + desc,
                                  scope='720p, 25 FPS, 40 fotogramas; se comprueba la ruta real antes de cada trabajo')


def probe_bitrate_formats(engine):
    """Validate rate control by measuring compressed packets on moving content."""
    backend = engine['id']
    formats, capped_formats = {}, {}
    motion_formats = {'vbr': {}, 'capped_quality': {}}
    adaptive_formats = {}
    if backend == 'qsv':
        engine.pop('qsv_adaptive_bitrate_formats', None)
    if backend == 'nvenc':
        engine.pop('nvenc_motion_bitrate_formats', None)
    cap, target_rate, buffer_size = 600_000, 540_000, 300_000
    frames, fps = 75, 25
    with tempfile.TemporaryDirectory(prefix='hx-vbr-probe-') as tmp:
        for codec, supported_formats in engine['pixel_formats'].items():
            for pixel_format in supported_formats:
                vf = f'format={pixel_format},hwupload' if backend == 'vaapi' else f'format={pixel_format}'
                prefix = [FFMPEG, '-hide_banner', '-v', 'verbose', '-nostdin', '-y', *device_args(backend, engine), '-f', 'lavfi',
                          '-i', f'testsrc2=size=1280x720:rate={fps},noise=alls=18:allf=t+u', '-vf', vf, '-frames:v', str(frames)]
                for capped in (False, True):
                    mode = 'capped_quality' if capped else 'vbr'
                    motion = backend == 'nvenc' and nvenc_motion_enabled(engine, codec, pixel_format)
                    candidates = [engine, {**engine, 'nvenc_motion_formats': {}, 'nvenc_motion_bitrate_formats': {}}] if motion else [engine]
                    if backend == 'qsv' and codec == 'hevc' and not capped:
                        candidates = [{**engine, 'qsv_adaptive_bitrate_formats': {codec: [pixel_format]}}, engine]
                    for candidate in candidates:
                        args = encoder_args(backend, codec, 18 if capped else None, candidate, target_rate, cap, buffer_size,
                                            mode, pixel_format)
                        target = Path(tmp)/'rate.mkv'
                        try:
                            result = subprocess.run([*prefix, *args, '-f', 'matroska', str(target)], capture_output=True, text=True, timeout=30)
                            if result.returncode or capped and backend == 'qsv' and 'QVBR' not in result.stderr:
                                continue
                            adaptive = backend == 'qsv' and '-extbrc' in args
                            if adaptive and not all(flag in result.stderr for flag in
                                                    ('RateControlMethod: VBR', 'ExtBRC: ON', 'LookAheadDepth: 24')):
                                continue
                            stats = packet_stats(target, stream_index=0)
                            measured = video_bitrate_from_packets(stats, {'video_index': 0, 'duration': frames/fps})
                            # Short clips can borrow bits from the VBV buffer.
                            if not measured or measured > cap + buffer_size * fps / frames:
                                continue
                            if backend == 'nvenc' and '-rc-lookahead' in args:
                                hdr.verify_timeline([i/fps for i in range(frames)], hdr.frame_times(target, 0))
                                motion_formats[mode].setdefault(codec, []).append(pixel_format)
                            if adaptive:
                                hdr.verify_timeline([i/fps for i in range(frames)], hdr.frame_times(target, 0))
                                adaptive_formats.setdefault(codec, []).append(pixel_format)
                        except (OSError, ValueError, subprocess.TimeoutExpired):
                            continue
                        (capped_formats if capped else formats).setdefault(codec, []).append(pixel_format)
                        break
    engine['bitrate_formats'] = formats
    engine['capped_quality_formats'] = capped_formats
    if backend == 'nvenc':
        engine['nvenc_motion_bitrate_formats'] = motion_formats
    if backend == 'qsv':
        engine['qsv_adaptive_bitrate_formats'] = adaptive_formats
    if formats:
        desc = ', '.join(f'{codec.upper()} ({"/".join(values)})' for codec, values in formats.items())
        cq = ', '.join(f'{codec.upper()} ({"/".join(values)})' for codec, values in capped_formats.items())
        adaptive_desc = ' · QSV con análisis anticipado de 24 fotogramas probado.' if adaptive_formats else ''
        return capabilities.supported('VBR limitado probado: ' + desc + (' · Calidad con límite: ' + cq if cq else ' · Calidad automática mediante VBR.') + adaptive_desc)
    return {'state': 'failed', 'reason': 'Ninguna ruta de bitrate variable superó la prueba.'}


def probe_scaling(engine, mode, vulkan_available):
    """Exercise a GPU resize on synthetic frames and the installed encoder."""
    backend = engine['id']
    codec = engine['codecs'][0]
    if mode == 'restore' and backend == 'vaapi' and engine.get('drm_vulkan_depths'):
        devices = drm_vulkan_devices(engine)
        shader = Path(__file__).parent / 'shaders' / 'sharpen-restoration.hook'
        vf = f'hwupload,libplacebo=w=256:h=256:format=nv12:downscaler=ewa_lanczos:custom_shader_path={shader},format=vulkan,hwmap=derive_device=vaapi,format=vaapi'
    elif mode == 'restore' and backend != 'vaapi':
        if not vulkan_available or engine.get('vulkan_route') == 'none':
            return {'state': 'not_tested', 'reason': 'Requiere libplacebo y acceso a Vulkan en esta GPU.'}
        devices = [*device_args(backend, engine), *vulkan_device_args(engine)]
        shader = Path(__file__).parent / 'shaders' / 'sharpen-restoration.hook'
        vf = f'format=nv12,hwupload,libplacebo=w=256:h=256:format=nv12:downscaler=ewa_lanczos:custom_shader_path={shader},hwdownload,format=nv12'
    else:
        devices = ['-init_hw_device', f"vaapi=enc:{engine.get('device', DEVICE)}"] if backend == 'vaapi' else device_args(backend, engine)
        devices += ['-filter_hw_device', 'enc']
        scaler = {'nvenc': 'scale_cuda=w=256:h=256:interp_algo=lanczos', 'qsv': 'scale_qsv=w=256:h=256:mode=hq', 'vaapi': 'scale_vaapi=w=256:h=256:mode=hq'}[backend]
        vf = ('hwupload=extra_hw_frames=16,' if backend == 'qsv' else 'hwupload,') + scaler
        if mode == 'restore':
            vf += ',sharpness_vaapi=sharpness=48'
    run([FFMPEG, '-hide_banner', '-v', 'error', '-xerror', '-noauto_conversion_filters', *devices, '-f', 'lavfi',
         '-i', 'color=size=512x512:rate=25,format=nv12', '-vf', vf, '-frames:v', '2',
         *encoder_args(backend, codec, 24, engine), '-f', 'null', '-'], timeout=20)
    return capabilities.supported('Reescalado real 512×512 → 256×256 y codificación GPU verificados.')


def probe_hdr(engine, tone_map=False, output_depth=None):
    """Four generated gray frames: test metadata round-trip, not image quality/4K."""
    asset = Path(__file__).parent / 'probes' / 'hdr10.mkv'
    if not asset.is_file():
        raise ValueError('Falta el patrón HDR10 de comprobación')
    with tempfile.TemporaryDirectory(prefix='hwencoderx-probe-') as directory:
        source, target = asset, Path(directory)/'output.mkv'
        info = probe(source)
        if info.get('hdr') != 'HDR10' or info.get('bit_depth') != 10 or info.get('color_primaries') != 'bt2020' or info.get('color_space') != 'bt2020nc' or not info.get('mastering_display') or not info.get('content_light'):
            raise ValueError('Patrón HDR inválido o sin señalización y metadatos estáticos verificables')
        test_engine = {**engine, 'hdr_static_metadata': True, 'hdr_enabled': True}
        settings = {'codec': 'hevc', 'container': 'mkv', 'color': 'sdr' if tone_map else 'preserve',
                    'bit_depth': str(output_depth or (8 if tone_map else 10)), 'quality_mode': 'manual', 'quality': 23,
                    'resolution': 'original', 'denoise': False, 'deinterlace': False,
                    'backend': engine['id'], 'gpu': gpu_id(engine)}
        args, _ = plan(source, target, info, settings, {'backends': [test_engine], 'libplacebo': tone_map})
        run(args, timeout=25)
        verified = verify_output(info, target, 'hevc', settings)
        if verified.get('bit_depth') != int(settings['bit_depth']):
            raise ValueError('La profundidad de salida no coincide con la prueba HDR.')
    return capabilities.supported(f'Ruta {engine["id"].upper()}: codificación y salida verificadas en este dispositivo.', scope=f'HEVC {info["width"]}×{info["height"]}, 25 FPS, 4 fotogramas; no valida resolución máxima ni perfiles DV')


def probe_hdr_repack(engine):
    asset = Path(__file__).parent / 'probes' / 'hybrid-hdr.mkv'
    if not asset.is_file() or not hdr.available():
        raise ValueError('Faltan las herramientas o el patrón de conservación HDR dinámica.')
    with tempfile.TemporaryDirectory(prefix='hwencoderx-hdr-probe-') as directory:
        folder = Path(directory)
        encoded, target = folder / 'encoded.mkv', folder / 'output.mkv'
        info = probe(asset)
        if info.get('dv_profile') != 8 or not info.get('hdr10plus') or not info.get('mastering_display'):
            raise ValueError('Patrón híbrido HDR inválido.')
        test_engine = {**engine, 'hdr_repack_verified': True}
        settings = {'codec': 'hevc', 'container': 'mkv', 'color': 'preserve', 'bit_depth': '10',
                    'quality_mode': 'manual', 'quality': 23, 'resolution': 'original',
                    'denoise': False, 'deinterlace': False, 'backend': engine['id'], 'gpu': gpu_id(engine)}
        gpu = {'backends': [test_engine], 'libplacebo': False}
        args, _ = plan(asset, encoded, info, settings, gpu)
        run(args, timeout=30)
        runner = lambda args, timeout=30: hdr.tool_run(args, timeout=min(timeout, 30))
        metadata = hdr.extract(asset, info, folder, runner)
        hdr.rebuild(asset, encoded, target, info, metadata, folder, runner)
        verify_output(info, target, 'hevc', {**settings, '_hdr_repacked': True})
    return capabilities.supported('DV 8.1 y HDR10+ verificados juntos, RPU, metadatos estáticos y secuencia de fotogramas conservados.',
                                  scope='HEVC 256×256, 25 FPS, 4 fotogramas; sin capa de mejora')


def probe_tone_mapping(engine, cuda_available, vulkan_available, opencl_available=False):
    """Probe the native tone mapper at both depths, then the Vulkan alternative."""
    engine['cuda_tonemap_depths'] = []
    engine['opencl_tonemap_depths'] = []
    engine['drm_vulkan_depths'] = []
    native = None
    if engine['id'] == 'nvenc' and cuda_available:
        native = 'cuda'
    elif engine['id'] == 'qsv' and opencl_available:
        native = 'opencl'
    elif engine['id'] == 'vaapi' and vulkan_available and engine.get('vendor') != 'Intel':
        native = 'drm_vulkan'
    depth_key = 'drm_vulkan_depths' if native == 'drm_vulkan' else f'{native}_tonemap_depths'
    depths = engine[depth_key] if native else []
    checks = []
    if native:
        for bits in (8, 10):
            try:
                check = probe_hdr({**engine, depth_key: [bits]}, tone_map=True, output_depth=bits)
            except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
                check = capabilities.failure(exc)
            checks.append(check)
            if check['state'] == 'supported':
                depths.append(bits)
    if depths == [8, 10]:
        label = {'cuda': 'CUDA', 'opencl': 'OpenCL', 'drm_vulkan': 'VAAPI / Vulkan (DRM PRIME)'}[native]
        detail = 'con superficies VAAPI y QSV en GPU' if native == 'opencl' else 'sin transferir fotogramas a RAM'
        return capabilities.supported(f'{label}: salida SDR de 8 y 10 bits verificada {detail}.',
                                      scope=checks[0].get('scope', 'Patrón HDR10 de prueba'))
    if vulkan_available and engine['id'] != 'vaapi':
        try:
            check = probe_hdr({**engine, 'cuda_tonemap_depths': [], 'opencl_tonemap_depths': []}, tone_map=True)
        except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
            check = capabilities.failure(exc)
        checks.append(check)
        if check['state'] == 'supported':
            return check
    if depths:
        label = {'cuda': 'CUDA', 'opencl': 'OpenCL', 'drm_vulkan': 'VAAPI / Vulkan (DRM PRIME)'}[native]
        return capabilities.supported(f'{label}: salida SDR comprobada a ' + ', '.join(map(str, depths)) + ' bits.',
                                      scope='Patrón HDR10 de prueba')
    return checks[-1] if checks else {'state': 'not_tested', 'reason': 'No hay un filtro de tone mapping disponible.'}


def detect_gpu(report=None):
    """Probe each physical GPU, grouping QSV/VAAPI of the same card as one slot."""
    result = {'ready': False, 'backends': [], 'error': '', 'libplacebo': False,
              'ffmpeg_version': None, 'checked_at': None, 'device_count': 0, 'diagnostics': []}
    samples_dir = None
    def step(engine, key, label, check):
        if report is not None:
            report({'id': f'{gpu_id(engine)}:{engine["id"]}:{key}' if engine else key,
                    'device': engine['name'] if engine else 'Sistema',
                    'gpu_id': gpu_id(engine) if engine else '',
                    'backend': engine['id'].upper() if engine else '', 'label': label,
                    'state': check['state'], 'reason': check.get('reason', '')})

    def test(engine, key, label, probe_call, reason=None):
        step(engine, key, label, {'state': 'running'})
        try:
            result = probe_call()
            check = capabilities.supported(reason) if reason else result
        except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
            check = capabilities.failure(exc)
        step(engine, key, label, check)
        return check

    step(None, 'inventory', 'Detectar GPU, FFmpeg y filtros', {'state': 'running'})
    try:
        try:
            result['ffmpeg_version'] = run([FFMPEG, '-version']).splitlines()[0].split(' Copyright')[0]
        except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
            pass
        filters = run([FFMPEG, '-hide_banner', '-filters'])
        result['libplacebo'] = 'libplacebo' in filters
        result['tonemap_cuda'] = 'tonemap_cuda' in filters
        result['tonemap_opencl'] = 'tonemap_opencl' in filters
        notices = []
        devices = hardware.inventory(timeout=hardware.DETECTION_TIMEOUT, errors=notices)['devices']
        devices = hardware.nvidia_cards(devices)
        if not any(device['vendor'] == 'NVIDIA' for device in devices):
            notices = []
        targets = []
        for device in devices:
            physical = 'pci:' + device['pci_bus'] if device.get('pci_bus') else device['device']
            common = {'gpu_id': physical, 'name': device['name'], 'pci_bus': device.get('pci_bus'),
                      'vendor': device['vendor'], 'device': device['device'],
                      'driver':device.get('driver'), 'driver_version':device.get('driver_version'),
                      'device_id':device.get('device_id')}
            if device['vendor'] == 'NVIDIA' and 'cuda_index' in device:
                targets.append({**common, 'id': 'nvenc', 'gpu_index': device['cuda_index']})
            if device['vendor'] == 'Intel':
                targets.extend([{**common, 'id': 'qsv'}, {**common, 'id': 'vaapi'}])
            elif device['vendor'] == 'AMD':
                targets.append({**common, 'id': 'vaapi'})
        if not targets:
            # Still provide real probes when PCI identity/NVML tools are unavailable.
            targets = [{'id': 'nvenc', 'gpu_index': 0, 'gpu_id': 'cuda:0', 'name': 'NVIDIA GPU'},
                       {'id': 'qsv', 'device': DEVICE, 'gpu_id': 'drm:' + DEVICE, 'name': 'Intel GPU'},
                       {'id': 'vaapi', 'device': DEVICE, 'gpu_id': 'drm:' + DEVICE, 'name': 'VAAPI GPU'}]
        targets.sort(key=lambda e: {'nvenc': 0, 'qsv': 1, 'vaapi': 2}[e['id']])
        if report is not None:
            report({'total': 1 + len(targets) * (len(CODECS) + sum(codec != 'h264' for codec in CODECS) + 7)
                              + sum(e['id'] == 'nvenc' for e in targets)})
        step(None, 'inventory', 'Detectar GPU, FFmpeg y filtros', capabilities.supported(
            f'{len(devices)} dispositivo(s) identificado(s) · libplacebo {"disponible" if result["libplacebo"] else "no disponible"}.'
            + (f' {notices[0]} La GPU NVIDIA se comprueba directamente.' if notices else '')))
        samples_dir = tempfile.TemporaryDirectory(prefix='hx-decode-')
        samples = generate_decode_samples(samples_dir.name)
        for engine in targets:
            codecs = []
            pixel_formats = {}
            checks = {}
            for codec, label in CODECS.items():
                encode_key = 'encode_' + codec
                checks[encode_key] = test(engine, encode_key, f'{label} · 8 bits',
                                          lambda: probe_engine(engine, codec), 'Prueba real de codificación de 8 bits superada.')
                if checks[encode_key]['state'] == 'supported':
                    codecs.append(codec)
                    pixel_formats[codec] = ['nv12']
                if codec != 'h264':
                    depth_key = 'depth10_' + codec
                    if codec in codecs:
                        checks[depth_key] = test(engine, depth_key, f'{label} · 10 bits',
                                                 lambda: probe_engine(engine, codec, 'p010le'), 'Prueba real de codificación de 10 bits superada.')
                        if checks[depth_key]['state'] == 'supported':
                            pixel_formats[codec].append('p010le')
                    else:
                        step(engine, depth_key, f'{label} · 10 bits', {'state': 'not_tested', 'reason': 'Requiere codificación de 8 bits operativa.'})
            engine = {**engine, 'codecs': codecs, 'pixel_formats': pixel_formats, 'checks': checks}
            if codecs and engine['id'] != 'vaapi':
                engine['vulkan_route'] = select_vulkan(engine, targets) if result['libplacebo'] else 'none'
            checks['decode'] = test(engine, 'decode', 'Decodificación de vídeo', lambda: probe_decoding(engine, samples))
            if engine['id'] == 'nvenc':
                checks['nvenc_motion'] = test(engine, 'nvenc_motion', 'Calidad de movimiento NVENC', lambda: probe_nvenc_motion(engine))
            if codecs:
                checks['bitrate_control'] = test(engine, 'bitrate_control', 'Control de bitrate variable (VBR)', lambda: probe_bitrate_formats(engine))
            else:
                engine['bitrate_formats'] = {}
                engine['capped_quality_formats'] = {}
                checks['bitrate_control'] = {'state': 'not_tested', 'reason': 'Requiere codificador operativo.'}
                step(engine, 'bitrate_control', 'Control de bitrate variable (VBR)', checks['bitrate_control'])
            hdr_static = False
            hdr_enabled = False
            checks['hdr_static'] = {'state': 'not_tested', 'reason': 'Requiere HEVC de 10 bits operativo en este dispositivo.'}
            checks['tone_mapping'] = {'state': 'not_tested', 'reason': 'Requiere HEVC de 10 bits y tone mapping CUDA, OpenCL o Vulkan operativo.'}
            if 'p010le' in pixel_formats.get('hevc', []):
                checks['hdr_static'] = test(engine, 'hdr_static', 'Conservar HDR10 estático', lambda: probe_hdr(engine))
                hdr_static = checks['hdr_static']['state'] == 'supported'
                if (engine['id'] != 'vaapi' or engine.get('vendor') != 'Intel') and (result['libplacebo'] or engine['id'] == 'nvenc' and result['tonemap_cuda'] or engine['id'] == 'qsv' and result['tonemap_opencl']):
                    checks['tone_mapping'] = test(engine, 'tone_mapping', 'HDR10 → SDR en GPU', lambda: probe_tone_mapping(engine, result['tonemap_cuda'], result['libplacebo'], result['tonemap_opencl']))
                    hdr_enabled = checks['tone_mapping']['state'] == 'supported'
                else:
                    step(engine, 'tone_mapping', 'HDR10 → SDR en GPU', checks['tone_mapping'])
            else:
                step(engine, 'hdr_static', 'Conservar HDR10 estático', checks['hdr_static'])
                step(engine, 'tone_mapping', 'HDR10 → SDR en GPU', checks['tone_mapping'])
            engine['optimized_filters'] = True
            engine['scale_modes'] = ['fast']
            for mode, label in (('quality', 'Reescalado de alta calidad'), ('restore', 'Restauración de detalle')):
                key = 'scale_' + mode
                if codecs:
                    checks[key] = test(engine, key, label, lambda: probe_scaling(engine, mode, result['libplacebo']))
                    if checks[key]['state'] == 'supported':
                        engine['scale_modes'].append(mode)
                else:
                    checks[key] = {'state': 'not_tested', 'reason': 'Requiere un codificador operativo.'}
                    step(engine, key, label, checks[key])
            if 'p010le' in pixel_formats.get('hevc', []) and hdr.available():
                checks['dv_preserve'] = test(engine, 'dv_preserve', 'Conservar Dolby Vision 8.1 + HDR10+', lambda: probe_hdr_repack(engine))
            else:
                checks['dv_preserve'] = {'state': 'not_implemented', 'reason': 'Requiere HEVC de 10 bits y herramientas de metadatos HDR disponibles.'}
                step(engine, 'dv_preserve', 'Conservar Dolby Vision 8.1 + HDR10+', checks['dv_preserve'])
            engine.update(hdr_static_metadata=hdr_static, hdr_enabled=hdr_enabled,
                          hdr_repack_verified=checks['dv_preserve']['state'] == 'supported')
            result['diagnostics'].append(engine)
            if codecs:
                result['backends'].append(engine)
        result['device_count'] = len({gpu_id(e) for e in result['backends']})
        result['ready'] = bool(result['backends'])
        if not result['ready']:
            result['error'] = 'No hay un codificador GPU operativo. Comprueba FFmpeg, drivers y permisos del dispositivo.'
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        result['error'] = f'No se puede comprobar la GPU: {exc}'
        if report is not None:
            report({'total': 1})
        step(None, 'inventory', 'Detectar GPU, FFmpeg y filtros', {'state': 'failed', 'reason': result['error']})
    finally:
        if samples_dir is not None:
            samples_dir.cleanup()
    result['checked_at'] = time.time()
    return result


def drm_vulkan_devices(engine):
    return ['-init_hw_device', f"drm=dr:{engine.get('device', DEVICE)}",
            '-init_hw_device', 'vaapi=enc@dr', '-init_hw_device', 'vulkan=tone@dr',
            '-filter_hw_device', 'tone']


def placebo_options(settings, image, size_options, pixel_format, high_quality, tone, restore, luma_only=False):
    options = [size_options, f'format={pixel_format}']
    if high_quality:
        options += ['downscaler=ewa_lanczos']
    if tone:
        mapping = settings.get('tone_mapping', 'bt.2390')
        if mapping not in ('bt.2390', 'mobius', 'reinhard'):
            raise ValueError('Método de tone mapping no permitido')
        options += [f'tonemapping={mapping}', 'colorspace=bt709', 'color_primaries=bt709', 'color_trc=bt709', 'range=tv', 'apply_dolbyvision=true']
    if image != {'brightness': 0, 'contrast': 1, 'saturation': 1, 'gamma': 1}:
        options += [f'{key}={value}' for key, value in image.items()]
    sharpen = settings.get('sharpen', 'off')
    if restore or sharpen != 'off':
        shader_name = f'sharpen-{sharpen if sharpen != "off" else "restoration"}'
        if luma_only and sharpen != 'off':
            shader_name += '-luma'
        shader = Path(__file__).parent / 'shaders' / (shader_name + '.hook')
        options += [f'custom_shader_path={shader}']
    if luma_only:
        options += ['upscaler=none', 'downscaler=none', 'peak_detect=false', 'contrast_recovery=0', 'dithering=none']
    return 'libplacebo=' + ':'.join(options)


def vulkan_device_args(engine, route=None):
    """Open the same card in Vulkan. The route is chosen in the GPU check."""
    route = route or engine.get('vulkan_route', 'derived')
    if route == 'derived' and engine['id'] == 'nvenc':
        # FFmpeg compares the UUID of the CUDA device opened as "enc".
        device = ['-init_hw_device', 'vulkan=tone@enc']
    elif route == 'derived':
        # The render node number identifies one card among identical models.
        device = ['-init_hw_device', f"drm=card:{engine.get('device', DEVICE)}", '-init_hw_device', 'vulkan=tone@card']
    elif route == 'name':
        default = (engine.get('name') or 'NVIDIA') if engine['id'] == 'nvenc' else 'Intel'
        device = ['-init_hw_device', f"vulkan=tone:{os.getenv('VULKAN_DEVICE') or default}"]
    else:
        raise ValueError('Este filtro requiere Vulkan en la GPU seleccionada.')
    return [*device, '-filter_hw_device', 'tone']


def shares_vulkan_name(engine, targets):
    """FFmpeg takes the first Vulkan device whose name contains the given text."""
    return any(other.get('vendor') == engine.get('vendor') and gpu_id(other) != gpu_id(engine)
               and (engine['id'] != 'nvenc' or engine.get('name', '') in other.get('name', '')) for other in targets)


def select_vulkan(engine, targets):
    """Keep the first route that runs a Vulkan filter on this card, or none."""
    routes = ['derived']
    if os.getenv('VULKAN_DEVICE') or not shares_vulkan_name(engine, targets):
        routes.append('name')
    for route in routes:
        try:
            run([FFMPEG, '-hide_banner', '-v', 'error', '-nostdin', *device_args(engine['id'], engine),
                 *vulkan_device_args(engine, route), '-f', 'lavfi', '-i', 'color=size=256x256:rate=25,format=nv12',
                 '-vf', 'hwupload,libplacebo=w=128:h=128:format=nv12,hwdownload,format=nv12',
                 '-frames:v', '2', '-f', 'null', '-'], timeout=20)
            return route
        except (OSError, ValueError, subprocess.TimeoutExpired):
            continue
    return 'none'


def native_prefilters(settings, acceleration, source_format, *, vaapi_mode='motion_adaptive'):
    filters = []
    mode = 'all' if settings.get('deinterlace_mode') == 'all' else 'interlaced'
    strength = settings.get('denoise_strength', 'light')
    if acceleration == 'cuda':
        if settings['deinterlace']:
            filters.append(f'bwdif_cuda=mode=send_frame:parity=auto:deint={mode}')
        if settings['denoise'] and source_format == 'nv12':
            sigma = {'light': 2, 'medium': 4, 'strong': 6}[strength]
            filters.append(f'bilateral_cuda=sigmaS={sigma}:sigmaR={sigma*2}')
    elif acceleration == 'vaapi':
        if settings['deinterlace']:
            filters.append(f'deinterlace_vaapi=mode={vaapi_mode}:rate=frame:auto={int(mode != "all")}')
        if settings['denoise']:
            level = {'light': 12, 'medium': 24, 'strong': 36}[strength]
            filters.append(f'denoise_vaapi=denoise={level}')
    return filters


def bilateral_shader(settings):
    strength = settings.get('denoise_strength', 'light')
    return Path(__file__).parent / 'shaders' / f'denoise-{strength}.hook'


def placebo_bilateral(settings, pixel_format):
    return (f'libplacebo=w=iw:h=ih:format={pixel_format}:custom_shader_path={bilateral_shader(settings)}'
            ':upscaler=none:downscaler=none:peak_detect=false:contrast_recovery=0:dithering=none')


def plan(source, target, info, settings, gpu):
    settings = profiles.effective(settings, info)
    target_color = output.color(info, settings)
    if settings.get('resolution') == 'auto':
        raise ValueError('La resolución automática debe resolverse mediante el análisis perceptual')
    container = output.validate_container(info, settings)
    available = compatible_engines(settings, gpu, info)
    if not available:
        raise ValueError(incompatibility_reason(settings, gpu, info) + ' No se permite CPU como alternativa.')
    engine = available[0]
    backend = engine['id']
    # Intel's adaptive filter drops the first picture of field-coded AVC.
    vaapi_mode = 'bob' if backend == 'qsv' and settings['deinterlace'] and hdr.interlaced_avc(info) else 'motion_adaptive'
    resolved = quality.resolve(settings, info, engine)
    pixel_format = resolved['pixel_format']
    # DV 7 FEL requires enhancement-layer reconstruction; do not silently discard it.
    if info['dv_profile'] == -1:
        raise ValueError('Se detectó RPU Dolby Vision sin configuración de perfil. Usa el original con dvcC; se bloquea para evitar colores incorrectos.')
    if info['dv_profile'] is not None and info['dv_profile'] not in (5, 8):
        raise ValueError(f"Dolby Vision perfil {info['dv_profile']}: conversión bloqueada; no hay ruta validada para su capa de mejora.")
    image = {key: settings.get(key, default) for key, default in (('brightness', 0), ('contrast', 1), ('saturation', 1), ('gamma', 1))}
    image_changed = image != {'brightness': 0, 'contrast': 1, 'saturation': 1, 'gamma': 1}
    tone = info['hdr'] != 'SDR' and target_color == 'SDR'
    scale_mode = quality.scaling_mode(settings, info, engine)
    restore = scale_mode == 'restore'
    advanced = settings['deinterlace'] or settings['denoise'] or settings.get('sharpen', 'off') != 'off' or image_changed or restore
    high_quality_scale = scale_mode in ('quality', 'restore')
    native_scale_option = ':interp_algo=lanczos' if backend == 'nvenc' and high_quality_scale else ':mode=hq' if backend in ('qsv', 'vaapi') and high_quality_scale else ''
    optimized = engine.get('optimized_filters', False)
    source_format = {8: 'nv12', 10: 'p010le', 12: 'p016le'}.get(info.get('bit_depth', 10 if tone else 8))
    native_cuda_tone = tone and settings.get('preview_tone_backend', 'cuda') == 'cuda' and backend == 'nvenc' and (not advanced or optimized) and resolved['bit_depth'] in engine.get('cuda_tonemap_depths', [])
    native_opencl_tone = tone and settings.get('preview_tone_backend', 'opencl') == 'opencl' and backend == 'qsv' and (not advanced or optimized and image['gamma'] == 1) and resolved['bit_depth'] in engine.get('opencl_tonemap_depths', [])
    cuda_filters = backend == 'nvenc' and optimized and advanced and (not tone or native_cuda_tone)
    intel_filters = backend == 'qsv' and optimized and advanced and image['gamma'] == 1 and (not tone or native_opencl_tone)
    intel_opencl = native_opencl_tone or intel_filters and (restore or settings.get('sharpen', 'off') != 'off')
    drm_filter_required = restore or settings.get('sharpen', 'off') != 'off' or image['gamma'] != 1
    drm_route = backend == 'vaapi' and resolved['bit_depth'] in engine.get('drm_vulkan_depths', []) and (tone or drm_filter_required or advanced and engine.get('drm_filter_fallback'))
    drm_bridge = drm_route and engine.get('drm_filter_bridge', False)
    drm_denoise = drm_route and engine.get('drm_vulkan_denoise', False)
    # Intel VAAPI retains Dolby Vision side data that QSV may omit.
    intel_dolby = backend == 'qsv' and info.get('hdr') == 'Dolby Vision' and target_color == 'SDR'
    intel_vaapi = intel_dolby or native_opencl_tone or intel_filters
    if intel_vaapi:
        hardware_device = ['-init_hw_device', f"vaapi=decode:{engine.get('device', DEVICE)}", '-init_hw_device', 'qsv=enc@decode']
    elif drm_route:
        hardware_device = drm_vulkan_devices(engine)
    elif backend == 'vaapi':
        hardware_device = ['-init_hw_device', f"vaapi=enc:{engine.get('device', DEVICE)}"]
    else:
        hardware_device = device_args(backend, engine)
    if intel_opencl:
        hardware_device += ['-init_hw_device', 'opencl=ocl@decode', '-filter_hw_device', 'enc']
    acceleration = 'vaapi' if intel_vaapi else 'cuda' if backend == 'nvenc' else backend
    decoder_device = 'decode' if intel_vaapi else 'enc'
    args = [FFMPEG, '-hide_banner', '-v', 'error', '-xerror', '-nostdin', '-n', '-noauto_conversion_filters',
            '-filter_threads', '1', '-threads', '2', *hardware_device,
            '-hwaccel', acceleration, '-hwaccel_device', decoder_device, '-hwaccel_output_format', acceleration]
    filters = []
    bounds = {'2160': (3840, 2160), '1440': (2560, 1440), '1080': (1920, 1080), '720': (1280, 720)}
    width, height = bounds.get(settings['resolution'], (None, None))
    if width and height:
        scale_factor = f'min(1,min({width}/iw,{height}/ih))'
        size_options = f"w='trunc(iw*{scale_factor}/2)*2':h='trunc(ih*{scale_factor}/2)*2'"
    else:
        size_options = 'w=iw:h=ih'
    if tone and settings.get('preview_tone_backend') in ('cuda', 'opencl') and not (native_cuda_tone or native_opencl_tone):
        raise ValueError('La ruta de tone mapping seleccionada en la muestra ya no está disponible.')
    if native_cuda_tone or native_opencl_tone or cuda_filters or intel_filters:
        mapping = settings.get('tone_mapping', 'bt.2390')
        if mapping not in ('bt.2390', 'mobius', 'reinhard'):
            raise ValueError('Método de tone mapping no permitido')
        mapping = 'bt2390' if mapping == 'bt.2390' else mapping
        options = f'format={pixel_format}:p=bt709:t=bt709:m=bt709:tonemap={mapping}:range=tv:apply_dovi=true'
        if cuda_filters or intel_filters:
            filters += native_prefilters(settings, acceleration, source_format, vaapi_mode=vaapi_mode)
        if acceleration == 'cuda':
            filters += [f'scale_cuda={size_options}:format={"p010le" if tone else pixel_format}{native_scale_option}']
            if native_cuda_tone:
                filters += [f'tonemap_cuda={options}']
            post_denoise = settings['denoise'] and source_format != 'nv12'
            if cuda_filters and (image_changed or restore or settings.get('sharpen', 'off') != 'off' or post_denoise):
                if not gpu.get('libplacebo'):
                    raise ValueError('Este filtro requiere Vulkan en la GPU seleccionada.')
                args += vulkan_device_args(engine)
                filters += ['hwdownload', f'format={pixel_format}', 'hwupload']
                if post_denoise:
                    filters += [placebo_bilateral(settings, pixel_format)]
                if image_changed or restore or settings.get('sharpen', 'off') != 'off':
                    filters += [placebo_options(settings, image, 'w=iw:h=ih', pixel_format, False, False, restore,
                                               luma_only=target_color == 'SDR' and not image_changed and not restore)]
                filters += ['hwdownload', f'format={pixel_format}']
        else:
            filters += [f'scale_vaapi={size_options}:format={"p010le" if tone else pixel_format}{native_scale_option}']
            if intel_opencl:
                filters += ['hwmap=derive_device=opencl:mode=read']
                if native_opencl_tone:
                    filters += [f'tonemap_opencl={options}']
                sharpen = settings.get('sharpen', 'off')
                if restore or sharpen != 'off':
                    amount = 0.5 if sharpen == 'medium' else 0.25
                    filters += [f'unsharp_opencl=luma_msize_x=3:luma_msize_y=3:luma_amount={amount}:chroma_amount=0']
                mapped_device = 'vaapi' if image_changed else 'qsv'
                filters += [f'hwmap=derive_device={mapped_device}:mode=write:reverse=1:extra_hw_frames=16', f'format={mapped_device}']
            if image_changed:
                filters += [f"procamp_vaapi=b={image['brightness']*100}:c={image['contrast']}:s={image['saturation']}"]
            if image_changed or not intel_opencl:
                filters += ['hwmap=derive_device=qsv', 'format=qsv']
    elif drm_route:
        if drm_bridge:
            # Fallback for VAAPI drivers without a requested VPP filter: process
            # that operation in Vulkan, while decoding and encoding in VAAPI.
            filters += ['hwdownload', f'format={source_format}', 'hwupload']
            if settings['deinterlace']:
                mode = 'all' if settings.get('deinterlace_mode') == 'all' else 'interlaced'
                filters += [f'bwdif_vulkan=mode=send_frame:parity=auto:deint={mode}']
        else:
            filters += native_prefilters({**settings, 'denoise': settings['denoise'] and not drm_denoise}, acceleration, source_format)
            filters += ['hwmap=derive_device=drm', 'format=drm_prime']
        if (drm_bridge or drm_denoise) and settings['denoise']:
            # Apply noise reduction after resizing, then restore detail if requested.
            filters += [placebo_options({**settings, 'sharpen': 'off'}, image, size_options, pixel_format, high_quality_scale, tone, False),
                        placebo_bilateral(settings, pixel_format)]
            if restore or settings.get('sharpen', 'off') != 'off':
                filters += [placebo_options(settings, {'brightness': 0, 'contrast': 1, 'saturation': 1, 'gamma': 1},
                                           'w=iw:h=ih', pixel_format, False, False, restore)]
        else:
            filters += [placebo_options(settings, image, size_options, pixel_format, high_quality_scale, tone, restore)]
        if drm_bridge:
            filters += ['hwdownload', f'format={pixel_format}', 'hwupload=derive_device=vaapi']
        else:
            filters += ['format=vulkan', 'hwmap=derive_device=vaapi', 'format=vaapi']
    elif tone or (advanced and backend != 'vaapi'):
        if backend == 'vaapi':
            raise ValueError('La conversión HDR a SDR no tiene una ruta Vulkan/VAAPI de GPU completa validada en este dispositivo.')
        if not gpu.get('libplacebo'):
            raise ValueError('Los filtros de este perfil requieren libplacebo y Vulkan en la GPU seleccionada.')
        args += vulkan_device_args(engine)
        if source_format is None:
            raise ValueError('La profundidad de la fuente no tiene una transferencia GPU validada.')
        # The download/upload pair transfers already decoded frames between device APIs.
        # All image processing takes place in Vulkan, with automatic software filters disabled.
        mode = 'all' if settings.get('deinterlace_mode') == 'all' else 'interlaced'
        strength = settings.get('denoise_strength', 'light')
        native_denoise = {'light': 12, 'medium': 24, 'strong': 36}[strength]
        vulkan_denoise = False
        if acceleration == 'cuda':
            if settings['deinterlace'] and source_format == 'nv12':
                filters += [f'bwdif_cuda=mode=send_frame:parity=auto:deint={mode}']
            if settings['denoise']:
                if source_format == 'nv12':
                    sigma = {'light': 2, 'medium': 4, 'strong': 6}[strength]
                    filters += [f'bilateral_cuda=sigmaS={sigma}:sigmaR={sigma*2}']
                else:
                    vulkan_denoise = True
        elif acceleration == 'vaapi':
            if settings['deinterlace']:
                filters += [f'deinterlace_vaapi=mode={vaapi_mode}:rate=frame:auto={int(mode != "all")}']
            if settings['denoise']:
                filters += [f'denoise_vaapi=denoise={native_denoise}']
        elif settings['denoise']:
            filters += [f'vpp_qsv=denoise={native_denoise}']
        filters += ['hwdownload', f'format={source_format}', 'hwupload']
        if settings['deinterlace'] and (acceleration == 'qsv' or (acceleration == 'cuda' and source_format != 'nv12')):
            filters += [f'bwdif_vulkan=mode=send_frame:parity=auto:deint={mode}']
        filters += [placebo_options(settings, image, size_options, pixel_format, high_quality_scale, tone, restore)]
        if vulkan_denoise:
            # Run the compute denoiser after resizing; reduce workgroup parallelism on older GPUs.
            filters += [placebo_bilateral(settings, pixel_format)]
        filters += ['hwdownload', f'format={pixel_format}']
    else:
        if backend == 'vaapi':
            if image['gamma'] != 1:
                raise ValueError('El ajuste de medios tonos requiere una ruta Vulkan validada; no se aplicará un filtro de CPU.')
            if settings['deinterlace']:
                auto = 0 if settings.get('deinterlace_mode') == 'all' else 1
                filters += [f'deinterlace_vaapi=mode={vaapi_mode}:rate=frame:auto={auto}']
            if settings['denoise']:
                level = {'light': 12, 'medium': 24, 'strong': 36}[settings.get('denoise_strength', 'light')]
                filters += [f'denoise_vaapi=denoise={level}']
            if settings.get('sharpen', 'off') != 'off':
                level = {'light': 48, 'medium': 56}[settings['sharpen']]
                filters += [f'sharpness_vaapi=sharpness={level}']
            if image_changed:
                filters += [f"procamp_vaapi=b={image['brightness']*100}:c={image['contrast']}:s={image['saturation']}"]
        filters += [f'scale_{acceleration}={size_options}:format={pixel_format}{native_scale_option}']
        if restore and backend == 'vaapi' and settings.get('sharpen', 'off') == 'off':
            filters += ['sharpness_vaapi=sharpness=48']
    if backend == 'qsv' and not engine.get('qsv_no_b_frames'):
        filters.insert(0, FRAME_CLOCK)
    if target_color != 'SDR':
        # Only metadata is changed here; decoded video surfaces remain on the device.
        filters += ['sidedata=mode=delete:type=DOVI_RPU_BUFFER', 'sidedata=mode=delete:type=DOVI_METADATA', 'sidedata=mode=delete:type=DYNAMIC_HDR_PLUS']
    if settings.get('sample_start'):
        args += seek_args(info, settings['sample_start'])
    preview = bool(settings.get('preview_group'))
    # Quick Sync gives a picture without a time the next one of the frame clock, which closes the gaps of an AVI.
    # The specifier keeps this filter apart from '-bsf:v', the one of the output.
    timed = ['-bsf:v:0', 'dts2pts'] if backend == 'qsv' and avi_h264(info) and not tracks.reordered(info) else []
    if info.get('frame_clock'):
        # Keep the first time only. FFmpeg gives the other pictures the following ones.
        timed = ['-bsf:v:0', 'setts=' + ':'.join(
            rf'{key}=if(ld(0)\,NOPTS\,st(0\,1-eq({key.upper()}\,NOPTS))*0+{key.upper()})' for key in ('pts', 'dts'))]
    args += [*input_args(info), *timed, '-i', str(source), '-map', f"0:{info['video_index']}", *([] if preview else tracks.mapping(info, settings)),
             '-map_metadata', '-1' if preview else '0', '-map_chapters', '-1' if preview else '0', '-vf', ','.join(filters),
             *encoder_args(backend, settings['codec'], resolved.get('value'), engine, resolved.get('bitrate'), resolved.get('maxrate') or resolved.get('cq_maxrate'), resolved.get('bufsize'), resolved.get('rate_control'), resolved['pixel_format']), '-c:a', 'copy', '-c:s', 'copy',
             *([] if preview else tracks.codec_args(info, settings) + tracks.disposition_args(info, settings))]
    if preview:
        args += ['-an', '-sn', '-dn']
    elif container == 'mkv' and any(s['codec_type'] == 'attachment' for s in info.get('streams', [])):
        args += ['-map', '0:t?', '-c:t', 'copy']
    # Every picture keeps its time. Quick Sync uses the frame clock unless the rate varies.
    args += ['-fps_mode', 'passthrough']
    if backend != 'qsv' or engine.get('qsv_no_b_frames'):
        args += ['-enc_time_base', 'demux']
    if info['hdr'] != 'SDR' and target_color == 'SDR':
        args += ['-color_primaries', 'bt709', '-color_trc', 'bt709', '-colorspace', 'bt709', '-color_range', 'tv']
        # Some QSV drivers omit transfer/primaries VUI despite encoder options.
        # Set them in the bitstream and verify again before publication.
        if settings['codec'] in ('hevc', 'h264'):
            args += ['-bsf:v', settings['codec'] + '_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1:video_full_range_flag=0']
        elif settings['codec'] == 'av1':
            args += ['-bsf:v', 'av1_metadata=color_primaries=1:transfer_characteristics=1:matrix_coefficients=1:color_range=tv']
    if target_color != 'SDR' and profiles.operation(settings) != 'copy':
        transfer = 'arib-std-b67' if target_color == 'HLG' else 'smpte2084'
        hdr_range = info.get('color_range') if info.get('color_range') in ('pc', 'tv') else 'tv'
        full_range = 1 if hdr_range == 'pc' else 0
        args += ['-color_primaries', 'bt2020', '-color_trc', transfer, '-colorspace', 'bt2020nc', '-color_range', hdr_range]
        trc = 18 if target_color == 'HLG' else 16
        args += ['-bsf:v', f'hevc_metadata=colour_primaries=9:transfer_characteristics={trc}:matrix_coefficients=9:video_full_range_flag={full_range}']
    if container == 'mkv':
        args += ['-default_mode', 'passthrough']
    if container == 'mp4':
        args += ['-movflags', '+faststart']
        if settings['codec'] == 'hevc':
            args += ['-tag:v', 'hvc1']
    if settings.get('sample_seconds'):
        args += ['-t', str(settings['sample_seconds'])]
    args += ['-progress', 'pipe:1', '-nostats', '-f', 'matroska' if container == 'mkv' else 'mp4', str(target)]
    return args, backend


def probe_gpu_plan(args, info, settings, engine, resolved):
    """Verify the complete hardware path on a few frames of the real input."""
    input_end = args.index('-i') + 2
    prefix = list(args[:input_end])
    settings = profiles.effective(settings, info)
    filters = args[args.index('-vf') + 1]
    dolby = info.get('hdr') == 'Dolby Vision' and settings.get('color', 'sdr') == 'sdr'
    if dolby:
        # Inspect side data before tone mapping, including native CUDA surfaces.
        marker = next((value for value in (',tonemap_cuda=', ',tonemap_opencl=', ',hwupload,', ',libplacebo=') if value in filters), None)
        if marker is None:
            raise ValueError('No se puede comprobar la conservación de metadatos Dolby Vision en esta ruta.')
        filters = filters.replace(marker, ',showinfo=checksum=0' + marker, 1)
        prefix[prefix.index('-v') + 1] = 'info'
    timing = [arg for option in ('-fps_mode', '-enc_time_base') if option in args
              for arg in (option, args[args.index(option) + 1])]
    probe_args = [*prefix, '-map', f"0:{info['video_index']}", '-vf', filters,
                  *encoder_args(engine['id'], settings['codec'], resolved.get('value'), engine, resolved.get('bitrate'), resolved.get('maxrate') or resolved.get('cq_maxrate'), resolved.get('bufsize'), resolved.get('rate_control'), resolved['pixel_format']),
                  *timing, '-an', '-sn', '-dn', '-frames:v', '4', '-f', 'null', '-']
    result = subprocess.run(probe_args, capture_output=True, text=True, timeout=30)
    if result.returncode:
        raise ValueError('La ruta completa de decodificación, filtros y codificación por GPU no supera la prueba. ' + result.stderr[-1200:])
    if dolby and 'Dolby Vision Metadata' not in result.stderr:
        raise ValueError('La decodificación GPU no proporciona los metadatos Dolby Vision necesarios para el tone mapping.')


class NoScene(ValueError):
    """The short scenes of a trial contain no picture."""


def probe_limited_rate(args, info, settings, engine, resolved):
    """Measure two short scenes before committing a long constrained encode."""
    duration = info.get('duration', 0)
    if not resolved.get('maxrate') or settings.get('sample_seconds') or duration < 10:
        return []
    fractions = (.15, .65) if duration >= 90 else (.25,)
    try:
        return probe_video_rates(args, info, fractions)
    except NoScene:
        # A recording can start long before its first keyframe. The limit is checked again in the whole result.
        return []


def probe_video_rates(args, info, fractions, runner=run):
    """Measure video-only clips with the actual GPU filters and encoder options."""
    duration = info['duration']
    prefix = list(args[:args.index('-i') + 2])
    video_options = args[args.index('-vf'):args.index('-c:a')]
    for option in ('-fps_mode', '-enc_time_base', '-color_primaries', '-color_trc',
                   '-colorspace', '-color_range', '-bsf:v'):
        if option in args:
            pos = args.index(option)
            video_options.extend(args[pos:pos+2])
    result = []
    with tempfile.TemporaryDirectory(prefix='hx-rate-probe-') as tmp:
        for index, fraction in enumerate(fractions):
            measured = None
            # A scene of a broadcast with few keyframes can end before its first picture. The start of the video has one.
            for start in (round(duration*fraction, 2), 0):
                probe_args = list(prefix)
                pos = probe_args.index('-i')
                probe_args[pos:pos] = ['-ss', str(start)] if start else []
                target = Path(tmp)/f'{index}-{start}.mkv'
                runner([*probe_args, '-map', f"0:{info['video_index']}", *video_options,
                        '-an', '-sn', '-dn', '-t', '6', '-f', 'matroska', str(target)], timeout=60)
                try:
                    measured = video_bitrate_from_packets(packet_stats(target, stream_index=0), {'video_index': 0, 'duration': 6})
                except ValueError:
                    continue
                if measured:
                    break
            if not measured:
                raise NoScene('No se pudo verificar el control de bitrate en una escena de prueba.')
            result.append(measured)
    return result


def plan_verified(source, target, info, settings, gpu, engine, resolved):
    settings = profiles.effective(settings, info)
    attempts = [(settings, engine)]
    if gpu.get('libplacebo'):
        if engine.get('drm_vulkan_depths'):
            if settings['denoise']:
                attempts.append((settings, {**engine, 'drm_filter_fallback': True, 'drm_vulkan_denoise': True}))
            elif info.get('hdr') == 'SDR' and not (settings.get('sharpen', 'off') != 'off' or settings.get('gamma', 1) != 1 or quality.scaling_mode(settings, info, engine) == 'restore'):
                attempts.append((settings, {**engine, 'drm_filter_fallback': True}))
            attempts.append((settings, {**engine, 'drm_filter_fallback': True, 'drm_filter_bridge': True}))
        elif not settings.get('preview_tone_backend') and (engine.get('optimized_filters') or engine.get('cuda_tonemap_depths') or engine.get('opencl_tonemap_depths')):
            attempts.append((settings, {**engine, 'optimized_filters': False, 'cuda_tonemap_depths': [], 'opencl_tonemap_depths': []}))
    if settings.get('scale_mode', 'auto') == 'auto' and quality.scaling_mode(settings, info, engine) == 'quality':
        attempts += [({**profile, 'scale_mode': 'fast'}, device) for profile, device in attempts.copy()]
    if engine['id'] == 'nvenc' and engine.get('nvenc_motion_formats'):
        attempts += [(profile, {**device, 'nvenc_motion_formats': {}, 'nvenc_motion_bitrate_formats': {}})
                     for profile, device in attempts.copy()]
    if engine['id'] == 'qsv' and engine.get('qsv_adaptive_bitrate_formats'):
        attempts += [(profile, {**device, 'qsv_adaptive_bitrate_formats': {}})
                     for profile, device in attempts.copy()]
    if engine['id'] == 'nvenc' and not settings.get('_fixed_perceptual') and quality.resolve(settings, info, engine).get('cq_maxrate'):
        attempts += [({**profile, '_nvenc_cq_maxrate': 0}, device) for profile, device in attempts.copy()]
    failure = None
    for profile, device in attempts:
        try:
            attempt_resolved = quality.resolve(profile, info, device)
            args, backend = plan(source, target, info, profile, {**gpu, 'backends': [device]})
            probe_gpu_plan(args, info, profile, device, attempt_resolved)
            if attempt_resolved.get('maxrate') and attempt_resolved.get('compression_limit'):
                samples = probe_limited_rate(args, info, profile, device, attempt_resolved)
                limit = attempt_resolved['compression_limit']
                budget = limit.get('max_bitrate', limit.get('budget_bitrate'))
                allowed = max(100_000, budget - attempt_resolved.get('metadata_bitrate_reserve', 0))
                if samples and max(samples) > allowed:
                    if attempt_resolved['rate_control'] == 'capped_quality' and profile.get('quality_mode') != 'manual':
                        # Some drivers accept quality-defined VBR but do not honor
                        # its bitrate ceiling for the actual source. Verify ordinary VBR instead.
                        profile = {**profile, '_force_vbr': True}
                    else:
                        profile = {**profile, '_rate_scale': allowed / max(samples) * .93}
                    attempt_resolved = quality.resolve(profile, info, device)
                    args, backend = plan(source, target, info, profile, {**gpu, 'backends': [device]})
                    samples = probe_limited_rate(args, info, profile, device, attempt_resolved)
                    if samples and max(samples) > allowed:
                        profile = {**profile, '_rate_scale': profile.get('_rate_scale', 1) * allowed / max(samples) * .93}
                        attempt_resolved = quality.resolve(profile, info, device)
                        args, backend = plan(source, target, info, profile, {**gpu, 'backends': [device]})
                        samples = probe_limited_rate(args, info, profile, device, attempt_resolved)
                if samples:
                    attempt_resolved['rate_probe_bitrates'] = samples
            if 'value' not in attempt_resolved:
                resolved.pop('value', None)
            if 'cq_maxrate' not in attempt_resolved:
                resolved.pop('cq_maxrate', None)
            if resolved.get('native_automatic_rate') and not attempt_resolved.get('native_automatic_rate'):
                for key in ('native_automatic_rate', 'rate_control', 'rate_scale', 'bitrate', 'maxrate', 'bufsize', 'source_bitrate'):
                    resolved.pop(key, None)
            resolved.update(attempt_resolved)
            resolved['scale_mode'] = quality.scaling_mode(profile, info, device)
            if backend == 'nvenc':
                resolved['nvenc_preset'] = args[args.index('-preset') + 1]
            if backend == 'qsv':
                resolved['qsv_adaptive'] = '-extbrc' in args
                resolved['qsv_no_b_frames'] = '-bf' in args and args[args.index('-bf') + 1] == '0'
            return args, backend
        except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
            failure = exc
    raise failure


def preview_stills(source, directory, info, engine, offsets=None):
    if info.get('hdr') != 'SDR':
        return []
    directory.mkdir(parents=True, exist_ok=True)
    offsets = offsets or [round(info['duration'] * fraction, 2) for fraction in (.2, .5, .8)]
    backend = engine['id']
    args = ['-init_hw_device', f"vaapi=enc:{engine.get('device', DEVICE)}"] if backend == 'vaapi' else device_args(backend, engine)
    accel = 'cuda' if backend == 'nvenc' else backend
    pixel_format = 'p010le' if info.get('bit_depth') == 10 else 'nv12'
    for index, offset in enumerate(offsets):
        target = directory / f'{index}.png'
        run([FFMPEG, '-hide_banner', '-v', 'error', '-nostdin', '-y', *args,
             '-hwaccel', accel, '-hwaccel_device', 'enc', '-hwaccel_output_format', accel,
             '-ss', str(offset), '-i', str(source), '-map', '0:v:0', '-frames:v', '1',
             '-vf', f'hwdownload,format={pixel_format},scale=in_color_matrix=auto:in_range=auto:out_range=pc,format=rgb24',
             '-threads', '1', str(target)], timeout=25)
        if not target.is_file():
            raise ValueError('No se pudo generar el fotograma de previsualización')
    return offsets


def preview_playback(source, directory, info, container):
    if container == 'mp4':
        return True
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / 'playback.mp4'
    tag = ['-tag:v', 'hvc1'] if info.get('codec') == 'hevc' else []
    run([FFMPEG, '-hide_banner', '-v', 'error', '-nostdin', '-y', '-i', str(source),
         '-map', '0:v:0', '-c:v', 'copy', *tag, '-movflags', '+faststart', str(target)], timeout=25)
    return target.is_file()


def expected_duration(info, settings, packets):
    """Duration of the retained tracks, for an original that does not declare its own or has a longer removed track."""
    if not packets:
        return info['duration']
    indices = ({s['index'] for s in copy_streams(info, settings)} if profiles.operation(settings) == 'copy' else
               {info['video_index'], *(s['index'] for kind in ('audio', 'subtitle') for s in tracks.selected(info, settings, kind))})
    removed = any(s['index'] not in indices for s in info['streams'] if s['codec_type'] in ('video', 'audio', 'subtitle'))
    stats = packets() if removed or not info['duration'] else None
    if not stats or not stats['ends']:
        return info['duration']
    start = info.get('start_time') or 0
    whole = max(stats['ends'].values()) - start
    if info['duration'] and abs(whole - info['duration']) > max(3, info['duration'] * .01):
        # The original ends before what it declares.
        return info['duration']
    return max((stats['ends'][key] for key in map(str, indices) if key in stats['ends']), default=start) - start


def same_rate(info, result, stats):
    """A container can declare a rate that its pictures do not follow. Compare the measured one."""
    index = str(info['video_index'])
    if comparable_frames(info, stats) and hdr.variable_cadence(picture_times(stats, index), info['fps']):
        # verify_frames checks the time of each picture.
        return True
    seconds = stats['durations'].get(index)
    return bool(seconds) and abs(stats['counts'][index] / seconds - result['fps']) <= 3 / seconds


def verify_output(source_info, path, expected_codec=None, settings=None, packets=None):
    """Check the declared characteristics. 'packets' returns packet_stats() of the original. It is only called
    when what the original declares does not explain the result."""
    check_container = settings is not None
    settings = profiles.effective(settings or {'color': 'sdr'}, source_info)
    result = probe(path)
    if expected_codec and result['codec'] != expected_codec:
        raise ValueError('El códec de salida no coincide con el perfil')
    target_color = output.color(source_info, settings or {'color': 'sdr'})
    if result['hdr'] != target_color:
        raise ValueError('El rango dinámico de salida no coincide con el perfil')
    if profiles.operation(settings) == 'recompress':
        # An average says nothing about a variable rate. verify_frames compares the frames themselves.
        # Matroska rounds times to milliseconds, which moves the average of a short clip.
        rate = source_info.get('fps') or 0
        allowed = max(.002, rate * .002 / max(result['duration'], .1))
        constant = abs(source_info.get('nominal_fps', 0) - rate) <= .002
        if (constant and rate and result.get('fps') and abs(result['fps'] - rate) > allowed
                and not (packets and (stats := packets()) and same_rate(source_info, result, stats))):
            raise ValueError('La recompresión ha modificado la frecuencia de fotogramas original.')
        for key in ('codec', 'width', 'height', 'bit_depth', 'color_space', 'color_range', 'color_primaries', 'color_transfer'):
            # A video that does not declare its range has the limited one.
            kept = result.get(key) or ('tv' if key == 'color_range' else None)
            if source_info.get(key) not in (None, '', 'unknown', 'unspecified') and kept != source_info[key]:
                raise ValueError('La recompresión ha modificado una característica original: ' + key)
    if target_color == 'SDR' and source_info['hdr'] != 'SDR' and (result.get('color_primaries') != 'bt709' or result.get('color_transfer') != 'bt709'):
        raise ValueError('La salida HDR → SDR no está señalizada como BT.709')
    if target_color != 'SDR' and profiles.operation(settings) != 'copy':
        transfer = 'arib-std-b67' if target_color == 'HLG' else 'smpte2084'
        if result.get('bit_depth', 8) < 10 or result.get('color_primaries') != 'bt2020' or result.get('color_transfer') != transfer:
            raise ValueError('La salida no conserva la profundidad y señalización HDR solicitadas')
        if result.get('color_space') != 'bt2020nc' or source_info.get('color_range') in ('pc', 'tv') and result.get('color_range') != source_info['color_range']:
            raise ValueError('La salida no conserva la matriz o rango de niveles HDR')
        if settings.get('_hdr_repacked'):
            if hdr.static_values(source_info) != hdr.static_values(result):
                raise ValueError('No se han conservado los metadatos HDR estáticos.')
        else:
            for key in ('mastering_display', 'content_light'):
                if source_info.get(key) and result.get(key) != source_info[key]:
                    raise ValueError('No se han conservado los metadatos HDR estáticos: ' + key)
        if output.dynamic_preservation(source_info, settings):
            if not settings.get('_hdr_repacked'):
                raise ValueError('Falta verificar la conservación completa de los metadatos HDR dinámicos.')
            for key in ('dv_profile', 'dv_compatibility_id', 'dv_el_present', 'hdr10plus'):
                if source_info.get(key) != result.get(key):
                    raise ValueError('La salida ha modificado la señalización HDR dinámica: ' + key)
        elif result.get('hdr10plus') or result.get('dv_profile') is not None:
            raise ValueError('La salida conserva metadatos dinámicos que este perfil no admite')
    if check_container:
        expected_container = settings.get('container', 'mkv')
        actual = result.get('container', '') or ''
        if expected_container == 'mkv' and 'matroska' not in actual or expected_container == 'mp4' and 'mp4' not in actual:
            raise ValueError('El contenedor de salida no coincide con el perfil')
    def same_duration(expected):
        return min(result['duration'], expected) > 0 and abs(result['duration'] - expected) <= max(3, expected * .01)
    if not same_duration(source_info['duration']) and not same_duration(expected_duration(source_info, settings, packets)):
        raise ValueError('La duración de salida no coincide con el original')
    for kind in ('audio', 'subtitle'):
        before = [] if settings and settings.get('preview_group') else tracks.selected(source_info, settings or {}, kind)
        after = [s for s in result['streams'] if s['codec_type'] == kind]
        if tracks.signature(before, settings.get('container', 'mkv')) != tracks.signature(after):
            raise ValueError(f'La verificación de pistas {kind} ha fallado')
        expected = [] if settings and settings.get('preview_group') else tracks.expected_flags(source_info, settings or {}, kind)
        actual = [(tracks.disposition(stream, 'default'), tracks.disposition(stream, 'forced')) for stream in after]
        if actual != expected:
            raise ValueError(f'El contenedor de salida no conserva las marcas de pista predeterminada o forzada ({kind}). Prueba con MKV.')
    return result


class Timestamps:
    """Packet times in microseconds, stored as the smallest integer steps that fit.

    A long TrueHD track has millions of packets; one Python float for each takes over 200 MB.
    """
    def __init__(self):
        self.first = self.last = 0
        self.steps = array('h')

    def append(self, seconds):
        value = round(seconds * 1_000_000)
        if not self.steps:
            self.first = self.last = value
        step, self.last = value - self.last, value
        while True:
            try:
                return self.steps.append(step)
            except OverflowError:
                self.steps = array('i' if self.steps.typecode == 'h' else 'q', self.steps)

    def __len__(self):
        return len(self.steps)

    def __iter__(self):
        value = self.first
        for step in self.steps:
            value += step
            yield value / 1_000_000


def packet_time(values, key):
    try:
        return float(values.get(key, 'nan'))
    except ValueError:
        return math.nan


def packet_stats(path, hashes=False, cancelled=None, stream_index=None, interval=None, report=None, info=None):
    """Measure actual compressed packet sizes without decoding any frame.

    Video is measured from its first keyframe, where decoding and copying start. 'early' has the times that
    need an earlier keyframe and 'hidden' those that the container asks not to show.
    """
    fields = 'codec_type,stream_index,size,pts_time,dts_time,duration_time,flags'
    if hashes:
        fields += ',data_hash'
    args = [FFPROBE, '-v', 'error', *packet_args(info or {}), '-show_packets', '-show_entries', 'packet=' + fields,
            '-of', 'compact=p=0:nk=0']
    if hashes:
        args += ['-show_data_hash', 'sha256']
    if stream_index is not None:
        args += ['-select_streams', str(stream_index)]
    if interval is not None:
        start, end = interval
        # Seek to the preceding keyframe and allow reordered packets at the end.
        args += ['-read_intervals', f'{max(0, start):.6f}%{end+2:.6f}']
    args += [str(path)]
    in_order = avi_h264(info or {}) and not tracks.reordered(info)
    sizes, counts, digests, timestamps, starts, lasts, ends = totals = {}, {}, {}, {}, {}, {}, {}
    keyframes, early, hidden, places, empty = {}, {}, {}, {}, {}
    # Compressed packet bytes are measured during the existing scan. No extra
    # reads or frame decoding are needed to report progress.
    total_bytes = Path(path).stat().st_size if report is not None else 0
    packet_bytes = 0
    next_report = time.monotonic() if report is not None else 0
    if report is not None:
        report(0, total_bytes)
    with tempfile.TemporaryFile() as errors:
        process = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=errors, text=True)
        try:
            for line in process.stdout:
                if cancelled and cancelled():
                    raise ValueError('Trabajo cancelado')
                values = dict(item.split('=', 1) for item in line.strip().split('|') if '=' in item)
                if 'stream_index' not in values or 'size' not in values:
                    continue
                index = values['stream_index']
                video, flags = values.get('codec_type') == 'video', values.get('flags', '')
                pts, dts, packet_duration = (packet_time(values, key) for key in ('pts_time', 'dts_time', 'duration_time'))
                if video and in_order and not math.isfinite(pts):
                    pts = dts
                if video and index not in keyframes and 'K' in flags:
                    keyframes[index] = pts
                    if interval is None and index in counts:
                        early[index] = set(timestamps.get(index, []))
                        for total in (*totals, places):
                            total.pop(index, None)
                if interval is not None and (not math.isfinite(pts) or not interval[0] <= pts < interval[1]):
                    continue
                # AVI only stores the decoding order.
                moment = pts if math.isfinite(pts) else dts
                if math.isfinite(moment):
                    starts[index] = min(starts.get(index, moment), moment)
                    lasts[index] = max(lasts.get(index, moment), moment)
                    if math.isfinite(packet_duration) and packet_duration > 0:
                        end = moment + packet_duration
                    else:
                        end = moment
                    ends[index] = max(ends.get(index, end), end)
                packet_size = int(values['size'])
                sizes[index] = sizes.get(index, 0) + packet_size
                if report is not None:
                    packet_bytes += packet_size
                    now = time.monotonic()
                    if now >= next_report:
                        report(min(packet_bytes, max(0, total_bytes - 1)), total_bytes)
                        next_report = now + .8
                counts[index] = counts.get(index, 0) + 1
                if packet_size <= 2:
                    empty[index] = empty.get(index, 0) + 1
                if video and math.isfinite(dts) and program_avc(info or {}):
                    places.setdefault(index, []).append((counts[index], dts))
                if hashes:
                    digest = digests.setdefault(index, hashlib.sha256())
                    if 'data_hash' not in values:
                        raise ValueError('No se puede verificar la integridad de una pista copiada.')
                    digest.update(values['data_hash'].encode())
                if math.isfinite(pts) and (hashes or video):
                    timestamps.setdefault(index, Timestamps()).append(pts)
                if video and 'D' in flags:
                    hidden.setdefault(index, set()).add(pts)
                elif video and pts < keyframes.get(index, pts):
                    early.setdefault(index, set()).add(pts)
            if process.wait():
                errors.seek(0)
                raise ValueError('No se pudieron analizar los paquetes: ' + errors.read().decode(errors='replace')[-1000:])
            if report is not None:
                report(total_bytes, total_bytes)
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
    return {'sizes': sizes, 'counts': counts, 'starts': starts, 'lasts': lasts, 'places': places, 'empty': empty,
            'hashes': {index: digest.hexdigest() for index, digest in digests.items()},
            'timestamps': timestamps, 'early': early, 'hidden': hidden, 'ends': ends,
            'durations': {index: ends[index]-start for index, start in starts.items() if ends[index]>start}}


def picture_times(stats, index, optional=False):
    """Times of the pictures that every decoder outputs, or also of those that it may output."""
    times, early, hidden = (stats.get(key, {}).get(str(index), ()) for key in ('timestamps', 'early', 'hidden'))
    if optional:
        return sorted([*times, *(set(early) - set(times))] if early else times)
    return sorted(time for time in times if time not in early and time not in hidden)


def decoded_times(path, info, runner, interval=None):
    """Times of the pictures that FFmpeg really outputs, for the files whose packets do not tell it."""
    lines = runner([FFPROBE, '-v', 'error', '-threads', '0', *input_args(info), '-select_streams', str(info['video_index']),
                    *(['-read_intervals', interval] if interval else []), '-show_frames', '-show_entries',
                    'frame=best_effort_timestamp_time', '-of', 'default=noprint_wrappers=1', str(path)]).splitlines()
    times = [value for key, _, value in (line.partition('=') for line in lines) if key == 'best_effort_timestamp_time']
    known = [(position, float(value)) for position, value in enumerate(times) if value != 'N/A']
    if not known:
        return []
    if info.get('frame_clock'):
        return [known[0][1] + position / info['fps'] for position in range(len(times))]
    # A picture without a time takes its place between its neighbours, or follows the rate at both ends.
    step = statistics.median((b - a) / (j - i) for (i, a), (j, b) in zip(known, known[1:])) if len(known) > 1 else 0
    result = [known[0][1] - step * (known[0][0] - position) for position in range(known[0][0])]
    for (i, a), (j, b) in zip(known, known[1:]):
        result += [a + (b - a) * (position - i) / (j - i) for position in range(i, j)]
    return sorted([*result, *(known[-1][1] + step * position for position in range(len(times) - known[-1][0]))])


def shown_times(path, info, stats, runner):
    """Times of the pictures that the encoder receives. A short decode tells where a cut recording starts."""
    index = str(info['video_index'])
    early = stats.get('early', {}).get(index)
    if not early:
        return picture_times(stats, index)
    first = min(decoded_times(path, info, runner, f'%+#{len(early) + 64}'), default=min(early))
    hidden = stats.get('hidden', {}).get(index, ())
    return [time for time in picture_times(stats, index, optional=True) if time >= first and time not in hidden]


def video_bitrate_from_packets(stats, info, fallback_duration=None):
    index = str(info.get('video_index', 0))
    packet_bytes = stats['sizes'].get(index)
    duration = stats.get('durations', {}).get(index) or fallback_duration or info.get('duration')
    if packet_bytes is None or not duration or duration <= 0:
        return None
    return round(packet_bytes*8/duration)


def measure_video_bitrate(path, info, sample_start=None, sample_seconds=None, cancelled=None):
    interval = None
    if sample_seconds is not None:
        start = info.get('start_time', 0) + (sample_start or 0)
        interval = (start, start+sample_seconds)
    stats = packet_stats(path, cancelled=cancelled, stream_index=info.get('video_index', 0), interval=interval)
    return video_bitrate_from_packets(stats, info, fallback_duration=sample_seconds)


def copy_streams(info, settings):
    retained = tracks.selected(info, settings, 'audio') + tracks.selected(info, settings, 'subtitle')
    indices = {s['index'] for s in retained}
    return [s for s in info['streams'] if s['index'] in indices
            or s['codec_type'] in ('video', 'attachment') and not tracks.empty(info, s)]


def plan_copy(source, target, info, settings):
    settings = profiles.effective(settings, info)
    container = output.validate_container(info, settings)
    # Use the same audio selection guard and disposition rules as conversion.
    tracks.mapping(info, settings)
    check_order(source, info)
    args = [FFMPEG, '-hide_banner', '-v', 'error', '-xerror', '-nostdin', '-n', *packet_args(info), '-i', str(source)]
    for stream in copy_streams(info, settings):
        args += ['-map', f"0:{stream['index']}"]
    args += ['-map_metadata', '0', '-map_chapters', '0', '-c', 'copy', *tracks.codec_args(info, settings),
             *tracks.disposition_args(info, settings)]
    if avi_h264(info):
        args += ['-bsf:v', 'dts2pts']
    if container == 'mkv':
        args += ['-default_mode', 'passthrough']
    else:
        args += ['-movflags', '+faststart']
    return [*args, '-progress', 'pipe:1', '-nostats', '-f', 'matroska' if container == 'mkv' else 'mp4', str(target)]


def plan_iso_avc_copy(source, target, info, settings, run_aux):
    """Keep the original field timestamps when FFmpeg cannot mux interlaced AVC."""
    data = json.loads(run_aux(['mkvmerge', '-J', str(source)]))
    by_number = {t['properties']['number']: t['id'] for t in data['tracks']}
    if len(by_number) != len(info['streams']):
        raise ValueError('No se pudieron comprobar las pistas del título extraído.')
    args = ['mkvmerge', '-o', str(target)]
    for kind in ('audio', 'subtitle'):
        selected = tracks.selected(info, settings, kind)
        ids = [str(by_number[s['index'] + 1]) for s in selected]
        args += [f'--{kind}-tracks', ','.join(ids)] if ids else [f'--no-{kind}']
        for ident, (default, forced) in zip(ids, tracks.expected_flags(info, settings, kind)):
            args += ['--default-track-flag', f'{ident}:{int(default)}',
                     '--forced-display-flag', f'{ident}:{int(forced)}']
    return [*args, str(source)]


def reframed_track(info, stream):
    """MPEG streams and AVI separate H.264 and HEVC units with start codes; other containers store their length."""
    return (info.get('container') in ('mpegts', 'mpeg', 'avi') and stream['codec_type'] == 'video'
            and stream.get('codec_name') in ('h264', 'hevc') and not tracks.empty(info, stream))


def reframed_video(info):
    return any(reframed_track(info, stream) for stream in info.get('streams', []))


def verify_avc_payload(source, target, run_aux, codec='h264', info=None):
    # MKVToolNix removes access unit delimiters (type 9, or 35 in HEVC). Compare every
    # other NAL, including parameter sets and SEI, without decoding the video.
    videos = [s for s in (info or {}).get('streams', []) if s['codec_type'] == 'video' and not tracks.empty(info, s)]
    pairs = [(stream['index'], f'v:{position}', stream['codec_name'])
             for position, stream in enumerate(videos) if reframed_track(info, stream)] or [('v:0', 'v:0', codec)]

    def digest(path, options=(), side=1):
        args = [FFMPEG, '-nostdin', '-v', 'error', *options, '-i', str(path)]
        for pair in pairs:
            args += ['-map', f'0:{pair[side]}']
        args += ['-c', 'copy']
        for position, pair in enumerate(pairs):
            args += [f'-bsf:v:{position}', f'filter_units=remove_types={35 if pair[2] == "hevc" else 9}']
        return run_aux([*args, '-f', 'streamhash', '-hash', 'SHA256', '-']).strip()
    original = digest(source, input_args(info or {}), 0)
    if not original.startswith('0,v,SHA256=') or original != digest(target):
        raise ValueError('La copia ha modificado el contenido del vídeo.')


def rewritten_track(source, info, container):
    """The output packets differ from the original ones even though nothing is lost."""
    return tracks.converted(source, container) or ('mpegts' in (info.get('container') or '')
                                                   and source.get('codec_name') in ('aac', 'hdmv_pgs_subtitle'))


def verify_rewritten_track(source, target, before, after, source_anchor, target_anchor):
    a, b = str(source['index']), str(target['index'])
    old, new = before['counts'].get(a, 0), after['counts'].get(b, 0)
    removed = before['sizes'].get(a, 0) - after['sizes'].get(b, 0)
    if source['codec_type'] == 'subtitle':
        # The segments of a PGS image are joined in one packet. MOV text fills
        # the gaps between lines with empty 2-byte packets.
        complete = (removed == 0 if source.get('codec_name') == 'hdmv_pgs_subtitle'
                    else new >= old - before.get('empty', {}).get(a, 0))
        if new > old or not complete:
            raise ValueError(f'La pista de subtítulos {source["index"]} ha perdido contenido.')
        return
    # MPEG-TS repeats a header of 7 or 9 bytes in each AAC packet.
    if source.get('codec_name') == 'aac' and (old != new or not 7 * old <= removed <= 9 * old):
        raise ValueError(f'La pista {source["index"]} no conserva todos sus paquetes originales.')
    times = [list(before['timestamps'].get(a, [])), list(after['timestamps'].get(b, []))]
    if bool(old) != bool(new) or times[0] and times[1] and (
            abs(times[0][0] - source_anchor - times[1][0] + target_anchor) > .05
            or abs(before['durations'].get(a, 0) - after['durations'].get(b, 0)) > .05):
        raise ValueError(f'La pista de audio {source["index"]} no conserva toda su duración.')


def verify_retained_tracks(info, result, settings, before, after):
    """Check audio and subtitles once the HDR video has been rebuilt."""
    container = settings.get('container', 'mkv')
    # A cut original can start with pictures that are not shown. The last one is always the same.
    source_anchor, target_anchor = ((picture_times(stats, video['video_index']) or [0])[-1]
                                    for stats, video in ((before, info), (after, result)))
    for kind in ('audio', 'subtitle'):
        for source, target in zip(tracks.selected(info, settings, kind),
                                  [s for s in result['streams'] if s['codec_type'] == kind]):
            if rewritten_track(source, info, container):
                verify_rewritten_track(source, target, before, after, source_anchor, target_anchor)
                continue
            a, b = str(source['index']), str(target['index'])
            if before['hashes'].get(a) != after['hashes'].get(b):
                raise ValueError(f'La pista {kind} copiada ha cambiado durante la restauración HDR.')
            if not hdr.timeline_matches(before['timestamps'].get(a, []), after['timestamps'].get(b, []),
                                        source_anchor, target_anchor, .003):
                raise ValueError(f'La pista {kind} ha cambiado de sincronización durante la restauración HDR.')


def verify_tracks(info, result, settings, before, after, decoded=None):
    """The copied audio and subtitles are complete, and start and end at the same distance from the video.

    'decoded' is only called when the first and the last packets of the video do not explain the distance."""
    container = settings.get('container', 'mkv')

    def edges(stats, index):
        times = picture_times(stats, index)
        return (times[0], times[-1]) if times else tuple(stats.get(key, {}).get(str(index), 0) for key in ('starts', 'lasts'))
    shown = edges(after, result['video_index'])
    frame = max(.1, 1 / info['fps']) if info.get('fps') else .1

    def moved(key, a, b, allowed, anchors):
        # The result can lack pictures that are not shown at one end of the original.
        return all(abs(before[key][a] - x - after[key][b] + y) > allowed for x, y in zip(anchors, shown))
    for kind in ('audio', 'subtitle'):
        for source, target in zip(tracks.selected(info, settings, kind),
                                  [s for s in result['streams'] if s['codec_type'] == kind]):
            a, b = str(source['index']), str(target['index'])
            rewritten = rewritten_track(source, info, container)
            count, removed = before['counts'].get(a, 0), before['sizes'].get(a, 0) - after['sizes'].get(b, 0)
            if rewritten:
                # The times are compared below.
                verify_rewritten_track(source, target, {**before, 'timestamps': {}}, {**after, 'timestamps': {}}, 0, 0)
            # An MP4 does not show its last packet when nothing tells how long it is.
            elif (removed and not (source.get('codec_name') == 'aac' and 7 * count <= removed <= 9 * count)
                  and not (container == 'mp4' and after['counts'].get(b) == count - 1)):
                raise ValueError(f'La pista {source["index"]} no conserva todos sus paquetes originales.')
            if kind == 'subtitle' and tracks.converted(source, container):
                # MOV text also stores the gaps between lines.
                continue
            # The joined segments of a PGS image have times of their own.
            allowed = 1 if rewritten and kind == 'subtitle' else frame
            for key in ('starts', 'lasts'):
                if a in before.get(key, {}) and b in after.get(key, {}) and moved(key, a, b, allowed, edges(before, info['video_index'])):
                    pictures = decoded() if decoded else []
                    if not pictures or moved(key, a, b, allowed, (pictures[0], pictures[-1])):
                        raise ValueError(f'La pista {source["index"]} ha perdido la sincronización con el vídeo.')


def verify_empty_tracks(info, before):
    """Confirm with the packets of the whole original that the skipped tracks hold nothing, and name them."""
    skipped = [stream['index'] for stream in info.get('streams', []) if tracks.empty(info, stream)]
    for index in skipped:
        if before['counts'].get(str(index)):
            raise ValueError(f'La pista {index} no conserva todos sus paquetes originales.')
    return f'Pistas sin contenido en el original, no incluidas: {", ".join(map(str, skipped))}.' if skipped else None


def comparable_frames(info, stats):
    """Two fields in separate packets, or packets without a time, cannot be paired with frames."""
    index = str(info.get('video_index', 0))
    return (not hdr.interlaced_avc(info) and bool(picture_times(stats, index))
            and len(stats['timestamps'][index]) == stats['counts'].get(index))


def verify_frames(info, result, before, after, decoded=None):
    """A recompression keeps the frames at their original times, whatever the rate.

    Damaged pictures cannot be decoded: a few of them may be missing. 'decoded' returns the times of the
    source pictures; it is only called when the packets do not match, as when some hold a single field."""
    index = str(info.get('video_index', 0))
    if not before.get('counts', {}).get(index):
        return
    source, optional = picture_times(before, index), picture_times(before, index, optional=True)
    target = picture_times(after, result.get('video_index', 0))
    if not source or lost_frames(source, optional, target) > len(source) // 1000:
        source = decoded() if decoded else []
        optional = source if info.get('frame_clock') else sorted({*source, *optional})
        if not source or lost_frames(source, optional, target) > len(source) // 1000:
            raise ValueError('La recompresión no conserva todos los fotogramas del original en su momento exacto.')


def lost_frames(source, optional, target):
    """How many source pictures are absent when every target picture matches one; otherwise infinity."""
    if not target:
        return math.inf
    interval = statistics.median(b - a for a, b in zip(source, source[1:])) if len(source) > 1 else .04
    tolerance = min(.05, interval / 2) + .002
    required = set(source)

    def missing(offset):
        found = position = 0
        for time in target:
            while position + 1 < len(optional) and abs(optional[position + 1] + offset - time) < abs(optional[position] + offset - time):
                position += 1
            if position == len(optional) or abs(optional[position] + offset - time) > tolerance:
                return math.inf
            found += optional[position] in required
            position += 1
        return len(source) - found
    # A cut recording can start with pictures that only some decoders output, so its end is also aligned.
    return min(missing(target[0] - source[0]), missing(target[-1] - source[-1]))


def verify_length(info, result, before, after, decoded=None):
    """Compare the video itself, because a container can declare a duration that it does not hold."""
    index, target = str(info.get('video_index', 0)), str(result.get('video_index', 0))
    lengths = []
    for stats, key in ((before, index), (after, target)):
        times = picture_times(stats, key)
        lengths.append(times[-1] - times[0] if times else stats.get('durations', {}).get(key) or 0)
    expected, actual = lengths
    missing, allowed = expected - actual, max(.2, min(2, expected * .1), expected * .001)
    if missing > allowed:
        pictures = decoded() if decoded and missing <= max(2, expected * .001) else []
        # The end of a short original may hold packets that cannot be decoded.
        if not pictures or pictures[-1] - pictures[0] - actual > allowed:
            raise ValueError(f'El vídeo de salida está incompleto: termina en {actual:.0f} s de {expected:.0f} s.')
    times, result_times = picture_times(before, index), picture_times(after, target)

    def hole(pictures):
        return max((b - a for a, b in zip(pictures, pictures[1:])), default=0)
    # Pictures missing together are a cut, even if they are few for the whole video.
    if hole(result_times) > hole(times) + .5 and not (decoded and hole(result_times) <= hole(decoded()) + .5):
        raise ValueError(f'El vídeo de salida está incompleto: le faltan {hole(result_times):.1f} s seguidos.')
    expected, actual = (stats.get('counts', {}).get(key) for stats, key in ((before, index), (after, target)))
    if not expected or actual is None:
        return
    expected = len(times) if len(before['timestamps'].get(index, ())) == expected else expected

    def incomplete():
        return expected - actual > max(2, min(48, expected * .1), expected * .02)
    if incomplete():
        # Some packets hold a single field or a hidden frame.
        expected = decoded and len(decoded()) or expected
        if incomplete():
            raise ValueError(f'El vídeo de salida está incompleto: tiene {actual} de {expected} fotogramas.')


def verify_copy(info, result, settings, before, after, *, avc_payload_verified=False, video_payload_verified=False):
    retained = copy_streams(info, settings)
    container = settings.get('container', 'mkv')
    # MP4 chapters appear as an additional data stream.
    actual = [stream for stream in result['streams'] if stream['codec_type'] != 'data']
    if len(actual) != len(retained):
        raise ValueError('La copia ha modificado la cantidad de pistas que debían conservarse.')
    source_anchor = min(before['timestamps'].get(str(info['video_index']), [0]))
    target_anchor = min(after['timestamps'].get(str(result['video_index']), [0]))
    for source, target in zip(retained, actual):
        a, b = str(source['index']), str(target['index'])
        if source['codec_type'] != target['codec_type'] or tracks.output_codec(source, container) != target.get('codec_name'):
            raise ValueError('Una pista copiada ha cambiado de formato.')
        if rewritten_track(source, info, container):
            verify_rewritten_track(source, target, before, after, source_anchor, target_anchor)
            continue
        same_payload = before['hashes'].get(a) == after['hashes'].get(b)
        if avc_payload_verified and source['codec_type'] == 'video' and source.get('codec_name') == 'h264':
            same_payload = source.get('extradata_hash') == target.get('extradata_hash')
        if video_payload_verified and (source['index'] == info['video_index'] or reframed_track(info, source)):
            same_payload = True
        if not same_payload or before['counts'].get(a) != after['counts'].get(b):
            raise ValueError(f'La pista {source["index"]} no conserva todos sus paquetes originales.')
        if source['codec_type'] == 'attachment' and source.get('extradata_hash') != target.get('extradata_hash'):
            raise ValueError('Un archivo adjunto ha cambiado durante la copia.')
        # A cover has no time of its own in the original.
        if source['codec_type'] in ('video', 'audio', 'subtitle') and not source.get('disposition', {}).get('attached_pic'):
            old_times, new_times = before['timestamps'].get(a, []), after['timestamps'].get(b, [])
            if not hdr.timeline_matches(old_times, new_times, source_anchor, target_anchor, .002):
                raise ValueError('La copia ha alterado la sincronización de una pista.')
    if hdr.static_values(info) != hdr.static_values(result):
        raise ValueError('La copia ha modificado los metadatos HDR estáticos.')
    for key in ('codec', 'width', 'height', 'bit_depth', 'hdr', 'dv_profile', 'dv_compatibility_id', 'dv_el_present', 'hdr10plus'):
        if info.get(key) != result.get(key):
            raise ValueError('La copia ha modificado las características originales del vídeo: ' + key)
