"""Bounded local calibration of hardware quality presets on real video."""
import hashlib
import json
import math
import subprocess
import tempfile
import time
from pathlib import Path

from . import hdr, media, output, perceptual, profiles, quality

VERSION = 1
CASE_SECONDS = 32
ENGINE_SECONDS = 120
MAX_CASES = 5
MAX_TRIALS = 4
MODES = profiles.AUTOMATIC_QUALITY
AVC_SAVING_GOALS = {'quality': 1, 'balanced': 35, 'compression': 50}
UHD_RECOMPRESSION_SAVING_GOALS = {'quality': 1, 'balanced': 25, 'compression': 45}


def identity(engine, gpu):
    fields = ('id', 'gpu_id', 'name', 'driver', 'driver_version', 'device_id',
              'pixel_formats', 'nvenc_motion_formats', 'hdr_repack_verified')
    value = {key: engine.get(key) for key in fields}
    value.update(ffmpeg=gpu.get('ffmpeg_version'), version=VERSION)
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def attach(gpu, records):
    engines = []
    for card in gpu.get('backends', []):
        engine = dict(card)
        record = records.get(identity(card, gpu), {})
        engine.pop('quality_calibration', None)
        engine.pop('calibrated_at', None)
        if record.get('anchors'):
            engine.update(quality_calibration=[review_anchor(anchor, card) for anchor in record['anchors']],
                          calibrated_at=record['at'])
        engines.append(engine)
    return {**gpu, 'backends': engines}


def source_kind(info):
    return 'dv' if info.get('hdr') == 'Dolby Vision' else 'hdr' if info.get('hdr') != 'SDR' else 'sdr'


def supported_source(info):
    if (info.get('duration', 0) < 10 or info.get('codec') not in ('h264', 'hevc', 'av1')
            or info.get('bit_depth', 8) not in (8, 10) or not info.get('width') or not info.get('height')):
        return False
    if source_kind(info) == 'dv':
        return (info.get('dv_profile') == 8 and info.get('dv_compatibility_id') == 1
                and not info.get('dv_el_present'))
    return True


def choose_cases(sources, engine, defaults):
    """Cover native SDR, HDR and DV, then include a distinct source or tone mapping."""
    codec = 'hevc' if 'hevc' in engine['codecs'] else 'h264' if 'h264' in engine['codecs'] else 'av1'
    cases = []
    groups = {kind: [(path, info) for path, info in sources if source_kind(info) == kind]
              for kind in ('sdr', 'hdr', 'dv')}

    def profile(info, color='preserve', target_codec=codec):
        native_recompression = (target_codec == info.get('codec') == 'hevc' and (color == 'preserve' or info.get('hdr') == 'SDR')
                                and (info.get('width', 0) > 2560 or info.get('height', 0) > 1440))
        return {**defaults, 'operation':'recompress' if native_recompression else 'convert', 'codec':target_codec, 'color':'preserve' if native_recompression else color,
                'container':'mkv', 'resolution':'original', 'bit_depth':'auto', 'scale_mode':'auto',
                'perceptual':False, 'perceptual_trial':False, 'quality_mode':'balanced',
                'limit_mode':'none', 'denoise':False, 'deinterlace':False, 'sharpen':'off',
                'brightness':0, 'contrast':1, 'gamma':1, 'saturation':1,
                'gpu':media.gpu_id(engine), 'backend':engine['id'], 'preview_group':'calibration',
                '_hdr_repacked':color != 'sdr' and source_kind(info) != 'sdr'}

    def add(source, label, color='preserve', target_codec=codec):
        path, info = source
        settings = profile(info, color, target_codec)
        try:
            output.color(info, settings)
            if not media.compatible_engines(settings, {'backends':[engine]}, info):
                return False
        except ValueError:
            return False
        cases.append((label, path, info, settings))
        return True

    # Preference for footage at the native display resolution and compressed
    # streaming material. Higher bitrate source serves as a separate anchor.
    for kind in ('sdr', 'hdr', 'dv'):
        options = groups[kind]
        if kind == 'sdr':
            options = sorted(options, key=lambda x: (x[1]['codec'] != 'h264', x[1]['height'] > 1440,
                                                       abs((quality.source_density(x[1]) or .16) - .16)))
        else:
            options = sorted(options, key=lambda x: (x[1]['width'] < 2560,
                                                       abs((quality.source_density(x[1]) or .13) - .13)))
        for source in options:
            if add(source, {'sdr':'SDR','hdr':'HDR10/HLG','dv':'Dolby Vision'}[kind], 'sdr' if kind == 'sdr' else 'preserve'):
                break

    used = {path for _, path, _, _ in cases}
    high = sorted([s for kind in ('hdr','dv') for s in groups[kind] if s[0] not in used
                   and (quality.source_density(s[1]) or 0) >= .27], key=lambda s:quality.source_density(s[1]), reverse=True)
    for source in high:
        if add(source, 'HDR de bitrate alto'):
            break
    # Tone mapping is a distinct quality regime from retaining HDR.
    for source in groups['hdr'] + groups['dv']:
        if add(source, 'HDR → SDR', 'sdr'):
            break
    # If there is spare coverage, test another native SDR output codec.
    for extra in engine.get('codecs', []):
        if len(cases) >= MAX_CASES:
            break
        if extra != codec:
            for source in groups['sdr']:
                if add(source, f'SDR → {extra.upper()}', 'sdr', extra):
                    break
    return cases[:MAX_CASES]


def mode_values(trials, targets, saving_goals=None):
    """Smallest measured result meeting each mode's quality and storage goals."""
    saving_goals = saving_goals or {}
    valid = [trial for trial in trials if trial.get('loss') is not None and trial.get('p95') is not None]
    result = {}
    previous = 0
    for mode in MODES:
        mean, tail = targets[mode]
        passing = [trial for trial in valid if trial['value'] >= previous
                   and trial['loss'] <= mean and trial['p95'] <= tail
                   and (mode not in saving_goals or (trial.get('saving') is not None and trial['saving'] >= saving_goals[mode]))]
        if passing:
            if mode == 'quality' and mode in saving_goals:
                best = min(passing, key=lambda trial: (trial['loss'], trial['p95'], trial['bytes'], trial['value']))
            else:
                best = min(passing, key=lambda trial: (trial['bytes'], trial['loss'], trial['p95'], trial['value']))
            previous = result[mode] = best['value']
    return result


def review_anchor(anchor, engine):
    """Reinterpret the original measurements without rerunning the GPU trials."""
    trials = [trial for trial in anchor.get('trials', [])
              if trial.get('loss') is not None and trial.get('p95') is not None]
    targets = quality.automatic_targets(anchor)
    saving_goals = AVC_SAVING_GOALS if quality.h264_to_hevc_sdr(anchor) else {}
    recompression_values = {}
    if quality.native_uhd_hevc(anchor):
        measured = mode_values(trials, targets, UHD_RECOMPRESSION_SAVING_GOALS)
        # Use a calibration only when it distinguishes all three modes and
        # demonstrates savings for each of them. Older fidelity-only anchors
        # remain available for other conversions.
        if all(mode in measured for mode in MODES) and measured['quality'] < measured['balanced'] < measured['compression']:
            recompression_values = measured
    if not trials:
        # Old records without measurement details may lower a starting value,
        # but cannot certify the revised loss thresholds.
        estimates = {**anchor.get('estimated_values', {}), **anchor.get('values', {})}
        return {**anchor, 'values': {}, 'estimated_values': {mode: value for mode, value in estimates.items() if mode not in saving_goals},
                'targets': targets, 'recompression_values': recompression_values}
    values = mode_values(trials, targets, saving_goals)
    # A fidelity-only extrapolation would restore large AVC outputs. Use the
    # validated hardware baseline when no measured trial meets both goals.
    estimated = {mode: max(1, higher_quality_value(trials, targets[mode]))
                 for mode in MODES if mode not in values and mode not in saving_goals}
    return {**anchor, 'values': values, 'estimated_values': estimated, 'targets': targets, 'recompression_values': recompression_values}


def higher_quality_value(trials, goal):
    """Estimate one higher-fidelity trial from the measured quality slope."""
    best, *other = sorted(trials, key=lambda trial:trial['value'])
    if not other:
        return best['value'] - 3
    following = other[0]
    distance = following['value'] - best['value']
    target, p95 = goal
    mean_slope = max(.25,(following['loss']-best['loss'])/distance)
    tail_slope = max(.25,(following['p95']-best['p95'])/distance)
    steps = math.ceil(max((best['loss']-target+.35)/mean_slope,
                          (best['p95']-p95)/tail_slope))
    return best['value'] - max(2,min(8,steps))


def prepare_clip(source, info, directory, run):
    target = directory / 'source.mkv'
    offset = min(info['duration'] - 4, max(0, info['duration'] * .37))
    duration = media.preview_cut_duration(source, info, offset, 3, run)
    run([media.FFMPEG, '-nostdin', '-v', 'error', '-n', '-ss', str(offset), '-i', str(source),
         '-map', f"0:{info['video_index']}", '-c:v', 'copy', '-an', '-sn', '-dn',
         '-map_chapters', '-1', '-t', str(duration), '-avoid_negative_ts', 'make_zero',
         '-f','matroska',str(target)])
    clip_info = {**media.probe(target), 'quality_basis':info}
    return target, clip_info


def calibrate_case(source, basis, settings, gpu, engine, run, cancelled):
    started = time.monotonic()
    card = {k:v for k,v in engine.items() if k != 'quality_calibration'}
    minimum = 1
    target_color = output.color(basis, settings)
    is_hdr = target_color != 'SDR'
    with tempfile.TemporaryDirectory(prefix='hx-calibrate-') as name:
        work = Path(name)
        clip, info = prepare_clip(source, basis, work, run)
        screen = perceptual.analysis_display({**settings, 'viewing_display':'uhd_living'}, info)
        goal = perceptual.quality_targets(screen, is_hdr)
        classification = quality.quality_class(settings, info)
        targets = quality.automatic_targets(classification)
        saving_goals = AVC_SAVING_GOALS if quality.h264_to_hevc_sdr(classification) else {}
        if profiles.automatic_hevc_recompression(settings, info) and quality.native_uhd_hevc(classification):
            saving_goals = UHD_RECOMPRESSION_SAVING_GOALS
        model = perceptual.model_path(screen, info['fps'], is_hdr)
        points = hdr.frame_times(clip, 0, run)
        # 16–24 frame trials keep the total one-time calibration bounded.
        frames = min(24 if screen['analysis_height'] <= 1080 else 20, len(points)-2)
        if frames < 16:
            raise ValueError('Fragmento insuficiente para calibrar la calidad.')
        reference = work/'reference.yuv'
        target = work/'candidate.mkv'
        report = work/'reference.json'
        geometry = (info['width'],info['height'],quality.depth(settings,info))
        plan,_ = media.plan(clip,target,info,settings,{**gpu,'backends':[card]})
        fmt = quality.resolve(settings,info,card)['pixel_format']
        ref_log = run(perceptual.raw_args(plan,clip,reference,screen,fmt,frames))
        ref_times = perceptual.raw_timeline(ref_log,frames)
        packets = perceptual.video_packets(clip,len(points),run)
        tolerance = .1 / max(1, info['fps']) + .002
        # The copied GOP can begin with non-displayed packets. Match the
        # actual decoded reference cadence before comparing its packet bytes.
        candidates = []
        for offset in range(min(12,len(packets)-frames+1)):
            window = packets[offset:offset+frames]
            try:
                hdr.verify_timeline(ref_times,[t for t,_ in window],tolerance)
                candidates.append(window)
            except ValueError:
                continue
        if not candidates:
            raise ValueError('No se pudo alinear la referencia decodificada con los paquetes originales.')
        window = min(candidates,key=lambda w:abs(w[0][0]-(info.get('start_time') or 0)-ref_times[0]))
        original_bytes = sum(size for _,size in window)
        if not original_bytes:
            raise ValueError('La muestra original no tiene bitrate verificable.')
        measured_density = original_bytes * 8 / (frames * info['width'] * info['height'])
        metadata_bytes = 0
        if settings.get('color') == 'preserve' and (info.get('hdr') == 'Dolby Vision' or info.get('hdr10plus')):
            metadata = hdr.extract(clip,info,work,run)
            metadata_bytes = math.ceil(sum(p.stat().st_size for p in metadata.values() if p) * 1.15 * frames / len(points))
        if quality.source_density(info) is None:
            info['quality_basis'] = {**basis,'source_video_bitrate':round(measured_density * basis['width'] * basis['height'] * info['fps'])}
        run(perceptual.metric_args(reference,reference,report,screen,model,geometry,is_hdr,info))
        reference_scores = perceptual.frame_scores(report)
        seeds = [quality.automatic_value(settings,info,card,mode)[0] for mode in MODES]
        # Start at the middle preference so the search has an anchor even
        # when time runs short.
        values = list(dict.fromkeys([seeds[1],seeds[0],seeds[2]]))
        trials = []
        for attempt in range(MAX_TRIALS):
            if cancelled():
                raise ValueError('Calibración cancelada.')
            if attempt >= len(values):
                completed = [trial for trial in trials if 'loss' in trial]
                if not completed:
                    break
                saving = [trial for trial in completed if trial['saving'] >= 1]
                growing = [trial for trial in completed if trial['saving'] < 1]
                last = completed[-1]
                measured_modes = mode_values(completed, targets, saving_goals)
                if 'quality' not in measured_modes and saving_goals:
                    # Search near the highest-fidelity trial that saved space.
                    value = min(t['value'] for t in saving) - 1 if saving else max(t['value'] for t in completed) + 2
                elif 'quality' not in measured_modes:
                    value = higher_quality_value(completed, targets['quality'])
                elif 'balanced' not in measured_modes and saving_goals:
                    value = last['value'] + 2 if last['saving'] < saving_goals['balanced'] else last['value'] - 2
                elif measured_modes.get('quality') == measured_modes.get('balanced'):
                    value = measured_modes['quality'] - 1
                elif 'balanced' in measured_modes and measured_modes.get('compression') == measured_modes['balanced']:
                    base = measured_modes['balanced']
                    higher = [t['value'] for t in completed if t['value'] > base]
                    value = (base + min(higher)) // 2 if higher else base + 2
                elif saving and growing:
                    upper = min(t['value'] for t in saving)
                    lower = max((t['value'] for t in growing if t['value'] < upper),default=upper)
                    value = (lower + upper) // 2
                elif growing and not saving:
                    value = max(t['value'] for t in growing) + 3
                else:
                    value = last['value'] + 2
                value = max(minimum,min(35,value))
                if value in values:
                    if saving and growing:
                        value = (min(t['value'] for t in saving) + max(t['value'] for t in growing)) // 2
                    if value in values or not minimum <= value <= 35:
                        break
                values.append(value)
            value = values[attempt]
            try:
                target.unlink(missing_ok=True)
                profile = {**settings,'_perceptual_value':value}
                plan,_ = media.plan(clip,target,info,profile,{**gpu,'backends':[card]})
                t = time.monotonic()
                run(perceptual.sample_args(plan,clip,target,frames))
                encode_seconds = time.monotonic()-t
                if settings['codec'] in ('h264','hevc') and info['codec'] in ('h264','hevc'):
                    hdr.verify_timeline(ref_times,hdr.frame_times(target,0,run),tolerance)
                out = work/'candidate.yuv'; metrics = work/'candidate.json'
                out.unlink(missing_ok=True);metrics.unlink(missing_ok=True)
                log = run(perceptual.raw_args(perceptual.decode_plan(card,fmt),target,out,screen,fmt,frames))
                hdr.verify_timeline(ref_times,perceptual.raw_timeline(log,frames),tolerance)
                if reference.stat().st_size != out.stat().st_size:
                    raise ValueError('Fotogramas de calibración desalineados.')
                candidate_geometry = perceptual.dimensions(target,run)
                run(perceptual.metric_args(reference,out,metrics,screen,model,candidate_geometry,is_hdr,info))
                scores = perceptual.comparison(reference_scores,perceptual.frame_scores(metrics))
                size = sum(size for _,size in perceptual.video_packets(target,frames,run)) + metadata_bytes
                trials.append({'value':value,'bytes':size,'saving':round(100*(1-size/original_bytes),2),
                               'loss':scores['drop'],'p95':scores['p95_drop'],
                               'fps':round(frames/max(.001,encode_seconds),1)})
            except (OSError,ValueError,subprocess.TimeoutExpired) as exc:
                if cancelled():
                    raise
                if isinstance(exc,subprocess.TimeoutExpired) or time.monotonic()-started >= CASE_SECONDS:
                    break
                trials.append({'value':value,'error':str(exc)[-180:]})
        classification = quality.quality_class(settings,info)
        return review_anchor({**classification, 'source_range':basis['hdr'], 'baseline':dict(zip(MODES,seeds)),
                              'trials':trials, 'frames':frames, 'goal':list(goal),
                              'seconds':round(time.monotonic()-started,1)}, card)
