import http.client
import json
import re
import time
import os
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.responses import JSONResponse, FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, model_validator
from typing import Annotated, Literal, Optional
from .engine import Engine, metadata_output_mode
from .auth import AdminStore
from .session import COOKIE, LIFETIME, LoginLimiter, SessionStore
from . import media, metadata, hardware, policy, quality, library, catalog, tracks, perceptual, providers, telegram

ROOT = Path(__file__).parent
HOST = re.compile(r'(?:[A-Za-z0-9._-]+|\[[0-9A-Fa-f:.]+\])(?::[0-9]{1,5})?')
GPU_ID = r'pci:[0-9a-fA-F:.]+|drm:/dev/dri/renderD[0-9]+|cuda:[0-9]+'
GpuId = Annotated[str, Field(max_length=128, pattern=f'^({GPU_ID})$')]


@asynccontextmanager
async def lifespan(app):
    data = Path(os.getenv('DATA_DIR', '.data'))
    app.state.admins = AdminStore(data / 'admins.json', os.getenv('HWENCODERX_ADMIN_PASSWORD', ''))
    app.state.sessions = SessionStore()
    app.state.limiter = LoginLimiter()
    app.state.engine = Engine(data, os.getenv('INPUT_DIR', '/input'), os.getenv('OUTPUT_DIR', '/output'))
    saved = app.state.engine.providers
    if saved.get('tmdb_key'):
        os.environ.pop('TMDB_ACCESS_TOKEN', None)
        os.environ['TMDB_API_KEY'] = saved['tmdb_key']
    app.state.engine.start()
    yield
    app.state.engine.close()


app = FastAPI(title='HWEncoderX', version='4.0.0', lifespan=lifespan, docs_url=None, redoc_url=None)


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    path = request.scope['path']
    if path == '/api/login' or path.startswith('/api/admins'):
        return JSONResponse({'detail': 'Revisa el usuario y la contraseña.'}, status_code=422)
    if path.startswith('/api/providers/'):
        return JSONResponse({'detail': 'Revisa los datos del proveedor y el formato de la clave.'}, status_code=422)
    return await request_validation_exception_handler(request, exc)


@app.middleware('http')
async def access(request: Request, call_next):
    # request.url is built from the Host header. Only the routed path decides access.
    path = request.scope['path']
    host = request.headers.get('host')
    origin = request.headers.get('origin')
    try:
        origin_host = urlsplit(origin).netloc if origin else None
        valid = not host or HOST.fullmatch(host)
    except ValueError:
        valid = False
    if not valid:
        return JSONResponse({'detail': 'Cabeceras de la petición no válidas'}, status_code=400)
    if path.startswith('/api/'):
        if request.method != 'GET' and origin and origin_host != host:
            return JSONResponse({'detail': 'Origen no autorizado'}, status_code=403)
        if path not in ('/api/login', '/api/health'):
            request.state.user = request.app.state.sessions.user(request.cookies.get(COOKIE))
            if not request.state.user:
                return JSONResponse({'detail': 'Inicia sesión para continuar.'}, status_code=401,
                                    headers={'Cache-Control': 'no-store'})
    response = await call_next(request)
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Referrer-Policy'] = 'same-origin'
    response.headers['Content-Security-Policy'] = "default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'"
    if path.startswith('/api/'):
        response.headers['Cache-Control'] = 'no-store'
    elif path in ('/', '/index.html', '/style.css', '/app.js', '/i18n.js') or path.startswith('/locales/'):
        response.headers['Cache-Control'] = 'no-cache'
    return response


def catalogue_language(request):
    return catalog.locale(getattr(request, 'headers', {}).get('X-HWEncoderX-Language'))


def secure_cookies(request):
    """Behind an HTTPS proxy the administrator states it; forwarded headers are not trusted by default."""
    return request.url.scheme == 'https' or os.getenv('HWENCODERX_SECURE_COOKIES', '').strip().lower() in ('1', 'true', 'yes', 'on')


@app.get('/api/health')
def health(request: Request):
    ok = request.app.state.engine.alive()
    return JSONResponse({'ok': ok}, status_code=200 if ok else 503)


class Password(BaseModel):
    password: str = Field(min_length=1, max_length=256)


class Login(Password):
    name: str = Field(min_length=1, max_length=32)


@app.post('/api/login')
def login(value: Login, request: Request):
    server = request.app.state
    address = request.client.host if request.client else 'unknown'
    with server.admins.lock:
        retry = server.limiter.retry_after(address)
        if retry:
            raise HTTPException(429, 'Demasiados intentos. Espera antes de volver a probar.',
                                headers={'Retry-After': str(retry)})
        if not server.admins.verify(value.name, value.password):
            server.limiter.failed(address)
            raise HTTPException(401, 'Usuario o contraseña incorrectos.')
        server.limiter.succeeded(address)
        server.sessions.end(request.cookies.get(COOKIE))
        token = server.sessions.create(value.name)
    response = JSONResponse({'user': value.name})
    response.set_cookie(COOKIE, token, max_age=LIFETIME, httponly=True, samesite='strict',
                        secure=secure_cookies(request))
    response.delete_cookie('hwencoderx')
    return response


@app.post('/api/logout')
def logout(request: Request):
    request.app.state.sessions.end(request.cookies.get(COOKIE))
    response = JSONResponse({'signed_out': True})
    response.delete_cookie(COOKIE)
    return response


@app.post('/api/admins')
def add_admin(value: Login, request: Request):
    server = request.app.state
    with server.admins.lock:
        server.admins.add(value.name, value.password)
        return {'admins': server.admins.names()}


@app.post('/api/admins/{name}/password')
def change_password(name: str, value: Password, request: Request):
    server = request.app.state
    with server.admins.lock:
        server.admins.change_password(name, value.password)
        server.sessions.end_user(name)
    if name == request.state.user:
        return logout(request)
    return {'signed_out': False}


@app.delete('/api/admins/{name}')
def remove_admin(name: str, request: Request):
    if name == request.state.user:
        raise ValueError('No puedes eliminar tu propia cuenta.')
    server = request.app.state
    with server.admins.lock:
        server.admins.delete(name)
        server.sessions.end_user(name)
        return {'admins': server.admins.names()}


class Settings(BaseModel):
    model_config = ConfigDict(extra='forbid')
    automatic: bool = False
    max_parallel: int = Field(default=0, ge=0, le=16)
    # Accept the former single selection. An empty list means every enabled card.
    gpu: str = Field(default='auto', max_length=128, pattern=f'^(auto|{GPU_ID})$')
    gpus: list[GpuId] = Field(default_factory=list, max_length=16)
    operation: Literal['convert', 'recompress', 'copy'] = 'convert'
    codec: Literal['hevc', 'h264', 'av1'] = 'hevc'
    backend: Literal['auto', 'nvenc', 'qsv', 'vaapi'] = 'auto'
    quality: int = Field(default=23, ge=16, le=35)
    quality_mode: Literal['balanced', 'quality', 'compression', 'manual', 'disabled', 'bitrate_percent', 'bitrate_target', 'size_target'] = 'balanced'
    perceptual: bool = False
    perceptual_trial: bool = False
    viewing_display: Literal['fhd', 'uhd_living', 'uhd_close', 'custom'] = 'uhd_living'
    screen_resolution: Literal['1080', '2160'] = '2160'
    screen_inches: float = Field(default=65, ge=10, le=200, allow_inf_nan=False)
    viewing_distance: float = Field(default=3, ge=.3, le=12, allow_inf_nan=False)
    limit_mode: Literal['none', 'bitrate_percent', 'bitrate_target', 'size_target'] = 'none'
    bitrate_reduction: float = Field(default=30, ge=5, le=90, allow_inf_nan=False)
    target_mbps: float = Field(default=10, ge=.1, le=200, allow_inf_nan=False)
    target_gb: float = Field(default=10, ge=.01, le=200, allow_inf_nan=False)
    min_video_mbps: float = Field(default=0, ge=0, le=200, allow_inf_nan=False)
    min_saving_percent: float = Field(default=0, ge=0, le=90, allow_inf_nan=False)
    bit_depth: Literal['auto', '8', '10'] = 'auto'
    input_extensions: list[Literal['.mkv', '.mp4', '.m4v', '.mov', '.avi', '.mpeg', '.mpg', '.ts', '.m2ts', '.webm', '.iso']] = Field(default_factory=lambda: policy.EXTENSIONS.copy(), max_length=11)
    input_codecs: list[Literal['h264', 'hevc', 'av1', 'vp9', 'vp8', 'mpeg2video', 'mpeg4', 'vc1', 'prores', 'mjpeg', 'other']] = Field(default_factory=lambda: policy.CODECS.copy(), max_length=11)
    input_ranges: list[Literal['SDR', 'HDR10', 'HDR10+', 'HLG', 'Dolby Vision']] = Field(default_factory=lambda: policy.RANGES.copy(), max_length=5)
    input_size_mode: Literal['any', 'above', 'at_most'] = 'any'
    input_size_gb: float = Field(default=30, ge=.01, le=10000, allow_inf_nan=False)
    input_bitrate_mode: Literal['any', 'above', 'at_most'] = 'any'
    input_bitrate_mbps: float = Field(default=10, ge=.01, le=2000, allow_inf_nan=False)
    audio_mode: Literal['all', 'languages'] = 'all'
    audio_languages: list[str] = Field(default_factory=list, max_length=100)
    subtitle_mode: Literal['all', 'languages'] = 'all'
    subtitle_languages: list[str] = Field(default_factory=list, max_length=100)
    skip_compliant: bool = False
    metadata_mode: Literal['review', 'automatic'] = 'automatic'
    # Accept legacy clients, but derive the action from the identification mode.
    metadata_output: Literal['manual', 'organize', 'export'] = 'organize'

    @model_validator(mode='before')
    @classmethod
    def remove_legacy_input_resolution(cls, value):
        if isinstance(value, dict) and 'input_resolution' in value:
            return {key: item for key, item in value.items() if key != 'input_resolution'}
        return value

    @model_validator(mode='after')
    def compatible_depth(self):
        self.metadata_output = metadata_output_mode(self.metadata_mode)
        selection = policy.select_gpus({}, policy.gpu_selection({'gpu': self.gpu, 'gpus': self.gpus}))
        self.gpu, self.gpus = selection['gpu'], selection['gpus']
        if self.operation != 'convert':
            self.resolution = 'original'
        for kind in ('audio', 'subtitle'):
            languages = getattr(self, f'{kind}_languages')
            normalized = []
            for tag in languages:
                code = tracks.language_code(tag)
                if code is None:
                    raise ValueError(f'Código de idioma no reconocido: {tag[:24]}')
                if code not in normalized:
                    normalized.append(code)
            if getattr(self, f'{kind}_mode') == 'languages' and not normalized:
                raise ValueError('Selecciona al menos un idioma para cada filtro de pistas activo')
            setattr(self, f'{kind}_languages', normalized)
        if self.perceptual_trial:
            self.perceptual = True
        if self.perceptual and not perceptual.eligible(self.model_dump()):
            self.perceptual = False
            self.perceptual_trial = False
            if self.resolution == 'auto':
                self.resolution = 'original'
        if self.operation != 'copy' and self.quality_mode == 'disabled' and self.limit_mode == 'none' and not self.perceptual:
            raise ValueError('Activa el modo perceptual o un objetivo de compresión para desactivar el control de calidad')
        if self.operation == 'convert' and self.resolution == 'auto' and not self.perceptual:
            raise ValueError('La resolución automática requiere activar la optimización perceptual')
        if self.operation == 'convert' and self.resolution != 'original' and self.color != 'sdr':
            raise ValueError('Cambiar la resolución requiere seleccionar salida SDR en esta versión')
        if self.operation == 'convert' and self.codec == 'h264' and self.bit_depth == '10':
            raise ValueError('Selecciona HEVC o AV1 para salida de 10 bits')
        return self

    container: Literal['mkv', 'mp4'] = 'mkv'
    color: Literal['sdr', 'preserve', 'hdr10'] = 'sdr'
    resolution: Literal['original', 'auto', '2160', '1440', '1080', '720'] = 'original'
    scale_mode: Literal['auto', 'fast', 'quality', 'restore'] = 'auto'
    denoise: bool = False
    denoise_strength: Literal['light', 'medium', 'strong'] = 'light'
    sharpen: Literal['off', 'light', 'medium'] = 'off'
    deinterlace: bool = False
    deinterlace_mode: Literal['auto', 'all'] = 'auto'
    brightness: float = Field(default=0, ge=-0.1, le=0.1, allow_inf_nan=False)
    contrast: float = Field(default=1, ge=0.8, le=1.2, allow_inf_nan=False)
    saturation: float = Field(default=1, ge=0, le=1.5, allow_inf_nan=False)
    gamma: float = Field(default=1, ge=0.8, le=1.2, allow_inf_nan=False)
    tone_mapping: Literal['bt.2390', 'mobius', 'reinhard'] = 'bt.2390'
    metadata: bool = False


class ConversionRule(BaseModel):
    model_config = ConfigDict(extra='forbid')
    id: str = Field(pattern=r'^[a-zA-Z0-9_-]{1,64}$')
    name: str = Field(min_length=1, max_length=80)
    enabled: bool = True
    settings: Settings

    @model_validator(mode='after')
    def valid_rule(self):
        self.name = self.name.strip()
        if not self.name or self.id == 'default':
            raise ValueError('La regla necesita un nombre y un identificador válido')
        if not all((self.settings.input_extensions, self.settings.input_codecs, self.settings.input_ranges)):
            raise ValueError('Selecciona al menos un contenedor, un códec y un rango de entrada')
        return self


class RoutingSettings(BaseModel):
    model_config = ConfigDict(extra='forbid')
    rules: list[ConversionRule] = Field(default_factory=list, max_length=50)
    fallback: Literal['default', 'skip'] = 'default'

    @model_validator(mode='after')
    def unique_ids(self):
        if len({r.id for r in self.rules}) != len(self.rules):
            raise ValueError('Los identificadores de regla deben ser únicos')
        return self


class FileSelection(BaseModel):
    path: str = Field(max_length=4096)
    sample: bool = False
    perceptual: bool = False
    auto_resolution: bool = False


class IsoSelection(BaseModel):
    model_config = ConfigDict(extra='forbid')
    path: str = Field(max_length=4096)
    fingerprint: str = Field(pattern=r'^[a-f0-9]{64}$')
    playlists: Optional[list[int]] = Field(default=None, min_length=1, max_length=256)
    action: Literal['convert'] = 'convert'


class CalibrationRequest(BaseModel):
    gpu: str = Field(default='auto', max_length=128)


class ComparisonRequest(BaseModel):
    path: str = Field(max_length=4096)
    start: float = Field(ge=0, allow_inf_nan=False)
    duration: int = Field(default=15, ge=3, le=45)
    profiles: list[Settings] = Field(min_length=1, max_length=1)


@app.exception_handler(ValueError)
async def value_error(request, exc):
    return JSONResponse({'detail': str(exc)}, status_code=409)


def editable_settings(settings):
    """The profile as the form sends it back, without the values the server keeps for itself."""
    return {key: value for key, value in settings.items() if not key.startswith('_')}


@app.get('/api/state')
def state(request: Request):
    e = request.app.state.engine
    return {'user': request.state.user, 'admins': request.app.state.admins.names(),
            'settings': editable_settings(e.settings), 'routing': e.routing, 'perceptual_available': perceptual.available(), 'calibration':e.calibration_snapshot(), 'gpu': {**e.gpu, 'checking': e.checking_gpu, 'hardware': hardware.snapshot(), 'device': media.DEVICE, 'processes': hardware.sample_processes(e.process_snapshot())}, 'gpu_slots': e.gpu_slots(), 'disabled_gpus': e.control['disabled_gpus'], 'queue': e.queue_snapshot(), 'jobs': e.jobs(), 'job_counts': e.job_counts(), 'ai_configured': metadata.configured(e.providers),
            'scan': e.scan_status, 'performance': {'live': e.performance_snapshot(), 'system': hardware.system_snapshot(), 'sampled_at': time.time()},
            'ai': {key: metadata.configuration(e.providers)[key] for key in ('model', 'base')},
            'telegram': telegram.status(e), 'catalog_configured': catalog.configured(), 'library_summary': library.summary(library.entries(e)),
            'paths': {'input': os.getenv('INPUT_LABEL') or str(e.source), 'output': os.getenv('OUTPUT_LABEL') or str(e.destination)}, 'version': app.version}


@app.put('/api/settings')
def settings(value: Settings, request: Request):
    return editable_settings(request.app.state.engine.configure(value.model_dump()))


class AutomaticMode(BaseModel):
    model_config = ConfigDict(extra='forbid')
    automatic: bool


@app.put('/api/automatic')
def automatic_mode(value: AutomaticMode, request: Request):
    e = request.app.state.engine
    with e.lock:
        if value.automatic:
            e.require_gpu()
        updates = {'automatic': value.automatic}
        if value.automatic:
            updates['_catalog_language'] = catalogue_language(request)
        return {'automatic': e.configure(updates)['automatic']}


@app.put('/api/rules')
def rules(value: RoutingSettings, request: Request):
    return request.app.state.engine.configure_rules(value.model_dump())


@app.get('/api/files')
def files(request: Request):
    return request.app.state.engine.files()


@app.get('/api/files/stream')
def stream_files(request: Request):
    e = request.app.state.engine
    return StreamingResponse(
        (json.dumps(event, ensure_ascii=False) + '\n' for event in e.file_inventory()),
        media_type='application/x-ndjson', headers={'X-Accel-Buffering': 'no'})


@app.get('/api/iso')
def inspect_iso(path: str, request: Request):
    return request.app.state.engine.inspect_iso(path)


@app.post('/api/iso')
def enqueue_iso(value: IsoSelection, request: Request):
    return {'ids': request.app.state.engine.enqueue_iso(
        value.path, value.fingerprint, value.playlists, value.action, language=catalogue_language(request))}


@app.post('/api/scan')
def scan(request: Request):
    return request.app.state.engine.scan(language=catalogue_language(request))


@app.get('/api/jobs/page')
def jobs_page(request: Request, tab: Literal['active', 'completed', 'failed', 'skipped'] = 'active', page: int = 1):
    e = request.app.state.engine
    result = e.job_page(tab, page)
    if tab == 'completed':
        for job in result['items']:
            job['artwork'] = library.history_artwork(e, job)
    return result


@app.get('/api/jobs/completed')
def completed_jobs(request: Request, page: int = 1):
    return jobs_page(request, 'completed', page)


@app.post('/api/jobs')
def enqueue(value: FileSelection, request: Request):
    return {'id': request.app.state.engine.enqueue(value.path, sample=value.sample, retry_existing=True,
                                                    optimize=value.perceptual, auto_resolution=value.auto_resolution,
                                                    language=catalogue_language(request))}


@app.post('/api/jobs/{ident}/{action}')
def action(ident: str, action: Literal['cancel', 'retry', 'reconvert'], request: Request):
    engine = request.app.state.engine
    getattr(engine, action)(ident)
    return {'ok': True}


@app.post('/api/queue/pause')
def pause_queue(request: Request):
    request.app.state.engine.pause(True)
    return {'paused': True}


@app.post('/api/queue/resume')
def resume_queue(request: Request):
    request.app.state.engine.pause(False)
    return {'paused': False}


@app.post('/api/queue/cancel')
def cancel_queue(request: Request):
    return {'cancelled': request.app.state.engine.cancel_queued()}


@app.post('/api/queue/retry')
def retry_queue(request: Request):
    return {'retried': request.app.state.engine.retry_failed()}


@app.post('/api/queue/restore')
def restore_queue(request: Request):
    return {'restored': request.app.state.engine.restore_cancelled()}


@app.get('/api/preview-source')
def preview_source(path: str, request: Request):
    return request.app.state.engine.preview_source(path)


@app.post('/api/previews')
def create_comparison(value: ComparisonRequest, request: Request):
    e = request.app.state.engine
    group = e.enqueue_comparison(value.path, value.start, value.duration, [p.model_dump() for p in value.profiles])
    return e.comparison(group)


@app.get('/api/previews/{group}')
def preview_comparison(group: str, request: Request):
    return request.app.state.engine.comparison(group)


@app.delete('/api/previews/{group}')
def discard_comparison(group: str, request: Request):
    request.app.state.engine.discard_comparison(group)
    return {'ok': True}


@app.post('/api/previews/{ident}/apply')
def apply_comparison(ident: str, request: Request):
    return {'id': request.app.state.engine.enqueue_from_preview(ident)}


@app.get('/api/previews/{ident}/frame/{index}')
def preview_frame(ident: str, index: int, request: Request):
    e, job = completed_job(request, ident)
    if index not in (0, 1, 2):
        raise HTTPException(404, 'Fotograma no disponible')
    path = (e.data / 'previews' / ident / f'{index}.png').resolve()
    if (e.data / 'previews') not in path.parents or not path.is_file():
        raise HTTPException(404, 'Fotograma no disponible')
    return FileResponse(path, media_type='image/png')


@app.get('/api/previews/{ident}/video')
def preview_video(ident: str, request: Request):
    e, job = completed_job(request, ident)
    path = Path(job['output']).resolve()
    if e.destination not in path.parents or not path.is_file():
        raise HTTPException(404, 'Muestra no disponible')
    with e.lock:
        row = e.db.execute("SELECT kind,settings FROM jobs WHERE id=?", (ident,)).fetchone()
    if row['kind'] != 'sample' or not json.loads(row['settings']).get('preview_group'):
        raise HTTPException(404, 'Muestra no disponible')
    playback = e.data / 'previews' / ident / 'playback.mp4'
    if playback.is_file():
        path = playback
    return FileResponse(path, media_type='video/mp4' if path.suffix.lower() == '.mp4' else 'video/x-matroska')


def original_preview(request, ident, filename):
    e, job = completed_job(request, ident)
    with e.lock:
        row = e.db.execute("SELECT kind,settings FROM jobs WHERE id=?", (ident,)).fetchone()
    if row['kind'] != 'sample' or not json.loads(row['settings']).get('preview_reference'):
        raise HTTPException(404, 'Referencia no disponible')
    path = (e.data / 'previews' / ident / 'original' / filename).resolve()
    if (e.data / 'previews') not in path.parents or not path.is_file():
        raise HTTPException(404, 'Referencia no disponible')
    return path, job


@app.get('/api/previews/{ident}/original/download')
def download_original_preview(ident: str, request: Request):
    path, job = original_preview(request, ident, 'original.mkv')
    return FileResponse(path, filename=Path(job['source']).stem + '_referencia.mkv', media_type='video/x-matroska')


@app.get('/api/previews/{ident}/original/video')
def original_preview_video(ident: str, request: Request):
    path, _ = original_preview(request, ident, 'playback.mp4')
    return FileResponse(path, media_type='video/mp4')


@app.get('/api/previews/{ident}/original/frame/{index}')
def original_preview_frame(ident: str, index: int, request: Request):
    if index not in (0, 1, 2):
        raise HTTPException(404)
    path, _ = original_preview(request, ident, f'{index}.png')
    return FileResponse(path, media_type='image/png')


class GpuAvailability(BaseModel):
    model_config = ConfigDict(extra='forbid')
    gpu_id: GpuId
    enabled: bool


@app.put('/api/gpu/enabled')
def gpu_enabled(value: GpuAvailability, request: Request):
    return {'disabled_gpus': request.app.state.engine.enable_gpu(value.gpu_id, value.enabled)}


@app.get('/api/gpu/calibration')
def gpu_calibration(request: Request):
    return request.app.state.engine.calibration_snapshot()


@app.post('/api/gpu/calibrate')
def calibrate_gpu(value: CalibrationRequest, request: Request):
    return request.app.state.engine.start_calibration(value.gpu)


@app.post('/api/gpu/calibration/cancel')
def cancel_gpu_calibration(request: Request):
    return request.app.state.engine.cancel_calibration()


@app.get('/api/gpu/check')
def gpu_check(request: Request):
    return request.app.state.engine.gpu_check_snapshot()


@app.post('/api/gpu/recheck')
def recheck(request: Request):
    e = request.app.state.engine
    return e.recheck_gpu()


def completed_job(request, ident):
    e = request.app.state.engine
    with e.lock:
        row = e.db.execute('SELECT id,source,state,output,kind,info,settings,output_size FROM jobs WHERE id=?', (ident,)).fetchone()
    job = dict(row) if row else None
    if not job or job['state'] != 'completed':
        raise ValueError('Selecciona una conversión completada')
    return e, job


class CatalogSearch(BaseModel):
    query: str = Field(min_length=1, max_length=250)
    media_type: Literal['movie', 'tv'] = 'movie'
    year: Optional[int] = Field(default=None, ge=1870, le=2100)
    use_ai: bool = False


class CatalogMatch(BaseModel):
    id: int = Field(gt=0)
    media_type: Literal['movie', 'tv']
    season: Optional[int] = Field(default=None, ge=0, le=999)
    episode: Optional[int] = Field(default=None, ge=1, le=9999)


@app.get('/api/library')
def processed(request: Request):
    if request.query_params.get('refresh') == 'true':
        request.app.state.engine.library_local_cache.clear()
    e=request.app.state.engine
    if catalog.configured() and e.settings.get('metadata_mode')=='automatic' and e.catalog_refresh['state']=='idle':
        library.start_catalog_refresh(e, language=catalogue_language(request))
    items = library.entries(e, language=catalogue_language(request))
    return {'items': items, 'summary': library.summary(items), 'catalog_refresh':dict(request.app.state.engine.catalog_refresh)}


@app.post('/api/library/identify')
def identify_library(request: Request):
    return library.start_catalog_refresh(request.app.state.engine, language=catalogue_language(request))


@app.get('/api/library/{ident}')
def processed_detail(ident: str, request: Request):
    e, job = completed_job(request, ident)
    if job.get('kind') == 'sample':
        raise HTTPException(404)
    items = library.entries(e, source=job['source'], language=catalogue_language(request))
    for item in items:
        if item['id'] == ident or any(v['id'] == ident for v in item['versions']):
            return item
    raise HTTPException(404)


@app.get('/api/library/{ident}/cached-artwork')
def cached_library_artwork(ident: str, request: Request):
    e, job = completed_job(request, ident)
    path = library.cached_artwork(e, job)
    if not path:
        raise HTTPException(404)
    return FileResponse(path)


@app.get('/api/library/{ident}/bitrate')
def processed_bitrate(ident: str, request: Request):
    return library.video_bitrates(request.app.state.engine, ident)


@app.get('/api/library/{ident}/artwork')
def artwork(ident: str, request: Request):
    import re
    if not re.fullmatch(r'[a-f0-9]{32}', ident):
        raise HTTPException(404)
    e, job = completed_job(request, ident)
    path = library.ensure_artwork(e, job)
    if not path:
        raise HTTPException(404)
    return FileResponse(path)


@app.get('/api/library/{ident}/image/{kind}')
def library_image(ident: str, kind: Literal['backdrop','still','season'], request: Request):
    e, job = completed_job(request, ident)
    import re
    if not re.fullmatch(r'[a-f0-9]{32}', ident):
        raise HTTPException(404)
    path = library.image_file(e,job,kind)
    if not path:
        raise HTTPException(404)
    return FileResponse(path)


@app.get('/api/library/{ident}/cast/{index}')
def library_cast_image(ident: str, index: int, request: Request):
    e,job=completed_job(request,ident)
    if job.get('kind')=='sample':
        raise HTTPException(404)
    path=library.cast_image(e,job,index)
    if not path:
        raise HTTPException(404)
    return FileResponse(path)


@app.post('/api/library/{ident}/search')
def catalog_search(ident: str, value: CatalogSearch, request: Request):
    e, job = completed_job(request, ident)
    query, year = value.query, value.year
    if value.use_ai:
        if not e.settings['metadata']:
            raise ValueError('Activa el asistente IA en Ajustes')
        suggestion = metadata.suggest(Path(job['source']).name, e.providers)
        query, year = suggestion['title'], suggestion['year']
    return {'query': query, 'results': catalog.search(query, value.media_type, year, language=catalogue_language(request))}


@app.post('/api/library/{ident}/match')
def catalog_match(ident: str, value: CatalogMatch, request: Request):
    if value.media_type == 'tv' and (value.season is None or value.episode is None):
        raise ValueError('Indica temporada y episodio para identificar un capítulo')
    e, job = completed_job(request, ident)
    return library.match(e, job, value.id, value.media_type, value.season, value.episode,
                         language=catalogue_language(request))


class PersonalMetadata(BaseModel):
    title: str = Field(min_length=1,max_length=250)
    year: Optional[int] = Field(default=None,ge=1870,le=2100)


@app.post('/api/library/{ident}/personal')
def personal_metadata(ident: str, value: PersonalMetadata, request: Request):
    e, job = completed_job(request,ident)
    return library.mark_personal(e,job,value.title,value.year)


@app.post('/api/library/{ident}/organize')
def organize_output(ident: str, request: Request):
    e, job = completed_job(request,ident)
    return library.organize(e,job)


@app.post('/api/library/{ident}/export')
def catalog_export(ident: str, request: Request):
    e, job = completed_job(request, ident)
    try:
        return library.export(e, job)
    except FileExistsError:
        raise ValueError('Ya existe un NFO junto al vídeo. No se sobrescribirá.')


class CatalogKey(BaseModel):
    key: str = Field(min_length=16, max_length=512, pattern=r'^[A-Za-z0-9._-]+$')


@app.put('/api/providers/catalog')
def catalog_key(value: CatalogKey, request: Request):
    e = request.app.state.engine
    # Never return credentials. Keep the private file out of the media folders.
    with e.lock:
        providers.save(e, 'tmdb_key', value.key)
        os.environ.pop('TMDB_ACCESS_TOKEN', None)
        os.environ['TMDB_API_KEY'] = value.key
    return {'configured': True}


@app.get('/api/library/{ident}/video')
def processed_video(ident: str, request: Request):
    e, job = completed_job(request, ident)
    path = Path(job['output']).resolve()
    if e.destination not in path.parents or not path.is_file():
        raise HTTPException(404, 'Salida no disponible')
    return FileResponse(path, media_type='video/mp4' if path.suffix.lower() == '.mp4' else 'video/x-matroska', filename=path.name)


class AIConnection(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    base: str = Field(max_length=400)
    key: str = Field(default='', max_length=512, pattern=r'^[!-~]*$')


class AIProvider(AIConnection):
    model: str = Field(min_length=1, max_length=metadata.MODEL_ID_LIMIT, pattern=metadata.MODEL_ID)


class TelegramProvider(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    token: str = Field(default='', max_length=150, pattern=r'^(?:[0-9]+:[A-Za-z0-9_-]{20,100})?$')
    chat_id: str = Field(max_length=80, pattern=r'^(?:-?[0-9]+|@[A-Za-z0-9_]{5,})$')
    enabled: bool = False
    completed: bool = True
    incidents: bool = True
    review: bool = True


def ai_connection(value: AIConnection, e: Engine):
    base = value.base.rstrip('/')
    try:
        parts = urlsplit(base)
        valid = parts.scheme == 'https' and parts.hostname and not (
            parts.username or parts.password or parts.query or parts.fragment or any(c.isspace() for c in base))
    except ValueError:
        valid = False
    if not valid:
        raise ValueError('Introduce la URL HTTPS del proveedor de IA')
    with e.lock:
        current = metadata.configuration(e.providers)
        key = value.key or (current['key'] if current['base'].rstrip('/') == base else '')
        if not key:
            raise ValueError('Introduce la clave del proveedor de IA')
    return base, key


@app.post('/api/providers/ai/models')
def ai_models(value: AIConnection, request: Request):
    base, key = ai_connection(value, request.app.state.engine)
    try:
        return {'models': metadata.list_models(base, key)}
    except (OSError, ValueError, http.client.HTTPException) as exc:
        raise HTTPException(502, 'No se pudo consultar la lista de modelos') from exc


@app.put('/api/providers/ai')
def ai_provider(value: AIProvider, request: Request):
    e = request.app.state.engine
    with e.lock:
        base, key = ai_connection(value, e)
        providers.save(e, 'ai', {'base': base, 'model': value.model, 'key': key})
    return {'configured': True}


@app.put('/api/providers/telegram')
def telegram_provider(value: TelegramProvider, request: Request):
    e = request.app.state.engine
    with e.lock:
        previous = e.providers.get('telegram', {})
        token = value.token or previous.get('token')
        if not token:
            raise ValueError('Introduce el token del bot de Telegram')
        if value.enabled and not (value.completed or value.incidents or value.review):
            raise ValueError('Selecciona al menos un tipo de aviso')
        changed = previous.get('chat_id') != value.chat_id or previous.get('token') != token
        welcomed = not changed and previous.get('welcomed', previous.get('enabled', False))
        providers.save(e, 'telegram', {**value.model_dump(), 'token': token, 'welcomed': welcomed or value.enabled})
        if not value.enabled or changed:
            e.db.execute("UPDATE telegram_outbox SET status='filtered' WHERE status='pending'")
        if value.enabled and not welcomed:
            telegram.queue_welcome(e, catalogue_language(request))
        if not value.enabled or changed or not welcomed:
            e.db.commit()
    return telegram.status(e)


@app.post('/api/providers/telegram/test')
def telegram_test(request: Request):
    config = request.app.state.engine.providers.get('telegram')
    if not config:
        raise ValueError('Guarda primero el bot y el chat de Telegram')
    photo = telegram.welcome(config, catalogue_language(request))
    return {'ok': True, 'photo': photo}


@app.post('/api/providers/ai/test')
def ai_test(request: Request):
    metadata.suggest('The Matrix (1999).mkv', request.app.state.engine.providers)
    return {'ok': True}


@app.post('/api/providers/test')
def providers_test(request: Request):
    result = {'catalog': {'configured': catalog.configured()}, 'ai': {'configured': metadata.configured(request.app.state.engine.providers)}}
    if catalog.configured():
        try:
            catalog.get('configuration')
            result['catalog']['ok'] = True
        except ValueError as exc:
            result['catalog'].update(ok=False, detail=str(exc))
    if result['ai']['configured'] and request.query_params.get('catalog_only') != '1':
        try:
            ai_test(request)
            result['ai']['ok'] = True
        except ValueError as exc:
            result['ai'].update(ok=False, detail=str(exc))
    return result


app.mount('/',  StaticFiles(directory=str(ROOT / 'static'), html=True), name='ui')
