"""Select audio and subtitle streams by their declared ISO language."""
import re
from functools import lru_cache

import pycountry


@lru_cache(maxsize=1024)
def language_code(tag):
    if not isinstance(tag, str):
        return None
    tag = tag.strip().lower().replace('_', '-')
    if not re.fullmatch(r'[a-z]{2,3}(?:-[a-z0-9]{2,8})*', tag):
        return None
    primary = tag.split('-', 1)[0]
    if primary in {'und', 'mul', 'mis', 'zxx'}:
        return None
    if len(primary) == 2:
        language = pycountry.languages.get(alpha_2=primary)
    else:
        language = pycountry.languages.get(alpha_3=primary) or pycountry.languages.get(bibliographic=primary)
    return language.alpha_3 if language else None


def stream_language(stream):
    tags = stream.get('tags') or {}
    return language_code(next((value for key, value in tags.items() if key.lower() == 'language'), None))


def empty(info, stream):
    """A transport stream can announce a track that it does not broadcast. No container accepts it."""
    if not info.get('deep_read'):
        return False
    return (stream['codec_type'] == 'audio' and not int(stream.get('sample_rate') or 0)
            or stream['codec_type'] == 'video' and not stream.get('width'))


def reordered(info):
    """AVI stores H.264 and HEVC in decoding order, without the time of each picture."""
    video = next((s for s in info.get('streams', []) if s.get('index') == info.get('video_index')), {})
    return info.get('container') == 'avi' and (
        info.get('codec') == 'hevc' or info.get('codec') == 'h264' and bool(video.get('has_b_frames')))


def selected(info, settings, kind):
    streams = [stream for stream in info.get('streams', []) if stream['codec_type'] == kind and not empty(info, stream)]
    if settings.get(f'{kind}_mode', 'all') == 'all':
        return streams
    wanted = {language_code(tag) for tag in settings.get(f'{kind}_languages', [])}
    return [stream for stream in streams if stream_language(stream) is None or stream_language(stream) in wanted]


def validate_audio(info, settings):
    if (settings.get('audio_mode', 'all') != 'all' and not selected(info, settings, 'audio')
            and selected(info, {}, 'audio')):
        raise ValueError('Ninguna pista de audio coincide con los idiomas seleccionados. Ajusta el perfil para conservar al menos una pista.')


LPCM = ('pcm_bluray', 'pcm_dvd')
MKV_SUBTITLES = ('subrip', 'srt', 'ass', 'ssa', 'text', 'webvtt', 'hdmv_pgs_subtitle', 'hdmv_text_subtitle',
                 'dvd_subtitle', 'dvb_subtitle', 'arib_caption')


def output_codec(stream, container='mkv'):
    """Codec of a retained track. Only disc PCM and MP4 text change, as Matroska cannot hold them."""
    codec = stream.get('codec_name')
    if container == 'mkv' and codec in LPCM:
        return 'pcm_s16le' if stream.get('sample_fmt') == 's16' else 'pcm_s24le'
    if container == 'mkv' and codec == 'mov_text':
        return 'subrip'
    return codec


def converted(stream, container='mkv'):
    return output_codec(stream, container) != stream.get('codec_name')


def codec_args(info, settings):
    args = []
    container = settings.get('container', 'mkv')
    for kind, letter in [('audio', 'a'), ('subtitle', 's')]:
        for index, stream in enumerate(selected(info, settings, kind)):
            if converted(stream, container):
                args += [f'-c:{letter}:{index}', output_codec(stream, container)]
    return args


def mapping(info, settings):
    validate_audio(info, settings)
    args = []
    for kind, letter in [('audio', 'a'), ('subtitle', 's')]:
        if settings.get(f'{kind}_mode', 'all') == 'all' and not any(
                s['codec_type'] == kind and empty(info, s) for s in info.get('streams', [])):
            args += ['-map', f'0:{letter}?']
            continue
        matches = selected(info, settings, kind)
        for stream in matches:
            args += ['-map', f'0:{stream["index"]}']
    return args


def removes_tracks(info, settings, kinds=('audio', 'subtitle')):
    return any(len(selected(info, settings, kind)) < len(selected(info, {}, kind)) for kind in kinds)


def signature(streams, container=None):
    return [(output_codec(stream, container), stream_language(stream)) for stream in streams]


def disposition(stream, key):
    return bool((stream.get('disposition') or {}).get(key))


def expected_flags(info, settings, kind):
    """Keep track flags and replace a removed default audio predictably."""
    retained = selected(info, settings, kind)
    defaults = [disposition(stream, 'default') for stream in retained]
    original_default = any(disposition(stream, 'default') for stream in info.get('streams', [])
                           if stream['codec_type'] == kind)
    # MP4 enables a track of each retained type even without an explicit
    # default flag. Pick the fallback deliberately and verify what was muxed.
    mp4 = settings.get('container', 'mkv') == 'mp4'
    if retained and not any(defaults):
        if kind == 'audio' and (original_default or mp4):
            index = next((i for i, stream in enumerate(retained) if stream_language(stream) is not None), 0)
            defaults[index] = True
        elif kind == 'subtitle' and mp4:
            index = next((i for i, stream in enumerate(retained) if disposition(stream, 'forced')), 0)
            defaults[index] = True
    return [(default, disposition(stream, 'forced')) for default, stream in zip(defaults, retained)]


def disposition_args(info, settings):
    args = []
    for kind, letter in [('audio', 'a'), ('subtitle', 's')]:
        for index, (default, forced) in enumerate(expected_flags(info, settings, kind)):
            # Modify only these two flags in the original disposition. Explicit
            # options prevent FFmpeg from inventing a default subtitle track.
            flags = ('+default' if default else '-default') + ('+forced' if forced else '-forced')
            args += [f'-disposition:{letter}:{index}', flags]
    return args
