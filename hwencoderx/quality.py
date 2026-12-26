"""Conservative hardware-specific starting profiles, not a perceptual guarantee."""
import math

from . import profiles, tracks

PROFILE_VERSION = 27
MODES = {'balanced': 'Automático · Estándar', 'quality': 'Automático · Priorizar calidad',
         'compression': 'Automático · Priorizar compresión', 'manual': 'Manual',
         'disabled': 'Desactivado',
         'bitrate_percent': 'Reducción de bitrate', 'bitrate_target': 'Bitrate objetivo',
         'size_target': 'Tamaño objetivo'}


BOUNDS = profiles.RESOLUTION_BOUNDS

# Local preservation targets: mean and 95th-percentile score loss relative
# to the decoded source. These are HWEncoderX policy, not normative ITU scores.
AUTOMATIC_LOSS_TARGETS = {
    ('hd', False): {'quality': (2.0, 4.0), 'balanced': (3.5, 7.0), 'compression': (4.5, 8.0)},
    ('hd', True): {'quality': (2.5, 5.0), 'balanced': (4.0, 7.0), 'compression': (5.5, 9.0)},
    ('uhd', False): {'quality': (2.5, 5.0), 'balanced': (4.5, 7.0), 'compression': (6.0, 9.0)},
    ('uhd', True): {'quality': (3.5, 6.0), 'balanced': (6.0, 9.0), 'compression': (7.5, 11.0)},
}


def h264_to_hevc_sdr(classification):
    return (classification.get('source_codec') == 'h264' and classification.get('codec') == 'hevc'
            and classification.get('signal') == 'sdr')


def native_uhd_hevc(classification):
    return (classification.get('source_codec') == 'hevc' and classification.get('codec') == 'hevc'
            and classification.get('resolution') == 'uhd' and classification.get('signal') in ('sdr', 'hdr', 'dv'))


def automatic_targets(classification):
    if h264_to_hevc_sdr(classification) and classification['resolution'] == 'hd':
        # Advisory mode goals, independent of explicitly requested perceptual analysis.
        return {'quality': (2.0, 4.0), 'balanced': (4.5, 8.0), 'compression': (6.0, 10.0)}
    return AUTOMATIC_LOSS_TARGETS[(classification['resolution'], classification['signal'] in ('hdr', 'dv'))]


def resizing(settings, info=None):
    resolution = settings.get('resolution', 'original')
    if resolution == 'auto':
        resolution = profiles.viewing_target(settings)['candidate']
    bounds = BOUNDS.get(resolution)
    if not bounds:
        return False
    if not info or not info.get('width') or not info.get('height'):
        return True
    return info['width'] > bounds[0] or info['height'] > bounds[1]


def scaling_mode(settings, info, engine):
    if not resizing(settings, info):
        return 'original'
    mode = settings.get('scale_mode', 'auto')
    if mode == 'auto':
        return 'quality' if 'quality' in engine.get('scale_modes', []) else 'fast'
    return mode


def depth(settings, info):
    if profiles.operation(settings) == 'copy':
        return info.get('bit_depth', 8)
    if profiles.operation(settings) == 'recompress':
        original = info.get('bit_depth', 8)
        if original not in (8, 10) or (original == 10 and settings['codec'] == 'h264'):
            raise ValueError('Esta profundidad del original no tiene una ruta de recompresión GPU validada.')
        return original
    requested = settings.get('bit_depth', 'auto')
    if settings.get('color', 'sdr') != 'sdr' and info.get('hdr', 'SDR') != 'SDR':
        return 10
    if requested == '10' and settings['codec'] == 'h264':
        raise ValueError('Este perfil H.264 utiliza salida de 8 bits. Selecciona HEVC/AV1 para 10 bits.')
    return 10 if requested == '10' or (requested == 'auto' and settings['codec'] != 'h264' and info.get('bit_depth', 8) > 8) else 8


def calibrated_intel_dolby_vision(engine, info, settings):
    return (engine['id'] == 'vaapi' and 'alder lake-p' in engine.get('name', '').lower()
            and info.get('hdr') == 'Dolby Vision' and settings.get('codec') == 'hevc'
            and settings.get('color') == 'preserve')


def source_density(info):
    basis = info.get('quality_basis', info)
    bitrate = video_bitrate(basis) or basis.get('container_bitrate') or video_bitrate(info)
    pixels = (basis.get('width') or info.get('width') or 0) * (basis.get('height') or info.get('height') or 0)
    fps = basis.get('fps') or info.get('fps') or 24
    return bitrate / (pixels * fps) if bitrate and pixels and fps > 0 else None


# Minimum source density, measured reference density, and target bitrate
# fractions (quality, balanced, compression) from the 4K remux trials.
QSV_UHD_RECOMPRESSION_RATES = {
    'SDR': (.32, .46, (.33, .22, .18)),
    'HDR10': (.32, .32, (.68, .60, .40)),
    'Dolby Vision': (.40, .43, (.91, .85, .80)),
}
REMBRANDT_UHD_RECOMPRESSION_RATES = {
    'Dolby Vision': (.42, .43, (.96, .90, .80)),
}


def native_automatic_scale(settings, info, engine, seed_scale=None):
    backend = engine['id']
    name = engine.get('name', '').lower()
    if backend == 'qsv':
        profiles_by_range = QSV_UHD_RECOMPRESSION_RATES
        tested_family = 'alder lake-p' in name
        supported_formats = engine.get('qsv_adaptive_bitrate_formats', {})
    elif backend == 'vaapi' and ('rembrandt' in name or '680m' in name):
        profiles_by_range = REMBRANDT_UHD_RECOMPRESSION_RATES
        tested_family = True
        supported_formats = engine.get('bitrate_formats', {})
    else:
        return None
    if (not profiles.automatic_hevc_recompression(settings, info)
            or profiles.perceptual_enabled(settings) or settings.get('_perceptual_value') is not None
            or info.get('bit_depth') != 10 or info.get('hdr') not in profiles_by_range
            or not (info.get('width', 0) > 2560 or info.get('height', 0) > 1440)):
        return None
    minimum_density, reference_density, rates = profiles_by_range[info['hdr']]
    scale = rates[profiles.AUTOMATIC_QUALITY.index(settings['quality_mode'])] if seed_scale is None else seed_scale
    fixed_rate = settings.get('_automatic_bitrate')
    density = source_density(info)
    if not fixed_rate and (not tested_family or density is None or density < minimum_density):
        return None
    if 'p010le' not in supported_formats.get('hevc', []):
        if fixed_rate:
            raise ValueError('La ruta de bitrate variable medida no está disponible en esta GPU.')
        return None
    if fixed_rate:
        return settings.get('_automatic_rate_scale', scale)
    # Keep at least the tested bits per pixel per frame as source density falls.
    return scale * max(1, reference_density / density)


def native_perceptual_rate(settings, info, engine):
    # On dense UHD Dolby Vision sources the integer ICQ steps can span a
    # large bitrate interval. Validated adaptive VBR can search that interval.
    backend = engine['id']
    name = engine.get('name', '').lower()
    if backend == 'qsv':
        minimum_density = .32
        supported_formats = engine.get('qsv_adaptive_bitrate_formats', {})
    elif backend == 'vaapi' and ('rembrandt' in name or '680m' in name):
        minimum_density = .42
        supported_formats = engine.get('bitrate_formats', {})
    else:
        return False
    if (settings.get('quality_mode') != 'disabled'
            or profiles.operation(settings) != 'recompress' or profiles.limit_mode(settings) != 'none'
            or info.get('hdr') != 'Dolby Vision' or info.get('codec') != 'hevc'
            or not (info.get('width', 0) > 2560 or info.get('height', 0) > 1440)):
        return False
    fixed_rate = settings.get('_fixed_perceptual') and settings.get('_perceptual_bitrate')
    density = source_density(info)
    if not fixed_rate and (not profiles.perceptual_enabled(settings) or density is None or density < minimum_density):
        return False
    supported = 'p010le' in supported_formats.get('hevc', [])
    if not supported and (fixed_rate or settings.get('_perceptual_rate_search')):
        raise ValueError('La ruta de bitrate adaptativo medida no está disponible en esta GPU.')
    return supported


def quality_class(settings, info):
    width, height = info.get('width') or 1920, info.get('height') or 1080
    bounds = BOUNDS.get(settings.get('resolution'))
    if bounds and width and height:
        scale = min(1, bounds[0] / width, bounds[1] / height)
        width, height = width * scale, height * scale
    source_hdr = info.get('hdr', 'SDR')
    signal = ('sdr' if source_hdr == 'SDR' else 'hdr_sdr' if settings.get('color') == 'sdr'
              else 'dv' if source_hdr == 'Dolby Vision' else 'hdr')
    return {'codec':settings['codec'], 'source_codec':info.get('codec', settings['codec']),
            'signal':signal, 'resolution':'uhd' if width > 2560 or height > 1440 else 'hd',
            'density':source_density(info)}


def native_hdr_quality(settings, info, engine, mode):
    """Start from measured UHD HDR profiles spanning streaming and remux rates."""
    if (settings.get('codec') != 'hevc' or settings.get('color') not in ('preserve', 'hdr10')
            or info.get('hdr', 'SDR') == 'SDR' or not (info.get('width', 0) > 2560 or info.get('height', 0) > 1440)):
        return None
    backend = engine['id']
    name = engine.get('name', '').lower()
    dv = info.get('hdr') == 'Dolby Vision'
    if backend == 'nvenc':
        high, low = (18, 20, 23), (24, 26, 28)
    elif backend == 'qsv' and 'alder lake-p' in name:
        # The HDR10 trial required substantially finer quantization than DV.
        high, low = ((4, 6, 10), (10, 14, 18)) if dv else ((2, 4, 4), (4, 6, 8))
    elif backend == 'vaapi' and 'alder lake-p' in name:
        high, low = ((13, 16, 18), (17, 20, 22)) if dv else ((12, 14, 15), (15, 17, 19))
    elif backend == 'vaapi' and ('rembrandt' in name or '680m' in name):
        high, low = (14, 16, 18), (19, 22, 25)
    else:
        return None
    high_density = .44
    if profiles.automatic_hevc_recompression(settings, info):
        # Dense native UHD sources can still grow with fidelity-only presets.
        # Keep the AVC and HDR-to-SDR conversion presets independent.
        if dv:
            if backend == 'nvenc':
                high = (18, 19, 20)
            elif backend == 'qsv' and 'alder lake-p' in name:
                high = (8, 9, 10)
            elif backend == 'vaapi' and 'alder lake-p' in name:
                high = (16, 18, 20)
            elif backend == 'vaapi' and ('rembrandt' in name or '680m' in name):
                high = (15, 16, 17)
        else:
            high_density = .32
            if backend == 'nvenc':
                # Keep perceptual search seeds from the previous measured profile.
                high = (18, 22, 24) if settings.get('_perceptual_seed') else (18, 19, 21)
            elif backend == 'qsv' and 'alder lake-p' in name:
                high, low = (4, 6, 8), (4, 6, 8)
            elif backend == 'vaapi' and ('rembrandt' in name or '680m' in name):
                high = (8, 10, 11)
    density = source_density(info)
    # Bits per pixel per frame, anchored to the UHD WEB-DL and remux trials.
    # Unknown source rates use the middle of the measured range.
    fraction = .5 if density is None else min(1, max(0, math.log2(high_density / density) / math.log2(high_density / .13)))
    index = profiles.AUTOMATIC_QUALITY.index(mode)
    return round(high[index] + fraction * (low[index] - high[index]))


def regular_hevc_quality(settings, info, engine, mode):
    """Conservative HEVC defaults for the supported hardware families."""
    if settings.get('codec') != 'hevc' or not info.get('width') or not info.get('height'):
        return None
    backend = engine['id']
    name = engine.get('name', '').lower()
    values = {'nvenc': (20, 23, 26), 'qsv': (14, 18, 22), 'vaapi': (17, 20, 24)}[backend]
    if info.get('hdr', 'SDR') == 'SDR':
        if backend == 'qsv' and 'alder lake-p' in name:
            values = (8, 11, 12)
        elif backend == 'vaapi' and 'alder lake-p' in name:
            values = (14, 17, 20)
        elif backend == 'vaapi' and ('rembrandt' in name or '680m' in name):
            values = (17, 18, 22)
            if (profiles.automatic_hevc_recompression(settings, info) and info.get('bit_depth') == 10
                    and native_uhd_hevc(quality_class(settings, info)) and (source_density(info) or 0) >= .32):
                values = (15, 18, 22)
        if info.get('codec') == 'h264' and profiles.operation(settings) == 'convert':
            # Re-encoding AVC needs its own compression-oriented starting values.
            # Recent SDR trials cover Pascal NVENC, Alder Lake QSV/VAAPI and Rembrandt VAAPI.
            if backend == 'nvenc':
                values = (26, 27, 30) if 'quadro p1000' in name else (25, 26, 29)
            elif backend == 'qsv' and 'alder lake-p' in name:
                values = (14, 15, 17)
            elif backend == 'vaapi' and 'alder lake-p' in name:
                values = (16, 17, 21)
            elif backend == 'vaapi' and ('rembrandt' in name or '680m' in name):
                values = (18, 19, 21)
            elif backend == 'qsv':
                values = (17, 18, 22)
            elif backend == 'vaapi':
                values = (19, 20, 24)
    elif settings.get('color') == 'sdr':
        if backend == 'nvenc':
            values = (20, 24, 26)
        elif backend == 'qsv' and 'alder lake-p' in name:
            values = (2, 4, 6)
        elif backend == 'vaapi' and 'alder lake-p' in name:
            values = (14, 17, 20)
    return values[profiles.AUTOMATIC_QUALITY.index(mode)]


def calibrated_value(settings, info, engine, mode, fallback):
    """Use nearby measurements of the same codec, range and resolution class."""
    classification = quality_class(settings, info)
    density = classification['density']
    if density is None:
        return fallback, None
    keys = ('codec', 'source_codec', 'signal', 'resolution')
    native_recompression = profiles.automatic_hevc_recompression(settings, info) and native_uhd_hevc(classification)
    values_key = 'recompression_values' if native_recompression else 'values'
    anchors = [a for a in engine.get('quality_calibration', [])
               if all(a.get(k) == classification[k] for k in keys)
               and a.get('density', 0) > 0
               and (mode in a.get(values_key, {}) or (not native_recompression and mode in a.get('estimated_values', {})))
               and .5 <= density / a['density'] <= 2]
    if not anchors:
        return fallback, None

    def value(anchor):
        measured = anchor.get(values_key, {})
        return measured[mode] if mode in measured else anchor['estimated_values'][mode]

    anchors.sort(key=lambda anchor: anchor['density'])
    lower = [a for a in anchors if a['density'] <= density]
    upper = [a for a in anchors if a['density'] >= density]
    if lower and upper and lower[-1]['density'] != upper[0]['density']:
        left, right = lower[-1], upper[0]
        fraction = math.log(density / left['density']) / math.log(right['density'] / left['density'])
        result = round(value(left) + fraction * (value(right) - value(left)))
        used = [left, right]
    else:
        nearest = min(anchors, key=lambda a: abs(math.log(density / a['density'])))
        weight = max(0, 1 - abs(math.log2(density / nearest['density'])))
        result = round(fallback + weight * (value(nearest) - fallback))
        used = [nearest]
    # Extrapolated limits can only increase fidelity. They do not establish
    # that the measured target was reached, so do not mark them as calibrated.
    if any(mode not in anchor.get(values_key, {}) for anchor in used):
        return max(1, min(51, result, fallback)), None
    return max(1, min(51, result)), [anchor['density'] for anchor in used]


def _automatic_value(settings, info, engine, mode):
    # CQ, ICQ and QP are independent hardware scales.
    table = {'nvenc': (19,23,26),
             'qsv': (18,22,25), 'vaapi': (18,22,25)}
    index = profiles.AUTOMATIC_QUALITY.index(mode)
    value = native_hdr_quality(settings, info, engine, mode)
    if value is None:
        value = regular_hevc_quality(settings, info, engine, mode)
    if value is None:
        value = table[engine['id']][index] + (2 if settings['codec'] == 'av1' else 0)
    if info.get('height', 1080) <= 720 or info.get('fps', 0) > 50:
        value -= 1
    value = max(1, value)
    calibrated, anchors = calibrated_value(settings, info, engine, mode, value)
    # A short calibration is representative of the encoder, but cannot prove
    # every scene of a different film tolerates aggressive compression.
    selected = min(calibrated, value + 2)
    if profiles.automatic_savings_required(settings, info) and (mode != 'quality' or not anchors):
        # Measured quality-first settings already demonstrated a reduction;
        # an extra quantizer step could erase that verified saving.
        selected = max(1, selected - 1)
    return selected, anchors


def automatic_value(settings, info, engine, mode):
    # Interpolating separate calibrated profiles can cross at intermediate
    # densities. Keep the more quality-oriented option at least as conservative.
    modes = profiles.AUTOMATIC_QUALITY
    requested = _automatic_value(settings, info, engine, mode)
    safest = min((requested, *(_automatic_value(settings, info, engine, candidate)
                              for candidate in modes[modes.index(mode) + 1:])), key=lambda result: result[0])
    return requested if safest[0] == requested[0] else (safest[0], None)


def nvenc_quality_ceiling(settings, info):
    """Common CQ peak headroom, independent of the selected quality mode."""
    basis = info.get('quality_basis', info)
    source_rate = (video_bitrate(basis) or video_bitrate(info)
                   or basis.get('container_bitrate') or info.get('container_bitrate') or 0)
    width, height = info.get('width') or 1920, info.get('height') or 1080
    bounds = BOUNDS.get(settings.get('resolution'))
    if bounds and width and height:
        factor = min(1, bounds[0] / width, bounds[1] / height)
        width, height = width * factor, height * factor
    minimum = 12_000_000 * width * height / (1920 * 1080) * max(1, (info.get('fps') or 24) / 24)
    return max(int(minimum), source_rate)


def resolve(settings, info, engine):
    if profiles.perceptual_enabled(settings) or settings.get('resolution') == 'auto':
        settings = profiles.effective(settings, info)
    mode = settings.get('quality_mode', 'balanced')
    if profiles.operation(settings) == 'copy':
        return {'mode': 'copy', 'label': 'Copia directa', 'bit_depth': info.get('bit_depth', 8),
                'profile_version': PROFILE_VERSION, 'video_processing': 'copy'}
    legacy = mode in profiles.LIMIT_MODES
    fixed = profiles.perceptual_enabled(settings)
    native_rate = native_perceptual_rate(settings, info, engine)
    automatic_scale = native_automatic_scale(settings, info, engine)
    quality_mode = 'balanced' if legacy or (mode == 'disabled' and (fixed or settings.get('_perceptual_value') is not None)) else mode
    anchors = None
    if native_rate or automatic_scale is not None:
        value = None
    elif quality_mode == 'disabled':
        if not profiles.bitrate_mode(settings):
            raise ValueError('Activa un objetivo de compresión para desactivar el control de calidad')
        value = None
    elif quality_mode == 'manual':
        value = int(settings['quality'])
    else:
        seed_settings = settings
        seed_mode = quality_mode
        if (mode == 'disabled' and fixed and engine['id'] in ('nvenc', 'qsv')
                and profiles.operation(settings) == 'recompress'
                and profiles.limit_mode(settings) == 'none' and native_uhd_hevc(quality_class(settings, info))):
            # Start the measured search with the native HEVC profiles, whose
            # bitrate and quality have already been checked on UHD remuxes.
            seed_mode = 'quality' if info.get('hdr') == 'Dolby Vision' else 'compression'
            seed_settings = {**settings, 'quality_mode': seed_mode, '_perceptual_seed': True}
        value, anchors = automatic_value(seed_settings, info, engine, seed_mode)
    if value is not None and settings.get('_perceptual_value') is not None:
        value = int(settings['_perceptual_value'])
    bits = depth(settings, info)
    result = {'mode': mode, 'label': 'Ajuste probado en muestra' if settings.get('_fixed_perceptual') else 'Perceptual' if fixed else MODES[mode], 'value': value, 'bit_depth': bits,
            'pixel_format': 'p010le' if bits == 10 else 'nv12',
            'profile_version': PROFILE_VERSION,
            'basis': 'Perfil por GPU, motor, códec, rango dinámico, resolución y FPS'}
    if mode in profiles.AUTOMATIC_QUALITY and not fixed:
        mean, tail = automatic_targets(quality_class(settings, info))[mode]
        result['quality_target'] = {'mean_drop': mean, 'p95_drop': tail}
    if anchors:
        result['calibration_densities'] = anchors
        result['basis'] = ('Perfil derivado de la calibración local con margen de calidad'
                           if profiles.automatic_savings_required(settings, info) and mode != 'quality'
                           else 'Perfil calibrado en esta GPU con muestras de vídeo')
    if settings.get('_perceptual_skipped'):
        result['perceptual_skipped'] = settings['_perceptual_skipped']
    if fixed:
        result['perceptual_profile'] = {'display': profiles.viewing_target(settings), 'resolution': settings.get('resolution', 'original')}
        result['basis'] = 'Calidad inicial por GPU y pantalla, ajustable mediante análisis perceptual'
    if native_rate or automatic_scale is not None:
        basis = info.get('quality_basis', info)
        source_rate = video_bitrate(basis) or basis.get('container_bitrate') or video_bitrate(info)
        if native_rate:
            scale = settings.get('_rate_scale')
            if scale is None:
                seed_mode = 'compression' if engine['id'] == 'qsv' else 'balanced'
                # The automatic HDR tuning is independent of the measured perceptual search.
                seed_scale = .74 if engine['id'] == 'qsv' else .88
                seed = native_automatic_scale({**settings, 'quality_mode': seed_mode, 'perceptual': False}, info, engine, seed_scale=seed_scale)
                scale = seed if seed is not None else 2 ** (-3 / 12)
            bitrate = int(settings.get('_perceptual_bitrate') or source_rate * scale)
            maxrate = int(settings.get('_perceptual_maxrate') or max(source_rate, bitrate))
            result.update(native_perceptual_rate=True,
                          basis='Bitrate adaptativo Quick Sync evaluado mediante análisis perceptual' if engine['id'] == 'qsv'
                          else 'Bitrate variable VAAPI evaluado mediante análisis perceptual')
        else:
            scale = automatic_scale
            bitrate = int(settings.get('_automatic_bitrate') or source_rate * scale)
            maxrate = int(settings.get('_automatic_maxrate') or max(source_rate, bitrate))
            result.update(native_automatic_rate=True,
                          basis='Perfil de recompresión UHD con bitrate adaptativo Quick Sync' if engine['id'] == 'qsv'
                          else 'Perfil de recompresión UHD con bitrate variable VAAPI')
        result.update(rate_control='vbr', rate_scale=scale, bitrate=bitrate, maxrate=maxrate,
                      bufsize=maxrate, source_bitrate=source_rate)
        result.pop('value', None)
    elif profiles.bitrate_mode(settings):
        limit = settings.get('_compression_limit') or compression_limit(settings, info, sample=bool(settings.get('sample_seconds')))
        duration = min(info.get('duration', 0), settings.get('sample_seconds', info.get('duration', 0)))
        cap = limit.get('max_bitrate', limit.get('budget_bitrate'))
        # Reserve restored HDR metadata and the VBV buffer's initial allowance.
        # A peak at or below this budget is safer than an average target alone.
        reserve = settings.get('_metadata_bitrate', 0)
        if duration <= 0:
            raise ValueError('Se necesita una duración válida para calcular el bitrate.')
        # Retained tracks can consume the whole size target. Keep the requested
        # target for reporting and use the encoder floor for the video stream.
        budget = cap - reserve
        maxrate = max(100_000, int(budget * .96 * duration / (duration + 1) * settings.get('_rate_scale', 1)))
        native = quality_mode != 'disabled' and not settings.get('_force_vbr') and result['pixel_format'] in engine.get('capped_quality_formats', {}).get(settings['codec'], [])
        if quality_mode == 'manual' and not native:
            raise ValueError('La GPU no ha validado calidad manual con bitrate limitado para este formato. Elige un modo automático.')
        fraction = {'quality': .95, 'balanced': .88, 'compression': .75, 'manual': .95, 'disabled': .95}[quality_mode]
        if legacy or settings.get('_perceptual_rate_search'):
            fraction = .95
        result.update(rate_scale=settings.get('_rate_scale', 1), bitrate=max(100_000, int(maxrate * fraction)), maxrate=maxrate, bufsize=maxrate,
                      source_bitrate=video_bitrate(info.get('quality_basis', info)),
                      rate_control='capped_quality' if native and not legacy else 'vbr',
                      compression_limit=limit, metadata_bitrate_reserve=reserve,
                      basis='Presupuesto previo a la codificación, con pico de bitrate limitado y margen de seguridad')
        if result['rate_control'] == 'vbr':
            result.pop('value', None)
    elif engine['id'] == 'nvenc' and result.get('value') is not None:
        # Always leave the same peak headroom for manual, automatic and
        # perceptual CQ. Explicit user limits use the separate VBR path above.
        ceiling = settings.get('_nvenc_cq_maxrate')
        if ceiling is None:
            ceiling = nvenc_quality_ceiling(settings, info)
        if ceiling and ceiling >= 100_000:
            result['cq_maxrate'] = min(int(ceiling), 2_000_000_000)
    return result


def video_bitrate(info):
    if info.get('source_video_bitrate'):
        return info['source_video_bitrate']
    stats = info.get('packet_sizes', {})
    video = stats.get(str(info.get('video_index', 0)))
    if video is not None and info.get('duration', 0) > 0:
        return int(video * 8 / info['duration'])
    return int(info.get('bit_rate') or 0)


def compression_limit(settings, info, sample=False, scene_bitrate=None):
    mode = profiles.limit_mode(settings)
    if mode == 'none':
        return None
    basis = info.get('quality_basis', info)
    original = scene_bitrate if scene_bitrate is not None else video_bitrate(basis)
    limit = {'mode': mode, 'scope': 'scene' if sample else 'full'}
    if mode == 'bitrate_percent':
        if not original:
            raise ValueError('No se puede calcular el bitrate de vídeo original.')
        limit['max_bitrate'] = int(original * (1 - settings.get('bitrate_reduction', 30) / 100))
    elif mode == 'bitrate_target':
        limit['max_bitrate'] = int(settings.get('target_mbps', 10) * 1_000_000)
    else:
        sizes = basis.get('packet_sizes', {})
        duration = basis.get('duration', 0)
        if not sizes or duration <= 0:
            raise ValueError('Se necesita analizar el tamaño de las pistas para calcular el límite.')
        retained = tracks.selected(basis, settings, 'audio') + tracks.selected(basis, settings, 'subtitle')
        retained += [s for s in basis.get('streams', []) if s['codec_type'] == 'attachment']
        fixed_bytes = sum(sizes.get(str(s['index']), int(s.get('extradata_size') or 0) if s['codec_type'] == 'attachment' else 0) for s in retained)
        max_bytes = int(settings.get('target_gb', 10) * 1024**3)
        budget = max_bytes * .99 - fixed_bytes
        limit['budget_bitrate'] = round(8 * budget / duration)
        if sample:
            limit['max_bitrate'] = limit['budget_bitrate']
        else:
            limit['max_bytes'] = max_bytes
    return limit


def check_compression_limit(limit, actual_bitrate, actual_size, video_bytes):
    """Verify the complete muxed output. Never schedule another full encode."""
    if not actual_bitrate or video_bytes is None or video_bytes <= 0:
        raise ValueError('No se pudo verificar el bitrate de vídeo de la salida.')
    result = {**limit, 'actual_bitrate': actual_bitrate, 'actual_bytes': actual_size}
    max_bitrate = limit.get('max_bitrate')
    max_bytes = limit.get('max_bytes')
    result['verified'] = (max_bytes is None or actual_size <= max_bytes) and (max_bitrate is None or actual_bitrate <= max_bitrate)
    return result
