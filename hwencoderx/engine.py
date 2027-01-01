import functools
import hashlib
import json
import logging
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
from . import disc_catalog, hardware, iso, library, media, policy, providers, telegram, quality, tracks, profiles, hdr, perceptual, calibration, storage, output as output_policy

log = logging.getLogger('hwencoderx')

DEFAULTS = {'automatic': False, 'operation': 'convert', 'bitrate_reduction': 30,
            'target_mbps': 10, 'target_gb': 10, 'min_video_mbps': 0, 'min_saving_percent': 0, 'codec': 'hevc', 'backend': 'auto', 'quality': 23,
            'container': 'mkv', 'color': 'sdr', 'resolution': 'original', 'denoise': False, 'deinterlace': False,
            'metadata': False, 'denoise_strength': 'light', 'sharpen': 'off',
            'deinterlace_mode': 'auto', 'brightness': 0, 'contrast': 1,
            'saturation': 1, 'gamma': 1, 'tone_mapping': 'bt.2390', 'max_parallel': 0, 'gpu': 'auto', 'gpus': [],
            'quality_mode': 'balanced', 'perceptual': False, 'perceptual_trial': False, 'viewing_display': 'uhd_living',
            'screen_resolution': '2160', 'screen_inches': 65, 'viewing_distance': 3, 'limit_mode': 'none', 'bit_depth': 'auto', 'scale_mode': 'auto', 'skip_compliant': False,
            'input_extensions': policy.EXTENSIONS, 'input_codecs': policy.CODECS, 'input_ranges': policy.RANGES,
            **policy.INPUT_CONDITIONS,
            'metadata_mode': 'automatic', 'metadata_output': 'organize', 'audio_mode': 'all', 'audio_languages': [],
            'subtitle_mode': 'all', 'subtitle_languages': []}
# Applied once to a new database. Saved profiles keep their own choices.
NEW_INSTALL = {'skip_compliant': True}
AUTOMATIC_RESTARTS = 2
CARD_RECHECK_SECONDS = 180
DETECTION_SECONDS = 300
FAILED_ANALYSIS_SECONDS = 3600
LOG_SECONDS = 30 * 24 * 3600


class GpuRequired(ValueError):
    pass


class WaitForSpace(ValueError):
    pass


# Conversions to try again, newest first, unless the same original or ISO title has another
# one queued, running or completed later.
UNFINISHED_JOBS = """SELECT job.id,job.source,job.settings,job.restarts,
        COALESCE(job.source_fingerprint,job.fingerprint) AS original FROM jobs AS job
    WHERE job.state IN ({states}) AND COALESCE(job.kind,'full')='full' AND NOT EXISTS (
        SELECT 1 FROM jobs AS other
        WHERE COALESCE(other.source_fingerprint,other.fingerprint)=COALESCE(job.source_fingerprint,job.fingerprint)
        AND COALESCE(other.kind,'full')='full'
        AND json_extract(other.settings,'$._iso.playlist') IS json_extract(job.settings,'$._iso.playlist')
        AND json_extract(other.settings,'$._iso.action') IS json_extract(job.settings,'$._iso.action')
        AND (other.state IN ('queued','running')
             OR other.state='completed' AND COALESCE(other.finished,other.created)>=job.created))
    ORDER BY job.created DESC,job.id DESC"""


def unfinished_jobs(*states):
    return UNFINISHED_JOBS.format(states=','.join(f"'{state}'" for state in states))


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
        self.started = time.time()
        self.wake = threading.Event()
        self.queue_cache = {}
        self.space_waits = {}
        self.temporary_waits = {}
        self.blocked = None
        self.observed = {}
        self.unavailable = {}
        self.card_losses = {}
        self.card_waits = {}
        # Cards that waiting jobs need, or 'auto' when none works.
        self.missing_cards = set()
        self.redetecting = False
        self.last_detection = time.monotonic()
        self.thread = self.notification_thread = None
        self.providers = providers.load(self.data)
        self.worker_threads = set()
        self.reservations = {}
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
        created = not (self.data / 'queue.sqlite3').exists()
        self.db = sqlite3.connect(str(self.data / 'queue.sqlite3'), check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript('''PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS config (id INTEGER PRIMARY KEY, value TEXT);
            CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, fingerprint TEXT UNIQUE,
                source TEXT, state TEXT, created REAL, progress REAL DEFAULT 0,
                detail TEXT DEFAULT '', output TEXT, settings TEXT, info TEXT DEFAULT '{}',
                input_size INTEGER DEFAULT 0, output_size INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS analysis (path TEXT PRIMARY KEY, size INTEGER, mtime INTEGER,
                info TEXT, error TEXT, checked REAL);
        ''')
        columns = {row[1] for row in self.db.execute('PRAGMA table_info(jobs)')}
        for name, kind in (('gpu_id', 'TEXT'), ('gpu_name', 'TEXT'), ('backend', 'TEXT'), ('started', 'REAL'), ('finished', 'REAL'), ('kind', "TEXT DEFAULT 'full'"), ('resolved', "TEXT DEFAULT '{}'"), ('source_fingerprint', 'TEXT'), ('restarts', 'INTEGER DEFAULT 0')):
            if name not in columns:
                self.db.execute(f'ALTER TABLE jobs ADD COLUMN {name} {kind}')
        self.db.execute("CREATE INDEX IF NOT EXISTS jobs_state ON jobs(state)")
        self.db.execute("CREATE INDEX IF NOT EXISTS jobs_original ON jobs(COALESCE(source_fingerprint,fingerprint))")
        self.db.execute("CREATE INDEX IF NOT EXISTS jobs_completed_order ON jobs(COALESCE(finished, created) DESC, id DESC) WHERE state='completed'")
        row = self.db.execute('SELECT value FROM config WHERE id=1').fetchone()
        saved = json.loads(row[0]) if row else {}
        if 'operation' not in saved and 'HDR10' in saved.get('input_ranges', []) and 'HDR10+' not in saved['input_ranges']:
            saved['input_ranges'].append('HDR10+')
        record = self.db.execute('SELECT value FROM config WHERE id=4').fetchone()
        self.control = {'disabled_gpus': [], 'paused': False, 'new_install': created,
                        **(json.loads(record[0]) if record else {})}
        earlier = not record and not created
        upgraded = earlier and saved.get('max_parallel') == 2
        if upgraded:
            # Two jobs was the former default. A later choice of two is kept.
            saved['max_parallel'] = 0
        self.settings = self.persistent_settings({**DEFAULTS, **saved})
        if upgraded or saved.get('perceptual_trial') or saved.get('metadata_output') == 'export' or 'input_resolution' in saved:
            self.db.execute('INSERT OR REPLACE INTO config VALUES (1,?)', (json.dumps(self.settings),))
        # Stored analyses are only valid for the code that produced them.
        revision = hashlib.sha256(Path(media.__file__).read_bytes()).hexdigest()
        if self.control.get('analysis') != revision:
            self.db.execute('DELETE FROM analysis')
        self.save_control(analysis=revision)
        record = self.db.execute('SELECT value FROM config WHERE id=3').fetchone()
        self.calibrations = json.loads(record[0]) if record else {}
        row = self.db.execute('SELECT value FROM config WHERE id=2').fetchone()
        routing = json.loads(row[0]) if row else {'rules': [], 'fallback': 'default'}
        if earlier:
            # The general choice of card used to apply to every rule.
            routing = {**routing, 'rules': [{**rule, 'settings': policy.select_gpus(rule['settings'], self.settings['gpus'])}
                                            for rule in routing['rules']]}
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
        library.initialize(self)
        telegram.initialize(self)
        self.recover_jobs()

    def save_control(self, **values):
        """Queue and card choices, kept apart from the conversion profile."""
        with self.lock:
            self.control = {**self.control, **values}
            self.db.execute('INSERT OR REPLACE INTO config VALUES (4,?)', (json.dumps(self.control),))
            self.db.commit()
        self.wake.set()

    def recover_jobs(self):
        """Settle the jobs an earlier stop left running and resume them in automatic mode."""
        for row in self.db.execute("SELECT id,output,output_size FROM jobs WHERE state='running' AND output IS NOT NULL").fetchall():
            # The name is recorded before publishing, so a stop in between is not a lost result.
            path = Path(row['output'])
            try:
                size = path.stat().st_size if path.is_file() and not path.is_symlink() else None
                if size == 0:
                    path.unlink()
            except OSError:
                continue
            if size and size == row['output_size']:
                self.db.execute("UPDATE jobs SET state='completed',progress=100,finished=? WHERE id=?", (time.time(), row['id']))
        stopped = {row['id'] for row in self.db.execute("SELECT id FROM jobs WHERE state='running'")}
        self.db.execute("""UPDATE jobs SET state='interrupted',output=NULL,output_size=0,
            detail='Interrumpido al reiniciar; puedes reintentar.' WHERE state='running'""")
        if self.settings['automatic']:
            missing = self.folders_reason()
            for row in self.db.execute(unfinished_jobs('failed', 'interrupted')).fetchall():
                ident = row['id']
                if ident not in stopped or row['restarts'] >= AUTOMATIC_RESTARTS or not missing and not self.unchanged(row):
                    continue
                self.db.execute("""UPDATE jobs SET state='queued',restarts=restarts+1,progress=0,resolved='{}',started=NULL,
                    finished=NULL,gpu_id=NULL,gpu_name=NULL,backend=NULL,
                    detail='Reanudado automáticamente tras una interrupción.' WHERE id=?""", (ident,))
                telegram.register(self, [ident])
        self.db.commit()

    def update(self, ident, **values):
        with self.lock:
            keys = ','.join(f'{key}=?' for key in values)
            try:
                self.db.execute(f'UPDATE jobs SET {keys} WHERE id=?', [*values.values(), ident])
                if values.get('state') == 'queued':
                    row = self.db.execute('SELECT kind FROM jobs WHERE id=?', (ident,)).fetchone()
                    if row and row['kind'] == 'full':
                        telegram.register(self, [ident])
                self.db.commit()
            except sqlite3.Error:
                self.db.rollback()
                raise
            if values.keys() - {'progress', 'detail'}:
                self.queue_cache.pop(ident, None)
        if 'state' in values:
            self.wake.set()

    def settle(self, ident, **values):
        """Record how an attempt ended, unless the user cancelled the job or the service is stopping."""
        with self.lock:
            if ident not in self.cancelled and not self.stop.is_set():
                self.update(ident, **values)

    def requeue(self, ident, detail, **values):
        self.settle(ident, state='queued', started=None, finished=None, progress=0, gpu_id=None, gpu_name=None, backend=None,
                    resolved='{}', output=None, output_size=0, detail=detail, **values)

    def forget_waits(self, ident):
        """Drop what the queue remembers of the earlier attempts of a job."""
        for pending in (self.route_failures, self.space_waits, self.temporary_waits, self.card_losses, self.card_waits):
            pending.pop(ident, None)

    def output_free(self):
        """Free bytes in the output folder, or None when it does not answer."""
        try:
            return storage.disk_usage(self.destination).free
        except OSError:
            return None

    def folders_reason(self):
        """Why no job can work now. An unmounted share is a missing or an empty input folder."""
        try:
            with os.scandir(self.source) as entries:
                available = next(entries, None) is not None
        except OSError:
            available = False
        if not available:
            return 'La carpeta de entrada está vacía o no está disponible.'
        return 'La carpeta de salida no está disponible.' if self.output_free() is None else ''

    def configure(self, values):
        with self.lock:
            current = self.settings
            if 'gpu' in values or 'gpus' in values:
                current = {**current, 'gpu': 'auto', 'gpus': []}
            self.settings = self.persistent_settings({**current, **values})
            self.card_waits.clear()
            self.db.execute('INSERT OR REPLACE INTO config VALUES (1,?)', (json.dumps(self.settings),))
            self.db.commit()
        self.wake.set()
        return self.settings

    @staticmethod
    def persistent_settings(settings, *, rule=False):
        result = perceptual.persistent_profile(settings, rule=rule)
        result.pop('input_resolution', None)
        if result.get('operation') in ('recompress', 'copy'):
            result['resolution'] = 'original'
        if 'metadata_mode' in result:
            result['metadata_output'] = metadata_output_mode(result['metadata_mode'])
        if not rule or 'gpus' in result:
            result = policy.select_gpus(result, policy.gpu_selection(result))
        elif 'gpu' in result:
            # Rules could not choose a card, so this value never had any effect.
            result['gpu'] = 'auto'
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
            self.card_waits.clear()
        self.wake.set()
        return values

    def active_profiles(self):
        with self.lock:
            enabled = [rule['settings'] for rule in self.routing['rules'] if rule['enabled']]
            return enabled + ([self.settings] if self.routing['fallback'] == 'default' else [])

    def require_gpu(self, *candidates):
        """Keeping the video needs no card; every other operation does."""
        candidates = candidates or self.active_profiles()
        if not self.gpu['ready'] and not any(profiles.operation(profile) == 'copy' for profile in candidates):
            raise GpuRequired(self.gpu['error'])

    def iso_profiles(self):
        return [profile for profile in self.active_profiles() if '.iso' in profile.get('input_extensions', [])]

    def iso_codec_enabled(self, codec):
        return any(policy.accepts_codec(profile, codec) for profile in self.iso_profiles())

    def iso_exclusion(self, codec):
        """Why no ISO profile can convert a title with this codec."""
        choices = [profile for profile in self.iso_profiles() if policy.accepts_codec(profile, codec)]
        if not choices:
            return 'Omitido: códec desactivado para ISO'
        reasons = [self.recompression_exclusion(self.hardware_profile(profile), codec) for profile in choices]
        return reasons[0] if all(reasons) else None

    def hardware_profile(self, profile):
        """A rule uses the general engine, and the general cards unless it has its own."""
        cards = profile.get('gpus', policy.gpu_selection(self.settings))
        return policy.select_gpus({**profile, 'backend': self.settings['backend']}, cards)

    def recompression_exclusion(self, profile, codec):
        """A running check may still validate the codec, so until it ends the job can be queued."""
        gpu = {**self.gpu, 'ready': self.gpu['ready'] and not self.checking_gpu}
        if media.cannot_recompress(profile, gpu, codec):
            return 'Omitido: Recomprimir vídeo no está disponible para este códec con la GPU seleccionada. Usa Convertir vídeo.'
        return None

    def exclusion(self, path, profile, info=None):
        reason = policy.exclusion(path, profile, info)
        return reason or (self.recompression_exclusion(profile, info.get('codec')) if info else None)

    def route_profile(self, path, info=None, measure_missing=True, *, disc=None):
        with self.lock:
            defaults = dict(self.settings)
            routing = self.routing
        if disc:
            defaults['_iso'] = disc
        enabled = [rule for rule in routing['rules'] if rule['enabled']]
        if not enabled and routing['fallback'] == 'default':
            return defaults, info or {}
        unsupported = None
        for rule in enabled:
            candidate = {**defaults, **policy.INPUT_CONDITIONS, **rule['settings']}
            # Hardware and service preferences apply to all conversion profiles.
            for key in ('automatic', 'max_parallel', 'backend', 'metadata', 'metadata_mode', 'metadata_output'):
                candidate[key] = defaults[key]
            candidate = policy.select_gpus(candidate, rule['settings'].get('gpus', policy.gpu_selection(defaults)))
            if policy.input_exclusion(path, candidate):
                continue
            info = self.inspect_for_profile(path, candidate, info, measure_missing=measure_missing)
            if policy.input_exclusion(path, candidate, info):
                continue
            candidate.update(_rule_id=rule['id'], _rule_name=rule['name'])
            if not self.recompression_exclusion(candidate, info.get('codec')):
                return candidate, info
            # The rule cannot use this codec, as if it were cleared. Without another rule, it explains the omission.
            unsupported = unsupported or candidate
        if unsupported and (routing['fallback'] == 'skip' or policy.input_exclusion(path, defaults, info)):
            return unsupported, info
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

    def unchanged(self, row):
        """Whether the original of a job is still the file that was added."""
        try:
            path = self.resolve_source(row['source'], disc='_iso' in json.loads(row['settings']))
            stat = path.stat()
        except (OSError, ValueError):
            return False
        return hashlib.sha256(f'{path}:{stat.st_size}:{stat.st_mtime_ns}'.encode()).hexdigest() == row['original']

    def inspect_iso(self, relative):
        if Path(relative).is_absolute() or '..' in Path(relative).parts:
            raise ValueError('Selecciona una ISO de la carpeta de entrada.')
        path = self.resolve_source(relative, disc=True)
        stat = path.stat()
        if not self.settled(path, stat):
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
        reasons = {title['codec']: self.iso_exclusion(title['codec']) for title in titles}
        return {'path': relative, 'fingerprint': fingerprint,
                'titles': [{**title, 'convertible': not reasons[title['codec']], 'reason': reasons[title['codec']]} for title in titles]}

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
                reasons = {number: self.iso_exclusion(titles[number]['codec']) for number in playlists}
                eligible = [number for number in playlists if not reasons[number]]
                unsupported = next((reason for reason in reasons.values() if reason and reason != 'Omitido: códec desactivado para ISO'), None)
                if unsupported and (not suggested or not eligible):
                    raise ValueError(unsupported)
                if not suggested and len(eligible) != len(playlists):
                    raise ValueError('Algún título seleccionado usa un códec desactivado para ISO.')
                if not eligible:
                    raise ValueError('Omitido: ningún título principal coincide con los códecs de los perfiles ISO')
                playlists = eligible
            if action == 'convert':
                self.require_gpu(*self.iso_profiles())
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
        self.wake.set()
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

    def settled(self, path, stat):
        """Whether a file has stopped changing. A date in the future needs two equal observations."""
        age = time.time() - stat.st_mtime
        if age >= 0:
            return age >= 30
        key = os.path.realpath(path)
        state = (stat.st_size, stat.st_mtime_ns)
        with self.lock:
            previous = self.observed.get(key)
            if previous is None or previous[0] != state:
                self.observed[key] = (state, time.monotonic())
                return False
            return time.monotonic() - previous[1] >= 10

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
                            'stable': self.settled(safe, stat), 'source_fingerprint': fingerprint,
                            'job': record.get('active') or record.get('latest'), 'result': record.get('result'),
                            'completed_count': record.get('completed_count', 0)}
                    yield {'processed': processed, 'total': total, 'file': item}
                    continue
                stable = self.settled(safe, stat)
                profile, info, reason = {}, {}, None
                if stable:
                    try:
                        profile, info = self.route_profile(safe, measure_missing=not include_bitrate)
                        reason = self.exclusion(path, profile)
                        if not reason and (info or policy.needs_probe(profile)):
                            info = self.inspect_for_profile(safe, profile, info, measure_missing=not include_bitrate)
                            reason = self.exclusion(path, profile, info)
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

    def stored_analysis(self, path, st):
        with self.lock:
            row = self.db.execute('SELECT info,error,checked FROM analysis WHERE path=? AND size=? AND mtime=?',
                                  (str(path), st.st_size, st.st_mtime_ns)).fetchone()
        if row and row['error'] is not None:
            if time.time() - row['checked'] < FAILED_ANALYSIS_SECONDS:
                raise ValueError(row['error'])
            return None
        return json.loads(row['info']) if row else None

    def store_analysis(self, path, st, info=None, error=None):
        # A file that could not be read because its share went away is not a bad file.
        if self.source not in path.parents or error and self.folders_reason():
            return
        with self.lock:
            self.db.execute('INSERT OR REPLACE INTO analysis VALUES (?,?,?,?,?,?)',
                            (str(path), st.st_size, st.st_mtime_ns, json.dumps(info) if info else None, error, time.time()))
            self.db.commit()

    def forget_failed_analysis(self, path):
        """An explicit request for one file always reads it again."""
        with self.lock:
            self.db.execute('DELETE FROM analysis WHERE path=? AND error IS NOT NULL', (str(path),))
            self.db.commit()

    def prune_analysis(self, paths):
        """Forget files that have left the input folder."""
        present = {os.path.realpath(path) for path in paths}
        if not present:
            # An unmounted share looks like an empty folder.
            return
        with self.lock:
            gone = [(row['path'],) for row in self.db.execute('SELECT path FROM analysis') if row['path'] not in present]
            if gone:
                self.db.executemany('DELETE FROM analysis WHERE path=?', gone)
                self.db.commit()
            self.observed = {key: value for key, value in self.observed.items() if key in present}

    def inspect(self, path, measure_bitrate=False):
        st = path.stat()
        info = self.stored_analysis(path, st)
        if info is None:
            try:
                info = media.probe(path)
            except subprocess.TimeoutExpired:
                error = 'El análisis de vídeo ha superado el tiempo de espera'
                self.store_analysis(path, st, error=error)
                raise ValueError(error) from None
            except (ValueError, KeyError, TypeError, ZeroDivisionError) as exc:
                self.store_analysis(path, st, error=str(exc))
                raise ValueError(str(exc)) from exc
            self.store_analysis(path, st, info)
        if measure_bitrate and not info.get('source_video_bitrate'):
            if not self.settled(path, st):
                raise ValueError('Archivo reciente: espera a que termine de escribirse')
            bitrate = media.measure_video_bitrate(path, info, cancelled=self.stop.is_set)
            current = path.stat()
            if (current.st_size, current.st_mtime_ns) != (st.st_size, st.st_mtime_ns):
                raise ValueError('El archivo cambió durante la medición del bitrate')
            if not bitrate:
                raise ValueError('No se pudo determinar el bitrate de vídeo')
            info = {**info, 'source_video_bitrate': bitrate}
            self.store_analysis(path, st, info)
        return info

    def inspect_for_profile(self, path, profile, info=None, measure_missing=True):
        info = info or self.inspect(path)
        # Only read the full file when a relevant bitrate condition lacks metadata.
        if (measure_missing and profile.get('input_bitrate_mode', 'any') != 'any' and not quality.video_bitrate(info)
                and not policy.input_exclusion(path, {**profile, 'input_bitrate_mode': 'any'}, info)):
            info = self.inspect(path, measure_bitrate=True)
        return info

    def enqueue(self, relative, sample=False, version=False, profile=None, retry_existing=False, force_repeat=False,
                optimize=False, auto_resolution=False, *, discovery=False, automatic=False, language=None):
        self.require_gpu(*([profile] if profile else []))
        path = self.resolve_source(relative)
        stat = path.stat()
        if not self.settled(path, stat):
            raise ValueError('Archivo reciente: espera al menos 30 segundos desde la última escritura')
        fingerprint = hashlib.sha256(f'{path}:{stat.st_size}:{stat.st_mtime_ns}'.encode()).hexdigest()
        source_fingerprint = fingerprint
        if discovery and self.latest_full_job(source_fingerprint):
            return None
        if not discovery:
            self.forget_failed_analysis(path)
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
        reason = self.exclusion(path, profile)
        if not reason and (discovery or inspected or policy.needs_probe(profile)):
            inspected = self.inspect_for_profile(path, profile, inspected)
            reason = self.exclusion(path, profile, inspected)
        if reason:
            raise ValueError(reason)
        self.require_gpu(profile)
        if discovery:
            # Check selected tracks before acquiring a slot or attempting a full encode.
            tracks.validate_audio(inspected, profile)
            output_policy.color(inspected, profile)
        if inspected and not sample:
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
        self.wake.set()
        return ident

    def preview_source(self, relative):
        path = self.resolve_source(relative)
        self.forget_failed_analysis(path)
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
            raise GpuRequired(self.gpu['error'])
        path = self.resolve_source(relative)
        stat = path.stat()
        if not self.settled(path, stat):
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
        self.wake.set()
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
                profile = policy.select_gpus({**profile, 'backend': row['backend']}, [row['gpu_id']])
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
            self.require_gpu()
            if not self.source.is_dir():
                raise ValueError('La carpeta de entrada no está disponible')
            added, skipped, errors, gpu_error = 0, 0, [], None
            paths = self.input_paths()
            for path in paths:
                if self.stop.is_set() or (automatic and not self.settings['automatic']):
                    break
                try:
                    stat = path.stat()
                    if not self.settled(path, stat):
                        if stat.st_mtime > time.time():
                            errors.append(f'{path.name} · La fecha del archivo es futura. Se añadirá cuando deje de cambiar.')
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
                except GpuRequired as exc:
                    gpu_error = str(exc)
                except (OSError, ValueError, KeyError, TypeError, ZeroDivisionError) as exc:
                    if str(exc).startswith('Omitido:'):
                        skipped += 1
                    else:
                        errors.append(f'{path.name} · {exc}')
            if gpu_error:
                errors.insert(0, gpu_error)
            self.prune_analysis(paths)
            self.scan_status = {'running': False, 'finished': time.time(), 'added': added,
                                'skipped': skipped, 'errors': len(errors), 'issues': errors[:10]}
            return {'added': added, 'errors': errors, 'skipped': skipped}
        except Exception as exc:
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
        except Exception:
            log.exception('Automatic scan failed')
        finally:
            with self.lock:
                self.worker_threads.discard(threading.current_thread())

    def cancel(self, ident):
        with self.lock:
            row = self.db.execute('SELECT state FROM jobs WHERE id=?', (ident,)).fetchone()
            if not row or row[0] not in ('queued', 'running'):
                raise ValueError('Este trabajo ya no se puede cancelar')
            self.cancelled.add(ident)
            self.forget_waits(ident)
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
            path = self.resolve_source(row['source'])
            current, info = self.route_profile(path) if profile is None else (profile, {})
            retry_settings = {**current, **{k: saved[k] for k in ('sample_seconds', '_version', '_manual_repeat',
                                                                   '_catalog_language') if k in saved}}
            if retry_settings.get('_manual_repeat'):
                retry_settings['skip_compliant'] = False
            if retry_settings.get('sample_seconds') and profiles.operation(retry_settings) == 'copy':
                raise ValueError('La regla actual conserva el vídeo. Selecciona el archivo completo.')
            # A job that the current rules would omit keeps its state, so it can be retried later.
            if profile is None and info and (reason := self.exclusion(path, retry_settings, info)):
                raise ValueError(reason)
            # What an earlier attempt read may be the reason it failed.
            info_update = {'info': json.dumps(info)}
        with self.lock:
            current_state = self.db.execute('SELECT state FROM jobs WHERE id=?', (ident,)).fetchone()
            if not current_state or current_state[0] not in ('failed', 'cancelled', 'interrupted') or ident in self.active:
                raise ValueError('El trabajo no se puede reintentar')
            self.cancelled.discard(ident)
            self.forget_waits(ident)
            self.requeue(ident, '', settings=json.dumps(retry_settings), restarts=0, **info_update)

    def cancel_queued(self):
        with self.lock, self.db:
            ids = [row['id'] for row in self.db.execute("SELECT id FROM jobs WHERE state='queued'")]
            # A job looking for another card is queued while its thread is still ending.
            self.cancelled.update(ident for ident in ids if ident in self.active)
            for ident in ids:
                self.forget_waits(ident)
            self.db.execute("UPDATE jobs SET state='cancelled',detail='Cancelado por el usuario' WHERE state='queued'")
            telegram.discard_cancelled(self)
        self.wake.set()
        return len(ids)

    def retry_failed(self):
        """Queue again every failed or interrupted conversion whose original has not changed."""
        return self.queue_again('failed', 'interrupted')

    def restore_cancelled(self):
        """Queue again every cancelled conversion whose original has not changed."""
        return self.queue_again('cancelled')

    def queue_again(self, *states):
        with self.lock:
            rows = self.db.execute(unfinished_jobs(*states)).fetchall()
        retried, queued = 0, set()
        for row in rows:
            disc = json.loads(row['settings']).get('_iso', {})
            title = (row['original'], disc.get('playlist'), disc.get('action'))
            if title in queued or not self.unchanged(row):
                continue
            try:
                self.forget_failed_analysis((self.source / row['source']).resolve())
                self.retry(row['id'])
            except (OSError, ValueError):
                continue
            queued.add(title)
            retried += 1
        return retried

    def pause(self, paused):
        self.save_control(paused=paused)

    def enable_gpu(self, card, enabled):
        with self.lock:
            disabled = [ident for ident in self.control['disabled_gpus'] if ident != card]
            if not enabled:
                if card not in self.physical_cards():
                    raise ValueError('La GPU seleccionada no está disponible.')
                disabled.append(card)
            self.save_control(disabled_gpus=disabled)
            return disabled

    def queue_snapshot(self):
        with self.lock:
            paused = self.control['paused']
            reason = ''
            if self.blocked:
                ident, text = self.blocked
                row = self.db.execute('SELECT state,kind FROM jobs WHERE id=?', (ident,)).fetchone()
                reason = text if row and row['state'] == 'queued' and (not paused or row['kind'] == 'sample') else ''
            return {'paused': paused, 'waiting': reason}

    def name_taken(self, ident, output, fingerprint):
        """Whether another original already uses this name. An unknown file is left alone."""
        with self.lock:
            if any(value.get('output') == output for key, value in self.active.items() if key != ident):
                return True
            if not output.exists():
                self.active[ident]['output'] = output
                return False
            owner = self.db.execute("SELECT COALESCE(source_fingerprint,fingerprint) AS original FROM jobs "
                                    "WHERE output=? AND state='completed'", (str(output),)).fetchone()
        if owner and owner['original'] != fingerprint:
            return True
        raise ValueError('La salida ya existe. No se sobrescribirá.')

    def publish_output(self, temporary, base, version=False, claim=lambda path: None):
        if not version:
            try:
                claim(base)
                storage.place(temporary, base)
                return base
            except FileExistsError:
                # The name was used during the encode. Keep both files.
                pass
        with self.lock:
            pattern = re.compile(re.escape(base.stem) + r'_(\d+)' + re.escape(base.suffix) + r'$')
            names = [entry.name for entry in base.parent.iterdir()]
            names.extend(Path(row['output']).name for row in self.db.execute(
                'SELECT output FROM jobs WHERE output IS NOT NULL AND instr(output, ?) = 1', (str(base.parent) + os.sep,)))
            number = max((int(match.group(1)) for name in names if (match := pattern.fullmatch(name))), default=1) + 1
            while True:
                output = base.with_name(f'{base.stem}_{number}{base.suffix}')
                try:
                    claim(output)
                    storage.place(temporary, output)
                    return output
                except FileExistsError:
                    number += 1

    @staticmethod
    def flush_folder(folder):
        try:
            storage.flush(folder)
        except OSError as exc:
            log.warning('The names of %s could not be written to the disk: %s', folder, exc)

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
        if json.loads(job['info']).get('hdr10plus'):
            # An earlier attempt found it after the part that the analysis reads.
            info = {**info, 'hdr10plus': True}
        current = source.stat()
        fingerprint = hashlib.sha256(f'{source}:{current.st_size}:{current.st_mtime_ns}'.encode()).hexdigest()
        if job['source_fingerprint'] != fingerprint:
            raise ValueError('La ISO cambió durante la extracción.')
        self.update(ident, input_size=target.stat().st_size, info=json.dumps(info))
        return info

    @staticmethod
    def output_space(settings, info, size, repack=False):
        """Free space a job needs in the output folder, including an extracted ISO title."""
        disc = settings.get('_iso')
        if disc and disc['action'] == 'extract':
            return size + storage.MARGIN
        seconds = settings.get('sample_seconds')
        fraction = 1
        if seconds:
            fraction = min(1, seconds / max(1, info['duration'])) if info.get('duration') else 0
        required = max(size * fraction * (3.5 if repack else 2 if seconds else 1.2), storage.MARGIN)
        return required + size if disc else required

    def free_space(self, ident=None):
        """Disk usage of the output and the bytes running jobs have not claimed yet."""
        usage = storage.disk_usage(self.destination)
        free = usage.free
        for other, value in self.active.items():
            if other != ident and other in self.reservations:
                free -= max(0, self.reservations[other] - storage.job_bytes(value.get('folders', ()), other))
        return usage, free

    @staticmethod
    def space_reason(required, free):
        return (f'No hay espacio suficiente en la carpeta de salida: se necesitan {telegram.size(required)} '
                f'y quedan {telegram.size(max(0, free))} libres.')

    def reserve_space(self, ident, required):
        with self.lock:
            usage, free = self.free_space(ident)
            if required > usage.total:
                raise ValueError(f'El trabajo necesita {telegram.size(required)} libres y la carpeta de salida tiene '
                                 f'{telegram.size(usage.total)} en total ({telegram.size(usage.free)} libres).')
            written = storage.job_bytes(self.active[ident].get('folders', ()), ident)
            if free < required - written:
                self.space_waits[ident] = required
                raise WaitForSpace(self.space_reason(required - written, free))
            self.reservations[ident] = required

    def wait_for_space(self, ident):
        """Queue a job again until the disk can hold more than it had already written."""
        with self.lock:
            written = storage.job_bytes(self.active[ident].get('folders', ()), ident)
            self.space_waits[ident] = max(self.reservations.get(ident, 0), self.space_waits.get(ident, 0),
                                          int(written * 1.25) + storage.MARGIN)
            self.requeue(ident, 'En espera de espacio libre en la carpeta de salida.')

    def wait_for_temporary_space(self, ident, required):
        """Queue a job again when the analysis folder can hold it once other files are gone."""
        if not required:
            return False
        with self.lock:
            # Files the analysis had already written are not part of the figure, so it grows with each attempt.
            required = max(required, self.temporary_waits.get(ident, 0) * 1.5)
            if required > shutil.disk_usage(tempfile.gettempdir()).total:
                return False
            self.temporary_waits[ident] = required
            self.requeue(ident, 'En espera de espacio libre para el análisis perceptual.')
        return True

    def wait_for_card(self, ident, settings, info):
        """Take one free card for an extracted title while the other cards keep working."""
        with self.lock:
            self.active[ident]['wants'] = (settings, info)
        detail = None
        while True:
            with self.lock:
                if ident in self.cancelled or self.stop.is_set():
                    return None
                self.serve_iso()
                if engine := self.active[ident]['engine']:
                    self.active[ident].pop('wants')
                    return engine
                gpu, engines = self.routes(ident, settings, info)
                failure, reason = (None, self.card_reason(engines)) if engines else self.no_route(ident, settings, info, gpu)
                if failure:
                    raise ValueError(failure)
                if engines and reason or not engines and media.absent_encoders(settings, self.gpu, info.get('codec')):
                    # Its cards may be away for long. Leave the ISO slot to the titles that can use another one.
                    self.active[ident].pop('wants')
                    self.card_waits[ident] = (settings, info)
                    self.requeue(ident, reason)
                    return None
                if detail != (reason or 'Título extraído. En espera de una GPU libre.'):
                    detail = reason or 'Título extraído. En espera de una GPU libre.'
                    self.update(ident, detail=detail)
            self.stop.wait(.25)

    def card_lost(self, ident, engine, info):
        """Test the card after a failure, so a GPU that stopped answering does not fail the file."""
        card = media.gpu_id(engine)
        if ident in self.cancelled or self.stop.is_set() or self.card_losses.get(ident, 0) >= 2 or self.card_works(card):
            return False
        with self.lock:
            if ident in self.cancelled or self.stop.is_set():
                return False
            self.card_losses[ident] = self.card_losses.get(ident, 0) + 1
            if card not in self.unavailable:
                log.warning('GPU %s stopped answering; its jobs wait', card)
                self.unavailable[card] = {'retry': time.monotonic() + CARD_RECHECK_SECONDS, 'checking': False}
                telegram.notify(self, f'La GPU {engine.get("name", card)} no responde. '
                                      'Sus trabajos quedan en espera y se comprobará cada pocos minutos.')
            self.requeue(ident, 'La GPU no responde. El trabajo continuará cuando haya una GPU compatible.',
                         info=json.dumps(info))
        return True

    def card_works(self, card):
        """Encode a generated pattern with the engines that passed the last check."""
        for engine in [e for e in self.gpu['backends'] if media.gpu_id(e) == card]:
            try:
                media.probe_engine(engine, engine['codecs'][0])
                return True
            except (OSError, ValueError, subprocess.TimeoutExpired):
                continue
        return False

    def recheck_cards(self):
        now = time.monotonic()
        with self.lock:
            due = [card for card, value in self.unavailable.items() if not value['checking'] and now >= value['retry']]
            for card in due:
                thread = threading.Thread(target=self.recheck_card, args=(card,), daemon=True, name='gpu-recheck')
                thread.start()
                self.worker_threads.add(thread)
                self.unavailable[card]['checking'] = True

    def recheck_card(self, card):
        works = False
        try:
            works = self.card_works(card)
        finally:
            with self.lock:
                self.worker_threads.discard(threading.current_thread())
                if works and card in self.unavailable:
                    self.unavailable.pop(card)
                    name = self.physical_cards().get(card, {}).get('name', card)
                    telegram.notify(self, f'La GPU {name} vuelve a estar disponible.')
                elif card in self.unavailable:
                    self.unavailable[card] = {'retry': time.monotonic() + CARD_RECHECK_SECONDS, 'checking': False}
            self.wake.set()

    def execute(self, job, assigned=None):
        ident = job['id']
        temporary = None
        metadata_work = None
        iso_work = None
        reference_dir = None
        completed_full = False
        try:
            with self.lock:
                self.active.setdefault(ident, {'process': None, 'engine': assigned})
                folders = self.active[ident].setdefault('folders', set())
                if ident in self.cancelled or self.stop.is_set():
                    return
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
                codec = json.loads(job['info'])['codec']
                if disc['action'] == 'convert' and not self.iso_codec_enabled(codec):
                    self.settle(ident, state='skipped', finished=time.time(),
                                detail='Omitido: códec desactivado para ISO')
                    return
                if disc['action'] == 'extract' and disc['multiple']:
                    relative = relative.parent / relative.stem / f"{relative.stem} - Título {disc['playlist']:05d}.mkv"
                elif disc['action'] == 'convert' and self.iso_exclusion(codec):
                    # Found before extracting: the cards changed after the title was queued.
                    raise ValueError('Recomprimir vídeo no está disponible para este códec con la GPU seleccionada. Usa Convertir vídeo.')
                folder = self.destination / relative.parent
                if folder.resolve() != self.destination and self.destination not in folder.resolve().parents:
                    raise ValueError('Destino no permitido')
                folder.mkdir(parents=True, exist_ok=True)
                relative = relative.with_suffix('.mkv')
                self.reserve_space(ident, self.output_space(stored_settings, {}, disc['size']))
                folders.add(folder)
                iso_work = tempfile.TemporaryDirectory(prefix='.iso-' + ident + '-', dir=folder)
                staged = Path(iso_work.name) / 'title.mkv'
                info = self.extract_iso(job, source, staged, disc)
                if disc['action'] == 'extract':
                    storage.flush(staged)
                    with self.lock:
                        if ident in self.cancelled or self.stop.is_set():
                            return
                        base = self.destination / relative
                        output = self.publish_output(staged, base, version=base.exists())
                        self.flush_folder(output.parent)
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
                    self.settle(ident, state='skipped', finished=time.time(), detail=str(exc))
                    return
                if reason := policy.input_exclusion(source, stored_settings, info):
                    self.settle(ident, state='skipped', finished=time.time(), detail=reason)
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
            settings = self.job_settings(stored_settings, job.get('kind'))
            if 'operation' not in stored_settings and 'HDR10' in settings.get('input_ranges', []) and 'HDR10+' not in settings['input_ranges']:
                settings['input_ranges'] = [*settings['input_ranges'], 'HDR10+']
            copy_mode = profiles.operation(settings) == 'copy'
            info = self.inspect_for_profile(source, settings, json.loads(job['info']))
            if not settings.get('_rule_id') and not settings.get('preview_group') and not settings.get('preview_origin'):
                info = self.inspect_for_profile(source, self.settings, info)
            settings = profiles.effective(settings, info)
            iso_encoding = profiles.iso_encoding(settings)
            if disc and not copy_mode and assigned is None:
                assigned = self.wait_for_card(ident, settings, info)
                if assigned is None:
                    return
            elif not copy_mode and assigned is None:
                self.gpu = calibration.attach(media.detect_gpu(), self.calibrations)
                choices = media.compatible_engines(settings, self.gpu, info)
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
                self.settle(ident, state='skipped', finished=time.time(), info=json.dumps(info), detail=reason)
                return
            target_color = output_policy.color(info, settings)
            output_policy.validate_container(info, settings)
            if not copy_mode and not media.compatible_engines(settings, {**self.gpu, 'backends': [assigned]}, info):
                self.requeue(ident, 'Buscando GPU compatible con el rango dinámico, profundidad de color y memoria disponible…', info=json.dumps(info))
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
            run_aux = lambda args, timeout=7200: self.run_aux(ident, args, timeout)
            def read_source_stats():
                nonlocal source_times
                stats = self.analyze_packets(ident, source, 'input',
                    'Analizando tamaño real de vídeo y pistas…', hashes=copy_mode or repack, info=info)
                updated = {**info, 'packet_sizes': stats['sizes'],
                           'source_video_bitrate': media.video_bitrate_from_packets(stats, info)}
                if repack and not has_samples:
                    index = str(updated['video_index'])
                    if len(stats['timestamps'].get(index, [])) != stats['counts'].get(index, 0):
                        raise ValueError('No se pudieron comprobar todas las marcas temporales antes de la recompresión HDR.')
                    source_times = media.shown_times(source, info, stats, run_aux)
                    hdr.validate_source_timeline(source_times)
                return stats, updated

            # The analysis may keep the original. Read a whole HDR film only after it finds a valid setting,
            # unless its search needs the measured bitrate and cadence.
            postponed = (repack and not has_samples and perceptual.trial_enabled(settings)
                         and not profiles.needs_packet_stats(settings)
                         and not quality.native_perceptual_rate(settings, info, assigned))
            if (profiles.needs_packet_stats(settings, sample=has_samples) or repack and not has_samples and not postponed) and measure:
                source_stats, info = read_source_stats()
            self.destination.mkdir(parents=True, exist_ok=True)
            self.reserve_space(ident, self.output_space(settings, info, original.st_size, repack))
            folder = self.destination / ('HWEncoderX-Pruebas' if job.get('kind') == 'sample' else '') / relative.parent
            folder.mkdir(parents=True, exist_ok=True)
            if self.destination not in folder.resolve().parents and folder.resolve() != self.destination:
                raise ValueError('Destino no permitido')
            folders.add(folder)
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
            if not numbered_version:
                numbered_version = self.name_taken(ident, output, fingerprint)
            temporary = folder / f'.{ident}.partial.{extension}'
            # An abrupt stop can leave a partial from an earlier attempt.
            temporary.unlink(missing_ok=True)
            resolved = {} if profiles.bitrate_mode(settings) else quality.resolve(settings, info, assigned)
            self.update(ident, resolved=json.dumps(resolved))
            encode_source, encode_info, encode_settings, encode_target = source, info, settings, temporary
            sample_timeline = None
            if settings.get('preview_reference') and has_samples:
                self.update(ident, detail='Preparando fragmento original de referencia…')
                reference_dir = self.data / 'previews' / ident / 'original'
                reference_dir.mkdir(parents=True, exist_ok=True)
                encode_source = reference_dir / 'original.mkv'
                encode_source.unlink(missing_ok=True)
                clip_duration = media.preview_cut_duration(source, info, settings['sample_start'], settings['sample_seconds'], run_aux)
                seek, clip_duration = media.clip_range(source, info, settings['sample_start'], clip_duration, run_aux)
                run_aux([media.FFMPEG, '-nostdin', '-v', 'error', '-n', *seek,
                         *media.packet_args(info), '-i', str(source), '-map', f"0:{info['video_index']}",
                         '-c:v', 'copy', *media.clip_start(source, info),
                         '-an', '-sn', '-dn', '-map_chapters', '-1', '-t', str(clip_duration),
                         '-avoid_negative_ts', 'make_zero', '-f', 'matroska', str(encode_source)], timeout=180)
                encode_info = {**media.probe(encode_source), 'quality_basis': info}
                encode_settings = {k: v for k, v in settings.items() if k not in ('sample_start', 'sample_seconds')}
                info['preview_original'] = {k: encode_info.get(k) for k in ('codec', 'width', 'height', 'bit_depth', 'hdr', 'hdr10plus', 'fps', 'duration')}
                info['preview_original']['size'] = encode_source.stat().st_size
            hdr_metadata = {'rpu': None, 'hdr10plus': None}
            def read_hdr_metadata():
                nonlocal encode_info, info
                self.update(ident, detail='Extrayendo metadatos Dolby Vision / HDR10+ originales…')
                if settings.get('color') != 'preserve':
                    return hdr_metadata
                metadata = hdr.extract(encode_source, encode_info, Path(metadata_work.name), run_aux)
                if source_times is not None and any(metadata.values()) and len(source_times) != source_stats['counts'][str(info['video_index'])]:
                    raise ValueError('El original empieza cortado u oculta fotogramas. No se pueden conservar sus metadatos Dolby Vision o HDR10+.')
                encode_info = {**encode_info, 'hdr10plus': bool(metadata['hdr10plus'])}
                if not has_samples:
                    info = {**info, 'hdr10plus': encode_info['hdr10plus']}
                output_policy.color(encode_info, encode_settings)
                return metadata

            if not repack and not copy_mode and settings.get('color') == 'preserve' and target_color == 'HDR10' and info['codec'] == 'hevc':
                # HDR10+ can appear later than the initial ffprobe sample. Check
                # the entire stream even on a GPU with only native static HDR.
                metadata_work = tempfile.TemporaryDirectory(prefix=f'.{ident}.hdr-', dir=folder)
                metadata = hdr.extract(encode_source, encode_info, Path(metadata_work.name), run_aux)
                if metadata['hdr10plus']:
                    info = {**info, 'hdr10plus': True}
                    output_policy.color(info, settings)
                    self.requeue(ident, 'HDR10+ detectado · buscando GPU con conservación validada', info=json.dumps(info))
                    return
            if repack:
                metadata_work = tempfile.TemporaryDirectory(prefix=f'.{ident}.hdr-', dir=folder)
                work = Path(metadata_work.name)
                encode_target = work / 'encoded.mkv'
                if has_samples and not reference_dir:
                    # Align metadata to the exact packets of the sample, including
                    # the preceding keyframe needed to decode the requested scene.
                    encode_source = work / 'sample.mkv'
                    clip_duration = media.preview_cut_duration(source, info, settings.get('sample_start', 0), settings['sample_seconds'], run_aux)
                    seek, clip_duration = media.clip_range(source, info, settings.get('sample_start', 0), clip_duration, run_aux)
                    clip = [media.FFMPEG, '-nostdin', '-v', 'error', '-n', *seek,
                            *media.packet_args(info), '-i', str(source), '-map', f"0:{info['video_index']}"]
                    if not settings.get('preview_group'):
                        clip += tracks.mapping(info, settings)
                    clip += ['-c', 'copy', *media.clip_start(source, info), *([] if settings.get('preview_group') else tracks.codec_args(info, settings)),
                             '-map_chapters', '-1', '-t', str(clip_duration),
                             '-avoid_negative_ts', 'make_zero', '-f', 'matroska', str(encode_source)]
                    run_aux(clip, timeout=180)
                    encode_info = {**media.probe(encode_source), 'quality_basis': info}
                    encode_settings = {k: v for k, v in settings.items() if k not in ('sample_start', 'sample_seconds')}
                if has_samples:
                    sample_timeline = hdr.frame_times(encode_source, encode_info['video_index'], run_aux)
                    hdr.validate_source_timeline(sample_timeline)
                if not postponed:
                    hdr_metadata = read_hdr_metadata()
                encode_settings = {**encode_settings, '_hdr_repacked': True}
                if reference_dir and perceptual.trial_enabled(encode_settings):
                    reserve = sum(path.stat().st_size for path in hdr_metadata.values() if path)
                    encode_settings['_perceptual_metadata_reserve'] = int(reserve * 1.15)
            def steady_card():
                # QSV's reordered B-frame DTS can become non-monotonic with variable presentation
                # intervals, and its frame clock moves the pictures. Such originals use neither.
                timeline = sample_timeline
                if timeline is None and reference_dir:
                    timeline = hdr.frame_times(encode_source, encode_info['video_index'], run_aux)
                elif timeline is None and source_stats is not None and not has_samples:
                    index = str(info['video_index'])
                    # AVI leaves pictures without a time.
                    complete = len(source_stats['timestamps'].get(index, [])) == source_stats['counts'].get(index)
                    timeline = source_times or (media.picture_times(source_stats, index) if complete else None)
                variable = not hdr.interlaced_avc(encode_info) and hdr.variable_cadence(timeline, encode_info.get('fps'))
                return {**assigned, 'qsv_no_b_frames': True} if variable else assigned

            if not copy_mode and assigned['id'] == 'qsv':
                # The packets have to be read anyway to verify the result.
                if source_stats is None and measure and not has_samples and not postponed:
                    source_stats, info = read_source_stats()
                assigned = steady_card()
            if not copy_mode and measure and not has_samples and media.program_avc(info):
                if source_stats is None:
                    source_stats, info = read_source_stats()
                info = media.frame_clock(info, source_stats)
                encode_info = {**encode_info, 'frame_clock': info.get('frame_clock', False)}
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
                                    self.settle(ident, state='skipped', finished=time.time(), info=json.dumps(info),
                                                resolved=json.dumps({**resolved, 'perceptual': exc.result}), detail=str(exc))
                                    return
                                # Keep the requested rule in the job history and verify the actual copy.
                                copy_mode = True
                                repack = False
                                if source_stats and not source_stats['hashes']:
                                    source_stats = None
                                encode_settings = {**settings, 'operation': 'copy', 'perceptual': False,
                                                   'perceptual_trial': False}
                                resolved = quality.resolve(encode_settings, info, None)
                                resolved.update(perceptual_audio_only=True, perceptual=exc.result)
                                output = folder / f'{relative.stem}_COPY.{extension}'
                                if not numbered_version:
                                    numbered_version = self.name_taken(ident, output, fingerprint)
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
                except perceptual.NoTemporarySpace:
                    raise
                except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
                    if self.folders_reason():
                        raise
                    if self.card_lost(ident, assigned, info):
                        return
                    with self.lock:
                        if ident in self.cancelled or self.stop.is_set():
                            return
                        route = (media.gpu_id(assigned), assigned['id'])
                        failure = f'{assigned.get("name", media.gpu_id(assigned))} / {assigned["id"].upper()}: {str(exc)[-1200:]}'
                        self.route_failures.setdefault(ident, {})[route] = failure
                        self.requeue(ident, 'Buscando otra GPU con decodificación, filtros y codificación verificados…', info=json.dumps(info))
                    return
            if postponed and repack:
                if measure:
                    source_stats, info = read_source_stats()
                hdr_metadata = read_hdr_metadata()
                if assigned['id'] == 'qsv' and (steady := steady_card()) != assigned:
                    assigned = steady
                    args, backend = media.plan_verified(encode_source, encode_target, encode_info, encode_settings, self.gpu, assigned, resolved)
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
                        self.settle(ident, state='skipped', finished=time.time(), info=json.dumps(info),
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
                        free = self.output_free()
                        if free is not None and free < storage.MARGIN:
                            process.kill()
                            process.wait()
                            raise WaitForSpace('Espacio libre crítico; conversión detenida sin publicar la salida')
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
                                self.requeue(ident, 'La muestra QSV tiene marcas DTS inválidas. Probando otra ruta de GPU…')
                                return
                    if not copy_mode and self.card_lost(ident, assigned, info):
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
            def original_packets():
                nonlocal source_stats
                if has_samples:
                    seconds = encode_settings.get('sample_seconds')
                    start = (encode_info.get('start_time') or 0) + encode_settings.get('sample_start', 0)
                    return media.packet_stats(encode_source, stream_index=encode_info['video_index'], info=encode_info,
                                              interval=(start, start + seconds) if seconds else None)
                if source_stats is None and measure:
                    source_stats = self.analyze_packets(ident, source, 'source_verification',
                                                        'Verificando tamaño de las pistas originales…', info=info)
                return source_stats
            verified = media.verify_output(verify_info, temporary, settings['codec'], encode_settings, original_packets)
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
            if not has_samples:
                original_packets()
            if source_stats is not None and not has_samples:
                if skipped := media.verify_empty_tracks(info, source_stats):
                    resolved['skipped_tracks'] = skipped
                after = after or self.analyze_packets(ident, temporary, 'output_verification', 'Verificando tamaño e integridad de las pistas de salida…', hashes=copy_mode or repack)
                @functools.cache
                def decoded():
                    self.update(ident, detail='Contando los fotogramas del original…')
                    return media.decoded_times(source, info, run_aux)
                if copy_mode:
                    reframed = media.reframed_video(info)
                    if iso_avc_copy or reframed:
                        media.verify_avc_payload(source, temporary, run_aux, info['codec'], info)
                    media.verify_copy(info, verified, encode_settings, source_stats, after,
                                      avc_payload_verified=iso_avc_copy, video_payload_verified=reframed)
                elif repack:
                    media.verify_retained_tracks(info, verified, settings, source_stats, after)
                elif profiles.operation(settings) == 'recompress':
                    media.verify_frames(info, verified, source_stats, after, decoded)
                if not copy_mode:
                    media.verify_length(info, verified, source_stats, after, decoded)
                    if not repack:
                        media.verify_tracks(info, verified, settings, source_stats, after, decoded)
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
                    self.settle(ident, state='skipped', finished=time.time(), info=json.dumps(info),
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
            if resolved.get('skipped_tracks'):
                detail += ' · ' + resolved['skipped_tracks']
            # A power cut must not leave a short file recorded as complete.
            storage.flush(temporary)
            with self.lock:
                if ident in self.cancelled or self.stop.is_set():
                    return
                # The complete record goes first: a stop during publication loses neither
                # the file nor its details. Existing files are never overwritten.
                record = {'output_size': temporary.stat().st_size, 'resolved': json.dumps(resolved), 'detail': detail,
                          'info': json.dumps({**info, 'performance': metrics, 'output': {k: verified.get(k) for k in ('width', 'height', 'codec', 'bit_depth', 'hdr', 'fps', 'duration', 'streams', 'dv_profile', 'dv_compatibility_id', 'dv_el_present', 'hdr10plus')}})}
                output = self.publish_output(temporary, output, numbered_version,
                                             lambda path: self.update(ident, output=str(path), **record))
                self.flush_folder(output.parent)
                self.update(ident, state='completed', progress=100, finished=time.time())
            completed_full = not sample
        except Exception as exc:
            if ident not in self.cancelled and not self.stop.is_set():
                if isinstance(exc, perceptual.NoTemporarySpace) and self.wait_for_temporary_space(ident, exc.required):
                    pass
                elif reason := self.folders_reason():
                    self.requeue(ident, reason)
                elif isinstance(exc, WaitForSpace) or (self.output_free() or 0) < storage.MARGIN:
                    self.wait_for_space(ident)
                else:
                    self.settle(ident, state='failed', finished=time.time(), output=None, output_size=0,
                                detail=str(exc)[-2200:])
        finally:
            self.discard_work(ident, temporary, metadata_work, iso_work)
            with self.lock:
                if completed_full:
                    self.enriching.add(ident)
                self.active.pop(ident, None)
                self.reservations.pop(ident, None)
                try:
                    row = self.db.execute('SELECT state FROM jobs WHERE id=?', (ident,)).fetchone()
                    if reference_dir and (not row or row['state'] != 'completed'):
                        shutil.rmtree(reference_dir, ignore_errors=True)
                    if not row or row['state'] != 'queued':
                        self.forget_waits(ident)
                    if row and row['state'] in ('completed', 'skipped'):
                        (self.data / f'{ident}.log').unlink(missing_ok=True)
                    if ident in self.discarded_samples:
                        self.discard_sample(ident)
                except (OSError, sqlite3.Error):
                    log.warning('Could not clean up job %s', ident, exc_info=True)
            self.wake.set()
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

    def discard_work(self, ident, temporary, *folders):
        """Stop the encoder and delete partial files. A folder that does not answer must not keep the card."""
        def stop():
            process = self.active.get(ident, {}).get('process')
            if process and process.poll() is None:
                process.kill()
                process.wait(timeout=10)
        steps = [stop, *([lambda: temporary.unlink(missing_ok=True)] if temporary else []),
                 *(folder.cleanup for folder in folders if folder)]
        for step in steps:
            try:
                step()
            except Exception:
                log.warning('Could not clean up job %s', ident, exc_info=True)

    def physical_cards(self):
        """One engine per physical card, including cards whose encoders failed the check."""
        cards = {}
        for engine in [*self.gpu.get('backends', []), *self.gpu.get('diagnostics', [])]:
            if engine.get('codecs') or engine.get('vendor'):
                cards.setdefault(media.gpu_id(engine), engine)
        return cards

    def usable_cards(self):
        return ({media.gpu_id(engine) for engine in self.gpu.get('backends', [])}
                - set(self.control['disabled_gpus']) - self.unavailable.keys())

    def idle_cards(self):
        """Free cards and how many of them may start under the parallel limit."""
        busy = {media.gpu_id(value['engine']) for value in self.active.values() if value.get('engine')}
        idle = self.usable_cards() - busy
        limit = int(self.settings.get('max_parallel', 0))
        return idle, max(0, min(len(idle), limit - len(busy))) if limit else len(idle)

    def gpu_slots(self):
        with self.lock:
            busy = {media.gpu_id(value['engine']): ident for ident, value in self.active.items() if value.get('engine')}
            working = {media.gpu_id(engine) for engine in self.gpu.get('backends', [])}
            slots = []
            for card, engine in self.physical_cards().items():
                lost = self.unavailable.get(card)
                state, reason = ('busy' if card in busy else 'idle'), ''
                if card in self.control['disabled_gpus']:
                    state, reason = 'disabled', 'Reservada para otros usos.'
                elif self.checking_gpu or self.calibrating or lost and lost['checking']:
                    state, reason = 'checking', 'Calibración en curso.' if self.calibrating else 'Comprobación en curso.'
                elif lost:
                    state, reason = 'unavailable', 'La GPU no responde. Se comprueba cada pocos minutos.'
                elif card not in working:
                    state, reason = 'unavailable', 'La GPU no supera la prueba de codificación.'
                slots.append({'gpu_id': card, 'name': engine.get('name') or card,
                              'vendor': engine.get('vendor') or {'nvenc': 'NVIDIA', 'qsv': 'Intel'}.get(engine['id'], ''),
                              'state': state, 'job_id': busy.get(card), 'reason': reason})
            return slots

    def routes(self, ident, settings, info):
        """Compatible engines of the chosen cards, without the routes that already failed."""
        chosen = policy.gpu_selection(settings)
        gpu = {**self.gpu, 'backends': [engine for engine in self.gpu.get('backends', [])
                                        if not chosen or media.gpu_id(engine) in chosen]}
        failures = self.route_failures.get(ident, {})
        return gpu, [engine for engine in media.compatible_engines(settings, gpu, info)
                     if (media.gpu_id(engine), engine['id']) not in failures]

    def no_route(self, ident, settings, info, gpu):
        """Why no engine accepts a job: a final failure, or a condition worth waiting for."""
        failures = self.route_failures.get(ident, {})
        chosen = policy.gpu_selection(settings)
        absent = media.absent_encoders(settings, self.gpu, info.get('codec') if info else None)
        if absent:
            self.missing_cards.update(absent)
            return None, 'No se detectan las GPU elegidas para el trabajo.'
        def compatible_with(**memory):
            engines = [{**engine, **memory} for engine in gpu['backends']]
            return any((media.gpu_id(engine), engine['id']) not in failures
                       for engine in media.compatible_engines(settings, {**gpu, 'backends': engines}, info))
        if compatible_with(memory_free=True):
            return None, 'La GPU no tiene memoria libre suficiente para el trabajo.'
        if failures:
            return 'Ninguna GPU supera la ruta completa de vídeo. ' + ' | '.join(failures.values()), None
        # Without a bus address the engine is judged only by its features.
        if compatible_with(pci_bus=None):
            return 'El vídeo necesita más memoria de la que tiene la GPU. Elige otra GPU o cambia el perfil.', None
        return media.incompatibility_reason(settings, gpu, info), None

    def card_reason(self, engines):
        """Why none of these compatible engines can start; empty when they are only busy."""
        cards = {media.gpu_id(engine) for engine in engines}
        if cards & self.usable_cards():
            return ''
        if not self.physical_cards().keys() - set(self.control['disabled_gpus']):
            return 'Todas las GPU están reservadas.'
        if cards & self.unavailable.keys() - set(self.control['disabled_gpus']):
            return 'La GPU no responde. Se comprueba cada pocos minutos.'
        return 'Las GPU compatibles con el trabajo están reservadas.'

    def iso_reason(self, codec):
        """Why a title cannot be extracted yet. Only the extracted title tells which ISO profile applies."""
        choices = [profile for profile in self.iso_profiles() if policy.accepts_codec(profile, codec)]
        if not choices or any(profiles.operation(profile) == 'copy' for profile in choices):
            return ''
        choices = [self.hardware_profile(profile) for profile in choices]
        choices = [profile for profile in choices if not self.recompression_exclusion(profile, codec)]
        if not choices:
            return ''
        cards = [policy.gpu_selection(profile) for profile in choices]
        absent = [media.absent_encoders(profile, self.gpu, codec) for profile in choices]
        if all(absent):
            self.missing_cards.update(*absent)
            return 'No se detectan las GPU elegidas para el trabajo.'
        wanted = set().union(*cards)
        return self.card_reason([engine for engine in self.gpu['backends'] if not all(cards) or media.gpu_id(engine) in wanted])

    def serve_iso(self):
        """An extracted title goes before queued jobs, so a long queue cannot hold it back."""
        for ident, value in self.active.items():
            if value.get('wants') and not value['engine']:
                idle, capacity = self.idle_cards()
                engines = self.routes(ident, *value['wants'])[1] if capacity else []
                value['engine'] = next((engine for engine in engines if media.gpu_id(engine) in idle), None)

    @staticmethod
    def job_settings(stored, kind):
        settings = {**DEFAULTS, **stored}
        if kind != 'sample':
            settings['perceptual_trial'] = perceptual.enabled(settings) and not settings.get('_fixed_perceptual')
        return settings

    def queued_job(self, ident):
        job = self.queue_cache.get(ident)
        if job is None:
            row = self.db.execute('SELECT source,settings,info,input_size,kind FROM jobs WHERE id=?', (ident,)).fetchone()
            job = self.queue_cache[ident] = {'source': row['source'], 'size': row['input_size'] or 0,
                                             'settings': self.job_settings(json.loads(row['settings']), row['kind']),
                                             'info': json.loads(row['info'])}
        return job

    def launch(self, ident, name, detail, engine=None, required=0, **slot):
        """Start one claimed job. An error releases its slot and leaves it queued."""
        job = dict(self.db.execute('SELECT * FROM jobs WHERE id=?', (ident,)).fetchone())
        backend = {'backend': engine['id'] if engine else 'copy'} if not slot.get('iso') else {}
        thread = threading.Thread(target=self.execute, args=(job, engine), daemon=True, name=name + '-' + ident[:8])
        self.cancelled.discard(ident)
        self.active[ident] = {'engine': engine, 'process': None, **slot}
        self.reservations[ident] = required
        try:
            self.update(ident, state='running', started=time.time(), detail=detail, **backend,
                        gpu_id=media.gpu_id(engine) if engine else None,
                        gpu_name=engine.get('name', media.gpu_id(engine)) if engine else None)
            self.worker_threads.add(thread)
            thread.start()
        except Exception:
            self.active.pop(ident, None)
            self.reservations.pop(ident, None)
            self.worker_threads.discard(thread)
            self.update(ident, state='queued', started=None)
            raise

    def dispatch_once(self):
        """Fill the free cards in order of arrival, one job per physical card and never one per API."""
        with self.lock:
            # Pausing holds the conversions; a comparison is something the user is waiting for.
            queued = "SELECT id FROM jobs WHERE state='queued'" if not self.control['paused'] else (
                "SELECT id FROM jobs WHERE state='queued' AND kind='sample'")
            waiting = self.db.execute(queued + ' LIMIT 1').fetchone()
        # A share can take long to answer, so it is not read with the lock.
        unavailable = self.folders_reason() if waiting else ''
        with self.lock:
            if self.checking_gpu or self.calibrating or self.stop.is_set():
                return
            self.serve_iso()
            if self.control['paused'] and not waiting:
                return
            if unavailable:
                self.blocked = (waiting['id'], unavailable)
                return
            idle, capacity = self.idle_cards()
            copying = any(value.get('copy') for value in self.active.values())
            extracting = any(value.get('iso') and not value.get('engine') for value in self.active.values())
            iso_copies = all(profiles.operation(profile) == 'copy' for profile in self.iso_profiles())
            assigned = {}
            blocked = None
            examined = False
            usage = None

            def assign(item, visited):
                cards = [card for card in dict.fromkeys(media.gpu_id(engine) for engine in item['engines']) if card in idle]
                for card in cards:
                    if card not in assigned:
                        assigned[card] = item
                        return True
                # An earlier job moves to another compatible card when that lets a later one start.
                for card in cards:
                    if card not in visited:
                        visited.add(card)
                        if assign(assigned[card], visited):
                            assigned[card] = item
                            return True
                return False

            ids = [row['id'] for row in self.db.execute(queued + ' ORDER BY created,rowid')]
            self.queue_cache = {ident: self.queue_cache[ident] for ident in ids if ident in self.queue_cache}
            for order, ident in enumerate(ids):
                room = len(assigned) < capacity
                if copying and not room and examined:
                    break
                if ident in self.active:
                    continue
                job = self.queued_job(ident)
                settings, info = job['settings'], job['info']
                disc = settings.get('_iso')
                extract = bool(disc and disc['action'] == 'extract')
                copy = extract or not disc and profiles.operation(settings) == 'copy'
                if copy and copying or disc and extracting:
                    continue
                needs_card = not copy and not (disc and iso_copies)
                if needs_card and not room and examined:
                    continue
                if needs_card and not self.gpu['ready']:
                    examined = True
                    self.missing_cards.add('auto')
                    blocked = blocked or (ident, self.gpu['error'])
                    continue
                engines = None
                if needs_card and (not disc or ident in self.card_waits):
                    examined = True
                    settings, info = self.card_waits.get(ident, (settings, info))
                    if not info and profiles.operation(settings) == 'recompress':
                        try:
                            info = self.inspect(self.resolve_source(job['source']))
                        except (OSError, ValueError) as exc:
                            if self.folders_reason():
                                continue
                            self.update(ident, state='failed', finished=time.time(), detail=str(exc)[-2000:])
                            continue
                        self.update(ident, info=json.dumps(info))
                    gpu, engines = self.routes(ident, settings, info)
                    failure, reason = (None, self.card_reason(engines)) if engines else self.no_route(ident, settings, info, gpu)
                    if failure:
                        self.update(ident, state='failed', finished=time.time(), detail=failure[:2400])
                        self.forget_waits(ident)
                        continue
                    if reason:
                        blocked = blocked or (ident, reason)
                        continue
                elif needs_card and (reason := self.iso_reason(info.get('codec', 'other'))):
                    examined = True
                    blocked = blocked or (ident, reason)
                    continue
                if needs_card and not room:
                    continue
                required = self.space_waits.get(ident) or self.output_space(settings, info, job['size'])
                if usage is None:
                    usage, free = self.free_space()
                if required > usage.total:
                    self.update(ident, state='failed', finished=time.time(), detail=(
                        f'El trabajo necesita {telegram.size(required)} libres y la carpeta de salida tiene '
                        f'{telegram.size(usage.total)} en total ({telegram.size(usage.free)} libres).'))
                    continue
                if required > free:
                    blocked = blocked or (ident, self.space_reason(required, free))
                    continue
                if self.temporary_waits.get(ident, 0) > shutil.disk_usage(tempfile.gettempdir()).free:
                    blocked = blocked or (ident, 'No hay espacio libre suficiente para el análisis perceptual.')
                    continue
                if copy:
                    copying = True
                    extracting = extracting or extract
                    self.launch(ident, 'iso' if extract else 'copy',
                                'Preparando extracción ISO…' if extract else 'Preparando copia directa…',
                                required=required, copy=True, **({'iso': True} if extract else {}))
                elif disc:
                    # The title takes a card once extracted; until then other jobs may use them all.
                    extracting = True
                    self.launch(ident, 'iso', 'Preparando extracción ISO…', required=required, iso=True, copy=False)
                elif not assign({'ident': ident, 'order': order, 'engines': engines, 'required': required}, set()):
                    continue
                free -= required
            self.blocked = blocked
            for card, item in sorted(assigned.items(), key=lambda pair: pair[1]['order']):
                engine = next(engine for engine in item['engines'] if media.gpu_id(engine) == card)
                self.launch(item['ident'], 'encode', 'Preparando GPU…', engine=engine, required=item['required'])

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
            cached = self.db.execute('SELECT path,size,mtime,info FROM analysis WHERE info IS NOT NULL LIMIT 300').fetchall()
        sources = {}
        def add(relative, info, fingerprint=None, stat_key=None):
            try:
                path = self.resolve_source(relative)
                stat = path.stat()
                if path in sources or not self.settled(path, stat):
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
        for row in cached:
            try:
                relative = str(Path(row['path']).relative_to(self.source))
            except ValueError:
                continue
            add(relative,json.loads(row['info']),stat_key=(row['path'],row['size'],row['mtime']))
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
            usable = self.usable_cards()
            cards = [card for card in self.gpu['backends'] if gpu_id in ('auto', media.gpu_id(card)) and media.gpu_id(card) in usable]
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

    def redetect_gpu(self):
        """Look for the missing cards in the background while the others keep working."""
        with self.lock:
            if self.redetecting or self.checking_gpu or self.calibrating:
                return
            thread = threading.Thread(target=self.find_cards, args=(set(self.missing_cards),), daemon=True, name='gpu-detection')
            thread.start()
            self.worker_threads.add(thread)
            self.redetecting = True

    def find_cards(self, wanted):
        try:
            if self.card_returned(wanted):
                found = media.detect_gpu()
                with self.lock:
                    if found['ready']:
                        self.gpu = calibration.attach(self.add_cards(found), self.calibrations)
        except Exception:
            log.exception('Could not look for the missing GPUs')
        finally:
            with self.lock:
                self.redetecting = False
                self.missing_cards.clear()
                self.last_detection = time.monotonic()
                self.worker_threads.discard(threading.current_thread())
            self.wake.set()

    def card_returned(self, wanted):
        """Whether a missing card may work now. The complete check also tests the busy cards, so it needs a reason."""
        with self.lock:
            gpu = self.gpu
        if not gpu['backends']:
            return True
        devices = hardware.nvidia_cards(hardware.inventory(timeout=hardware.DETECTION_TIMEOUT)['devices'])
        present = wanted & {'pci:' + device['pci_bus'] if device.get('pci_bus') else device['device'] for device in devices}
        failed = [engine for engine in gpu.get('diagnostics', []) if media.gpu_id(engine) in present]
        if present - {media.gpu_id(engine) for engine in failed}:
            return True
        for engine in failed:
            for codec in media.CODECS:
                try:
                    media.probe_engine(engine, codec)
                    return True
                except (OSError, ValueError, subprocess.TimeoutExpired):
                    continue
        return False

    def add_cards(self, found):
        """Add the new cards. The ones already in use keep their results and only change position."""
        known = {(media.gpu_id(engine), engine['id']): engine for engine in self.gpu['backends']}
        tested = []
        for engine in found['diagnostics']:
            if earlier := known.pop((media.gpu_id(engine), engine['id']), None):
                # A new card of the same model also makes the Vulkan name ambiguous.
                changing = ('gpu_index', 'device', *(['vulkan_route'] if earlier.get('vulkan_route') == 'name' else []))
                engine = {**earlier, **{key: engine[key] for key in changing if key in engine}}
            tested.append(engine)
        tested.extend(known.values())
        backends = [engine for engine in tested if engine['codecs']]
        return {**found, 'diagnostics': tested, 'backends': backends,
                'device_count': len({media.gpu_id(engine) for engine in backends})}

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
                self.unavailable.clear()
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
                self.last_detection = time.monotonic()
            self.wake.set()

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

    def clean_leftovers(self, known):
        """Remove what an abrupt stop left behind, only for jobs of this application."""
        try:
            storage.clean_temporary(self.started)
            storage.clean_output(self.destination, known, self.active, self.lock)
            with self.lock:
                states = {row['id']: row['state'] for row in self.db.execute('SELECT id,state FROM jobs')}
            for path in self.data.glob('*.log'):
                if re.fullmatch(r'[a-f0-9]{32}', path.stem) and (
                        states.get(path.stem) in ('completed', 'skipped') or path.stat().st_mtime < self.started - LOG_SECONDS):
                    path.unlink()
        except Exception:
            log.exception('Could not clean the leftovers of earlier jobs')
        finally:
            with self.lock:
                self.worker_threads.discard(threading.current_thread())

    def recover_orphans(self):
        """Release jobs whose thread ended without being able to record it."""
        with self.lock:
            for row in self.db.execute("SELECT id FROM jobs WHERE state='running'").fetchall():
                if row['id'] not in self.active:
                    self.update(row['id'], state='interrupted', finished=time.time(), output=None, output_size=0,
                                detail='Interrumpido por un error interno; puedes reintentar.')

    def start_work(self):
        with self.lock:
            known = {row['id'] for row in self.db.execute('SELECT id FROM jobs')}
            thread = threading.Thread(target=self.clean_leftovers, args=(known,), daemon=True, name='leftovers')
            self.worker_threads.add(thread)
            thread.start()
        try:
            self.cleanup_samples(all_samples=True)
        except sqlite3.Error:
            log.exception('Could not discard earlier samples')
        try:
            self.recheck_gpu()
        except ValueError:
            # A request can already be checking GPUs while the worker starts.
            pass

    def work_once(self, times):
        now = time.monotonic()
        if now - times['cleanup'] >= 60:
            times['cleanup'] = now
            self.cleanup_samples()
            self.recover_orphans()
        self.recheck_cards()
        if self.settings['automatic'] and not self.gpu['ready'] and any(
                profiles.operation(profile) != 'copy' for profile in self.active_profiles()):
            # Nothing is queued without a GPU, so no job asks for one.
            self.missing_cards.add('auto')
        if self.missing_cards and now - self.last_detection >= DETECTION_SECONDS:
            self.redetect_gpu()
        try:
            self.require_gpu()
            ready = self.settings['automatic']
        except GpuRequired:
            ready = False
        if not ready:
            times['scan'] = None
        elif (times['scan'] is None or now - times['scan'] >= 30) and not self.scan_lock.locked():
            with self.lock:
                worker = threading.Thread(target=self.automatic_scan, daemon=True, name='automatic-scan')
                self.worker_threads.add(worker)
                worker.start()
            times['scan'] = now
        self.dispatch_once()

    def work(self):
        times = {'cleanup': time.monotonic(), 'scan': None}
        started = False
        while not self.stop.is_set():
            self.wake.clear()
            try:
                if not started:
                    started = True
                    self.start_work()
                self.work_once(times)
            except Exception:
                # The queue has to outlive a full disk or any other unexpected error.
                log.exception('Queue worker failed; trying again')
                self.stop.wait(5)
                continue
            # Changes wake the queue at once. The interval covers free space and memory.
            self.stop.wait(.25)
            self.wake.wait(2)

    def alive(self):
        return all(thread is not None and thread.is_alive() for thread in (self.thread, self.notification_thread))

    def start(self):
        if self.control['new_install']:
            self.configure(NEW_INSTALL)
            self.save_control(new_install=False)
        self.thread = threading.Thread(target=self.work, daemon=True)
        self.thread.start()
        self.notification_thread = threading.Thread(target=telegram.work, args=(self,), daemon=True)
        self.notification_thread.start()

    def close(self):
        self.stop.set()
        self.wake.set()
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
        deadline = time.monotonic() + 15
        threads = [self.thread, self.notification_thread, *workers]
        for thread in threads:
            thread.join(timeout=max(.1, deadline - time.monotonic()))
        if not any(thread.is_alive() for thread in threads):
            self.db.close()
