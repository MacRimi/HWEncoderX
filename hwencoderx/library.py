"""Processed media, separate from job attempts and sample encodes."""
import json
import hashlib
import os
import re
import tempfile
import threading
import subprocess
import time
import unicodedata
from pathlib import Path
from . import catalog, media, metadata, local_metadata, storage

_THUMBNAIL_SLOTS = threading.BoundedSemaphore(2)


def initialize(e):
    e.db.execute('CREATE TABLE IF NOT EXISTS library (job_id TEXT PRIMARY KEY, metadata TEXT, status TEXT, updated REAL)')
    e.db.execute('CREATE TABLE IF NOT EXISTS localized_catalog (key TEXT PRIMARY KEY, metadata TEXT)')
    e.db.commit()
    (e.data / 'artwork').mkdir(exist_ok=True)
    e.library_local_cache = {}
    e.pending_locales = {}
    e.locale_retry = {}
    e.locale_worker = None
    e.catalog_refresh = {'state':'idle','total':0,'completed':0,'matched':0}


def metadata_for(e, job, record=None):
    if record is None:
        with e.lock:
            record = e.db.execute('SELECT * FROM library WHERE job_id=?', (job['id'],)).fetchone()
    inferred = catalog.identify(job['source'])
    settings = job.get('settings') or {}
    if isinstance(settings, str):
        settings = json.loads(settings)
    disc = settings.get('_iso')
    if disc and disc.get('metadata'):
        inferred = dict(disc['metadata'])
        if inferred['media_type'] == 'tv' and inferred.get('episode') is None:
            inferred['title'] += f" · Título {disc['playlist']:05d}"
    elif disc and disc['multiple']:
        inferred.update(title=f"{inferred['title']} · Título {disc['playlist']:05d}",
                        media_type='tv', season=None, episode=None)
    status = record['status'] if record else 'unmatched'
    value = {**inferred, **(json.loads(record['metadata']) if record and status != 'unmatched' else {})}
    if status == 'unmatched':
        local, _ = local_metadata.inspect(e, job, inferred)
        if local.get('title'):
            value.update(local)
            status = 'matched'
    if status == 'matched' and value.get('category') != 'documentary':
        value['category'] = catalog.category({**value,'category':None},job['source'])
    elif status == 'personal':
        value['category'] = 'personal'
    return value,status


def output_file(e, job):
    if not job.get('output'):
        raise ValueError('Salida no disponible')
    output = Path(job['output']).resolve()
    if e.destination not in output.parents or not output.is_file():
        raise ValueError('Salida no disponible')
    return output


def ensure_artwork(e, job):
    ident = job['id']
    if job.get('kind') == 'sample' or not re.fullmatch(r'[a-f0-9]{32}',ident):
        return None
    _, local_art = local_metadata.inspect(e, job, catalog.identify(job['source']))
    if local_art.get('poster'):
        return local_art['poster']
    image = e.data/'artwork'/(ident+'.jpg')
    if image.is_file():
        return image
    if not _THUMBNAIL_SLOTS.acquire(timeout=5):
        return None
    try:
        if image.is_file():
            return image
        output = output_file(e,job)
        value,status = metadata_for(e,job)
        if status=='matched' and catalog.download_poster(value,image):
            return image
        info = job.get('info') or {}
        if isinstance(info,str):
            info = json.loads(info)
        final = info.get('output') or info
        target_hdr = final.get('hdr','SDR')
        duration = final.get('duration') or info.get('duration') or 5
        offset = min(60,max(0,duration*.20))
        thumbnail_filter = 'scale=640:-2'
        if target_hdr != 'SDR':
            thumbnail_filter = 'zscale=transfer=linear:npl=100,format=gbrpf32le,tonemap=hable:desat=0,zscale=primaries=bt709:transfer=bt709:matrix=bt709:range=limited,format=yuv420p,scale=640:-2'
        with tempfile.TemporaryDirectory(dir=e.data/'artwork') as tmp:
            target = Path(tmp)/'frame.jpg'
            result = subprocess.run([media.FFMPEG,'-hide_banner','-v','error','-nostdin','-n','-ss',str(offset),
                                      '-i',str(output),'-map','0:v:0','-frames:v','1','-vf',thumbnail_filter,
                                      '-threads','1',str(target)],timeout=25,capture_output=True)
            if result.returncode==0 and target.is_file():
                try:
                    storage.place(target,image)
                except FileExistsError:
                    pass
    except (OSError,ValueError,subprocess.TimeoutExpired):
        pass
    finally:
        _THUMBNAIL_SLOTS.release()
    return image if image.is_file() else None


def record(e, ident):
    with e.lock:
        row = e.db.execute('SELECT * FROM jobs WHERE id=?', (ident,)).fetchone()
        if not row or row['state'] != 'completed' or row['kind'] == 'sample':
            return
        job = dict(row)
        settings = json.loads(job['settings'])
        disc = settings.get('_iso', {})
        value = disc.get('metadata') or catalog.identify(job['source'])
        confirmed = value.get('provider') == 'TMDB' and (value['media_type'] == 'movie' or value.get('episode') is not None)
        e.db.execute('INSERT OR IGNORE INTO library VALUES (?,?,?,?)',
                     (ident, json.dumps(value), 'matched' if confirmed else 'unmatched', time.time()))
        e.db.commit()
    value,status=metadata_for(e,job)
    if status=='matched' and value.get('provider')=='NFO':
        with e.lock:
            e.db.execute("UPDATE library SET metadata=?,status='matched',updated=? WHERE job_id=? AND status='unmatched'",(json.dumps(value),time.time(),ident))
            e.db.commit()
    elif not disc and e.settings.get('metadata_mode') == 'automatic' and catalog.configured() and value.get('category') != 'personal':
        if automatic_match(e,job,value,language=settings.get('_catalog_language')):
            status = 'matched'
    ensure_artwork(e,job)
    if status == 'matched':
        apply_output(e, job)


def image_url(e, job, value, local_art, kind):
    if local_art.get(kind) or (e.data/'artwork'/(job['id']+'-'+kind+'.jpg')).is_file() or value.get(kind+'_poster_path' if kind=='season' else kind+'_path'):
        return '/api/library/'+job['id']+'/image/'+kind
    return None


def image_file(e, job, kind):
    _, local_art = local_metadata.inspect(e,job,catalog.identify(job['source']))
    if local_art.get(kind):
        return local_art[kind]
    target = e.data/'artwork'/(job['id']+'-'+kind+'.jpg')
    if target.is_file():
        return target
    value,_ = metadata_for(e,job)
    remote = value.get('season_poster_path' if kind=='season' else kind+'_path')
    if remote and catalog.download_image(remote,target,'w780' if kind=='backdrop' else 'w500'):
        return target
    return None


def cast_image(e, job, index):
    value,_=metadata_for(e,job)
    cast=value.get('cast',[])
    if not 0<=index<len(cast):
        return None
    path=cast[index].get('profile_path')
    if not isinstance(path,str) or not re.fullmatch(r'/[A-Za-z0-9_-]+\.(jpg|png)',path):
        return None
    target=e.data/'artwork'/('actor-'+hashlib.sha256(path.encode()).hexdigest()+'.jpg')
    if target.is_file() or catalog.download_image(path,target,'w185'):
        return target
    return None


def cached_artwork(e, job):
    """List thumbnails only from existing local or cached artwork."""
    ident = job['id']
    if job.get('kind') == 'sample' or not re.fullmatch(r'[a-f0-9]{32}', ident):
        return None
    _, local_art = local_metadata.inspect(e, job, catalog.identify(job['source']))
    for path in (local_art.get('still'), e.data/'artwork'/(ident+'-still.jpg'),
                 local_art.get('poster'), e.data/'artwork'/(ident+'.jpg')):
        if path and path.is_file():
            return path
    return None


def history_artwork(e, job):
    path = cached_artwork(e, job)
    if path:
        try:
            return f"/api/library/{job['id']}/cached-artwork?v={path.stat().st_mtime_ns}"
        except OSError:
            pass
    return None


def localized_details(e, value, language):
    """Keep translated display fields separate from the confirmed match and file paths."""
    if value.get('provider') != 'TMDB' or not value.get('tmdb_id') or value.get('catalog_language', 'es-ES') == language:
        return value
    identity = (value['tmdb_id'], value['media_type'], value.get('season'), value.get('episode'))
    key = json.dumps([*identity, language, catalog.CATALOG_REVISION])
    with e.lock:
        row = e.db.execute('SELECT metadata FROM localized_catalog WHERE key=?', (key,)).fetchone()
        if row:
            return {**value, **json.loads(row[0])}
        if not catalog.configured() or e.stop.is_set() or e.locale_retry.get(key, 0) > time.monotonic():
            return value
        e.pending_locales[key] = (identity, language)
        if e.locale_worker is None:
            e.locale_worker = threading.Thread(target=load_locales, args=(e,), daemon=True)
            e.worker_threads.add(e.locale_worker)
            e.locale_worker.start()
    return value


def load_locales(e):
    while True:
        with e.lock:
            if not e.pending_locales or e.stop.is_set():
                e.worker_threads.discard(threading.current_thread())
                e.locale_worker = None
                return
            key, (identity, language) = next(iter(e.pending_locales.items()))
        try:
            localized = catalog.details(*identity, language=language)
            fields = ('title', 'plot', 'tagline', 'genres', 'episode_title', 'series_plot', 'season_title',
                      'catalog_language', 'trailer_url', 'episode_trailer_url')
            translated = {field: localized[field] for field in fields if localized.get(field)}
            with e.lock:
                e.db.execute('INSERT OR REPLACE INTO localized_catalog VALUES (?,?)', (key, json.dumps(translated)))
                e.db.commit()
                e.locale_retry.pop(key, None)
        except (ValueError, KeyError, TypeError, OSError, AttributeError):
            with e.lock:
                e.locale_retry[key] = time.monotonic() + 300
        finally:
            with e.lock:
                e.pending_locales.pop(key, None)


def entries(e, source=None, *, language=None):
    with e.lock:
        if source is None:
            rows = e.db.execute('SELECT * FROM library')
        else:
            rows = e.db.execute('SELECT library.* FROM library JOIN jobs ON jobs.id=library.job_id WHERE jobs.source=?', (source,))
        records = {r['job_id']: dict(r) for r in rows}
    grouped = {}
    for j in e.jobs(limit=1000000, source=source):
        if j['state'] != 'completed' or j.get('kind') == 'sample':
            continue
        rec = records.get(j['id'])
        meta,status = metadata_for(e,j,rec)
        if language and status == 'matched':
            meta = localized_details(e, meta, catalog.locale(language))
        _, local_art = local_metadata.inspect(e,j,catalog.identify(j['source']))
        key = (j['source'], j['settings'].get('_iso', {}).get('playlist'))
        output = Path(j['output']) if j.get('output') else None
        available = bool(output and e.destination in output.resolve().parents and output.is_file())
        item = {**j, 'metadata': meta, 'metadata_status': status,
                'available': available, 'artwork': '/api/library/' + j['id'] + '/artwork?v=' + str(int(rec['updated'] * 1000) if rec else 0) if available or (e.data/'artwork'/(j['id']+'.jpg')).is_file() else None,
                'has_poster': bool(local_art.get('poster') or meta.get('poster_path')),
                'backdrop': image_url(e,j,meta,local_art,'backdrop'),
                'still': image_url(e,j,meta,local_art,'still'),
                'season_artwork': image_url(e,j,meta,local_art,'season'),
                'reduction': j['input_size'] - j['output_size'] if j.get('kind') != 'sample' else None,
                'reduction_percent': round((1-j['output_size']/j['input_size'])*100, 1) if j['input_size'] and j.get('kind') != 'sample' else None}
        if key in grouped:
            grouped[key]['versions'].append(item)
        else:
            item['versions'] = []
            grouped[key] = item
    result = []
    for group in grouped.values():
        versions = [{k: v for k, v in item.items() if k != 'versions'} for item in [group, *group['versions']]]
        index = next((n for n, item in enumerate(versions) if item['available']), 0)
        current = versions.pop(index)
        current['versions'] = versions
        result.append(current)
    return result


def summary(items):
    # One latest existing full output per source. Samples and retries never inflate savings.
    full = []
    for item in items:
        if item.get('kind') == 'sample':
            continue
        candidate = next((v for v in [item, *item.get('versions', [])] if v['available']), None)
        if candidate:
            full.append(candidate)
    return {'count': len(full), 'input_bytes': sum(i['input_size'] for i in full),
            'output_bytes': sum(i['output_size'] for i in full),
            'reduction_bytes': sum(i['reduction'] for i in full),
            'originals_policy': 'preserved', 'freed_bytes': 0}


def match(e, job, ident, media_type, season=None, episode=None, *, automatic=False, refresh=False, language=None):
    if job.get('kind') == 'sample':
        raise ValueError('Las muestras no forman parte de la biblioteca')
    value = catalog.details(ident, media_type, season, episode, language=language)
    metadata.validate(value)
    old={}
    with e.lock:
        if automatic or refresh:
            current=e.db.execute('SELECT status,metadata FROM library WHERE job_id=?',(job['id'],)).fetchone()
            if automatic and current and current['status'] in ('matched','personal'):
                return None
            if refresh:
                if not current or current['status']!='matched':
                    return None
                old=json.loads(current['metadata'])
                if (old.get('tmdb_id'),old.get('media_type'),old.get('season'),old.get('episode'))!=(ident,media_type,season,episode):
                    return None
        e.db.execute('INSERT OR REPLACE INTO library VALUES (?,?,?,?)',
                     (job['id'], json.dumps(value), 'matched', time.time()))
        e.db.commit()
    poster=e.data/'artwork'/(job['id']+'.jpg')
    if not refresh or not poster.is_file() or old.get('poster_path')!=value.get('poster_path'):
        catalog.download_poster(value,poster)
    for name in ('backdrop','still','season'):
        destination = e.data/'artwork'/(job['id']+'-'+name+'.jpg')
        field='season_poster_path' if name=='season' else name+'_path'
        remote=value.get(field)
        if refresh and destination.is_file() and old.get(field)==remote:
            continue
        if remote:
            catalog.download_image(remote,destination,'w780' if name=='backdrop' else 'w500')
        else:
            destination.unlink(missing_ok=True)
    if not refresh and not automatic:
        apply_output(e, job)
    return value


def mark_personal(e, job, title, year):
    if job.get('kind') == 'sample':
        raise ValueError('Las muestras no forman parte de la biblioteca')
    value = {**metadata.validate({'title':title,'year':year}), 'media_type':'movie','category':'personal'}
    old,status=metadata_for(e,job)
    with e.lock:
        e.db.execute('INSERT OR REPLACE INTO library VALUES (?,?,?,?)',
                     (job['id'],json.dumps(value),'personal',time.time()))
        e.db.commit()
    if status=='matched':
        for suffix in ('','-backdrop','-still','-season'):
            (e.data/'artwork'/(job['id']+suffix+'.jpg')).unlink(missing_ok=True)
    ensure_artwork(e,job)
    return value


def copy_artwork(source, target):
    if source and source.is_file():
        try:
            with target.open('xb') as handle:
                handle.write(source.read_bytes())
        except FileExistsError:
            pass


def export(e, job, organized=False):
    if job.get('kind') == 'sample':
        raise ValueError('Las muestras no forman parte de la biblioteca')
    value,status=metadata_for(e,job)
    if status!='matched' and value.get('category')!='personal':
        raise ValueError('Identifica primero el archivo con un catálogo')
    output=output_file(e,job)
    nfo=metadata.write_nfo(output,value)
    poster=ensure_artwork(e,job)
    episode=value.get('media_type')=='tv' and value.get('episode') is not None
    if episode:
        still=image_file(e,job,'still')
        copy_artwork(still,output.with_name(output.stem+'-thumb.jpg'))
    else:
        copy_artwork(poster,output.with_name('poster.jpg' if organized else output.stem+'-poster.jpg'))
        copy_artwork(image_file(e,job,'backdrop'),output.with_name('fanart.jpg' if organized else output.stem+'-fanart.jpg'))
    return {'file':nfo}


def apply_output(e, job):
    if e.settings.get('metadata_output') != 'organize':
        return
    try:
        organize(e, job)
    except FileExistsError:
        # Keep a pre-existing, possibly hand-edited NFO.
        return
    except (OSError, ValueError):
        e.update(job['id'], detail='Conversión verificada · Revisa la exportación de metadatos')


def safe_name(name, max_bytes=150):
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', ' ', str(name))
    name = re.sub(r'\s+', ' ', name).strip(' .')
    return name.encode('utf-8')[:max_bytes].decode('utf-8','ignore').rstrip(' .') or 'Vídeo'


def organized_destination(e, job, value):
    current=output_file(e,job)
    name=safe_name(value['title'])+(f" ({value['year']})" if value.get('year') else '')
    category=value.get('category') or catalog.category(value)
    is_episode=value.get('media_type')=='tv' and value.get('season') is not None and value.get('episode') is not None
    if is_episode:
        root=e.destination/('Documentales/Series' if category=='documentary' else 'Series')
        settings = job.get('settings') or {}
        if isinstance(settings, str):
            settings = json.loads(settings)
        label = 'Temporada' if settings.get('_iso') else 'Season'
        folder=root/name/f"{label} {int(value['season']):02d}"
        stem=f"{name} S{int(value['season']):02d}E{int(value['episode']):02d}"
        if value.get('episode_title'):
            stem+=' - '+safe_name(value['episode_title'])
    else:
        root=e.destination/('Vídeos personales' if category=='personal' else 'Documentales/Películas' if category=='documentary' else 'Películas')
        folder=root/name
        stem=name
    stem=safe_name(stem,210)
    if e.destination not in folder.resolve().parents:
        raise ValueError('Destino de biblioteca no permitido')
    if current.parent==folder.resolve() and (current.stem==stem or current.stem.startswith(stem+' - ')):
        return current
    return folder/(stem+current.suffix)


def organize(e, job):
    """Organize a selected completed output without overwriting media or originals."""
    if job.get('kind')=='sample':
        raise ValueError('Las muestras no forman parte de la biblioteca')
    value,status=metadata_for(e,job)
    with e.lock:
        current_row=e.db.execute("SELECT id,output,source,kind,state,output_size FROM jobs WHERE id=? AND state='completed' AND kind='full'",(job['id'],)).fetchone()
        if not current_row:
            raise ValueError('Salida no disponible')
        current=output_file(e,dict(current_row))
        if Path(current_row['output']).is_symlink() or current_row['output_size'] and current.stat().st_size != current_row['output_size']:
            raise ValueError('El archivo procesado ha cambiado; revisa la salida.')
        target=organized_destination(e,{**dict(current_row), 'settings': job.get('settings')},value)
        if target!=current:
            target.parent.mkdir(parents=True,exist_ok=True)
            if e.destination not in target.parent.resolve().parents:
                raise ValueError('Destino de biblioteca no permitido')
            base=target
            index=2
            while True:
                try:
                    moved=storage.place(current,target)
                    break
                except FileExistsError:
                    target=base.with_name(f'{base.stem} - Versión {index}{base.suffix}')
                    index+=1
            try:
                if moved:
                    # Without hard links there is one file, so every job that uses it follows the new name.
                    e.db.execute('UPDATE jobs SET output=? WHERE output=?',(str(target),str(current)))
                # Commit the newly linked output before removing the old name.
                e.update(job['id'],output=str(target))
            except Exception:
                if moved:
                    os.replace(target,current)
                else:
                    target.unlink(missing_ok=True)
                raise
            if not e.db.execute("SELECT 1 FROM jobs WHERE id!=? AND output=?", (job['id'],str(current))).fetchone():
                current.unlink(missing_ok=True)
        job={**job,'output':str(target)}
    if status=='matched' or value.get('category')=='personal':
        try:
            export(e,job,organized=True)
        except FileExistsError:
            pass
        if status=='matched' and value.get('media_type')=='tv' and value.get('episode') is not None:
            series_dir=target.parent.parent
            show={**value,'season':None,'episode':None,'plot':value.get('series_plot') or value.get('plot','')}
            try:
                metadata.write_nfo(target,show,path=series_dir/'tvshow.nfo')
            except FileExistsError:
                pass
            copy_artwork(ensure_artwork(e,job),series_dir/'poster.jpg')
            copy_artwork(image_file(e,job,'backdrop'),series_dir/'fanart.jpg')
            copy_artwork(image_file(e,job,'season'),target.parent/'poster.jpg')
    return {'path':str(target.relative_to(e.destination))}


def normalized_title(title):
    return re.sub(r'[^a-z0-9]', '', unicodedata.normalize('NFKD', title or '').encode('ascii', 'ignore').decode().lower())


def candidate_id(value):
    if value.get('category')=='personal':
        return None
    known_id = catalog.find_external(value)
    if known_id:
        return known_id
    if not value.get('year'):
        return None
    title=normalized_title(value['title'])
    candidates = catalog.search(value['title'], value['media_type'], value['year'])
    exact = [c['id'] for c in candidates if title in (normalized_title(c['title']),normalized_title(c.get('original_title')))
             and str(c['year']) == str(value['year'])]
    return exact[0] if len(set(exact))==1 else None


def automatic_match(e, job, value, cache=None, *, language=None):
    try:
        key=(value['media_type'],value['title'],value.get('year'),value.get('tmdb_id'),value.get('tvdb_id'),value.get('imdb_id'))
        if cache is not None and key in cache:
            ident=cache[key]
        else:
            ident=candidate_id(value)
            if cache is not None:
                cache[key]=ident
        if ident:
            return match(e,job,ident,value['media_type'],value.get('season'),value.get('episode'),
                         automatic=True,language=language)
    except ValueError:
        # Identification is optional; user can retry in the library.
        return None
    return None


def start_catalog_refresh(e, *, language=None):
    if not catalog.configured():
        raise ValueError('Configura primero el acceso a TMDB')
    with e.lock:
        if e.catalog_refresh['state']=='running':
            return dict(e.catalog_refresh)
        e.catalog_refresh={'state':'running','total':0,'completed':0,'matched':0}
        worker=threading.Thread(target=refresh_catalog,args=(e,language),daemon=True)
        e.worker_threads.add(worker)
        worker.start()
        return dict(e.catalog_refresh)


def refresh_catalog(e, language=None):
    try:
        items=[i for i in entries(e) if i['available'] and (
            i['metadata_status']=='unmatched' and i['metadata']['category']!='personal' or
            i['metadata_status']=='matched' and i['metadata'].get('provider')=='TMDB'
            and i['metadata'].get('tmdb_id') and i['metadata'].get('catalog_revision',0)<catalog.CATALOG_REVISION
        )]
        with e.lock:
            e.catalog_refresh['total']=len(items)
        if items:
            catalog.get('configuration')
        cache={}
        for item in items:
            if e.stop.is_set():
                break
            value=item['metadata']
            if item['metadata_status']=='matched':
                try:
                    found=match(e,item,value['tmdb_id'],value['media_type'],value.get('season'),value.get('episode'),
                                refresh=True, language=value.get('catalog_language') or language)
                except ValueError:
                    found=None
            else:
                found=automatic_match(e,item,value,cache,language=language)
            with e.lock:
                e.catalog_refresh['completed']+=1
                e.catalog_refresh['matched']+=int(found is not None)
        with e.lock:
            e.catalog_refresh['state']='completed'
    except Exception:
        with e.lock:
            e.catalog_refresh.update(state='error',detail='No se pudo completar la consulta al catálogo. Comprueba la conexión.')
    finally:
        with e.lock:
            e.worker_threads.discard(threading.current_thread())


def video_bitrates(e, ident):
    """Measure an older completed result on demand and cache the recorded values."""
    with e.lock:
        row = e.db.execute("SELECT * FROM jobs WHERE id=? AND state='completed'", (ident,)).fetchone()
        if row is None:
            raise ValueError('Selecciona una conversión completada')
        job = dict(row)
    info = json.loads(job['info'] or '{}')
    settings = json.loads(job['settings'] or '{}')
    saved = info.get('video_bitrates') or {}
    if saved.get('original') is not None and saved.get('result') is not None:
        return saved
    sample = job.get('kind') == 'sample'
    # Existing full jobs already recorded the exact number of compressed bytes.
    old = info.get('stream_savings', {}).get('video')
    final = info.get('output', {})
    one_video = all(sum(s.get('codec_type') == 'video' for s in x.get('streams', [])) == 1
                    for x in (info, final))
    if not sample and old and one_video and info.get('duration') and final.get('duration'):
        measured = {'original': round(old['input']*8/info['duration']),
                    'result': round(old['output']*8/final['duration']), 'scope': 'full'}
    else:
        scene = sample and not json.loads(job.get('resolved') or '{}').get('hdr_metadata_verified') and settings.get('sample_seconds')
        measured = {'original': saved.get('original'), 'result': saved.get('result'),
                    'scope': saved.get('scope') or ('scene' if scene else 'original_full' if sample else 'full')}
        if measured['original'] is None:
            try:
                source = e.resolve_source(job['source'])
                stat = source.stat()
                fingerprint = hashlib.sha256(f'{source}:{stat.st_size}:{stat.st_mtime_ns}'.encode()).hexdigest()
                if job.get('source_fingerprint') and fingerprint != job['source_fingerprint']:
                    raise ValueError('El original ha cambiado')
                if job.get('input_size') and stat.st_size != job['input_size']:
                    raise ValueError('El original ha cambiado')
                original = media.probe(source)
                if not scene and sample:
                    measured['scope'] = 'original_full'
                measured['original'] = media.measure_video_bitrate(source, original,
                    sample_start=settings.get('sample_start') if scene else None,
                    sample_seconds=settings['sample_seconds'] if scene else None)
            except (OSError, ValueError, subprocess.TimeoutExpired):
                pass
        if measured['result'] is None and job.get('output'):
            try:
                path = Path(job['output']).resolve()
                if e.destination not in path.parents or not path.is_file() or (job.get('output_size') and path.stat().st_size != job['output_size']):
                    raise ValueError('Salida no disponible')
                measured['result'] = media.measure_video_bitrate(path, media.probe(path))
            except (OSError, ValueError, subprocess.TimeoutExpired):
                pass
    if measured['original'] is not None and measured['result'] is not None:
        with e.lock:
            current = e.db.execute("SELECT info FROM jobs WHERE id=? AND state='completed'", (ident,)).fetchone()
            if current:
                e.update(ident, info=json.dumps({**json.loads(current['info'] or '{}'), 'video_bitrates': measured}))
    return measured
