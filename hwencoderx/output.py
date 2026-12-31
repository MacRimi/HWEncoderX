"""Independent container, dynamic-range and resolution policies."""
from . import tracks, profiles

CONTAINERS = {'mkv': 'Matroska', 'mp4': 'MP4'}
UNORDERED = 'El AVI no indica el orden de los fotogramas de este vídeo. Solo se puede convertir el archivo completo.'
UNORDERED_SCENE = 'El AVI no indica el orden de los fotogramas de este vídeo. Desactiva el modo perceptual para convertirlo.'
UNTIMED = 'El MPG no indica el momento de cada fotograma y su cadencia no es constante. No se puede convertir sin perder la sincronización.'
SUBTITLE_NAMES = {'dvb_teletext': 'teletexto', 'eia_608': 'subtítulos CEA-608', 'ttml': 'TTML', 'xsub': 'XSUB'}


def dynamic_preservation(info, settings):
    settings = profiles.effective(settings, info)
    return (profiles.operation(settings) != 'copy' and settings.get('color') == 'preserve'
            and (info.get('hdr') == 'Dolby Vision' or info.get('hdr10plus', False)))


def color(info, settings):
    settings = profiles.effective(settings, info)
    if profiles.operation(settings) == 'copy':
        return info.get('hdr', 'SDR')
    mode = settings.get('color', 'sdr')
    source = info.get('hdr', 'SDR')
    if mode != 'sdr' and settings.get('resolution', 'original') != 'original':
        raise ValueError('En esta versión, cambiar la resolución requiere salida SDR. Usa resolución original para conservar HDR.')
    if mode == 'sdr':
        return 'SDR'
    if mode == 'preserve':
        if source == 'Dolby Vision':
            if info.get('dv_profile') != 8 or info.get('dv_compatibility_id') != 1 or info.get('dv_el_present'):
                raise ValueError('Conservación al recomprimir validada para Dolby Vision 8.1 sin capa de mejora. Para preservar perfiles 5, 7 y otras capas, selecciona Conservar vídeo.')
        if dynamic_preservation(info, settings) and settings.get('container', 'mkv') != 'mkv':
            raise ValueError('La recompresión conservando HDR10+ o Dolby Vision requiere MKV en la ruta validada.')
        target = source
    elif mode == 'hdr10':
        compatible_dv = source == 'Dolby Vision' and info.get('dv_profile') == 8 and info.get('dv_compatibility_id') == 1 and not info.get('dv_el_present')
        if source != 'HDR10' and not compatible_dv:
            raise ValueError('La salida HDR10 admite HDR10/HDR10+ o la capa HDR10 de DV 8.1 sin capa de mejora. No convierte SDR, HLG o DV 5 en HDR10.')
        target = 'HDR10'
    else:
        raise ValueError('Tratamiento de color no permitido')
    if target != 'SDR':
        if settings['codec'] != 'hevc':
            raise ValueError('Conservar HDR requiere HEVC/H.265 en la ruta validada actual')
        if settings.get('bit_depth') == '8':
            raise ValueError('Conservar HDR requiere salida de 10 bits. Selecciona profundidad automática o 10 bits.')
        transfer = 'arib-std-b67' if target == 'HLG' else 'smpte2084'
        if info.get('color_primaries') != 'bt2020' or info.get('color_space') != 'bt2020nc' or info.get('color_transfer') != transfer or info.get('bit_depth', 8) < 10:
            raise ValueError('La señalización o profundidad HDR de la fuente no permite una conservación fiable')
        if settings.get('denoise') or settings.get('deinterlace') or settings.get('sharpen', 'off') != 'off' or any(settings.get(k, d) != d for k,d in [('brightness',0),('contrast',1),('saturation',1),('gamma',1)]):
            raise ValueError('Conservar HDR permite compresión y escalado. Desactiva los filtros de imagen SDR para evitar alterar la curva HDR.')
    return target


def validate_container(info, settings):
    container = settings.get('container', 'mkv')
    if container not in CONTAINERS:
        raise ValueError('Contenedor de salida no permitido')
    if profiles.operation(settings) == 'copy' and tracks.reordered(info):
        raise ValueError(UNORDERED)
    if container == 'mp4':
        if profiles.operation(settings) == 'copy' and any(s['codec_type'] == 'attachment' for s in info.get('streams', [])):
            raise ValueError('MP4 no puede conservar todos los archivos adjuntos. Selecciona MKV.')
        for stream in tracks.selected(info, settings, 'audio') + tracks.selected(info, settings, 'subtitle'):
            kind, codec = stream.get('codec_type'), stream.get('codec_name')
            if kind == 'audio' and codec not in ('aac', 'ac3', 'eac3', 'mp3', 'alac'):
                raise ValueError(f'MP4: la pista de audio {codec} no está habilitada para copia compatible. Selecciona MKV; las pistas seleccionadas se copian sin recodificar.')
            if kind == 'subtitle' and codec != 'mov_text':
                raise ValueError(f'MP4: el subtítulo {codec} no se puede copiar en esta ruta. Selecciona MKV para conservarlo.')
    else:
        for stream in tracks.selected(info, settings, 'subtitle'):
            codec = tracks.output_codec(stream)
            if codec not in tracks.MKV_SUBTITLES:
                name = SUBTITLE_NAMES.get(codec, codec or 'desconocido')
                raise ValueError(f'MKV no admite los subtítulos de la pista {stream["index"]} ({name}). Elige en el perfil otros idiomas de subtítulos.')
    return container
