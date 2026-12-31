"""Input selection shared by manual and automatic processing."""
from pathlib import Path
from . import tracks, profiles, quality

EXTENSIONS = ['.mkv', '.mp4', '.m4v', '.mov', '.avi', '.mpeg', '.mpg', '.ts', '.m2ts', '.webm']
CODECS = ['h264', 'hevc', 'av1', 'vp9', 'vp8', 'mpeg2video', 'mpeg4', 'vc1', 'prores', 'mjpeg', 'other']
RANGES = ['SDR', 'HDR10', 'HDR10+', 'HLG', 'Dolby Vision']
INPUT_CONDITIONS = {'input_size_mode': 'any', 'input_size_gb': 30,
                    'input_bitrate_mode': 'any', 'input_bitrate_mbps': 10}


def gpu_selection(settings):
    """Physical cards allowed by a profile; an empty list means every enabled card."""
    selected = list(dict.fromkeys(settings.get('gpus') or []))
    single = settings.get('gpu', 'auto')
    return selected or ([] if single == 'auto' else [single])


def select_gpus(settings, selected):
    return {**settings, 'gpus': list(selected), 'gpu': selected[0] if len(selected) == 1 else 'auto'}


def matches_threshold(value, mode, threshold):
    return mode == 'any' or (value > threshold if mode == 'above' else value <= threshold)


def accepts_codec(settings, codec):
    return (codec if codec in CODECS else 'other') in settings.get('input_codecs', CODECS)


def input_exclusion(path, settings, info=None):
    # A staged title has the disc's input format and its own video properties.
    extension = '.iso' if settings.get('_iso') else Path(path).suffix.lower()
    if extension not in settings.get('input_extensions', EXTENSIONS):
        return 'Omitido: contenedor desactivado'
    size_mode = settings.get('input_size_mode', 'any')
    if size_mode != 'any' and not matches_threshold(Path(path).stat().st_size, size_mode,
                                                    round(settings.get('input_size_gb', 30)*1024**3)):
        return 'Omitido: tamaño de entrada fuera de la condición'
    if not settings.get('input_codecs', CODECS):
        return 'Omitido: todos los códecs de entrada están desactivados'
    if not settings.get('input_ranges', RANGES):
        return 'Omitido: todos los rangos dinámicos están desactivados'
    if info:
        if not accepts_codec(settings, info.get('codec', 'other')):
            return 'Omitido: códec de entrada desactivado'
        ranges = settings.get('input_ranges', RANGES)
        detected = {info.get('hdr', 'SDR')}
        if info.get('hdr10plus'):
            detected.add('HDR10+')
            if info.get('hdr') == 'HDR10' and 'operation' in settings:
                detected.discard('HDR10')
        if not detected.intersection(ranges):
            return 'Omitido: rango dinámico desactivado'
        bitrate_mode = settings.get('input_bitrate_mode', 'any')
        if bitrate_mode != 'any':
            bitrate = quality.video_bitrate(info)
            if not bitrate:
                raise ValueError('Bitrate de vídeo pendiente de medir para aplicar la regla')
            if not matches_threshold(bitrate, bitrate_mode, round(settings.get('input_bitrate_mbps', 10)*1_000_000)):
                return 'Omitido: bitrate de vídeo de entrada fuera de la condición'
    return None


def exclusion(path, settings, info=None):
    reason = input_exclusion(path, settings, info)
    if reason:
        return reason
    if info:
        settings = profiles.effective(settings, info)
        if not settings.get('_iso') and profiles.operation(settings) == 'copy' and Path(path).suffix.lower() == '.' + settings.get('container', 'mkv') and not tracks.removes_tracks(info, settings):
            return 'Omitido: el archivo ya conserva las pistas elegidas'
        if settings.get('skip_compliant') and Path(path).suffix.lower() == '.' + settings.get('container', 'mkv') and compliant(info, settings):
            return 'Omitido: ya cumple el perfil de salida'
    return None


def needs_probe(settings):
    return (set(settings.get('input_codecs', CODECS)) != set(CODECS)
            or set(settings.get('input_ranges', RANGES)) != set(RANGES)
            or settings.get('input_bitrate_mode', 'any') != 'any'
            or settings.get('skip_compliant', False) or profiles.operation(settings) != 'convert')


def compliant(info, s):
    if profiles.operation(s) == 'copy':
        return not tracks.removes_tracks(info, s)
    if profiles.operation(s) == 'recompress' or profiles.bitrate_mode(s) or profiles.perceptual_enabled(s) or s.get('resolution') == 'auto':
        return False
    if info.get('codec') != s['codec'] or info.get('hdr') == 'Dolby Vision' or info.get('hdr10plus'):
        return False
    if s.get('color', 'sdr') == 'sdr' and info.get('hdr') != 'SDR' or s.get('color') == 'hdr10' and info.get('hdr') != 'HDR10':
        return False
    if tracks.removes_tracks(info, s):
        return False
    if s.get('denoise') or s.get('deinterlace') or s.get('sharpen', 'off') != 'off':
        return False
    if any(s.get(k, d) != d for k, d in [('brightness', 0), ('contrast', 1), ('saturation', 1), ('gamma', 1)]):
        return False
    if s.get('bit_depth') == '10' and info.get('bit_depth', 8) < 10:
        return False
    if s.get('bit_depth') == '8' and info.get('bit_depth', 8) > 8:
        return False
    bounds = {'720': (1280, 720), '1080': (1920, 1080), '1440': (2560, 1440), '2160': (3840, 2160)}
    w, h = bounds.get(s.get('resolution'), (float('inf'), float('inf')))
    return info.get('width', 0) <= w and info.get('height', 0) <= h
