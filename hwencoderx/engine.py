import hashlib
import json
import math
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import threading
import tempfile
import time
import uuid
from pathlib import Path
from . import disc_catalog, iso, media, policy, providers, telegram, quality, tracks, profiles, hdr, perceptual, calibration, output as output_policy

DEFAULTS = {'automatic': False, 'operation': 'convert', 'bitrate_reduction': 30,
            'target_mbps': 10, 'target_gb': 10, 'min_video_mbps': 0, 'min_saving_percent': 0, 'codec': 'hevc', 'backend': 'auto', 'quality': 23,
            'container': 'mkv', 'color': 'sdr', 'resolution': 'original', 'denoise': False, 'deinterlace': False,
            'metadata': False, 'denoise_strength': 'light', 'sharpen': 'off',
            'deinterlace_mode': 'auto', 'brightness': 0, 'contrast': 1,
            'saturation': 1, 'gamma': 1, 'tone_mapping': 'bt.2390', 'max_parallel': 2, 'gpu': 'auto',
            'quality_mode': 'balanced', 'perceptual': False, 'perceptual_trial': False, 'viewing_display': 'uhd_living',
            'screen_resolution': '2160', 'screen_inches': 65, 'viewing_distance': 3, 'limit_mode': 'none', 'bit_depth': 'auto', 'scale_mode': 'auto', 'skip_compliant': False,
            'input_extensions': policy.EXTENSIONS, 'input_codecs': policy.CODECS, 'input_ranges': policy.RANGES,
            **policy.INPUT_CONDITIONS,
            'metadata_mode': 'automatic', 'metadata_output': 'organize', 'audio_mode': 'all', 'audio_languages': [],
            'subtitle_mode': 'all', 'subtitle_languages': []}


JOB_TABS = {
    'active': ('running', 'queued'),
    'completed': ('completed',),
    'failed': ('failed', 'cancelled', 'interrupted'),
    'skipped': ('skipped',),
}

def metadata_output_mode(identification):
    return 'organize' if identification == 'automatic' else 'manual'


def progress_metrics(fields):
    """FFmpeg's machine-readable progress values; absent values remain null."""
    result = {}
    for key in ('fps', 'speed', 'frame'):
        try:
            value = float(fields[key].rstrip('x'))
            if math.isfinite(value) and value >= 0:
                result['frames' if key == 'frame' else key] = int(value) if key == 'frame' else value
        except (KeyError, ValueError, OverflowError):
            continue
    return result


def video_progress(fields, video_pts, elapsed, duration):
    """Use the video stream's timeline rather than the slowest muxed stream."""
    metrics = progress_metrics(fields)
    if video_pts is not None:
        seconds = max(0, video_pts)
        metrics['video_seconds'] = round(seconds, 3)
        if elapsed > 0:
            metrics['speed'] = round(seconds / elapsed, 3)
    else:
        try:
            seconds = float(fields['out_time_us']) / 1_000_000
        except (KeyError, ValueError, OverflowError):
            seconds = None
    progress = min(99.5, max(0, seconds / duration * 100)) if seconds is not None and math.isfinite(seconds) and duration > 0 else None
    return metrics, progress


class Engine:
    def __init__(self, data, source, destination):
        self.data = Path(data).resolve()
        self.source = Path(source).resolve()
        self.destination = Path(destination).resolve()
        if self.source == self.destination or self.source in self.destination.parents or self.destination in self.source.parents:
            raise ValueError('Entrada y salida deben ser carpetas independientes, sin anidación')
        self.data.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.stop = threading.Event()
        self.scan_lock = threading.Lock()
        self.scan_status = {'running': False, 'finished': None}
        self.active = {}
        self.enriching = set()
        self.providers = providers.load(self.data)
        self.worker_threads = set()
        self.reservations = {}
        self.probe_cache = {}
        self.iso_cache = {}
        self.iso_metadata = {}
        self.route_failures = {}
        self.checking_gpu = False
        self.gpu_check = {'state': 'idle', 'steps': {}, 'total': None}
        self.calibrating = False
        self.calibration_cancelled = threading.Event()
        self.calibration_process = None
        self.calibration_job = {'state':'idle', 'completed':0, 'total':0, 'results':[]}
        self.cancelled = set()
        self.discarded_samples = set()
        self.sample_access = {}
        self.gpu = {'ready': False, 'backends': [], 'error': 'Comprobando GPU…', 'libplacebo': False}
        self.db = sqlite3.connect(str(self.data / 'queue.sqlite3'), check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript('''PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS config (id INTEGER PRIMARY KEY, value TEXT);
            CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, fingerprint TEXT UNIQUE,
                source TEXT, state TEXT, created REAL, progress REAL DEFAULT 0,
                detail TEXT DEFAULT '', output TEXT, settings TEXT, info TEXT DEFAULT '{}',
                input_size INTEGER DEFAULT 0, output_size INTEGER DEFAULT 0);
        ''')
        columns = {row[1] for row in self.db.execute('PRAGMA table_info(jobs)')}
        for name, kind in (('gpu_id', 'TEXT'), ('gpu_name', 'TEXT'), ('backend', 'TEXT'), ('started', 'REAL'), ('finished', 'REAL'), ('kind', "TEXT DEFAULT 'full'"), ('resolved', "TEXT DEFAULT '{}'"), ('source_fingerprint', 'TEXT')):
            if name not in columns:
                self.db.execute(f'ALTER TABLE jobs ADD COLUMN {name} {kind}')
        self.db.execute("CREATE INDEX IF NOT EXISTS jobs_state ON jobs(state)")
        self.db.execute("CREATE INDEX IF NOT EXISTS jobs_completed_order ON jobs(COALESCE(finished, created) DESC, id DESC) WHERE state='completed'")
        self.db.execute("UPDATE jobs SET state='interrupted', detail='Interrumpido al reiniciar; puedes reintentar.' WHERE state='running'")
        row = self.db.execute('SELECT value FROM config WHERE id=1').fetchone()
        saved = json.loads(row[0]) if row else {}
        if 'operation' not in saved and 'HDR10' in saved.get('input_ranges', []) and 'HDR10+' not in saved['input_ranges']:
            saved['input_ranges'].append('HDR10+')
        self.settings = self.persistent_settings({**DEFAULTS, **saved})
        if saved.get('perceptual_trial') or saved.get('metadata_output') == 'export' or 'input_resolution' in saved:
            self.db.execute('INSERT OR REPLACE INTO config VALUES (1,?)', (json.dumps(self.settings),))
        record = self.db.execute('SELECT value FROM config WHERE id=3').fetchone()
        self.calibrations = json.loads(record[0]) if record else {}
        row = self.db.execute('SELECT value FROM config WHERE id=2').fetchone()
        routing = json.loads(row[0]) if row else {'rules': [], 'fallback': 'default'}
        self.routing = self.persistent_routing(routing)
        if self.routing != routing:
            self.db.execute('INSERT OR REPLACE INTO config VALUES (2,?)', (json.dumps(self.routing),))
        # Older full jobs may carry the former per-file analysis switch. Full
        # conversions derive the analysis flag from the stored profile at execution.
        for job in self.db.execute("SELECT id,kind,settings FROM jobs WHERE state='queued'").fetchall():
            snapshot = json.loads(job['settings'])
            if job['kind'] != 'sample' and (snapshot.get('perceptual_trial') or snapshot.get('_perceptual_requested')):
                snapshot['perceptual_trial'] = False
                snapshot.pop('_perceptual_requested', None)
                self.db.execute('UPDATE jobs SET settings=? WHERE id=?', (json.dumps(snapshot), job['id']))
            elif job['kind'] == 'sample' and snapshot.get('perceptual') and 'perceptual_trial' not in snapshot:
                snapshot['perceptual_trial'] = True
                self.db.execute('UPDATE jobs SET settings=? WHERE id=?', (json.dumps(snapshot), job['id']))
        self.db.commit()
        from . import library
        library.initialize(self)
        telegram.initialize(self)

    def update(self, ident, **values):
        with self.lock:
            keys = ','.join(f'{key}=?' for key in values)
            self.db.execute(f'UPDATE jobs SET {keys} WHERE id=?', [*values.values(), ident])
            if values.get('state') == 'queued':
                row = self.db.execute('SELECT kind FROM jobs WHERE id=?', (ident,)).fetchone()
                if row and row['kind'] == 'full':
                    telegram.register(self, [ident])
            self.db.commit()

    def configure(self, values):
        with self.lock:
            self.settings = self.persistent_settings({**self.settings, **values})
            self.db.execute('INSERT OR REPLACE INTO config VALUES (1,?)', (json.dumps(self.settings),))
            self.db.commit()
        return self.settings

    @staticmethod
    def persistent_settings(settings, *, rule=False):
        result = perceptual.persistent_profile(settings, rule=rule)
        result.pop('input_resolution', None)
        if result.get('operation') in ('recompress', 'copy'):
            result['resolution'] = 'original'
        if 'metadata_mode' in result:
            result['metadata_output'] = metadata_output_mode(result['metadata_mode'])
        return result

    @staticmethod
    def persistent_routing(values):
        return {**values, 'rules': [{**rule, 'settings': Engine.persistent_settings(rule['settings'], rule=True)}
                                    for rule in values['rules']]}

    def configure_rules(self, values):
        values = self.persistent_routing(values)
        with self.lock:
            self.db.execute('INSERT OR REPLACE INTO config VALUES (2,?)', (json.dumps(values),))
            self.db.commit()
            self.routing = values
        return values

    def iso_profiles(self):
        with self.lock:
            profiles = [rule['settings'] for rule in self.routing['rules'] if rule['enabled']]
            if self.routing['fallback'] == 'default':
                profiles.append(self.settings)
            return [profile for profile in profiles if '.iso' in profile.get('input_extensions', [])]

    def iso_codec_enabled(self, codec):
        return any(policy.accepts_codec(profile, codec) for profile in self.iso_profiles())

    def route_profile(self, path, info=None, measure_missing=True, *, disc=None):
        with self.lock:
            defaults = dict(self.settings)
            routing = self.routing
        if disc:
            defaults['_iso'] = disc
        enabled = [rule for rule in routing['rules'] if rule['enabled']]
        if not enabled and routing['fallback'] == 'default':
            return defaults, info or {}
        for rule in enabled:
            candidate = {**defaults, **policy.INPUT_CONDITIONS, **rule['settings']}
            # Hardware and service preferences apply to all conversion profiles.
            for key in ('automatic', 'max_parallel', 'gpu', 'backend', 'metadata', 'metadata_mode', 'metadata_output'):
                candidate[key] = defaults[key]
            if policy.input_exclusion(path, candidate):
                continue
            info = self.inspect_for_profile(path, candidate, info, measure_missing=measure_missing)
            if not policy.input_exclusion(path, candidate, info):
                return {**candidate, '_rule_id': rule['id'], '_rule_name': rule['name']}, info
        if routing['fallback'] == 'skip':
            raise ValueError('Omitido: ninguna regla coincide con el archivo')
        return {**defaults, '_rule_id': 'default', '_rule_name': 'Perfil predeterminado'}, info or {}

    def jobs(self, limit=300, *, completed_only=False, offset=0, source=None, tab=None):
        tab = 'completed' if completed_only else tab
        conditions = []
        params = []
        if tab == 'completed':
            conditions.append("state='completed'")
        elif tab is not None:
            states = JOB_TABS[tab]
            conditions.append('state IN (' + ','.join('?' for _ in states) + ')')
            params.extend(states)
        if source is not None:
            conditions.append('source=?')
            params.append(source)
        where = ' WHERE ' + ' AND '.join(conditions) if conditions else ''
        if tab == 'active':
            order = "CASE WHEN state='running' THEN 0 ELSE 1 END, created ASC, id ASC"
        elif tab:
            order = 'COALESCE(finished, created) DESC, id DESC'
        else:
            order = 'created DESC'
        with self.lock:
            rows = self.db.execute(f'SELECT * FROM jobs{where} ORDER BY {order} LIMIT ? OFFSET ?',
                                   (*params, limit, offset)).fetchall()
            result = []
            for row in rows:
                value = dict(row)
                value['settings'] = json.loads(value['settings'])
                value['info'] = json.loads(value['info'])
                value['resolved'] = json.loads(value.get('resolved') or '{}')
                if value['state'] == 'running' and (analysis := self.active.get(value['id'], {}).get('analysis')):
                    value['analysis'] = dict(analysis)
                result.append(value)
            return result

    def job_counts(self):
        with self.lock:
            return {row['state']: row['count'] for row in self.db.execute('SELECT state, COUNT(*) AS count FROM jobs GROUP BY state')}

    def job_page(self, tab, page):
        size = 10
        with self.lock:
            counts = self.job_counts()
            total = sum(counts.get(state, 0) for state in JOB_TABS[tab])
            pages = max(1, (total + size - 1) // size)
            page = min(max(1, page), pages)
            items = self.jobs(limit=size, tab=tab, offset=(page - 1) * size)
            return {'items': items, 'page': page, 'page_size': size, 'total': total, 'pages': pages}

    def completed_page(self, page):
        return self.job_page('completed', page)

    def resolve_source(self, relative, *, disc=False):
        path = (self.source / relative).resolve()
        extensions = {'.iso'} if disc else media.EXTENSIONS
        if self.source not in path.parents or not path.is_file() or path.suffix.lower() not in extensions:
            raise ValueError('Archivo no permitido o fuera de la carpeta de entrada')
        return path

    def inspect_iso(self, relative):
        if Path(relative).is_absolute() or '..' in Path(relative).parts:
            raise ValueError('Selecciona una ISO de la carpeta de entrada.')
        path = self.resolve_source(relative, disc=True)
        stat = path.stat()
        if time.time() - stat.st_mtime < 30:
            raise ValueError('Espera a que termine de escribirse la ISO.')
        fingerprint = hashlib.sha256(f'{path}:{stat.st_size}:{stat.st_mtime_ns}'.encode()).hexdigest()
        with self.lock:
            titles = self.iso_cache.get(fingerprint)
        if titles is None:
            titles = iso.inspect(path)
            current = path.stat()
            if (stat.st_size, stat.st_mtime_ns) != (current.st_size, current.st_mtime_ns):
                raise ValueError('La ISO cambió durante el análisis. Vuelve a abrirla.')
            with self.lock:
                if len(self.iso_cache) >= 32:
                    self.iso_cache.clear()
                    self.iso_metadata.clear()
                self.iso_cache[fingerprint] = titles
        # Keep the cached disc description independent of changes to the profiles.
        return {'path': relative, 'fingerprint': fingerprint,
                'titles': [{**title, 'convertible': self.iso_codec_enabled(title['codec'])} for title in titles]}

    def enqueue_iso(self, relative, fingerprint, playlists, action, *, discovery=False, automatic=False, language=None):
        if discovery:
            if not self.iso_profiles():
                raise ValueError('Omitido: ISO desactivada en los perfiles de entrada')
            if self.latest_full_job(fingerprint):
                return []
        disc = self.inspect_iso(relative)
        if disc['fingerprint'] != fingerprint:
            raise ValueError('La ISO ha cambiado. Vuelve a analizarla.')
        titles = {title['playlist']: title for title in disc['titles']}
        suggested = playlists is None and action == 'convert'
        if suggested:
            playlists = [number for number, title in titles.items() if title['suggested']]
        if not playlists or len(playlists) > 256 or len(set(playlists)) != len(playlists) or not set(playlists) <= titles.keys():
            raise ValueError('Selecciona títulos válidos y distintos de la ISO.')
        if action not in ('extract', 'convert'):
            raise ValueError('Operación de ISO no válida.')
        with self.lock:
            if discovery:
                if self.stop.is_set() or (automatic and not self.settings['automatic']):
                    return []
                if self.latest_full_job(fingerprint):
                    return []
            if action == 'convert':
                if not self.iso_profiles():
                    raise ValueError('Activa ISO en los formatos de entrada del perfil de conversión.')
                # Recheck the live rules after analysis, before extracting any streams.
                eligible = [number for number in playlists if self.iso_codec_enabled(titles[number]['codec'])]
                if not suggested and len(eligible) != len(playlists):
                    raise ValueError('Algún título seleccionado usa un códec desactivado para ISO.')
                if not eligible:
                    raise ValueError('Omitido: ningún título principal coincide con los códecs de los perfiles ISO')
                playlists = eligible
            if action == 'convert' and not self.gpu['ready']:
                raise ValueError(self.gpu['error'])
            existing = self.db.execute(
                "SELECT settings FROM jobs WHERE source_fingerprint=? AND state IN ('queued','running')",
                (fingerprint,)).fetchall()
            active = {json.loads(row[0]).get('_iso', {}).get('playlist') for row in existing}
            if active.intersection(playlists):
                raise ValueError('Uno de los títulos ya está en la cola.')
            multiple = len(playlists) > 1 or sum(t.get('suggested', False) for t in titles.values()) > 1
            rows = []
            for number in playlists:
                title = titles[number]
                ident = uuid.uuid4().hex
                settings = {**self.settings, '_iso': {'playlist': number, 'action': action,
                            'size': title['size'], 'multiple': multiple, 'label': title.get('label', '')}}
                settings['_iso']['language'] = language or self.settings.get('_catalog_language')
                if action == 'extract':
                    settings.update(operation='copy', container='mkv', perceptual=False)
                info = {key: title[key] for key in ('width', 'height', 'codec', 'duration')}
                rows.append((ident, ident, relative, 'queued', time.time(), json.dumps(settings),
                             title['size'], 'full', fingerprint, json.dumps(info)))
            with self.db:
                self.db.executemany(
                    'INSERT INTO jobs (id,fingerprint,source,state,created,settings,input_size,kind,source_fingerprint,info) '
                    'VALUES (?,?,?,?,?,?,?,?,?,?)', rows)
                ids = [row[0] for row in rows]
                telegram.register(self, ids)
        return ids

    def latest_full_job(self, source_fingerprint):
        with self.lock:
            return self.db.execute(
                "SELECT id,state FROM jobs WHERE COALESCE(source_fingerprint,fingerprint)=? "
                "AND COALESCE(kind,'full')='full' "
                "ORDER BY CASE WHEN state IN ('queued','running') THEN 0 WHEN state='skipped' THEN 2 ELSE 1 END, created DESC,id DESC LIMIT 1",
                (source_fingerprint,)).fetchone()

    def file_history(self):
        """Summarize full jobs for unchanged originals, including earlier results."""
        with self.lock:
            rows = self.db.execute(
                "SELECT COALESCE(source_fingerprint,fingerprint) AS source_key,id,state,progress,created,finished,output_size,detail "
                "FROM jobs WHERE COALESCE(kind,'full')='full' ORDER BY created DESC,id DESC").fetchall()
        history = {}
        for row in rows:
            job = dict(row)
            fingerprint = job.pop('source_key')
            record = history.setdefault(fingerprint, {'latest': job, 'active': None, 'result': None, 'completed_count': 0})
            if job['state'] in ('queued', 'running') and not record['active']:
                record['active'] = job
            if job['state'] == 'completed':
                record['completed_count'] += 1
                if not record['result']:
                    record['result'] = job
        return history

    def input_paths(self):
        paths = []
        if self.source.is_dir():
            for path in self.source.rglob('*'):
                try:
                    if path.suffix.lower() in media.EXTENSIONS | {'.iso'} and path.is_file():
                        paths.append(path)
                except OSError:
                    continue
        return sorted(paths, key=lambda path: str(path.relative_to(self.source)))

    def file_inventory(self, include_bitrate=True):
        """Report discovery and per-file analysis as the inventory is built."""
        paths = self.input_paths()
        total = len(paths)
        yield {'processed': 0, 'total': total, 'file': None}
        history = self.file_history() if include_bitrate else {}
        iso_enabled = bool(self.iso_profiles())
        for processed, path in enumerate(paths, 1):
            item = None
            try:
                relative = str(path.relative_to(self.source))
                is_disc = path.suffix.lower() == '.iso'
                safe = self.resolve_source(relative, disc=is_disc)
                stat = safe.stat()
                if is_disc:
                    fingerprint = hashlib.sha256(f'{safe}:{stat.st_size}:{stat.st_mtime_ns}'.encode()).hexdigest()
                    record = history.get(fingerprint, {})
                    item = {'path': relative, 'size': stat.st_size, 'iso': True, 'iso_convert': iso_enabled, 'excluded': False,
                            'stable': time.time() - stat.st_mtime >= 30, 'source_fingerprint': fingerprint,
                            'job': record.get('active') or record.get('latest'), 'result': record.get('result'),
                            'completed_count': record.get('completed_count', 0)}
                    yield {'processed': processed, 'total': total, 'file': item}
                    continue
                stable = time.time() - stat.st_mtime >= 30
                profile, info, reason = {}, {}, None
                if stable:
                    try:
                        profile, info = self.route_profile(safe, measure_missing=not include_bitrate)
                        reason = policy.exclusion(path, profile)
                        if not reason and (info or policy.needs_probe(profile)):
                            info = self.inspect_for_profile(safe, profile, info, measure_missing=not include_bitrate)
                            reason = policy.exclusion(path, profile, info)
                    except ValueError as exc:
                        reason = str(exc) if str(exc).startswith(('Omitido:', 'Bitrate de vídeo pendiente')) else 'No se pudo analizar: ' + str(exc)
                if include_bitrate and not info and stable:
                    try:
                        info = self.inspect(safe)
                    except (OSError, ValueError):
                        pass
                bitrate = quality.video_bitrate(info) or None
                fingerprint = hashlib.sha256(f'{safe}:{stat.st_size}:{stat.st_mtime_ns}'.encode()).hexdigest()
                record = history.get(fingerprint, {})
                latest = record.get('active') or record.get('latest')
                can_repeat = (reason == 'Omitido: ya cumple el perfil de salida' and
                              bool(latest and latest['state'] not in ('queued', 'running') and
                                   (latest['state'] in ('completed', 'cancelled', 'failed', 'interrupted') or record.get('result'))))
                item = {'excluded': bool(reason), 'manual_repeat': can_repeat, 'reason': reason, 'path': str(path.relative_to(self.source)), 'size': stat.st_size,
                               'stable': stable, 'rule_name': profile.get('_rule_name'),
                               'operation': profiles.operation(profile), 'perceptual_eligible': perceptual.eligible(profile),
                               'perceptual_auto_resolution': perceptual.automatic_resolution_available(profile), 'video_bitrate': bitrate,
                               'video_bitrate_source': ('measured' if info.get('source_video_bitrate') else 'metadata') if bitrate else None,
                               'source_fingerprint': fingerprint, 'job': latest, 'result': record.get('result'),
                               'completed_count': record.get('completed_count', 0)}
                if include_bitrate and info:
                    item['details'] = {key: info.get(key) for key in ('codec', 'width', 'height', 'hdr', 'hdr10plus',
                                                                    'bit_depth', 'fps', 'duration')}
                    for kind in ('audio', 'subtitle'):
                        item['details'][kind] = [
                            {'codec': stream.get('codec_name'), 'language': tracks.stream_language(stream),
                             'channels': stream.get('channels'), 'default': tracks.disposition(stream, 'default'),
                             'forced': tracks.disposition(stream, 'forced')}
                            for stream in info.get('streams', []) if stream.get('codec_type') == kind
                        ]
            except (OSError, ValueError):
                pass
            yield {'processed': processed, 'total': total, 'file': item}

    def files(self, include_bitrate=True):
        return [event['file'] for event in self.file_inventory(include_bitrate) if event['file'] is not None]

    def inspect(self, path, measure_bitrate=False):
        st = path.stat()
        key = (str(path), st.st_size, st.st_mtime_ns)
        with self.lock:
            cached = self.probe_cache.get(key)
        if cached is None:
            try:
                cached = media.probe(path)
            except subprocess.TimeoutExpired:
                raise ValueError('El análisis de vídeo ha superado el tiempo de espera') from None
            with self.lock:
                if len(self.probe_cache) > 500:
                    self.probe_cache.clear()
                self.probe_cache[key] = cached
        if measure_bitrate and not cached.get('source_video_bitrate'):
            if time.time() - st.st_mtime < 30:
                raise ValueError('Archivo reciente: espera a que termine de escribirse')
            bitrate = media.measure_video_bitrate(path, cached, cancelled=self.stop.is_set)
            current = path.stat()
            if (current.st_size, current.st_mtime_ns) != (st.st_size, st.st_mtime_ns):
                raise ValueError('El archivo cambió durante la medición del bitrate')
            if not bitrate:
                raise ValueError('No se pudo determinar el bitrate de vídeo')
            cached = {**cached, 'source_video_bitrate': bitrate}
            with self.lock:
                self.probe_cache[key] = cached
        return cached

    def inspect_for_profile(self, path, profile, info=None, measure_missing=True):
        info = info or self.inspect(path)
        # Only read the full file when a relevant bitrate condition lacks metadata.
        if (measure_missing and profile.get('input_bitrate_mode', 'any') != 'any' and not quality.video_bitrate(info)
                and not policy.input_exclusion(path, {**profile, 'input_bitrate_mode': 'any'}, info)):
            info = self.inspect(path, measure_bitrate=True)
        return info

    def enqueue(self, relative, sample=False, version=False, profile=None, retry_existing=False, force_repeat=False,
                optimize=False, auto_resolution=False, *, discovery=False, automatic=False, language=None):
        if not self.gpu['ready']:
            raise ValueError(self.gpu['error'])
        path = self.resolve_source(relative)
        stat = path.stat()
        if time.time() - stat.st_mtime < 30:
            raise ValueError('Archivo reciente: espera al menos 30 segundos desde la última escritura')
        fingerprint = hashlib.sha256(f'{path}:{stat.st_size}:{stat.st_mtime_ns}'.encode()).hexdigest()
        source_fingerprint = fingerprint
        if discovery and self.latest_full_job(source_fingerprint):
            return None
        profile, inspected = self.route_profile(path) if profile is None else (dict(profile), {})
        if not sample and language:
            profile['_catalog_language'] = language
        if optimize:
            profile = perceptual.request_profile(profile, auto_resolution, trial=sample)
        elif auto_resolution:
            raise ValueError('La resolución automática requiere activar el modo perceptual.')
        if sample and profiles.operation(profile) == 'copy':
            raise ValueError('Conservar vídeo copia los fotogramas originales. Selecciona el archivo completo.')
        if force_repeat:
            profile = {**profile, 'skip_compliant': False, '_manual_repeat': True}
        latest = self.latest_full_job(source_fingerprint) if retry_existing and not version and not sample else None
        if latest and latest['state'] in ('completed', 'cancelled', 'failed', 'interrupted'):
            profile = {**profile, 'skip_compliant': False, '_manual_repeat': True}
        reason = policy.exclusion(path, profile)
        if not reason and (discovery or inspected or policy.needs_probe(profile)):
            inspected = self.inspect_for_profile(path, profile, inspected)
            reason = policy.exclusion(path, profile, inspected)
        if reason:
            raise ValueError(reason)
        if discovery:
            # Check selected tracks before acquiring a slot or attempting a full encode.
            tracks.validate_audio(inspected, profile)
            output_policy.color(inspected, profile)
            output_policy.validate_container(inspected, profile)
        if version:
            fingerprint = hashlib.sha256((fingerprint + ':version:' + uuid.uuid4().hex).encode()).hexdigest()
        if sample:
            fingerprint = hashlib.sha256((fingerprint + ':sample:v' + str(quality.PROFILE_VERSION) + ':' + json.dumps(profile, sort_keys=True)).encode()).hexdigest()
        job_settings = {**profile}
        if not sample:
            job_settings['perceptual_trial'] = False
        if version:
            job_settings['_version'] = True
        if sample:
            job_settings['sample_seconds'] = 45
        with self.lock:
            if discovery:
                if self.stop.is_set() or (automatic and not self.settings['automatic']):
                    return None
                current = path.stat()
                if (current.st_size, current.st_mtime_ns) != (stat.st_size, stat.st_mtime_ns):
                    return None
                if self.latest_full_job(source_fingerprint):
                    return None
            existing = self.db.execute('SELECT id,state FROM jobs WHERE fingerprint=?', (fingerprint,)).fetchone()
            if retry_existing and not version and not sample:
                # A cancelled reconversion has its own fingerprint. Reuse the latest
                # full job for the same unchanged source when the user explicitly adds it.
                latest = self.latest_full_job(source_fingerprint)
                if latest:
                    if latest['state'] in ('cancelled', 'failed', 'interrupted'):
                        self.retry(latest['id'], profile=profile)
                        return latest['id']
                    if latest['state'] in ('queued', 'running'):
                        return None
                    if latest['state'] == 'completed':
                        fingerprint = hashlib.sha256((source_fingerprint + ':version:' + uuid.uuid4().hex).encode()).hexdigest()
                        job_settings.update(_version=True, _manual_repeat=True, skip_compliant=False)
                        existing = None
            if existing:
                if retry_existing and existing['state'] in ('cancelled', 'failed', 'interrupted'):
                    self.retry(existing['id'], profile=profile)
                    return existing['id']
                if existing['state'] == 'skipped':
                    self.update(existing['id'], state='queued', detail='', settings=json.dumps(job_settings), info=json.dumps(inspected), finished=None)
                    return existing['id']
                return None
            ident = uuid.uuid4().hex
            self.db.execute('INSERT INTO jobs (id,fingerprint,source,state,created,settings,input_size,kind,source_fingerprint,info) VALUES (?,?,?,?,?,?,?,?,?,?)',
                            (ident, fingerprint, relative, 'queued', time.time(), json.dumps(job_settings), stat.st_size, 'sample' if sample else 'full', source_fingerprint, json.dumps(inspected)))
            if not sample:
                telegram.register(self, [ident])
            self.db.commit()
        return ident


    def preview_source(self, relative):
        path = self.resolve_source(relative)
        info = self.inspect(path)
        profile, info = self.route_profile(path, info)
        info = self.inspect_for_profile(path, profile, info)
        reason = policy.input_exclusion(path, profile, info)
        if reason:
            raise ValueError(reason)
        latest = None
        return {'duration': info['duration'], 'width': info['width'], 'height': info['height'],
                'hdr': info['hdr'], 'codec': info.get('codec','hevc'), 'bit_depth': info.get('bit_depth',8), 'hdr10plus': info.get('hdr10plus', False), 'latest': latest,
                'dv_profile': info.get('dv_profile'), 'dv_compatibility_id': info.get('dv_compatibility_id'),
                'dv_el_present': info.get('dv_el_present', False),
                'video_bitrate': quality.video_bitrate(info) or None, 'fps': info.get('fps'), 'size': path.stat().st_size,
                'profile': {k: profile[k] for k in DEFAULTS if k in profile}, 'rule_name': profile.get('_rule_name')}

    def enqueue_comparison(self, relative, start, duration, output_profiles):
        if not self.gpu['ready']:
            raise ValueError(self.gpu['error'])
        path = self.resolve_source(relative)
        stat = path.stat()
        if time.time() - stat.st_mtime < 30:
            raise ValueError('Archivo reciente: espera a que termine de escribirse.')
        info = self.inspect(path)
        if start < 0 or duration <= 0 or start + duration > info['duration'] + .01:
            raise ValueError('La escena seleccionada queda fuera de la duración del vídeo.')
        source_fingerprint = hashlib.sha256(f'{path}:{stat.st_size}:{stat.st_mtime_ns}'.encode()).hexdigest()
        group = uuid.uuid4().hex
        if len(output_profiles) != 1:
            raise ValueError('Selecciona un perfil de salida para comparar con el original.')
        rows = []
        for profile in output_profiles:
            variant = 'output'
            profile = dict(profile)
            if profile.get('operation') == 'copy':
                raise ValueError('La comparación de vídeo requiere un perfil de recompresión o conversión.')
            info = self.inspect_for_profile(path, profile, info)
            if perceptual.trial_enabled(profiles.effective(profile, info)) and not perceptual.available():
                raise ValueError('El análisis perceptual no está disponible en este servidor.')
            reason = policy.exclusion(path, {**profile, 'skip_compliant': False}, info)
            if reason:
                raise ValueError(reason)
            output_policy.color(info, profile)
            output_policy.validate_container(info, profile)
            if not media.compatible_engines(profile, self.gpu, info):
                raise ValueError(f'Perfil {variant}: ' + media.incompatibility_reason(profile, self.gpu, info))
            job_settings = {**profile, 'sample_start': start, 'sample_seconds': duration,
                            'preview_group': group, 'preview_variant': variant, 'preview_reference': True}
            ident = uuid.uuid4().hex
            fingerprint = hashlib.sha256(f'{source_fingerprint}:preview:{group}:{variant}'.encode()).hexdigest()
            rows.append((ident, fingerprint, relative, 'queued', time.time(), json.dumps(job_settings),
                         json.dumps(info), stat.st_size, 'sample', source_fingerprint))
        with self.lock, self.db:
            self.db.executemany('INSERT INTO jobs (id,fingerprint,source,state,created,settings,info,input_size,kind,source_fingerprint) VALUES (?,?,?,?,?,?,?,?,?,?)', rows)
        return group

    def comparison(self, group):
        with self.lock:
            rows = self.db.execute("SELECT * FROM jobs WHERE kind='sample' AND json_extract(settings,'$.preview_group')=? ORDER BY created", (group,)).fetchall()
            analyses = {row['id']: dict(analysis) for row in rows if row['state'] == 'running' and (analysis := self.active.get(row['id'], {}).get('analysis'))}
            for row in rows:
                self.sample_access[row['id']] = time.time()
        if len(rows) not in (1, 2):
            raise ValueError('Comparación no encontrada')
        jobs = []
        for row in rows:
            job = dict(row)
            for key in ('settings', 'info', 'resolved'):
                job[key] = json.loads(job[key] or '{}')
            if job['id'] in analyses:
                job['analysis'] = analyses[job['id']]
            jobs.append(job)
        return {'id': group, 'jobs': jobs}

    def discard_sample(self, ident):
        with self.lock:
            row = self.db.execute("SELECT id,state,output FROM jobs WHERE id=? AND kind='sample'", (ident,)).fetchone()
            if not row:
                return
            if row['state'] in ('queued','running'):
                self.cancel(ident)
            if ident in self.active:
                self.discarded_samples.add(ident)
                return
            if row['output']:
                path = Path(row['output'])
                sample_root = (self.destination / 'HWEncoderX-Pruebas').resolve()
                if sample_root in path.resolve().parents and '_SAMPLE_' in path.name and ident[:8] in path.name:
                    path.unlink(missing_ok=True)
            if re.fullmatch(r'[a-f0-9]{32}', ident):
                directory = self.data / 'previews' / ident
                if directory.is_dir() and not directory.is_symlink():
                    shutil.rmtree(directory)
                (self.data / 'artwork' / (ident+'.jpg')).unlink(missing_ok=True)
            with self.db:
                self.db.execute('DELETE FROM library WHERE job_id=?', (ident,))
                self.db.execute("DELETE FROM jobs WHERE id=? AND kind='sample'", (ident,))
            self.discarded_samples.discard(ident)
            self.sample_access.pop(ident, None)
            self.cancelled.discard(ident)
            self.route_failures.pop(ident, None)

    def discard_comparison(self, group):
        with self.lock:
            ids = [row['id'] for row in self.db.execute(
                "SELECT id FROM jobs WHERE kind='sample' AND json_extract(settings,'$.preview_group')=?", (group,))]
        for ident in ids:
            self.discard_sample(ident)

    def cleanup_samples(self, all_samples=False):
        # Completed previews expire even if the browser closed without sending DELETE.
        with self.lock:
            rows = self.db.execute("SELECT id,state,created,finished FROM jobs WHERE kind='sample'").fetchall()
            cutoff = time.time()-2*60*60
            expired = [row['id'] for row in rows if all_samples or
                       (row['state'] not in ('queued','running') and
                        self.sample_access.get(row['id'],row['finished'] or row['created']) < cutoff)]
        for ident in expired:
            try:
                self.discard_sample(ident)
            except OSError:
                continue

    def enqueue_from_preview(self, ident):
        with self.lock:
            row = self.db.execute('SELECT * FROM jobs WHERE id=? AND state=? AND kind=?', (ident, 'completed', 'sample')).fetchone()
            if not row:
                raise ValueError('Selecciona una muestra completada')
            profile = json.loads(row['settings'])
            if not profile.get('preview_group'):
                raise ValueError('La muestra no pertenece a una comparación')
            path = self.resolve_source(row['source'])
            stat = path.stat()
            fingerprint = hashlib.sha256(f'{path}:{stat.st_size}:{stat.st_mtime_ns}'.encode()).hexdigest()
            if fingerprint != row['source_fingerprint']:
                raise ValueError('El original ha cambiado desde la previsualización.')
            for key in ('preview_group', 'preview_variant', 'preview_reference', 'sample_start', 'sample_seconds'):
                profile.pop(key, None)
            # Apply the exact hardware route and effective scaler used for the selected preview.
            resolved = json.loads(row['resolved'] or '{}')
            if row['gpu_id'] and row['backend']:
                profile.update(gpu=row['gpu_id'], backend=row['backend'])
            if resolved.get('scale_mode') in ('fast', 'quality', 'restore'):
                profile['scale_mode'] = resolved['scale_mode']
            if resolved.get('tone_mapping_backend'):
                profile['preview_tone_backend'] = resolved['tone_mapping_backend']
            if (resolved.get('perceptual_skipped') or resolved.get('preview_analysis_fallback')) and not resolved.get('perceptual', {}).get('selected'):
                profile.update(perceptual=False, perceptual_trial=False)
                if profile.get('quality_mode') == 'disabled' and profiles.limit_mode(profile) == 'none':
                    profile['quality_mode'] = 'balanced'
                if profile.get('resolution') == 'auto':
                    profile['resolution'] = 'original'
            elif profile.get('perceptual_trial') or resolved.get('perceptual', {}).get('selected'):
                selected = resolved.get('perceptual', {}).get('selected')
                if not selected:
                    raise ValueError('No hay un ajuste perceptual verificado en esta muestra.')
                profile.update(perceptual=False, perceptual_trial=False, resolution=selected['resolution'], _fixed_perceptual=True)
                if resolved.get('value') is not None:
                    profile['_perceptual_value'] = resolved['value']
                elif resolved.get('rate_control') == 'vbr':
                    profile['_force_vbr'] = True
                    profile['_rate_scale'] = resolved.get('rate_scale', 1)
                    if resolved.get('perceptual', {}).get('control') == 'vbr':
                        profile['_perceptual_rate_search'] = True
                    if resolved.get('native_perceptual_rate'):
                        profile['_perceptual_bitrate'] = resolved['bitrate']
                        profile['_perceptual_maxrate'] = resolved['maxrate']
                if resolved.get('cq_maxrate'):
                    profile['_nvenc_cq_maxrate'] = resolved['cq_maxrate']
            # A later GPU calibration must not change an already tested CQ/ICQ/QP.
            if resolved.get('value') is not None:
                profile['_perceptual_value'] = resolved['value']
            if resolved.get('cq_maxrate'):
                profile['_nvenc_cq_maxrate'] = resolved['cq_maxrate']
            if resolved.get('native_automatic_rate'):
                profile['_automatic_bitrate'] = resolved['bitrate']
                profile['_automatic_maxrate'] = resolved['maxrate']
                profile['_automatic_rate_scale'] = resolved['rate_scale']
            profile['skip_compliant'] = False
            profile['preview_origin'] = ident
            if self.db.execute("SELECT 1 FROM jobs WHERE source=? AND kind='full' AND state IN ('queued','running')", (row['source'],)).fetchone():
                raise ValueError('Ya hay una conversión completa en cola para este archivo.')
            version = self.db.execute("SELECT 1 FROM jobs WHERE fingerprint=? AND state!='skipped'", (fingerprint,)).fetchone() is not None
            return self.enqueue(row['source'], version=version, profile=profile)

    def scan(self, *, automatic=False, language=None):
        if not self.scan_lock.acquire(blocking=False):
            raise ValueError('Ya hay un escaneo en curso')
        try:
            self.scan_status = {**self.scan_status, 'running': True}
            if not self.gpu['ready']:
                raise ValueError(self.gpu['error'])
            if not self.source.is_dir():
                raise ValueError('La carpeta de entrada no está disponible')
            added, skipped, errors = 0, 0, []
            for path in self.input_paths():
                if self.stop.is_set() or (automatic and not self.settings['automatic']):
                    break
                try:
                    stat = path.stat()
                    if time.time() - stat.st_mtime < 30:
                        continue
                    relative = str(path.relative_to(self.source))
                    if path.suffix.lower() == '.iso':
                        source = self.resolve_source(relative, disc=True)
                        fingerprint = hashlib.sha256(f'{source}:{stat.st_size}:{stat.st_mtime_ns}'.encode()).hexdigest()
                        ids = self.enqueue_iso(relative, fingerprint, None, 'convert', discovery=True,
                                               automatic=automatic, language=language)
                        added += len(ids)
                    else:
                        added += self.enqueue(relative, discovery=True, automatic=automatic, language=language) is not None
                except (OSError, ValueError, KeyError, TypeError, ZeroDivisionError) as exc:
                    if str(exc).startswith('Omitido:'):
                        skipped += 1
                    else:
                        errors.append(f'{path.name} · {exc}')
            self.scan_status = {'running': False, 'finished': time.time(), 'added': added,
                                'skipped': skipped, 'errors': len(errors), 'issues': errors[:10]}
            return {'added': added, 'errors': errors, 'skipped': skipped}
        except (ValueError, OSError) as exc:
            self.scan_status = {'running': False, 'finished': time.time(), 'error': str(exc)}
            raise
        finally:
            self.scan_lock.release()

    def automatic_scan(self):
        try:
            self.scan(automatic=True)
        except (ValueError, OSError):
            # scan() records the failure for the activity panel.
            pass
        finally:
            with self.lock:
                self.worker_threads.discard(threading.current_thread())

    def cancel(self, ident):
        with self.lock:
            row = self.db.execute('SELECT state FROM jobs WHERE id=?', (ident,)).fetchone()
            if not row or row[0] not in ('queued', 'running'):
                raise ValueError('Este trabajo ya no se puede cancelar')
            self.cancelled.add(ident)
            self.route_failures.pop(ident, None)
            process = self.active.get(ident, {}).get('process')
            if process and process.poll() is None:
                process.terminate()
                timer = threading.Timer(5, lambda: process.kill() if process.poll() is None else None)
                timer.daemon = True
                timer.start()
            self.update(ident, state='cancelled', detail='Cancelado por el usuario')

    def reconvert(self, ident):
        with self.lock:
            row = self.db.execute('SELECT source,state,kind,settings,source_fingerprint FROM jobs WHERE id=?', (ident,)).fetchone()
            if not row or row['state'] != 'completed':
                raise ValueError('Selecciona un resultado completado')
        settings = json.loads(row['settings'])
        if disc := settings.get('_iso'):
            return self.enqueue_iso(row['source'], row['source_fingerprint'], [disc['playlist']], 'convert',
                                    language=disc.get('language'))[0]
        return self.enqueue(row['source'], sample=row['kind'] == 'sample', version=True, force_repeat=True,
                            language=settings.get('_catalog_language'))

    def retry(self, ident, profile=None):
        with self.lock:
            row = self.db.execute('SELECT state,settings,source FROM jobs WHERE id=?', (ident,)).fetchone()
            if not row or row[0] not in ('failed', 'cancelled', 'interrupted'):
                raise ValueError('El trabajo no se puede reintentar')
            if ident in self.active:
                raise ValueError('Espera a que el proceso cancelado termine de liberar la GPU')
            saved = json.loads(row['settings'])
        if saved.get('_iso'):
            retry_settings = saved
            info_update = {}
        elif saved.get('preview_group'):
            retry_settings = saved
            info_update = {}
        else:
            current, info = self.route_profile(self.resolve_source(row['source'])) if profile is None else (profile, {})
            retry_settings = {**current, **{k: saved[k] for k in ('sample_seconds', '_version', '_manual_repeat',
                                                                   '_catalog_language') if k in saved}}
            if retry_settings.get('_manual_repeat'):
                retry_settings['skip_compliant'] = False
            if retry_settings.get('sample_seconds') and profiles.operation(retry_settings) == 'copy':
                raise ValueError('La regla actual conserva el vídeo. Selecciona el archivo completo.')
            info_update = {'info': json.dumps(info)} if current.get('_rule_id') else {}
        with self.lock:
            current_state = self.db.execute('SELECT state FROM jobs WHERE id=?', (ident,)).fetchone()
            if not current_state or current_state[0] not in ('failed', 'cancelled', 'interrupted') or ident in self.active:
                raise ValueError('El trabajo no se puede reintentar')
            self.cancelled.discard(ident)
            self.route_failures.pop(ident, None)
            self.update(ident, state='queued', progress=0, detail='', settings=json.dumps(retry_settings), resolved='{}', started=None, finished=None, gpu_id=None, gpu_name=None, backend=None, **info_update)

    def publish_output(self, temporary, base, version=False):
        if not version:
            os.link(temporary, base)
            return base
        with self.lock:
            pattern = re.compile(re.escape(base.stem) + r'_(\d+)' + re.escape(base.suffix) + r'$')
            names = [entry.name for entry in base.parent.iterdir()]
            names.extend(Path(row['output']).name for row in self.db.execute(
                'SELECT output FROM jobs WHERE output IS NOT NULL AND instr(output, ?) = 1', (str(base.parent) + os.sep,)))
            number = max((int(match.group(1)) for name in names if (match := pattern.fullmatch(name))), default=1) + 1
            while True:
                output = base.with_name(f'{base.stem}_{number}{base.suffix}')
                try:
                    os.link(temporary, output)
                    return output
                except FileExistsError:
                    number += 1

    def run_aux(self, ident, args, timeout=7200):
        """Track the current auxiliary remux/extraction process for cancellation."""
        with self.lock:
            if ident in self.cancelled or self.stop.is_set():
                raise ValueError('Trabajo cancelado')
            process = subprocess.Popen([str(a) for a in args], stdout=subprocess.PIPE,
                                       stderr=subprocess.PIPE, text=True)
            self.active[ident]['process'] = process
        try:
            stdout, stderr = process.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate()
            raise
        if process.returncode:
            raise ValueError((stderr or stdout)[-2000:] or 'Falló la operación auxiliar.')
        return stdout

    def analyze_packets(self, ident, path, phase, detail, **options):
        """Expose transient packet-scan progress without changing video progress."""
        self.update(ident, detail=detail)
        partial = options.get('stream_index') is not None or options.get('interval') is not None
        with self.lock:
            self.active[ident]['analysis'] = {'phase': phase, 'percent': None}

        def report(done, total):
            percent = min(100, done * 100 / total) if total > 0 else None
            if done < total and percent is not None:
                percent = min(99.9, percent)
            with self.lock:
                active = self.active.get(ident)
                if active is not None and ident not in self.cancelled:
                    active['analysis'] = {'phase': phase, 'percent': percent,
                        'bytes_read': done, 'total_bytes': total}
        try:
            return media.packet_stats(path, report=None if partial else report,
                cancelled=lambda: ident in self.cancelled or self.stop.is_set(), **options)
        finally:
            with self.lock:
                if ident in self.active:
                    self.active[ident].pop('analysis', None)

    def estimate_growth(self, ident, args, info, settings, resolved, original_size, run_aux):
        """Only skip clear growth across all scenes. Borderline cases need the final mux."""
        duration = info['duration']
        rates = resolved.get('rate_probe_bitrates', [])
        retained = tracks.selected(info, settings, 'audio') + tracks.selected(info, settings, 'subtitle')
        sizes = info.get('packet_sizes', {})
        retained_bytes = sum(sizes.get(str(stream['index']), 0) for stream in retained)
        # Unknown track sizes count as zero, so they cannot trigger a false rejection.
        threshold = original_size * 1.20
        original_rate = quality.video_bitrate(info)
        if rates and min(rates) <= original_rate and min(rates) * duration / 8 + retained_bytes <= threshold:
            return None
        # Reuse the rate-control probes from the final plan, or sample the same
        # distributed windows used by perceptual analysis without running VMAF.
        fractions = perceptual.scene_fractions(duration)
        if rates:
            fractions = tuple(f for f in fractions if min(abs(f - .15), abs(f - .65)) >= .05)
        try:
            self.update(ident, detail='Estimando el tamaño de salida con muestras de vídeo…')
            rates = rates + media.probe_video_rates(args, info, fractions, runner=run_aux)
        except (OSError, ValueError, subprocess.TimeoutExpired):
            # A failed estimate cannot invalidate a working hardware route.
            return None
        if not rates or min(rates) <= 0:
            return None
        smallest = min(rates) * duration / 8 + retained_bytes
        estimate = round(sum(rates) / len(rates) * duration / 8 + retained_bytes)
        resolved['size_estimate'] = {'scene_count': len(rates), 'bytes': estimate,
                                     'minimum_bytes': round(smallest), 'retained_bytes': retained_bytes,
                                     'original_video_bitrate': original_rate,
                                     'estimated_video_bitrate': round(sum(rates) / len(rates))}
        if original_rate and min(rates) > original_rate:
            return f'Omitido: las {len(rates)} muestras indican un bitrate de vídeo mayor que el original.'
        if smallest > threshold:
            return f'Omitido: las {len(rates)} muestras indican que la salida sería mayor que el original.'
        return None

    def extract_iso(self, job, source, target, disc):
        ident = job['id']
        self.update(ident, detail=f"Extrayendo título {disc['playlist']:05d} de la ISO…")
        self.run_aux(ident, [sys.executable, '-m', 'hwencoderx.iso', 'extract',
                             str(source), str(disc['playlist']), str(target)])
        info = media.probe(target)
        current = source.stat()
        fingerprint = hashlib.sha256(f'{source}:{current.st_size}:{current.st_mtime_ns}'.encode()).hexdigest()
        if job['source_fingerprint'] != fingerprint:
            raise ValueError('La ISO cambió durante la extracción.')
        self.update(ident, input_size=target.stat().st_size, info=json.dumps(info))
        return info

    def execute(self, job, assigned=None):
        ident = job['id']
        temporary = None
        metadata_work = None
        iso_work = None
        reference_dir = None
        completed_full = False
        try:
            with self.lock:
                if ident in self.cancelled or self.stop.is_set():
                    return
                self.active.setdefault(ident, {'process': None, 'engine': assigned})
                self.update(ident, state='running', started=time.time(), detail='Analizando vídeo y comprobando GPU…')
            stored_settings = json.loads(job['settings'])
            disc = stored_settings.get('_iso')
            source = self.resolve_source(job['source'], disc=bool(disc))
            original = source.stat()
            fingerprint = hashlib.sha256(f'{source}:{original.st_size}:{original.st_mtime_ns}'.encode()).hexdigest()
            if job.get('kind') == 'sample' and not job.get('source_fingerprint'):
                original_settings = {k: v for k, v in stored_settings.items() if k != 'sample_seconds'}
                fingerprint = hashlib.sha256((fingerprint + ':sample:' + json.dumps(original_settings, sort_keys=True)).encode()).hexdigest()
            if fingerprint != (job.get('source_fingerprint') or job['fingerprint']):
                raise ValueError('El original ha cambiado desde que se añadió a la cola. Vuelve a escanear.')
            relative = Path(job['source'])
            if disc:
                if disc['action'] == 'convert' and not self.iso_codec_enabled(json.loads(job['info'])['codec']):
                    self.update(ident, state='skipped', finished=time.time(),
                                detail='Omitido: códec desactivado para ISO')
                    return
                if disc['action'] == 'extract' and disc['multiple']:
                    relative = relative.parent / relative.stem / f"{relative.stem} - Título {disc['playlist']:05d}.mkv"
                folder = self.destination / relative.parent
                if folder.resolve() != self.destination and self.destination not in folder.resolve().parents:
                    raise ValueError('Destino no permitido')
                folder.mkdir(parents=True, exist_ok=True)
                relative = relative.with_suffix('.mkv')
                if shutil.disk_usage(folder).free < disc['size'] + 100 * 1024**2:
                    raise ValueError('No hay espacio suficiente para extraer el título.')
                iso_work = tempfile.TemporaryDirectory(prefix='.iso-' + ident + '-', dir=folder)
                staged = Path(iso_work.name) / 'title.mkv'
                info = self.extract_iso(job, source, staged, disc)
                if disc['action'] == 'extract':
                    with self.lock:
                        if ident in self.cancelled or self.stop.is_set():
                            return
                        base = self.destination / relative
                        output = self.publish_output(staged, base, version=base.exists())
                        self.update(ident, state='completed', progress=100, output=str(output),
                                    output_size=output.stat().st_size, finished=time.time(),
                                    resolved=json.dumps({'mode': 'copy', 'label': 'Extracción ISO',
                                                         'video_processing': 'copy', 'bit_depth': info['bit_depth']}),
                                    info=json.dumps({**info, 'output': info}), detail='Título extraído y verificado')
                    completed_full = True
                    return
                source = staged
                original = source.stat()
                try:
                    stored_settings, info = self.route_profile(source, info, disc=disc)
                except ValueError as exc:
                    if not str(exc).startswith('Omitido:'):
                        raise
                    self.update(ident, state='skipped', finished=time.time(), detail=str(exc))
                    return
                if reason := policy.input_exclusion(source, stored_settings, info):
                    self.update(ident, state='skipped', finished=time.time(), detail=reason)
                    return
                tracks.validate_audio(info, stored_settings)
                output_policy.color(info, stored_settings)
                output_policy.validate_container(info, stored_settings)
                if 'metadata' not in disc:
                    self.update(ident, detail='Identificando la ISO y sus rótulos…')
                    with self.lock:
                        cache = self.iso_metadata.setdefault((fingerprint, disc.get('language')), {})
                    assistant = self.providers if self.settings.get('metadata') else None
                    disc['metadata'] = disc_catalog.identify(Path(job['source']), disc, source, info['duration'], cache,
                                                            assistant=assistant, index_dir=self.data / 'disc-index')
                relative = disc_catalog.destination(Path(job['source']), disc)
                stored_settings.update(skip_compliant=False)
                self.update(ident, settings=json.dumps(stored_settings), info=json.dumps(info))
                job['info'] = json.dumps(info)
            settings = {**DEFAULTS, **stored_settings}
            if job.get('kind') != 'sample':
                settings['perceptual_trial'] = perceptual.enabled(settings) and not settings.get('_fixed_perceptual')
            if 'operation' not in stored_settings and 'HDR10' in settings.get('input_ranges', []) and 'HDR10+' not in settings['input_ranges']:
                settings['input_ranges'] = [*settings['input_ranges'], 'HDR10+']
            copy_mode = profiles.operation(settings) == 'copy'
            info = self.inspect_for_profile(source, settings, json.loads(job['info']))
            if not settings.get('_rule_id') and not settings.get('preview_group') and not settings.get('preview_origin'):
                info = self.inspect_for_profile(source, self.settings, info)
            settings = profiles.effective(settings, info)
            iso_encoding = profiles.iso_encoding(settings)
            if copy_mode:
                if not self.gpu['ready']:
                    raise ValueError(self.gpu['error'])
            elif assigned is None:
                if not disc:
                    self.gpu = calibration.attach(media.detect_gpu(), self.calibrations)
                choices = media.compatible_engines(settings, self.gpu, info)
                if disc:
                    failures = self.route_failures.get(ident, {})
                    choices = [card for card in choices if (media.gpu_id(card), card['id']) not in failures]
                    if not choices and failures:
                        raise ValueError('Ninguna GPU compatible: ' + ' | '.join(failures.values()))
                if not choices:
                    raise ValueError(media.incompatibility_reason(settings, self.gpu, info))
                assigned = choices[0]
                with self.lock:
                    self.active[ident]['engine'] = assigned
            if settings.get('preview_group') or settings.get('preview_origin'):
                reason = policy.exclusion(source, {**settings, 'skip_compliant': False}, info)
            elif disc or settings.get('_rule_id'):
                reason = policy.exclusion(source, settings, info)
            elif settings.get('_manual_repeat'):
                reason = policy.exclusion(source, {**self.settings, 'skip_compliant': False}, info) or policy.exclusion(source, {**settings, 'skip_compliant': False}, info)
            else:
                current_rules = self.settings
                if profiles.operation(settings) != profiles.operation(current_rules):
                    current_rules = {**current_rules, 'operation': 'convert', 'skip_compliant': False}
                reason = policy.exclusion(source, current_rules, info) or policy.exclusion(source, settings, info)
            if reason:
                self.update(ident, state='skipped', finished=time.time(), info=json.dumps(info), detail=reason)
                return
            target_color = output_policy.color(info, settings)
            output_policy.validate_container(info, settings)
            if not copy_mode and not media.compatible_engines(settings, {**self.gpu, 'backends': [assigned]}, info):
                self.update(ident, state='queued', info=json.dumps(info), gpu_id=None, gpu_name=None, backend=None, started=None, detail='Buscando GPU compatible con el rango dinámico, profundidad de color y memoria disponible…')
                return
            if copy_mode:
                self.update(ident, gpu_id=None, gpu_name=None, backend='copy')
            else:
                self.update(ident, gpu_id=media.gpu_id(assigned), gpu_name=assigned.get('name', media.gpu_id(assigned)), backend=assigned['id'])
            repack = (not copy_mode and target_color in ('HDR10', 'Dolby Vision')
                      and settings['codec'] == 'hevc' and settings['container'] == 'mkv'
                      and assigned.get('hdr_repack_verified', False))
            has_samples = bool(settings.get('sample_seconds'))
            source_stats = None
            source_times = None
            measure = bool(info.get('streams')) and all('index' in s for s in info['streams'])
            def read_source_stats():
                nonlocal source_times
                stats = self.analyze_packets(ident, source, 'input',
                    'Analizando tamaño real de vídeo y pistas…', hashes=copy_mode or repack)
                updated = {**info, 'packet_sizes': stats['sizes'],
                           'source_video_bitrate': media.video_bitrate_from_packets(stats, info)}
                if repack and not has_samples:
                    index = str(updated['video_index'])
                    source_times = sorted(stats['timestamps'].get(index, []))
                    if len(source_times) != stats['counts'].get(index, 0):
                        raise ValueError('No se pudieron comprobar todas las marcas temporales antes de la recompresión HDR.')
                    hdr.validate_source_timeline(source_times)
                return stats, updated

            if (profiles.needs_packet_stats(settings, sample=has_samples) or repack and not has_samples) and measure:
                source_stats, info = read_source_stats()
            self.destination.mkdir(parents=True, exist_ok=True)
            fraction = min(1, settings['sample_seconds'] / max(1, info['duration'])) if settings.get('preview_group') else 1
            if has_samples:
                fraction = min(1, settings['sample_seconds'] / max(1, info['duration']))
            required = max(original.st_size * fraction * (3.5 if repack else 2 if has_samples else 1.2), 100 * 1024**2)
            with self.lock:
                if shutil.disk_usage(self.destination).free - sum(self.reservations.values()) < required:
                    raise ValueError('No hay espacio libre suficiente para los trabajos en paralelo')
                self.reservations[ident] = required
            folder = self.destination / ('HWEncoderX-Pruebas' if job.get('kind') == 'sample' else '') / relative.parent
            folder.mkdir(parents=True, exist_ok=True)
            if self.destination not in folder.resolve().parents and folder.resolve() != self.destination:
                raise ValueError('Destino no permitido')
            extension = settings.get('container', 'mkv')
            sample = job.get('kind') == 'sample'
            numbered_version = bool(settings.get('_version') and not sample)
            suffix = '_SAMPLE_' + settings['quality_mode'] + '_' + ident[:8] if sample else ''
            output_tag = 'COPY' if copy_mode else settings['codec'].upper() + '_' + target_color
            if disc and disc.get('metadata', {}).get('episode') is not None:
                output = folder / f'{relative.stem}.{extension}'
            else:
                output = folder / f'{relative.stem}_{output_tag}{suffix}.{extension}'
            if disc and output.exists():
                numbered_version = True
            if not numbered_version and output.exists():
                raise ValueError('La salida ya existe. No se sobrescribirá.')
            temporary = folder / f'.{ident}.partial.{extension}'
            resolved = {} if profiles.bitrate_mode(settings) else quality.resolve(settings, info, assigned)
            self.update(ident, resolved=json.dumps(resolved))
            encode_source, encode_info, encode_settings, encode_target = source, info, settings, temporary
            run_aux = lambda args, timeout=7200: self.run_aux(ident, args, timeout)
            sample_timeline = None
            if settings.get('preview_reference') and has_samples:
                self.update(ident, detail='Preparando fragmento original de referencia…')
                reference_dir = self.data / 'previews' / ident / 'original'
                reference_dir.mkdir(parents=True, exist_ok=True)
                encode_source = reference_dir / 'original.mkv'
                encode_source.unlink(missing_ok=True)
                clip_duration = media.preview_cut_duration(source, info, settings['sample_start'], settings['sample_seconds'], run_aux)
                run_aux([media.FFMPEG, '-nostdin', '-v', 'error', '-n', '-ss', str(settings['sample_start']),
                         '-i', str(source), '-map', f"0:{info['video_index']}", '-c:v', 'copy',
                         '-an', '-sn', '-dn', '-map_chapters', '-1', '-t', str(clip_duration),
                         '-avoid_negative_ts', 'make_zero', '-f', 'matroska', str(encode_source)], timeout=180)
                encode_info = {**media.probe(encode_source), 'quality_basis': info}
                encode_settings = {k: v for k, v in settings.items() if k not in ('sample_start', 'sample_seconds')}
                info['preview_original'] = {k: encode_info.get(k) for k in ('codec', 'width', 'height', 'bit_depth', 'hdr', 'hdr10plus', 'fps', 'duration')}
                info['preview_original']['size'] = encode_source.stat().st_size
            hdr_metadata = {'rpu': None, 'hdr10plus': None}
            if not repack and not copy_mode and settings.get('color') == 'preserve' and target_color == 'HDR10' and info['codec'] == 'hevc':
                # HDR10+ can appear later than the initial ffprobe sample. Check
                # the entire stream even on a GPU with only native static HDR.
                metadata_work = tempfile.TemporaryDirectory(prefix=f'.{ident}.hdr-', dir=folder)
                metadata = hdr.extract(encode_source, encode_info, Path(metadata_work.name), run_aux)
                if metadata['hdr10plus']:
                    info = {**info, 'hdr10plus': True}
                    output_policy.color(info, settings)
                    self.update(ident, state='queued', started=None, info=json.dumps(info), gpu_id=None,
                                gpu_name=None, backend=None, detail='HDR10+ detectado · buscando GPU con conservación validada')
                    return
            if repack:
                metadata_work = tempfile.TemporaryDirectory(prefix=f'.{ident}.hdr-', dir=folder)
                work = Path(metadata_work.name)
                encode_target = work / 'encoded.mkv'
                if has_samples and not reference_dir:
                    # Align metadata to the exact packets of the sample, including
                    # the preceding keyframe needed to decode the requested scene.
                    encode_source = work / 'sample.mkv'
                    clip = [media.FFMPEG, '-nostdin', '-v', 'error', '-n', '-ss', str(settings.get('sample_start', 0)),
                            '-i', str(source), '-map', f"0:{info['video_index']}"]
                    if not settings.get('preview_group'):
                        clip += tracks.mapping(info, settings)
                    clip_duration = media.preview_cut_duration(source, info, settings.get('sample_start', 0), settings['sample_seconds'], run_aux)
                    clip += ['-c', 'copy', '-map_chapters', '-1', '-t', str(clip_duration),
                             '-avoid_negative_ts', 'make_zero', '-f', 'matroska', str(encode_source)]
                    run_aux(clip, timeout=180)
                    encode_info = {**media.probe(encode_source), 'quality_basis': info}
                    encode_settings = {k: v for k, v in settings.items() if k not in ('sample_start', 'sample_seconds')}
                if has_samples:
                    sample_timeline = hdr.frame_times(encode_source, encode_info['video_index'], run_aux)
                    hdr.validate_source_timeline(sample_timeline)
                self.update(ident, detail='Extrayendo metadatos Dolby Vision / HDR10+ originales…')
                if settings.get('color') == 'preserve':
                    hdr_metadata = hdr.extract(encode_source, encode_info, work, run_aux)
                    encode_info = {**encode_info, 'hdr10plus': bool(hdr_metadata['hdr10plus'])}
                    if not has_samples:
                        info = {**info, 'hdr10plus': encode_info['hdr10plus']}
                    output_policy.color(encode_info, encode_settings)
                encode_settings = {**encode_settings, '_hdr_repacked': True}
                if reference_dir and perceptual.trial_enabled(encode_settings):
                    reserve = sum(path.stat().st_size for path in hdr_metadata.values() if path)
                    encode_settings['_perceptual_metadata_reserve'] = int(reserve * 1.15)
            if (not copy_mode and assigned['id'] == 'qsv' and encode_settings['codec'] == 'hevc'
                    and (profiles.bitrate_mode(settings) or quality.native_perceptual_rate(encode_settings, encode_info, assigned)
                         or quality.native_automatic_scale(encode_settings, encode_info, assigned) is not None)):
                # QSV's reordered B-frame DTS can become non-monotonic with
                # variable presentation intervals. Use its non-reordering path
                # only when the already available source timeline requires it.
                timeline = sample_timeline
                if timeline is None and reference_dir:
                    timeline = hdr.frame_times(encode_source, encode_info['video_index'], run_aux)
                elif timeline is None and source_stats is not None and not has_samples:
                    timeline = source_times if source_times is not None else sorted(
                        source_stats['timestamps'].get(str(info['video_index']), []))
                if hdr.variable_cadence(timeline, encode_info.get('fps')):
                    assigned = {**assigned, 'qsv_no_b_frames': True}
            limit = None
            if profiles.bitrate_mode(settings):
                scene_bitrate = None
                if has_samples and profiles.limit_mode(settings) == 'bitrate_percent':
                    scene_bitrate = media.measure_video_bitrate(encode_source, encode_info,
                        sample_start=encode_settings.get('sample_start'), sample_seconds=encode_settings.get('sample_seconds'),
                        cancelled=lambda: ident in self.cancelled or self.stop.is_set())
                    if not scene_bitrate:
                        raise ValueError('No se pudo medir el bitrate original de la escena.')
                limit = quality.compression_limit(settings, info, sample=has_samples, scene_bitrate=scene_bitrate)
                # Dynamic metadata is restored after encoding and counts toward the final video bitrate.
                reserve_bytes = sum(path.stat().st_size for path in hdr_metadata.values() if path)
                seconds = min(encode_info['duration'], encode_settings.get('sample_seconds', encode_info['duration']))
                # Include escaping and SEI overhead. JSON is a conservative estimate for HDR10+.
                reserve_rate = int(reserve_bytes * 8 * 1.15 / seconds + (encode_info.get('fps', 0) * 128 * 8 if repack else 0))
                encode_settings = {**encode_settings, '_compression_limit': limit, '_metadata_bitrate': reserve_rate}
                resolved = quality.resolve(encode_settings, encode_info, assigned)
                resolved['limit_attempt'] = 1
                self.update(ident, detail='Validando presupuesto de bitrate en la GPU…', resolved=json.dumps(resolved), info=json.dumps(info))
            if not copy_mode:
                try:
                    if perceptual.trial_enabled(encode_settings):
                        def report_perceptual(percent, detail):
                            with self.lock:
                                self.active[ident]['analysis'] = {'phase': 'perceptual', 'percent': percent}
                                self.update(ident, detail=detail)
                        try:
                            args, backend, encode_settings = perceptual.optimize(
                                encode_source, encode_target, encode_info, encode_settings, self.gpu,
                                assigned, resolved, run_aux, report_perceptual,
                                lambda: ident in self.cancelled or self.stop.is_set(), sample=has_samples)
                        except perceptual.NoCandidate as exc:
                            if ident in self.cancelled or self.stop.is_set():
                                return
                            if not settings.get('preview_group') and not iso_encoding:
                                if (disc or sample or has_samples or profiles.operation(settings) != 'recompress'
                                        or info['codec'] != 'hevc' or not tracks.removes_tracks(info, settings, ('audio',))):
                                    self.update(ident, state='skipped', finished=time.time(), info=json.dumps(info),
                                                resolved=json.dumps({**resolved, 'perceptual': exc.result}), detail=str(exc))
                                    return
                                # Keep the requested rule in the job history and verify the actual copy.
                                copy_mode = True
                                repack = False
                                encode_settings = {**settings, 'operation': 'copy', 'perceptual': False,
                                                   'perceptual_trial': False}
                                resolved = quality.resolve(encode_settings, info, None)
                                resolved.update(perceptual_audio_only=True, perceptual=exc.result)
                                output = folder / f'{relative.stem}_COPY.{extension}'
                                if not numbered_version and output.exists():
                                    raise ValueError('La salida ya existe. No se sobrescribirá.')
                                with self.lock:
                                    self.active[ident].update(engine=None, copy=True)
                                    self.update(ident, gpu_id=None, gpu_name=None, backend='copy',
                                                resolved=json.dumps(resolved))
                            else:
                                # ISO titles and comparison clips still need an encoded result.
                                encode_settings = {**encode_settings, 'perceptual': False, 'perceptual_trial': False}
                                if iso_encoding:
                                    encode_settings['quality_mode'] = 'quality'
                                elif encode_settings.get('quality_mode') == 'disabled' and profiles.limit_mode(encode_settings) == 'none':
                                    encode_settings['quality_mode'] = 'balanced'
                                if encode_settings.get('resolution') == 'auto':
                                    encode_settings['resolution'] = 'original'
                                args, backend = media.plan_verified(encode_source, encode_target, encode_info, encode_settings, self.gpu, assigned, resolved)
                                if iso_encoding:
                                    resolved['iso_analysis_fallback'] = True
                                    resolved['perceptual'] = exc.result
                                else:
                                    resolved['preview_analysis_fallback'] = True
                        finally:
                            with self.lock:
                                self.active[ident].pop('analysis', None)
                    else:
                        args, backend = media.plan_verified(encode_source, encode_target, encode_info, encode_settings, self.gpu, assigned, resolved)
                except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
                    with self.lock:
                        if ident in self.cancelled or self.stop.is_set():
                            return
                        route = (media.gpu_id(assigned), assigned['id'])
                        failure = f'{assigned.get("name", media.gpu_id(assigned))} / {assigned["id"].upper()}: {str(exc)[-1200:]}'
                        self.route_failures.setdefault(ident, {})[route] = failure
                        self.update(ident, state='queued', started=None, info=json.dumps(info), gpu_id=None, gpu_name=None, backend=None, detail='Buscando otra GPU con decodificación, filtros y codificación verificados…',
                                    resolved='{}')
                    return
            iso_avc_copy = copy_mode and bool(disc) and settings['container'] == 'mkv' and hdr.interlaced_avc(info)
            if copy_mode:
                if iso_avc_copy:
                    args = media.plan_iso_avc_copy(source, temporary, info, settings, run_aux)
                else:
                    args = media.plan_copy(source, temporary, info, encode_settings)
                backend = 'copy'
                resolved['video_processing'] = 'copy'
                detail = 'Copiando vídeo y pistas originales · remux'
                if source_stats is None and not has_samples:
                    source_stats, info = read_source_stats()
            else:
                if (not iso_encoding and not sample and not has_samples and info['duration'] >= 120
                        and not perceptual.enabled(settings) and not settings.get('_fixed_perceptual')):
                    if measure and source_stats is None:
                        source_stats, info = read_source_stats()
                    reason = self.estimate_growth(ident, args, info, settings, resolved, original.st_size, run_aux)
                    if reason:
                        self.update(ident, state='skipped', finished=time.time(), info=json.dumps(info),
                                    resolved=json.dumps(resolved), detail=reason)
                        return
                decoder = {'cuda': 'NVDEC', 'qsv': 'QSV', 'vaapi': 'VAAPI'}[args[args.index('-hwaccel') + 1]]
                resolved['decode'] = decoder.lower()
                resolved['video_processing'] = 'gpu'
                resolved.setdefault('scale_mode', quality.scaling_mode(encode_settings, info, assigned))
                filters = args[args.index('-vf') + 1]
                filter_backends = [name for name, markers in (
                    ('CUDA', ('scale_cuda=', 'bwdif_cuda=', 'bilateral_cuda=', 'tonemap_cuda=')),
                    ('VAAPI', ('scale_vaapi=', 'denoise_vaapi=', 'deinterlace_vaapi=', 'procamp_vaapi=', 'sharpness_vaapi=')),
                    ('QSV', ('scale_qsv=', 'vpp_qsv=')),
                    ('OpenCL', ('tonemap_opencl=', 'unsharp_opencl=')),
                    ('Vulkan', ('libplacebo=', 'bwdif_vulkan=', 'nlmeans_vulkan=')),
                ) if any(marker in filters for marker in markers)]
                resolved['filter_backends'] = filter_backends
                filter_label = ' / '.join(filter_backends) or 'GPU'
                tone_label = ''
                if info['hdr'] != 'SDR' and target_color == 'SDR':
                    resolved['tone_mapping_backend'] = next((name for name in ('cuda', 'opencl') if f'tonemap_{name}=' in filters), 'vulkan')
                    tone_label = ' · tone mapping ' + resolved['tone_mapping_backend'].upper()
                progress_index = args.index('-progress')
                args[progress_index:progress_index] = ['-stats_enc_post:v:0', 'pipe:1', '-stats_enc_post_fmt:v:0', 'video_pts={t}']
                encoder_label = backend.upper() + (' P6 · AQ espacial' if resolved.get('nvenc_preset') == 'p6' else ' P5' if resolved.get('nvenc_preset') == 'p5' else '')
                detail = (f'Límite VBR {resolved["maxrate"]/1e6:.2f} Mbps · ' if limit else '') + f'Decodificación {decoder} · filtros {filter_label}{tone_label} · codificación {encoder_label} · ' + ('muestra de vídeo' if settings.get('preview_group') else 'audio original')
            self.update(ident, resolved=json.dumps(resolved), info=json.dumps(info), detail=detail)
            # stderr goes to disk to avoid a pipe deadlock during long encodes.
            with open(self.data / f'{ident}.log', 'w+') as log:
                with self.lock:
                    if ident in self.cancelled or self.stop.is_set():
                        return
                    process = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=log, text=True)
                    self.active[ident]['process'] = process
                encode_start = time.monotonic()
                fields = {}
                metrics = {}
                video_pts = None
                duration = min(encode_info['duration'], encode_settings.get('sample_seconds', encode_info['duration']))
                for line in process.stdout:
                    key, _, value = line.strip().partition('=')
                    if key == 'video_pts':
                        try:
                            pts = float(value)
                            if math.isfinite(pts):
                                video_pts = max(0, pts, video_pts if video_pts is not None else 0)
                        except ValueError:
                            pass
                        continue
                    fields[key] = value
                    if key == 'progress':
                        metrics, progress = video_progress(fields, video_pts, time.monotonic() - encode_start, duration)
                        with self.lock:
                            self.active[ident]['performance'] = metrics
                        fields.clear()
                        if progress is not None:
                            self.update(ident, progress=progress)
                        if shutil.disk_usage(self.destination).free < 100 * 1024**2:
                            process.kill()
                            process.wait()
                            raise RuntimeError('Espacio libre crítico; conversión detenida sin publicar la salida')
                code = process.wait()
                elapsed = time.monotonic() - encode_start
                metrics = {**metrics, 'encode_seconds': round(elapsed, 2)}
                if metrics.get('frames') is not None and elapsed > 0:
                    metrics['average_fps'] = round(metrics['frames'] / elapsed, 2)
                if ident in self.cancelled or self.stop.is_set():
                    return
                if code:
                    log.seek(0, 2)
                    log.seek(max(0, log.tell() - 4000))
                    error = log.read()[-2000:]
                    if (has_samples and backend == 'qsv' and settings.get('backend', 'auto') == 'auto'
                            and 'Non-monotonic DTS' in error):
                        with self.lock:
                            route = (media.gpu_id(assigned), assigned['id'])
                            failed = self.route_failures.setdefault(ident, {})
                            failed[route] = 'Quick Sync: marcas DTS fuera de orden durante la prueba.'
                            if any((media.gpu_id(e), e['id']) not in failed for e in media.compatible_engines(settings, self.gpu, info)):
                                self.update(ident, state='queued', started=None, progress=0, gpu_id=None,
                                            gpu_name=None, backend=None, resolved='{}',
                                            detail='La muestra QSV tiene marcas DTS inválidas. Probando otra ruta de GPU…')
                                return
                    raise ValueError('FFmpeg: ' + error)
            if repack:
                self.update(ident, detail='Restaurando y verificando metadatos HDR originales…')
                hdr.rebuild(encode_source, encode_target, temporary, encode_info, hdr_metadata,
                            Path(metadata_work.name), run_aux, lambda: ident in self.cancelled or self.stop.is_set(),
                            source_times=source_times)
                resolved['hdr_metadata_verified'] = True
                self.update(ident, resolved=json.dumps(resolved))
            self.update(ident, detail='Verificando duración y pistas…')
            verify_info = {**encode_info, 'duration': duration}
            verified = media.verify_output(verify_info, temporary, settings['codec'], encode_settings)
            if reference_dir and encode_info['codec'] in ('h264', 'hevc') and verified['codec'] in ('h264', 'hevc'):
                before = hdr.preview_frame_times(encode_source, encode_info, run_aux)
                after_frames = hdr.preview_frame_times(temporary, verified, run_aux)
                if not before or not after_frames or not hdr.timeline_matches(before, after_frames, before[0], after_frames[0], .003):
                    raise ValueError('La muestra no conserva la secuencia temporal de la referencia original.')
                info['preview_original']['frame_count'] = len(before)
            if not copy_mode and (selected := resolved.get('perceptual', {}).get('selected')):
                if reference_dir:
                    actual = temporary.stat().st_size
                    reference_size = encode_source.stat().st_size
                    resolved['perceptual'].update(actual_output_bytes=actual, actual_source_bytes=reference_size,
                                                  savings_goal_met=actual < reference_size)
                for key in ('width', 'height', 'bit_depth'):
                    if verified.get(key) != selected[key]:
                        raise ValueError('La salida no coincide con la muestra perceptual validada: ' + key)
            after = None
            if limit:
                after = self.analyze_packets(ident, temporary, 'limit',
                    'Comprobando el objetivo de compresión…', hashes=not has_samples and repack,
                    stream_index=verified.get('video_index') if has_samples else None)
                actual_bitrate = media.video_bitrate_from_packets(after, verified)
                measured = quality.check_compression_limit(limit, actual_bitrate, temporary.stat().st_size,
                    after['sizes'].get(str(verified['video_index'])))
                resolved['compression_limit'] = measured
                self.update(ident, resolved=json.dumps(resolved))
            if not has_samples and measure and source_stats is None:
                source_stats = self.analyze_packets(ident, source, 'source_verification', 'Verificando tamaño de las pistas originales…')
            if source_stats is not None and not has_samples:
                after = after or self.analyze_packets(ident, temporary, 'output_verification', 'Verificando tamaño e integridad de las pistas de salida…', hashes=copy_mode or repack)
                if copy_mode:
                    if iso_avc_copy:
                        media.verify_avc_payload(source, temporary, run_aux)
                    media.verify_copy(info, verified, encode_settings, source_stats, after, avc_payload_verified=iso_avc_copy)
                elif repack:
                    for kind in ('audio', 'subtitle'):
                        for a, b in zip(tracks.selected(info, settings, kind), [s for s in verified['streams'] if s['codec_type'] == kind]):
                            a_index, b_index = str(a['index']), str(b['index'])
                            if source_stats['hashes'].get(a_index) != after['hashes'].get(b_index):
                                raise ValueError(f'La pista {kind} copiada ha cambiado durante la restauración HDR.')
                            a_times = source_stats['timestamps'].get(a_index, [])
                            b_times = after['timestamps'].get(b_index, [])
                            a_anchor = min(source_stats['timestamps'].get(str(info['video_index']), [0]))
                            b_anchor = min(after['timestamps'].get(str(verified['video_index']), [0]))
                            if not hdr.timeline_matches(a_times, b_times, a_anchor, b_anchor, .003):
                                raise ValueError(f'La pista {kind} ha cambiado de sincronización durante la restauración HDR.')
                savings = {}
                for kind in ('video', 'audio', 'subtitle'):
                    a = sum(source_stats['sizes'].get(str(s['index']), 0) for s in info['streams'] if s['codec_type'] == kind)
                    b = sum(after['sizes'].get(str(s['index']), 0) for s in verified['streams'] if s['codec_type'] == kind)
                    savings[kind] = {'input': a, 'output': b, 'reduction': a-b}
                info = {**info, 'stream_savings': savings, 'video_bitrates': {
                    'original': media.video_bitrate_from_packets(source_stats, info),
                    'result': media.video_bitrate_from_packets(after, verified), 'scope': 'full'}}
            if has_samples and measure:
                self.update(ident, detail='Midiendo bitrate de vídeo original y de la muestra…')
                cancelled = lambda: ident in self.cancelled or self.stop.is_set()
                try:
                    original_bitrate = media.measure_video_bitrate(
                        encode_source, encode_info,
                        sample_start=encode_settings.get('sample_start'),
                        sample_seconds=encode_settings.get('sample_seconds'),
                        cancelled=cancelled)
                    result_bitrate = media.video_bitrate_from_packets(after, verified) if after is not None else media.measure_video_bitrate(temporary, verified, cancelled=cancelled)
                    info = {**info, 'video_bitrates': {'original': original_bitrate, 'result': result_bitrate,
                                                     'scope': 'scene'}}
                except (OSError, ValueError, subprocess.TimeoutExpired):
                    # An optional measurement cannot invalidate a verified video.
                    pass
            if (settings.get('preview_group') and reference_dir and not resolved.get('perceptual')
                    and (settings.get('quality_mode') not in profiles.AUTOMATIC_QUALITY
                         or perceptual.enabled(settings) or resolved.get('preview_analysis_fallback'))):
                self.update(ident, detail='Midiendo calidad de la muestra fija con VMAF…')
                try:
                    measurement_settings = {**encode_settings}
                    if resolved.get('tone_mapping_backend'):
                        measurement_settings['preview_tone_backend'] = resolved['tone_mapping_backend']
                    resolved['quality_measurement'] = perceptual.measure_preview(
                        encode_source,temporary,encode_info,verified,measurement_settings,self.gpu,assigned,run_aux,
                        lambda: ident in self.cancelled or self.stop.is_set())
                except (OSError,ValueError,subprocess.TimeoutExpired) as exc:
                    resolved['quality_measurement'] = {'error':str(exc)[-250:]}
            if settings.get('preview_group'):
                self.update(ident, detail='Generando fotogramas de comparación…')
                directory = self.data / 'previews' / ident
                try:
                    info['preview_playback'] = media.preview_playback(temporary, directory, verified, settings.get('container'))
                except (OSError, ValueError, subprocess.TimeoutExpired):
                    info['preview_playback'] = False
                try:
                    offsets = media.preview_stills(temporary, directory, verified, assigned)
                    info['preview_offsets'] = offsets
                except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
                    info['preview_error'] = str(exc)[-500:]
                if reference_dir:
                    reference = info['preview_original']
                    try:
                        reference['preview_offsets'] = media.preview_stills(
                            encode_source, reference_dir, encode_info, assigned, offsets=info.get('preview_offsets'))
                    except (OSError, ValueError, subprocess.TimeoutExpired):
                        reference['preview_offsets'] = []
                    try:
                        reference['preview_playback'] = encode_info['hdr'] == 'SDR' and media.preview_playback(
                            encode_source, reference_dir, encode_info, 'mkv')
                    except (OSError, ValueError, subprocess.TimeoutExpired):
                        reference['preview_playback'] = False
            if verified.get('bit_depth', 8) != resolved['bit_depth']:
                raise ValueError('La profundidad de color de salida no coincide con el perfil validado')
            final_stat = source.stat()
            if disc:
                image = self.resolve_source(job['source'], disc=True)
                image_stat = image.stat()
                if hashlib.sha256(f'{image}:{image_stat.st_size}:{image_stat.st_mtime_ns}'.encode()).hexdigest() != fingerprint:
                    raise ValueError('La ISO cambió durante la conversión.')
            if (original.st_size, original.st_mtime_ns) != (final_stat.st_size, final_stat.st_mtime_ns):
                raise ValueError('El original cambió durante la conversión; se descarta la salida')
            # Compare the complete mux, including retained tracks, against the
            # input video or extracted ISO title. Comparison clips are diagnostic.
            if not sample:
                output_bytes = temporary.stat().st_size
                analysis = resolved.get('perceptual', {})
                perceptual_mode = (analysis.get('selected') or settings.get('_fixed_perceptual')
                                   or perceptual.enabled(settings))
                if not copy_mode and analysis.get('selected'):
                    analysis['actual_output_bytes'] = output_bytes
                excess = output_bytes - original.st_size
                reason = None
                if excess > 0:
                    increase = 100 * excess / original.st_size
                    change = f'{increase:.2f} %'.replace('.', ',') if increase >= .005 else f'{excess} bytes'
                    reason = f'la salida ocupa {change} más que el original.'
                elif excess == 0 and perceptual_mode:
                    reason = 'el modo perceptual no reduce el tamaño original.'
                elif not copy_mode:
                    rates = info.get('video_bitrates', {})
                    before_rate, after_rate = rates.get('original'), rates.get('result')
                    if before_rate and after_rate and after_rate > before_rate:
                        reason = 'el bitrate de vídeo supera al original.'
                if reason and not iso_encoding:
                    self.update(ident, state='skipped', finished=time.time(), info=json.dumps(info),
                                resolved=json.dumps(resolved), detail='Omitido: ' + reason)
                    return
                if iso_encoding:
                    resolved['iso_size_notice'] = reason
                    if analysis.get('selected'):
                        analysis['savings_goal_met'] = excess < 0
            if resolved.get('perceptual_audio_only'):
                detail = 'Vídeo original conservado · Audio filtrado'
            elif copy_mode:
                detail = 'Copia de vídeo y pistas verificada'
            elif limit:
                outcome = 'alcanzado' if measured['verified'] else 'no alcanzado'
                detail = f'Verificado · objetivo de compresión {outcome}'
            elif settings.get('preview_group'):
                detail = 'Muestra de vídeo verificada'
            elif tracks.removes_tracks(info, settings):
                detail = 'Verificado · pistas seleccionadas copiadas'
            else:
                detail = 'Verificado · audio y subtítulos conservados'
            if iso_encoding:
                detail = f'{"Recompresión" if settings["operation"] == "recompress" else "Conversión"} a {verified["codec"].upper()} verificada'
                if resolved.get('iso_analysis_fallback'):
                    detail += ' · Perfil de calidad aplicado sin medición completa'
                elif analysis.get('selected', {}).get('passed') is False:
                    detail += ' · Calidad por debajo del objetivo perceptual'
                if limit and not measured['verified']:
                    detail += ' · Objetivo de compresión no alcanzado'
                if reason:
                    detail += ' · ' + reason
            with self.lock:
                if ident in self.cancelled or self.stop.is_set():
                    return
                # Exclusive publication: a concurrently created output is never overwritten.
                output = self.publish_output(temporary, output, numbered_version)
                temporary.unlink()
                self.update(ident, state='completed', progress=100, output=str(output), finished=time.time(),
                            output_size=output.stat().st_size, resolved=json.dumps(resolved), info=json.dumps({**info, 'performance': metrics, 'output': {k: verified.get(k) for k in ('width', 'height', 'codec', 'bit_depth', 'hdr', 'fps', 'duration', 'streams', 'dv_profile', 'dv_compatibility_id', 'dv_el_present', 'hdr10plus')}}),
                            detail=detail)
            completed_full = not sample
        except Exception as exc:
            if ident not in self.cancelled and not self.stop.is_set():
                self.update(ident, state='failed', finished=time.time(), detail=str(exc)[-2200:])
        finally:
            if temporary and temporary.exists():
                temporary.unlink()
            if metadata_work is not None:
                metadata_work.cleanup()
            if iso_work is not None:
                iso_work.cleanup()
            with self.lock:
                process = self.active.get(ident, {}).get('process')
                if process and process.poll() is None:
                    process.kill()
                    process.wait()
                if completed_full:
                    self.enriching.add(ident)
                self.active.pop(ident, None)
                self.reservations.pop(ident, None)
                row = self.db.execute('SELECT state FROM jobs WHERE id=?', (ident,)).fetchone()
                if reference_dir and (not row or row['state'] != 'completed'):
                    shutil.rmtree(reference_dir, ignore_errors=True)
                if not row or row['state'] != 'queued':
                    self.route_failures.pop(ident, None)
                if self.stop.is_set() and ident not in self.cancelled and row and row['state']!='completed':
                    self.update(ident, state='interrupted', finished=time.time(), detail='Interrumpido al detener el servicio; puedes reintentar.')
                if ident in self.discarded_samples:
                    try:
                        self.discard_sample(ident)
                    except OSError:
                        pass
            # Enrichment runs after releasing the encoder's physical GPU slot.
            try:
                if completed_full and not self.stop.is_set():
                    from . import library
                    library.record(self, ident)
            except Exception:
                pass
            finally:
                with self.lock:
                    self.enriching.discard(ident)
                    self.worker_threads.discard(threading.current_thread())

    def dispatch_once(self):
        """Claim jobs atomically, one slot per physical card, never one per API."""
        with self.lock:
            if self.checking_gpu or self.calibrating:
                return
            if any(value.get('iso') and not value.get('engine') and not value.get('copy')
                   for value in self.active.values()):
                return
            busy = {media.gpu_id(value['engine']) for value in self.active.values() if value.get('engine')}
            slots = max(0, int(self.settings.get('max_parallel', 2)) - len(busy))
            copy_busy = any(value.get('copy') for value in self.active.values())
            rows = self.db.execute("SELECT * FROM jobs WHERE state='queued' ORDER BY created").fetchall()
            for row in rows:
                if self.stop.is_set():
                    break
                job = dict(row)
                ident = job['id']
                if ident in self.active:
                    continue
                settings = {**DEFAULTS, **json.loads(job['settings'])}
                if disc := settings.get('_iso'):
                    if any(value.get('iso') for value in self.active.values()):
                        continue
                    extracting = disc['action'] == 'extract'
                    if (extracting and copy_busy) or (not extracting and self.active):
                        continue
                    self.active[ident] = {'engine': None, 'iso': True, 'copy': extracting, 'process': None}
                    self.update(ident, state='running', started=time.time(), detail='Preparando extracción ISO…')
                    thread = threading.Thread(target=self.execute, args=(job,), daemon=True, name='iso-' + ident[:8])
                    self.worker_threads.add(thread)
                    thread.start()
                    break
                if profiles.operation(settings) == 'copy':
                    if not self.gpu['ready']:
                        self.update(ident, state='failed', finished=time.time(), detail=self.gpu['error'])
                        continue
                    if copy_busy:
                        continue
                    self.active[ident] = {'engine': None, 'copy': True, 'process': None}
                    self.update(ident, state='running', started=time.time(), gpu_id=None, gpu_name=None,
                                backend='copy', detail='Preparando copia directa…')
                    thread = threading.Thread(target=self.execute, args=(job, None), daemon=True, name='copy-' + ident[:8])
                    self.worker_threads.add(thread)
                    copy_busy = True
                    thread.start()
                    continue
                if not slots:
                    continue
                info = json.loads(job['info'])
                if profiles.operation(settings) == 'recompress' and not info:
                    try:
                        info = self.inspect(self.resolve_source(job['source']))
                        self.update(ident, info=json.dumps(info))
                        job['info'] = json.dumps(info)
                    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
                        self.update(ident, state='failed', finished=time.time(), detail=str(exc)[-2000:])
                        continue
                failures = self.route_failures.get(ident, {})
                engines = [engine for engine in media.compatible_engines(settings, self.gpu, info)
                           if (media.gpu_id(engine), engine['id']) not in failures]
                if not engines:
                    detail = ('Ninguna GPU supera la ruta completa de vídeo. ' + ' | '.join(failures.values())
                              if failures else media.incompatibility_reason(settings, self.gpu, json.loads(job['info'])))
                    self.update(ident, state='failed', finished=time.time(), detail=detail[:2400])
                    self.route_failures.pop(ident, None)
                    continue
                engine = next((engine for engine in engines if media.gpu_id(engine) not in busy), None)
                if engine is None:
                    continue
                self.active[ident] = {'engine': engine, 'process': None}
                self.update(ident, state='running', started=time.time(), gpu_id=media.gpu_id(engine),
                            gpu_name=engine.get('name', media.gpu_id(engine)), backend=engine['id'], detail='Preparando GPU…')
                thread = threading.Thread(target=self.execute, args=(job, engine), daemon=True, name='encode-' + ident[:8])
                self.worker_threads.add(thread)
                busy.add(media.gpu_id(engine))
                slots -= 1
                thread.start()

    def calibration_snapshot(self):
        with self.lock:
            return {**self.calibration_job, 'results':list(self.calibration_job['results']),
                    'devices':[{'gpu_id':media.gpu_id(card),'name':card.get('name'),'backend':card['id'],
                                'at':card.get('calibrated_at'),'anchors':card.get('quality_calibration', [])}
                               for card in self.gpu.get('backends', [])]}

    def calibration_sources(self):
        """Use inspected media and history before probing a bounded set of new files."""
        with self.lock:
            recent = self.db.execute("SELECT source,source_fingerprint,info FROM jobs ORDER BY created DESC LIMIT 300").fetchall()
            cached = list(self.probe_cache.items())
        sources = {}
        def add(relative, info, fingerprint=None, stat_key=None):
            try:
                path = self.resolve_source(relative)
                stat = path.stat()
                if path in sources or time.time()-stat.st_mtime < 30:
                    return
                if fingerprint and fingerprint != hashlib.sha256(f'{path}:{stat.st_size}:{stat.st_mtime_ns}'.encode()).hexdigest():
                    return
                if stat_key and stat_key != (str(path),stat.st_size,stat.st_mtime_ns):
                    return
                if calibration.supported_source(info):
                    sources[path] = info
            except (OSError,ValueError):
                return
        for row in recent:
            if row['source_fingerprint']:
                add(row['source'],json.loads(row['info'] or '{}'),row['source_fingerprint'])
        for key,info in cached:
            try:
                relative = str(Path(key[0]).relative_to(self.source))
            except ValueError:
                continue
            add(relative,info,stat_key=key)
        missing = {'sdr','hdr','dv'} - {calibration.source_kind(i) for i in sources.values()}
        if missing:
            # Fresh installations may not have an inventory or completed jobs.
            # Discover at most 180 paths, probe only 20 or for 20 seconds.
            paths = []
            deadline = time.monotonic()+20
            for path in self.source.rglob('*'):
                if self.calibration_cancelled.is_set() or time.monotonic() >= deadline:
                    break
                if path.suffix.lower() in media.EXTENSIONS and path.is_file() and path not in sources:
                    paths.append(path)
                    if len(paths) >= 180:
                        break
            def hint(path):
                name = path.name.upper()
                return 'dv' if 'DV' in name or 'DOLBY VISION' in name else 'hdr' if 'HDR' in name or 'HLG' in name else 'sdr'
            paths.sort(key=lambda p: hint(p) not in missing)
            for path in paths[:20]:
                if self.calibration_cancelled.is_set() or time.monotonic() >= deadline or not missing:
                    break
                try:
                    path = self.resolve_source(str(path.relative_to(self.source)))
                    info = self.inspect(path)
                    add(str(path.relative_to(self.source)),info)
                    if path in sources:
                        missing.discard(calibration.source_kind(info))
                except (OSError,ValueError,subprocess.TimeoutExpired):
                    continue
        return list(sources.items())

    def start_calibration(self, gpu_id='auto'):
        with self.lock:
            if self.active or self.checking_gpu or self.calibrating:
                raise ValueError('Espera a que las GPU estén libres para calibrarlas.')
            if not self.gpu['ready'] or not perceptual.available():
                raise ValueError('La calibración requiere una GPU y VMAF disponibles.')
            cards = [card for card in self.gpu['backends'] if gpu_id in ('auto', media.gpu_id(card))]
            if not cards:
                raise ValueError('La GPU seleccionada no está disponible.')
            self.calibrating = True
            self.calibration_cancelled.clear()
            self.calibration_job = {'state':'running','id':uuid.uuid4().hex,'completed':0,'total':0,
                                    'current':'Seleccionando muestras de vídeo…','results':[],
                                    'started':time.time()}
            worker = threading.Thread(target=self.run_calibration,args=(cards,),daemon=True,name='gpu-calibration')
            self.worker_threads.add(worker)
            worker.start()
            return self.calibration_snapshot()

    def cancel_calibration(self):
        with self.lock:
            self.calibration_cancelled.set()
            process = self.calibration_process
            if process and process.poll() is None:
                process.terminate()
            return self.calibration_snapshot()

    def run_calibration(self, cards):
        def cancelled():
            return self.calibration_cancelled.is_set() or self.stop.is_set()
        def run(args, timeout=30):
            remaining = case_deadline-time.monotonic()
            if cancelled():
                raise ValueError('Calibración cancelada.')
            if remaining <= 0:
                raise subprocess.TimeoutExpired(args, timeout)
            with self.lock:
                if cancelled():
                    raise ValueError('Calibración cancelada.')
                process = subprocess.Popen([str(a) for a in args],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
                self.calibration_process = process
            try:
                stdout,stderr = process.communicate(timeout=min(timeout,remaining))
            except subprocess.TimeoutExpired:
                process.kill()
                process.communicate()
                raise
            finally:
                with self.lock:
                    self.calibration_process = None
            if process.returncode:
                raise ValueError(stderr[-900:] or 'Falló la prueba de GPU.')
            return stdout

        try:
            sources = self.calibration_sources()
            cases = [(card,calibration.choose_cases(sources,card,DEFAULTS)) for card in cards]
            with self.lock:
                self.calibration_job['total'] = sum(len(items) for _,items in cases)
            if not self.calibration_job['total']:
                raise ValueError('No se encontraron fuentes compatibles para la calibración.')
            records = {}
            for card,items in cases:
                engine_deadline = time.monotonic()+calibration.ENGINE_SECONDS
                identity = calibration.identity(card,self.gpu)
                anchors = []
                for label,path,info,settings in items:
                    if cancelled():
                        return
                    with self.lock:
                        self.calibration_job['current'] = f"{card['name']} · {card['id'].upper()} · {label}"
                    case_deadline = min(time.monotonic()+calibration.CASE_SECONDS,engine_deadline)
                    row = {'device':card['name'],'backend':card['id'],'label':label,
                           'source':str(path.relative_to(self.source))}
                    try:
                        if time.monotonic() >= case_deadline:
                            raise ValueError('Se alcanzó el presupuesto de tiempo de este motor.')
                        result = calibration.calibrate_case(path,info,settings,self.gpu,card,run,cancelled)
                        row.update(result)
                        if result['values'] or result.get('estimated_values'):
                            anchors.append(result)
                    except (OSError,ValueError,subprocess.TimeoutExpired) as exc:
                        row['error'] = str(exc)[-240:]
                    with self.lock:
                        self.calibration_job['results'].append(row)
                        self.calibration_job['completed'] += 1
                if anchors:
                    # Keep valid coverage from earlier calibrations if a new
                    # source is unavailable. Replace nearby anchors with the
                    # most recent measurement for the same video class.
                    old = self.calibrations.get(identity,{}).get('anchors',[])
                    keys = ('codec','source_codec','signal','resolution')
                    keep = [a for a in old if not any(all(a.get(k)==b.get(k) for k in keys)
                              and a.get('density') and b.get('density') and .8 <= a['density']/b['density'] <= 1.25 for b in anchors)]
                    records[identity] = {'at':time.time(),'anchors':(anchors+keep)[:12]}
            if cancelled():
                return
            with self.lock:
                updated = {**self.calibrations, **records}
                self.db.execute('INSERT OR REPLACE INTO config VALUES (3,?)',(json.dumps(updated),))
                self.db.commit()
                self.calibrations = updated
                self.gpu = calibration.attach(self.gpu, updated)
                self.calibration_job.update(state='completed',current='Calibración guardada' if records else 'No se obtuvo una medición de calidad válida.')
        except Exception as exc:
            with self.lock:
                self.calibration_job.update(state='failed',current=str(exc)[-300:])
        finally:
            with self.lock:
                if cancelled():
                    self.calibration_job.update(state='cancelled',current='Calibración cancelada')
                self.calibration_job['finished'] = time.time()
                self.calibrating = False
                self.worker_threads.discard(threading.current_thread())

    def gpu_check_event(self, event):
        with self.lock:
            if 'total' in event:
                self.gpu_check['total'] = event['total']
            else:
                self.gpu_check['steps'][event['id']] = event

    def gpu_check_snapshot(self):
        with self.lock:
            check = self.gpu_check
            steps = [dict(step) for step in check['steps'].values()]
            return {**check, 'steps': steps,
                    'completed': sum(step['state'] != 'running' for step in steps)}

    def recheck_gpu(self):
        with self.lock:
            if self.active or self.checking_gpu or self.calibrating:
                raise ValueError('Espera a que las GPU queden libres antes de comprobarlas')
            self.checking_gpu = True
            self.gpu_check = {'id': uuid.uuid4().hex, 'state': 'running', 'started': time.time(),
                              'finished': None, 'total': None, 'steps': {}}
        try:
            gpu = media.detect_gpu(report=self.gpu_check_event)
            with self.lock:
                self.gpu = calibration.attach(gpu, self.calibrations)
                self.gpu_check.update(state='completed', ready=gpu['ready'],
                                      device_count=gpu.get('device_count', 0), error=gpu.get('error', ''))
            return gpu
        except Exception as exc:
            with self.lock:
                for step in self.gpu_check['steps'].values():
                    if step['state'] == 'running':
                        step.update(state='failed', reason=str(exc))
                self.gpu_check.update(state='failed', error=str(exc))
            raise
        finally:
            with self.lock:
                self.gpu_check['finished'] = time.time()
                self.checking_gpu = False

    def process_snapshot(self):
        with self.lock:
            return [{'job_id': ident, 'pid': value['process'].pid, 'gpu_id': media.gpu_id(value['engine']),
                     'backend': value['engine']['id']}
                    for ident, value in self.active.items() if value.get('process') and value.get('engine')]

    def performance_snapshot(self):
        with self.lock:
            return [{'job_id': ident, 'gpu_id': media.gpu_id(value['engine']),
                     **value.get('performance', {})}
                    for ident, value in self.active.items()
                    if value.get('engine') and value.get('process') and value['process'].poll() is None]

    def work(self):
        self.cleanup_samples(all_samples=True)
        try:
            self.recheck_gpu()
        except ValueError:
            # A request can already be checking GPUs while the worker starts.
            pass
        last_scan = None
        last_cleanup = time.monotonic()
        while not self.stop.is_set():
            if time.monotonic()-last_cleanup >= 60:
                self.cleanup_samples()
                last_cleanup = time.monotonic()
            if not self.settings['automatic']:
                last_scan = None
            elif (last_scan is None or time.monotonic() - last_scan >= 30) and not self.scan_lock.locked():
                with self.lock:
                    worker = threading.Thread(target=self.automatic_scan, daemon=True, name='automatic-scan')
                    self.worker_threads.add(worker)
                    worker.start()
                last_scan = time.monotonic()
            self.dispatch_once()
            self.stop.wait(.25)

    def start(self):
        self.thread = threading.Thread(target=self.work, daemon=True)
        self.thread.start()
        self.notification_thread = threading.Thread(target=telegram.work, args=(self,), daemon=True)
        self.notification_thread.start()

    def close(self):
        self.stop.set()
        with self.lock:
            processes = [value['process'] for value in self.active.values() if value.get('process')]
            if self.calibration_process:
                processes.append(self.calibration_process)
            workers = list(self.worker_threads)
        for process in processes:
            if process.poll() is None:
                process.terminate()
        deadline = time.monotonic() + 8
        for process in processes:
            try:
                process.wait(timeout=max(.1, deadline - time.monotonic()))
            except subprocess.TimeoutExpired:
                process.kill()
        self.thread.join(timeout=20)
        self.notification_thread.join(timeout=20)
        for thread in workers:
            thread.join(timeout=20)
        if not self.thread.is_alive() and not self.notification_thread.is_alive() and not any(thread.is_alive() for thread in workers):
            self.db.close()
