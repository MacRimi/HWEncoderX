"""Operations and per-file targets shared by the queue and the video planner."""
import math


def operation(settings):
    return settings.get('operation', 'convert')


def iso_encoding(settings):
    """An ISO profile requesting encoding must deliver the configured video format."""
    return (settings.get('_iso', {}).get('action') == 'convert'
            and operation(settings) in ('convert', 'recompress'))


AUTOMATIC_QUALITY = ('quality', 'balanced', 'compression')
RESOLUTION_BOUNDS = {'2160': (3840, 2160), '1440': (2560, 1440), '1080': (1920, 1080), '720': (1280, 720)}


def perceptual_eligible(settings):
    return (settings.get('quality_mode', 'balanced') in (*AUTOMATIC_QUALITY, 'disabled')
            and operation(settings) != 'copy' and limit_mode(settings) != 'size_target')


def perceptual_enabled(settings):
    return bool(settings.get('perceptual') and perceptual_eligible(settings))


def viewing_target(settings):
    choice = settings.get('viewing_display', 'uhd_living')
    if choice == 'fhd':
        return {'height': 1080, 'model': '3d0h', 'candidate': '1080'}
    if choice == 'uhd_close':
        return {'height': 2160, 'model': '1d5h', 'candidate': '2160'}
    if choice != 'custom':
        return {'height': 2160, 'model': '3d0h', 'candidate': '1440'}
    height = int(settings.get('screen_resolution', '2160'))
    diagonal = settings.get('screen_inches', 65) * .0254
    physical_height = diagonal * 9 / math.hypot(16, 9)
    distance = settings.get('viewing_distance', 3)
    needed = physical_height / (distance * math.tan(math.pi / (180 * 94)))
    candidate = next((str(n) for n in (720, 1080, 1440, 2160) if n >= needed), '2160')
    return {'height': height, 'model': '1d5h' if height == 2160 and distance / physical_height < 2.25 else '3d0h',
            'candidate': str(min(height, int(candidate))), 'distance_m': distance, 'diagonal_in': settings.get('screen_inches', 65)}


def effective(settings, info):
    mode = operation(settings)
    settings = {**settings, 'min_video_mbps': 0, 'min_saving_percent': 0}
    if (perceptual_enabled(settings) and settings.get('quality_mode') != 'disabled'
            and info.get('width') and info.get('height')):
        screen_height = viewing_target(settings)['height']
        screen_width = screen_height * 16 // 9
        if info['width'] < screen_width and info['height'] < screen_height:
            settings.update(perceptual=False, perceptual_trial=False,
                            _perceptual_skipped={'source_width': info['width'], 'source_height': info['height'],
                                                 'screen_width': screen_width, 'screen_height': screen_height})
            if settings.get('resolution') == 'auto':
                settings['resolution'] = 'original'
    if mode == 'convert':
        if settings.get('resolution') == 'auto' and not settings.get('perceptual_trial') and perceptual_enabled(settings):
            if info.get('width') and info.get('height'):
                candidate = viewing_target(settings)['candidate']
                width, height = RESOLUTION_BOUNDS[candidate]
                settings['resolution'] = candidate if info['width'] > width or info['height'] > height else 'original'
        return settings
    # Hidden conversion controls cannot affect a copy or same-format encode.
    return {**settings, 'codec': info.get('codec', settings.get('codec', 'hevc')),
            'resolution': 'original', 'scale_mode': 'auto', 'color': 'preserve',
            'bit_depth': 'auto', 'denoise': False, 'deinterlace': False,
            'sharpen': 'off', 'brightness': 0, 'contrast': 1,
            'saturation': 1, 'gamma': 1}


LIMIT_MODES = ('bitrate_percent', 'bitrate_target', 'size_target')


def limit_mode(settings):
    if operation(settings) == 'copy':
        return 'none'
    # Existing saved profiles used the rate target in place of quality.
    legacy = settings.get('quality_mode')
    return legacy if legacy in LIMIT_MODES else settings.get('limit_mode', 'none')


def automatic_savings_required(settings, info):
    return (operation(settings) == 'convert' and info.get('codec') == 'h264'
            and settings.get('codec', 'hevc') == 'hevc'
            and settings.get('quality_mode', 'balanced') in AUTOMATIC_QUALITY
            and limit_mode(settings) == 'none')


def automatic_hevc_recompression(settings, info):
    return (operation(settings) == 'recompress' and info.get('codec') == 'hevc'
            and settings.get('quality_mode', 'balanced') in AUTOMATIC_QUALITY
            and limit_mode(settings) == 'none')


def bitrate_mode(settings):
    return limit_mode(settings) in LIMIT_MODES


def needs_packet_stats(settings, *, sample=False):
    # Bitrate-limited previews measure the actual fragment. A size limit needs
    # the complete original's duration and retained-track sizes even in previews.
    return operation(settings) == 'copy' or (limit_mode(settings) == 'size_target' if sample else bitrate_mode(settings))
