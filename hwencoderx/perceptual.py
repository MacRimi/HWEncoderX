"""Bounded, per-device quality trials measured on a common display raster."""
import json
import math
import os
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from . import hdr as hdr_tools, media, output, profiles, quality

VMAF = Path(os.getenv('VMAF_HOME', '/opt/vmaf'))
BUDGET_SECONDS = 90
MAX_CANDIDATES = 6
# Maximum mean and 95th-percentile score loss within each sampled scene.
# These are local-library quality goals, calibrated against real GPU trials.
# The 4K@3H model has a 0–110 scale; the full reference score is preserved.
QUALITY_TARGETS = {
    'hd': {False: (3.5, 7.0), True: (5.0, 9.0)},
    'uhd_living': {False: (6.0, 9.0), True: (7.5, 11.0)},
    'uhd_close': {False: (3.0, 6.0), True: (4.0, 8.0)},
}
_ANALYSIS_SLOT = threading.Lock()


class NoCandidate(ValueError):
    def __init__(self, result, message=None):
        self.result = result
        scored = [c for c in result.get('candidates', []) if 'worst_drop' in c and not c.get('passed')]
        if message is None and scored:
            best = min(scored, key=lambda c: max(objective_losses(c)[0] / result['target_drop'],
                                                 objective_losses(c)[1] / result['target_p95_drop']))
            drop, p95 = objective_losses(best)
            message = (f'Omitido: pérdida evaluada para el objetivo de calidad de {drop:.1f} puntos '
                       f'(máximo {result["target_drop"]:g}). Peores fotogramas {p95:.1f}/{result["target_p95_drop"]:g}.')
        super().__init__(message or 'Ninguna muestra alcanza el objetivo perceptual dentro de los ajustes y el tiempo disponibles.')


class BudgetExpired(ValueError):
    pass


class NoTemporarySpace(ValueError):
    """The analysis folder is full. The GPU and the file are not at fault."""

    def __init__(self, message, required=0):
        super().__init__(message)
        self.required = required


def require_space(folder, required):
    free = shutil.disk_usage(folder).free
    if free < required:
        needed, missing = (f'{math.ceil(value / 1024**3 * 10) / 10:.1f} GB'.replace('.', ',')
                           for value in (required, required - free))
        raise NoTemporarySpace(f'Falta espacio en {Path(folder).parent} para el análisis perceptual: necesita {needed} y faltan {missing}.', required)


def disk_full(exc):
    return 'no space left on device' in str(exc).lower()


VIEWING_FIELDS = ('viewing_display', 'screen_resolution', 'screen_inches', 'viewing_distance')


def persistent_profile(settings, *, rule=False):
    """Store the perceptual preference; execution enables trials when applicable."""
    result = {**settings, 'perceptual_trial': False}
    if not eligible(result):
        result['perceptual'] = False
    if result.get('resolution') == 'auto' and not result.get('perceptual'):
        result['resolution'] = 'original'
    return result


def eligible(settings):
    return profiles.perceptual_eligible(settings)


def automatic_resolution_available(settings):
    return (eligible(settings) and profiles.operation(settings) == 'convert'
            and settings.get('color', 'sdr') == 'sdr' and settings.get('resolution', 'original') in ('original', 'auto'))


def request_profile(settings, auto_resolution=False, *, trial=False):
    if trial and not available():
        raise ValueError('El análisis perceptual no está disponible en este servidor.')
    if not eligible(settings):
        raise ValueError('El modo perceptual requiere convertir o recomprimir vídeo, sin calidad manual ni tamaño máximo.')
    if auto_resolution and not automatic_resolution_available(settings):
        raise ValueError('La resolución automática requiere convertir a SDR con resolución original en el perfil.')
    result = {**settings, 'perceptual': True, 'perceptual_trial': trial}
    if auto_resolution:
        result['resolution'] = 'auto'
    return result


def enabled(settings):
    return profiles.perceptual_enabled(settings)


def trial_enabled(settings):
    return bool(settings.get('perceptual_trial') and enabled(settings))


def display(settings):
    return profiles.viewing_target(settings)


def analysis_display(settings, info):
    """Use a common comparison raster for reference and candidate frames.

    Independent perceptual analysis for UHD displays evaluates the simulated
    playback raster, including sources below 4K. Output sizing remains governed
    separately by resolution_options. Fixed-profile measurements retain the
    source-limited canvas used for their calibration.
    """
    screen = display(settings)
    native_height = max(info['height'], info['width'] * 9 / 16)
    simulate_uhd = (screen['height'] == 2160 and
                    settings.get('quality_mode') == 'disabled' and enabled(settings))
    height = screen['height'] if simulate_uhd else max(2, int(min(screen['height'], native_height)) // 2 * 2)
    width = max(2, height * 16 // 9 // 2 * 2)
    model_height = 2160 if height > 1080 else 1080
    return {**screen, 'analysis_width': width, 'analysis_height': height,
            'analysis_model_height': model_height,
            'analysis_model': screen['model'] if model_height == 2160 else '3d0h',
            'analysis_upscaled': height > native_height}


def analysis_raster(screen):
    height = screen.get('analysis_height', screen['height'])
    return screen.get('analysis_width', height * 16 // 9), height


def resolution_options(settings, info, screen):
    def actual(value):
        return value if quality.resizing({**settings, 'resolution': value}, info) else 'original'
    if settings.get('resolution') != 'auto':
        resolution = actual(settings.get('resolution', 'original'))
        return resolution, resolution
    return actual(screen['candidate']), actual(str(screen['height']))


def model_path(screen, fps, hdr):
    name = 'hdr_vmaf_v1.1.8' if hdr else 'vmaf_v1.0.16'
    if fps >= 48:
        name += '_hfr'
    suffix = f"_{screen.get('analysis_model', screen['model'])}" + ('_2160' if screen.get('analysis_model_height', screen['height']) == 2160 else '')
    return VMAF / 'models' / name / (name + suffix + '.json')


def available():
    return (VMAF / 'vmaf').is_file() and all(model_path(screen, fps, hdr).is_file()
        for screen in ({'height': 1080, 'model': '3d0h'}, {'height': 2160, 'model': '1d5h'}, {'height': 2160, 'model': '3d0h'})
        for fps in (24, 60) for hdr in (False, True))


def prefix(plan, source):
    args = list(plan[:plan.index('-i')])
    if '-ss' in args:
        index = args.index('-ss')
        del args[index:index+2]
    return [*args, '-i', str(source)]


def graph(plan):
    return plan[plan.index('-vf') + 1]


def encoder_options(plan):
    return plan[plan.index('-c:v'):plan.index('-c:a')]


def signature(plan):
    return (tuple(prefix(plan, 'source')), graph(plan), tuple(encoder_options(plan)))


def raw_args(plan, source, target, screen, pixel_format, frames, seek=None, frame_start=None):
    filters = graph(plan)
    # The existing conversion graph ends either in device surfaces or in a
    # downloaded NV12/P010 frame after a GPU API transfer. Only the metric's
    # raw raster is converted to planar 10-bit and fitted to the display.
    if not filters.endswith('hwdownload,format=' + pixel_format):
        filters += ',hwdownload,format=' + pixel_format
    # Repeated input seeking can produce different decoded frames on open GOPs
    # even when the reported timestamps match. Short clips can be decoded in order.
    if frame_start is not None and frame_start > 0:
        filters += f',select=gte(n\\,{frame_start})'
    w, h = analysis_raster(screen)
    filters += (f',scale=w={w}:h={h}:force_original_aspect_ratio=decrease:force_divisible_by=2:flags=lanczos'
                f',format=yuv420p10le,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2')
    args = prefix(plan, source)
    if frame_start is None and seek is not None and seek > 0:
        index = args.index('-i')
        args[index:index] = ['-ss', str(seek)]
    return [*args, '-map', '0:v:0', '-an', '-sn', '-dn', '-vf', filters,
            '-frames:v', str(frames), '-fps_mode', 'passthrough', '-enc_time_base', 'demux',
            '-c:v', 'rawvideo', '-threads', '1', '-stats_enc_post:v:0', 'pipe:1',
            '-stats_enc_post_fmt:v:0', 'sample_pts={t}', '-f', 'rawvideo', str(target)]


def decode_plan(engine, pixel_format):
    backend = engine['id']
    accel = 'cuda' if backend == 'nvenc' else backend
    device = (['-init_hw_device', f"vaapi=enc:{engine['device']}"] if backend == 'vaapi'
              else media.device_args(backend, engine))
    return [media.FFMPEG, '-hide_banner', '-v', 'error', '-xerror', '-nostdin', '-n',
            '-noauto_conversion_filters', '-filter_threads', '1', '-threads', '2', *device,
            '-hwaccel', accel, '-hwaccel_device', 'enc', '-hwaccel_output_format', accel,
            '-i', 'source', '-vf', f'scale_{accel}=w=iw:h=ih:format={pixel_format}']


def sample_args(plan, source, target, frames, *, seek=None):
    inputs = prefix(plan, source)
    if seek is not None:
        index = inputs.index('-i')
        inputs[index:index] = ['-ss', str(seek)]
    args = [*inputs, '-map', '0:v:0', '-map_metadata', '-1', '-map_chapters', '-1',
            '-vf', graph(plan), *encoder_options(plan), '-an', '-sn', '-dn', '-frames:v', str(frames),
            '-fps_mode', 'passthrough']
    for key in ('-enc_time_base', '-color_primaries', '-color_trc', '-colorspace', '-color_range', '-bsf:v'):
        if key in plan:
            args += [key, plan[plan.index(key) + 1]]
    return [*args, '-f', 'matroska', str(target)]


def metric_args(reference, distorted, report, screen, model, geometry, hdr, info):
    width, height, depth = geometry
    w, h = analysis_raster(screen)
    params = f'path={model}:cambi.enc_width={width}:cambi.enc_height={height}:cambi.enc_bitdepth={depth}'
    args = [str(VMAF / 'vmaf'), '-r', str(reference), '-d', str(distorted), '-w', str(w), '-h', str(h),
            '-p', '420', '-b', '10', '-m', params, '--threads', '1', '--subsample', '4', '--json', '-o', str(report), '--quiet']
    if hdr:
        # DV 8.1 and HDR10+ are measured on their compatible HDR base layer.
        # The existing HDR reinjection and verification separately validate dynamic metadata.
        transfer = 'hlg' if info.get('color_transfer') == 'arib-std-b67' else 'pq'
        color_range = 'full' if info.get('color_range') == 'pc' else 'limited'
        for suffix in ('ref', 'dist'):
            args += [f'--color_range_{suffix}', color_range, f'--color_primaries_{suffix}', 'bt2020',
                     f'--color_trc_{suffix}', transfer, f'--color_matrix_{suffix}', 'bt2020nc']
    return args


def frame_scores(report):
    result = json.loads(report.read_text())
    scores = {f['frameNum']: f['metrics']['vmaf'] for f in result['frames']}
    if len(scores) < 3 or not all(math.isfinite(v) for v in scores.values()):
        raise ValueError('La muestra no aporta suficientes fotogramas válidos para VMAF.')
    return scores


def comparison(reference, candidate):
    if reference.keys() != candidate.keys():
        raise ValueError('VMAF recibió fotogramas desalineados.')
    losses = sorted(max(0, reference[n] - candidate[n]) for n in reference)
    return {'score': round(sum(candidate.values()) / len(candidate), 2),
            'reference': round(sum(reference.values()) / len(reference), 2),
            'drop': round(sum(losses) / len(losses), 2),
            'p95_drop': round(losses[math.ceil(.95 * len(losses))-1], 2)}


def quality_targets(screen, hdr):
    model = screen.get('analysis_model', screen['model'])
    height = screen.get('analysis_model_height', screen['height'])
    viewing = 'hd' if height == 1080 else 'uhd_living' if model == '3d0h' else 'uhd_close'
    return QUALITY_TARGETS[viewing][hdr]


def objective_losses(candidate):
    return candidate.get('worst_drop'), candidate.get('worst_p95_drop')


def raw_timeline(log, frames):
    times = [float(line.split('=', 1)[1]) for line in log.splitlines() if line.startswith('sample_pts=')]
    if len(times) != frames or not all(math.isfinite(value) for value in times):
        raise ValueError('No se pudo verificar la secuencia temporal de los fotogramas de análisis.')
    return times


def video_packets(clip, frames, run, *, picture_times=None, offset=0):
    interval = ['-read_intervals', f'{offset:.6f}%+5'] if picture_times is not None else []
    data = json.loads(run([media.FFPROBE, '-v', 'error', '-select_streams', 'v:0', *interval, '-show_packets',
                           '-show_entries', 'packet=pts_time,size', '-of', 'json', str(clip)]))['packets']
    ordered = sorted((float(p['pts_time']), int(p['size'])) for p in data if 'pts_time' in p and 'size' in p)
    if picture_times is not None:
        # A field-coded picture may occupy two packets. Count every packet
        # that contributes to the decoded pictures in the reference sample.
        start = offset + picture_times[0]
        end = offset + picture_times[-1] + (picture_times[-1] - picture_times[-2])
        ordered = [(pts, size) for pts, size in ordered if start - .000001 <= pts < end - .000001]
    if len(ordered) < frames:
        raise ValueError('No se pudo medir el tamaño de los fotogramas de referencia.')
    return ordered if picture_times is not None else ordered[:frames]


def near_miss(candidate, target_drop, target_p95):
    drop, p95 = objective_losses(candidate)
    return (not candidate.get('passed') and drop is not None and p95 is not None
            and drop <= target_drop + 1.5
            and p95 <= target_p95 + 2
            and candidate['estimated_video_saving_percent'] >= 10)


def dimensions(path, run):
    data = json.loads(run([media.FFPROBE, '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                           'stream=width,height,pix_fmt', '-of', 'json', str(path)]))['streams'][0]
    return data['width'], data['height'], 10 if '10' in data['pix_fmt'] else 8


def saves_space(measurement):
    return 'bytes' in measurement and measurement['bytes'] < measurement['source_bytes']


def preferred_candidate(candidates, target_drop, target_p95, *, require_encoding=False):
    """First respect the storage objective, then choose the best measured quality."""
    saving = [item for item in candidates if saves_space(item[0])]
    passing = [item for item in saving if item[0]['passed']]
    if passing:
        return min(passing, key=lambda item: item[0]['bytes'])
    if require_encoding:
        # If no trial passes, favor a smaller encode over a larger file
        # that also misses the target. An ISO must still be encoded.
        passing = [item for item in candidates if item[0]['passed']]
        if passing:
            return min(passing, key=lambda item: item[0]['bytes'])
        if not saving:
            saving = candidates
    if saving:
        return min(saving, key=lambda item: (max(objective_losses(item[0])[0]/target_drop,
                                                  objective_losses(item[0])[1]/target_p95), item[0]['bytes']))
    return None


def quality_increase_step(candidate, target_drop, target_p95):
    drop, p95 = objective_losses(candidate)
    excess = max(drop-target_drop, (p95-target_p95)/2)
    return 1 if excess <= .75 else 2 if excess <= 2.5 else min(12, max(3, math.ceil(excess)))


def next_quality_value(candidates, resolution, value, minimum, target_drop, target_p95, *, fine_search=False):
    if value is None:
        return None
    measured = [c for c in candidates if c['resolution'] == resolution and 'bytes' in c and c['value'] is not None]
    rejected = [c for c in candidates if c['resolution'] == resolution and c.get('rejected_early') and c['value'] is not None]
    current = candidates[-1]
    if current.get('rejected_early'):
        lower = max((c['value'] for c in measured if c['passed'] and saves_space(c) and c['value'] < value), default=None)
        if lower is not None:
            proposed = (lower + value) // 2
        else:
            proposed = max(minimum, value-quality_increase_step(current, target_drop, target_p95))
            lower_growth = max((c['value'] for c in measured if not saves_space(c) and c['value'] < value), default=None)
            if lower_growth is not None:
                proposed = max(proposed, lower_growth+1)
        tested = {c['value'] for c in candidates if c['resolution'] == resolution}
        return proposed if minimum <= proposed <= 35 and proposed not in tested else None
    if 'bytes' not in current:
        return None
    saving = saves_space(current)
    passing = saving and current['passed']
    if not saving:
        # A larger quantizer spends fewer bits. Never search toward a larger
        # file when the current trial already exceeds the original.
        growth = current['bytes'] / current['source_bytes']
        step = max(1, min(8, math.ceil(math.log2(max(1, growth)) * 6)))
        upper = min((c['value'] for c in measured if saves_space(c) and c['value'] > value), default=None)
        proposed = (value + upper) // 2 if upper is not None else min(35, value + step)
    elif passing:
        upper = min((c['value'] for c in measured + rejected if not c['passed'] and c['value'] > value), default=None)
        drop, p95 = objective_losses(current)
        step = 1 if fine_search and (target_drop - drop <= 1 or target_p95 - p95 <= 2) else 3
        proposed = (value + upper) // 2 if upper is not None else min(35, value + step)
    else:
        lower_pass = max((c['value'] for c in measured if saves_space(c) and c['passed'] and c['value'] < value), default=None)
        lower_growth = max((c['value'] for c in measured if not saves_space(c) and c['value'] < value), default=None)
        if lower_pass is not None:
            proposed = (value + lower_pass) // 2
        else:
            proposed = max(minimum, value-quality_increase_step(current, target_drop, target_p95))
        if lower_growth is not None:
            proposed = max(proposed, lower_growth+1)
    tested = {c['value'] for c in candidates if c['resolution'] == resolution}
    return proposed if minimum <= proposed <= 35 and proposed not in tested else None


def scene_passes(measurement, target_drop, target_p95):
    return (measurement['drop'] <= target_drop
            and measurement['p95_drop'] <= target_p95)


def prioritize_scenes(scenes, candidates, resolution, target_drop, target_p95):
    # Packet sizes seed the order. The measured perceptual loss takes
    # precedence once a candidate has been assessed on that scene.
    difficulty = {}
    for candidate in candidates:
        if candidate['resolution'] != resolution:
            continue
        for scene in candidate.get('scenes', []):
            index = scene.get('scene_index')
            if index is None:
                continue
            severity = max(scene['drop'] / target_drop,
                           scene['p95_drop'] / target_p95)
            difficulty[index] = max(difficulty.get(index, 0), severity)
    return sorted(range(len(scenes)), key=lambda index: (
        difficulty.get(index, -1), sum(size for _, size in scenes[index][4])), reverse=True)


def scene_fractions(duration, sample=False):
    """Cover evenly spaced time intervals, avoiding the opening and end credits."""
    if duration < 12:
        return (.1,)
    if sample or duration < 120:
        return (.20, .70)
    # Increasing coverage with duration without scanning the whole file.
    count = 3 if duration < 20 * 60 else 4 if duration < 45 * 60 else 5 if duration < 90 * 60 else 6
    return tuple((index + .5) / count for index in range(count))


def scene_frame_count(fps, duration, count):
    frames = min(48, max(16, round(fps * 1.25)))
    if count > 3:
        # Keep the total sampled frame count bounded as coverage expands.
        # At least four VMAF measurements (subsample=4) per reference window.
        frames = max(16, round(frames * 3 / count))
    return min(frames, max(1, int(duration * fps)))


def optimize(source, target, info, settings, gpu, engine, resolved, run_aux, report, cancelled, *, sample=False):
    if not available():
        raise ValueError('El motor de análisis perceptual VMAF no está instalado. Actualiza la imagen de HWEncoderX.')
    screen = analysis_display(settings, info)
    require_encoding = not sample and profiles.iso_encoding(settings)
    target_color = output.color(info, settings)
    hdr = target_color != 'SDR'
    first_resolution, full_resolution = resolution_options(settings, info, screen)
    target_drop, target_p95 = quality_targets(screen, hdr)
    native_uhd_search = (settings.get('quality_mode') == 'disabled'
                         and profiles.operation(settings) == 'recompress'
                         and profiles.limit_mode(settings) == 'none'
                         and quality.native_uhd_hevc(quality.quality_class(settings, info)))
    result = {'model': model_path(screen, info['fps'], hdr).name, 'display': screen,
              'target_drop': target_drop, 'target_p95_drop': target_p95,
              'range': 'HDR base compatible' if hdr else 'SDR renderizado en GPU', 'candidates': []}
    model = model_path(screen, info['fps'], hdr)
    whole_sample = bool(settings.get('preview_reference') and not settings.get('sample_seconds'))
    result['size_scope'] = 'complete_sample' if whole_sample else 'sampled_scenes'
    duration = min(info['duration'], settings.get('sample_seconds', info['duration']))
    fractions = scene_fractions(duration, sample=sample)
    result.update(planned_scene_count=len(fractions), scene_offsets_seconds=[])
    estimated_steps = len(fractions) * (1 + MAX_CANDIDATES) + (MAX_CANDIDATES if whole_sample else 0)
    steps = 0
    scenes = []
    report(None, 'Esperando turno para el análisis perceptual…')
    while not _ANALYSIS_SLOT.acquire(timeout=.25):
        if cancelled():
            raise ValueError('Trabajo cancelado')
    start = time.monotonic()

    def run(args):
        if cancelled():
            raise ValueError('Trabajo cancelado')
        remaining = BUDGET_SECONDS - (time.monotonic() - start)
        if remaining <= 0:
            raise BudgetExpired('Tiempo máximo de análisis alcanzado')
        try:
            return run_aux(args, timeout=remaining)
        except subprocess.TimeoutExpired as exc:
            raise BudgetExpired('Tiempo máximo de análisis alcanzado') from exc

    def step(message):
        nonlocal steps
        report(min(95, max(steps * 100 / estimated_steps, (time.monotonic() - start) * 100 / BUDGET_SECONDS)), message)
        steps += 1

    def score(reference, distorted, report_path, geometry):
        run(metric_args(reference, distorted, report_path, screen, model, geometry, hdr, info))
        return frame_scores(report_path)

    def evaluate(plan, work, value, resolution, *, early_reject=False):
        measured = []
        bitrate_bytes = 0
        geometries = set()
        whole = work / ('candidate-full.' + settings.get('container', 'mkv'))
        try:
            if whole_sample:
                step('Comprobando tamaño real del fragmento en la GPU…')
                run([*plan[:-1], str(whole)])
                bitrate_bytes = whole.stat().st_size + settings.get('_perceptual_metadata_reserve', 0)
                if info['codec'] in ('h264', 'hevc') and settings['codec'] in ('h264', 'hevc'):
                    hdr_tools.verify_timeline(source_timeline, hdr_tools.frame_times(whole, 0, run), .003)
            order = (prioritize_scenes(scenes, result['candidates'], resolution, target_drop, target_p95)
                     if not sample and len(scenes) > 2 else range(len(scenes)))
            for position, index in enumerate(order):
                clip, reference, reference_scores, frames, packets, reference_times, seek, frame_start = scenes[index]
                step(f'Análisis perceptual · {resolution if resolution == "original" else resolution + "p"} · muestra {position+1}/{len(scenes)}')
                encoded = whole if whole_sample else work / 'candidate.mkv'
                raw = work / 'candidate.yuv'
                report_path = work / 'candidate.json'
                try:
                    if not whole_sample:
                        run(sample_args(plan, clip, encoded, frames, seek=seek))
                    geometry = dimensions(encoded, run)
                    geometries.add(geometry)
                    pixel_format = 'p010le' if geometry[2] == 10 else 'nv12'
                    log = run(raw_args(decode_plan(engine, pixel_format), encoded, raw, screen, pixel_format,
                                       frames, seek=seek if whole_sample else None, frame_start=frame_start))
                    candidate_times = raw_timeline(log, frames)
                    tolerance = .55 / max(1, info['fps']) + .002
                    hdr_tools.verify_timeline(reference_times, candidate_times, tolerance)
                    if whole_sample and abs(reference_times[0]-candidate_times[0]) > tolerance:
                        raise ValueError('La escena codificada no empieza en el mismo fotograma que la referencia.')
                    if raw.stat().st_size != reference.stat().st_size:
                        raise ValueError('La muestra tiene una cantidad de fotogramas distinta de la referencia.')
                    measurement = comparison(reference_scores, score(reference, raw, report_path, geometry))
                    measurement['scene_index'] = index
                    if not whole_sample:
                        encoded_bytes = encoded.stat().st_size
                        bitrate_bytes += encoded_bytes
                        measurement.update(source_video_bytes=sum(size for _, size in packets), encoded_video_bytes=encoded_bytes)
                    measured.append(measurement)
                    if early_reject and position + 1 < len(scenes) and not scene_passes(measurement, target_drop, target_p95):
                        # A full-file candidate cannot qualify if even one
                        # scene misses the target. Use that failed bound to
                        # refine the quality without measuring the remaining scenes.
                        rejected = {'value': value, 'resolution': resolution, 'passed': False, 'rejected_early': True,
                                    'tested_scene_count': len(measured), 'scenes': sorted(measured, key=lambda x: x['scene_index']),
                                    'worst_drop': max(x['drop'] for x in measured), 'worst_p95_drop': max(x['p95_drop'] for x in measured)}
                        return rejected
                finally:
                    for path in (raw, report_path):
                        path.unlink(missing_ok=True)
                    if not whole_sample:
                        encoded.unlink(missing_ok=True)
        finally:
            whole.unlink(missing_ok=True)
        if len(geometries) != 1:
            raise ValueError('La GPU produjo resoluciones distintas en las muestras.')
        geometry = geometries.pop()
        measured.sort(key=lambda x: x['scene_index'])
        original_bytes = source.stat().st_size if whole_sample else sum(size for scene in scenes for _, size in scene[4])
        result_sample = {'value': value, 'resolution': resolution, 'bytes': bitrate_bytes, 'scenes': measured,
                'width': geometry[0], 'height': geometry[1], 'bit_depth': geometry[2],
                'source_bytes': original_bytes, 'estimated_video_saving_percent': round(100 * (1 - bitrate_bytes / original_bytes), 1),
                'score': round(sum(v['score'] for v in measured) / len(measured), 2),
                'reference': round(sum(v['reference'] for v in measured) / len(measured), 2),
                'worst_drop': max(v['drop'] for v in measured), 'worst_p95_drop': max(v['p95_drop'] for v in measured)}
        drop, p95 = objective_losses(result_sample)
        result_sample['passed'] = drop <= target_drop and p95 <= target_p95
        return result_sample

    try:
        with tempfile.TemporaryDirectory(prefix='hx-perceptual-') as tmp:
            work = Path(tmp)
            fps = info['fps'] or 25
            if not 0 < fps <= 120:
                raise ValueError('La frecuencia de fotogramas no permite un análisis perceptual fiable.')
            if duration < 1:
                raise ValueError('El vídeo es demasiado corto para aplicar el análisis perceptual.')
            count = scene_frame_count(fps, duration, len(fractions))
            width, height = analysis_raster(screen)
            frame_bytes = width * height * 3
            sample_reserve = source.stat().st_size * 2 if whole_sample else 0
            require_space(work, frame_bytes * count * (len(fractions) + 1) + 128 * 1024**2 + sample_reserve)
            reference_settings = {**settings, 'resolution': 'original', 'limit_mode': 'none',
                                  'quality_mode': 'balanced', 'preview_group': 'perceptual'}
            for k in ('sample_start', 'sample_seconds', '_compression_limit', '_metadata_bitrate', '_perceptual_value'):
                reference_settings.pop(k, None)
            reference_plan, _ = media.plan(source, work / 'unused.mkv', info, reference_settings, {**gpu, 'backends': [engine]})
            reference_format = quality.resolve(reference_settings, info, engine)['pixel_format']
            source_timeline = hdr_tools.preview_frame_times(source, info, run) if whole_sample and info['codec'] in ('h264', 'hevc') else None
            for index, fraction in enumerate(fractions):
                step(f'Preparando referencia perceptual · muestra {index+1}/{len(fractions)}')
                offset = settings.get('sample_start', 0) + max(0, min(duration - 2, duration * fraction))
                reference = work / f'reference-{index}.yuv'
                # Remuxing a short field-coded AVC segment can duplicate PTS.
                # Seek in the original for both the reference and the candidate.
                direct_seek = not whole_sample and hdr_tools.interlaced_avc(info)
                seek = offset if whole_sample or direct_seek else None
                frame_start = None
                if whole_sample:
                    clip = source
                    if source_timeline:
                        frame_start = max(0, min(len(source_timeline)-count, round(offset*fps)))
                        seek = None
                elif direct_seek:
                    clip = source
                else:
                    clip = work / f'scene-{index}.mkv'
                    run(media.scene_args(source, info, offset, 5, clip, run))
                log = run(raw_args(reference_plan, clip, reference, screen, reference_format, count, seek=seek, frame_start=frame_start))
                frames, remainder = divmod(reference.stat().st_size, frame_bytes)
                if remainder or frames < 12:
                    raise ValueError('La referencia no contiene suficientes fotogramas completos.')
                reference_times = raw_timeline(log, frames)
                if direct_seek:
                    hdr_tools.validate_source_timeline(reference_times)
                packets = [] if whole_sample else video_packets(
                    clip, frames, run, picture_times=reference_times if direct_seek else None,
                    offset=offset + info.get('start_time', 0) if direct_seek else 0)
                # Several requested times may land on the same keyframe in legacy clips.
                if not whole_sample and any(packets == scene[4] for scene in scenes):
                    continue
                baseline = score(reference, reference, work / f'reference-{index}.json',
                                 (info['width'], info['height'], 10 if reference_format == 'p010le' else 8))
                scenes.append((clip, reference, baseline, frames, packets, reference_times, seek, frame_start))
                result['scene_offsets_seconds'].append(round(offset, 1))
                result['scene_count'] = len(scenes)
            if not scenes:
                raise ValueError('El vídeo no contiene muestras perceptuales distintas y válidas.')
            baseline_settings = {**settings, 'resolution': first_resolution}
            initial = quality.resolve(baseline_settings, info, engine)
            base = initial.get('value')
            rate_search = initial.get('rate_control') == 'vbr'
            rate_anchor = initial.get('rate_scale') if initial.get('native_perceptual_rate') else None
            rate_steps = 24 if rate_anchor is not None and engine['id'] == 'vaapi' else 12
            if rate_search:
                # The search uses an increasing compression index on GPUs
                # where constrained quality is unavailable. The actual
                # encoder consumes a fraction of the allowed bitrate.
                if rate_anchor is not None:
                    base = round(10 - rate_steps * math.log2(rate_anchor))
                else:
                    base = {'quality': 10, 'balanced': 12, 'compression': 15, 'disabled': 12}[settings['quality_mode']]
            result.update(initial_quality=initial.get('value'), initial_bitrate=initial.get('bitrate'),
                          initial_mode=settings['quality_mode'], control='vbr' if rate_search else 'quality')
            resolution, value = first_resolution, base
            measured_candidates = []
            tested = set()
            # ICQ and QVBR allow values down to 1. VBR's search index is
            # a bitrate fraction, so its lower bound remains 10.
            minimum = 10 if rate_search else {'qsv': 1, 'nvenc': 10}.get(engine['id'], 8)
            for attempt in range(MAX_CANDIDATES):
                if attempt >= 3 and not native_uhd_search:
                    saving = [item for item in measured_candidates if saves_space(item[0])]
                    if (any(item[0]['passed'] for item in saving)
                            and not any(near_miss(item[0], target_drop, target_p95) for item in saving)
                            and not any(c.get('rejected_early') and c['resolution'] == resolution for c in result['candidates'])):
                        break
                if (resolution, value) in tested:
                    break
                tested.add((resolution, value))
                candidate = {**settings, 'resolution': resolution}
                if rate_search:
                    rate_scale = rate_anchor * 2 ** (-(value - base) / rate_steps) if rate_anchor is not None else 2 ** (-(value - 10) / 12)
                    candidate.update(_rate_scale=rate_scale, _perceptual_rate_search=True, _force_vbr=True)
                elif value is not None:
                    candidate['_perceptual_value'] = value
                early_reject = not sample and not require_encoding and len(scenes) > 2 and value is not None
                try:
                    plan, _ = media.plan(source, target, info, candidate, {**gpu, 'backends': [engine]})
                    try:
                        sampled = evaluate(plan, work, value, resolution, early_reject=early_reject)
                    except BudgetExpired:
                        raise
                    except (OSError, ValueError) as exc:
                        if not candidate.get('_nvenc_cq_maxrate') or cancelled() or disk_full(exc):
                            raise
                        candidate = {**candidate, '_nvenc_cq_maxrate': 0}
                        plan, _ = media.plan(source, target, info, candidate, {**gpu, 'backends': [engine]})
                        sampled = evaluate(plan, work, value, resolution)
                        settings = {**settings, '_nvenc_cq_maxrate': 0}
                except BudgetExpired:
                    result['time_limited'] = True
                    break
                except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
                    if cancelled() or disk_full(exc):
                        raise
                    sampled = {'resolution': resolution, 'value': value, 'passed': False, 'error': str(exc)[-500:]}
                if rate_search:
                    sampled['rate_scale'] = candidate['_rate_scale']
                    sampled['bitrate'] = quality.resolve(candidate, info, engine).get('bitrate')
                result['candidates'].append(sampled)
                if 'bytes' in sampled:
                    measured_candidates.append((sampled, candidate, signature(plan)))
                drop, p95 = objective_losses(sampled)
                if resolution != full_resolution and not sampled['passed'] and (saves_space(sampled) or sampled.get('rejected_early')) and (
                        drop > target_drop + 1.5 or p95 > target_p95 + 2):
                    resolution, value = full_resolution, base
                    continue
                proposed = next_quality_value(result['candidates'], resolution, value, minimum, target_drop, target_p95,
                                              fine_search=native_uhd_search)
                if proposed is None:
                    if resolution != full_resolution and not sampled['passed']:
                        resolution, value = full_resolution, base
                        continue
                    break
                value = proposed
            selected = preferred_candidate(measured_candidates, target_drop, target_p95, require_encoding=require_encoding)
            if selected is None and sample and measured_candidates:
                # Preserve a directly comparable clip even when all tested
                # candidates grow. Its actual loss and size remain visible.
                selected = min(measured_candidates, key=lambda item: (not item[0]['passed'],
                    max(objective_losses(item[0])[0] / target_drop, objective_losses(item[0])[1] / target_p95),
                    item[0]['bytes']))
            if selected is None:
                if measured_candidates:
                    result.update(savings_goal_met=False, seconds=round(time.monotonic() - start, 1))
                    raise NoCandidate(result, 'Ningún ajuste probado reduce el tamaño original. Cambia la calidad o el objetivo de compresión.')
                failures = [item['error'] for item in result['candidates'] if item.get('error')]
                if failures and len(failures) == len(result['candidates']) and not result.get('time_limited'):
                    raise ValueError('No se pudo medir la ruta perceptual de GPU: ' + failures[-1])
                result['seconds'] = round(time.monotonic() - start, 1)
                raise NoCandidate(result)
            best, chosen, checked_signature = selected
            if not sample and not require_encoding and (not best['passed'] or not saves_space(best)):
                result.update(selected=best, seconds=round(time.monotonic() - start, 1))
                raise NoCandidate(result, 'Omitido: ningún ajuste cumple el objetivo de calidad y reduce el tamaño.')
            report(98, 'Validando el perfil perceptual seleccionado en la GPU…')
            args, backend = media.plan_verified(source, target, info, chosen, gpu, engine, resolved)
            if signature(args) != checked_signature:
                # A driver fallback or tighter bitrate budget must pass its own
                # short trial. Never label an unmeasured route as approved.
                try:
                    best = evaluate(args, work, resolved.get('value'), chosen['resolution'])
                    if resolved.get('rate_control') == 'vbr':
                        best.update(bitrate=resolved.get('bitrate'), rate_scale=resolved.get('rate_scale', 1))
                except BudgetExpired:
                    best = {'passed': False, 'error': 'El ajuste final de GPU requiere otra prueba y se agotó el presupuesto.'}
                result['candidates'].append(best)
                if not best['passed'] and (not (sample or require_encoding) or 'width' not in best):
                    result['seconds'] = round(time.monotonic() - start, 1)
                    raise NoCandidate(result)
            result.update(selected=best, savings_goal_met=saves_space(best), seconds=round(time.monotonic() - start, 1),
                          avoided_scene_evaluations=sum(len(scenes) - c['tested_scene_count']
                                                        for c in result['candidates'] if c.get('rejected_early')))
            if not sample and not require_encoding and not saves_space(best):
                raise NoCandidate(result, 'La ruta final de la GPU no reduce el tamaño original. Cambia los ajustes.')
            if not sample and not require_encoding and not best['passed']:
                raise NoCandidate(result, 'Omitido: ningún ajuste cumple el objetivo de calidad y reduce el tamaño.')
            resolved['perceptual'] = result
            resolved['resolution'] = chosen['resolution']
            report(100, 'Análisis perceptual completado')
            return args, backend, chosen
    except BudgetExpired as exc:
        result.update(seconds=round(time.monotonic() - start, 1), time_limited=True)
        raise NoCandidate(result) from exc
    except (OSError, ValueError) as exc:
        if disk_full(exc):
            raise NoTemporarySpace(f'Falta espacio en {tempfile.gettempdir()} para el análisis perceptual.') from exc
        raise
    finally:
        _ANALYSIS_SLOT.release()


def measure_preview(source, target, info, verified, settings, gpu, engine, run_aux, cancelled):
    """Measure an already encoded fixed-profile sample without tuning its settings."""
    if not available():
        raise ValueError('VMAF no está disponible.')
    start = time.monotonic()
    budget = 30

    def run(args):
        remaining = budget - (time.monotonic() - start)
        if cancelled():
            raise ValueError('Trabajo cancelado')
        if remaining <= 0:
            raise BudgetExpired('Tiempo máximo de medición alcanzado')
        return run_aux(args, timeout=remaining)

    if not _ANALYSIS_SLOT.acquire(timeout=3):
        raise BudgetExpired('El análisis de calidad está ocupado')
    try:
        # Fixed samples use the same display and HDR model as the perceptual mode.
        screen = analysis_display(settings, info)
        is_hdr = verified.get('hdr', 'SDR') != 'SDR'
        model = model_path(screen, info['fps'], is_hdr)
        goal, p95 = quality_targets(screen, is_hdr)
        if profiles.automatic_savings_required(settings, info) and not enabled(settings):
            goal, p95 = quality.automatic_targets(quality.quality_class(settings, info))[settings['quality_mode']]
        ref_settings = {**settings, 'resolution':'original','scale_mode':'auto',
                        'perceptual':False,'perceptual_trial':False,'quality_mode':'balanced',
                        'limit_mode':'none','preview_group':'quality'}
        for key in ('_compression_limit','_perceptual_value','_fixed_perceptual',
                    '_metadata_bitrate','sample_start','sample_seconds'):
            ref_settings.pop(key,None)
        if settings.get('preview_tone_backend'):
            ref_settings['preview_tone_backend'] = settings['preview_tone_backend']
        with tempfile.TemporaryDirectory(prefix='hx-preview-quality-') as name:
            work = Path(name)
            n = min(24,scene_frame_count(info['fps'],info['duration'],2))
            points = hdr_tools.preview_frame_times(source,info,run)
            n = min(n,len(points))
            if n < 12:
                raise ValueError('Muestra demasiado corta para VMAF.')
            width, height = analysis_raster(screen)
            require_space(work, width * height * 3 * n * 2)
            plan,_ = media.plan(source,work/'unused.mkv',info,ref_settings,{**gpu,'backends':[engine]})
            fmt = quality.resolve(ref_settings,info,engine)['pixel_format']
            output_fmt = 'p010le' if verified['bit_depth']==10 else 'nv12'
            geometry = (verified['width'],verified['height'],verified['bit_depth'])
            scenes = []
            for index,fraction in enumerate(scene_fractions(info['duration'],sample=True)):
                offset = max(0,min(info['duration']-2,info['duration']*fraction))
                frame = min(len(points)-n, max(0,round(offset*info['fps'])))
                raw_ref,raw_dist = work/'reference.yuv',work/'distorted.yuv'
                self_report,dist_report = work/'reference.json',work/'distorted.json'
                for path in (raw_ref,raw_dist,self_report,dist_report):
                    path.unlink(missing_ok=True)
                ref = run(raw_args(plan,source,raw_ref,screen,fmt,n,frame_start=frame))
                dist = run(raw_args(decode_plan(engine,output_fmt),target,raw_dist,screen,output_fmt,n,frame_start=frame))
                reference_times,candidate_times = raw_timeline(ref,n),raw_timeline(dist,n)
                tolerance = .55 / max(1,info['fps'])+.002
                hdr_tools.verify_timeline(reference_times,candidate_times,tolerance)
                if abs(reference_times[0]-candidate_times[0]) > tolerance or raw_ref.stat().st_size != raw_dist.stat().st_size:
                    raise ValueError('La comparación de calidad requiere fotogramas alineados.')
                run(metric_args(raw_ref,raw_ref,self_report,screen,model,(info['width'],info['height'],10 if fmt=='p010le' else 8),is_hdr,info))
                run(metric_args(raw_ref,raw_dist,dist_report,screen,model,geometry,is_hdr,info))
                scenes.append(comparison(frame_scores(self_report),frame_scores(dist_report)))
            drop = max(s['drop'] for s in scenes)
            tail = max(s['p95_drop'] for s in scenes)
            return {'display':screen,'range':'HDR base compatible' if is_hdr else 'SDR',
                    'target_drop':goal,'target_p95_drop':p95,'scene_count':len(scenes),
                    'seconds':round(time.monotonic()-start,1),'selected':{
                        'worst_drop':drop,'worst_p95_drop':tail,'passed':drop<=goal and tail<=p95,
                        'reference':round(sum(s['reference'] for s in scenes)/len(scenes),2),
                        'score':round(sum(s['score'] for s in scenes)/len(scenes),2)}}
    finally:
        _ANALYSIS_SLOT.release()
