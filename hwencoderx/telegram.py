"""Deliver one notification for each full conversion or submitted set of ISO titles."""
import json
import logging
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

from . import catalog, library

log = logging.getLogger('hwencoderx')


WELCOME = {
    'es': '¡Bienvenido a HWEncoderX! Aquí recibirás los avisos que elijas. Si quieres, usa este logo como foto de perfil del bot en @BotFather.',
    'en': 'Welcome to HWEncoderX! You’ll receive your selected notifications here. You can use this logo as your bot’s profile photo in @BotFather.',
    'de': 'Willkommen bei HWEncoderX! Hier erhältst du die ausgewählten Benachrichtigungen. In @BotFather kannst du dieses Logo als Profilbild deines Bots verwenden.',
    'fr': 'Bienvenue sur HWEncoderX ! Vous recevrez ici les notifications choisies. Vous pouvez utiliser ce logo comme photo de profil du bot dans @BotFather.',
    'it': 'Benvenuto in HWEncoderX! Qui riceverai le notifiche selezionate. Puoi usare questo logo come foto del profilo del bot in @BotFather.',
    'pt': 'Boas-vindas ao HWEncoderX! Aqui receberá as notificações escolhidas. Pode usar este logótipo como foto de perfil do bot em @BotFather.',
    'sk': 'Vitajte v HWEncoderX! Tu budete dostávať vybrané upozornenia. V @BotFather môžete toto logo použiť ako profilový obrázok bota.',
    'sv': 'Välkommen till HWEncoderX! Här får du de aviseringar du har valt. Du kan använda logotypen som botens profilbild i @BotFather.',
}


def initialize(engine):
    engine.db.execute('''CREATE TABLE IF NOT EXISTS telegram_outbox (
        id TEXT PRIMARY KEY, members TEXT NOT NULL, created REAL NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending', detail TEXT, welcome_locale TEXT)''')
    if 'welcome_locale' not in {row[1] for row in engine.db.execute('PRAGMA table_info(telegram_outbox)')}:
        engine.db.execute('ALTER TABLE telegram_outbox ADD COLUMN welcome_locale TEXT')
    if 'message' not in {row[1] for row in engine.db.execute('PRAGMA table_info(telegram_outbox)')}:
        engine.db.execute('ALTER TABLE telegram_outbox ADD COLUMN message TEXT')
    # A request interrupted after transmission may already have reached the chat.
    engine.db.execute("CREATE INDEX IF NOT EXISTS telegram_pending ON telegram_outbox(status) WHERE status='pending'")
    engine.db.execute("UPDATE telegram_outbox SET status='failed', detail='Envío interrumpido' WHERE status='sending'")
    engine.db.commit()


def status(engine):
    with engine.lock:
        config = engine.providers.get('telegram', {})
        last = engine.db.execute(
            "SELECT detail FROM telegram_outbox WHERE status IN ('sent','failed') ORDER BY rowid DESC LIMIT 1"
        ).fetchone()
        return {'configured': bool(config.get('token') and config.get('chat_id')),
                'chat_id': config.get('chat_id', ''), 'enabled': config.get('enabled', False),
                'completed': config.get('completed', True), 'incidents': config.get('incidents', True),
                'review': config.get('review', True), 'last': last[0] if last else ''}


def register(engine, ids):
    """Call inside the same transaction that queues the jobs, including retries."""
    if not engine.providers.get('telegram', {}).get('enabled'):
        return
    if len(ids) == 1 and engine.db.execute(
            """SELECT 1 FROM telegram_outbox, json_each(members)
               WHERE status='pending' AND value=?""", (ids[0],)).fetchone():
        return
    engine.db.execute('INSERT INTO telegram_outbox(id,members,created) VALUES (?,?,?)',
                      (uuid.uuid4().hex, json.dumps(ids), time.time()))


def notify(engine, message):
    """Queue an incident that does not belong to a job."""
    config = engine.providers.get('telegram', {})
    if config.get('enabled') and config.get('incidents', True):
        engine.db.execute("INSERT INTO telegram_outbox(id,members,created,message) VALUES (?,'[]',?,?)",
                          (uuid.uuid4().hex, time.time(), message))
        engine.db.commit()


def discard_cancelled(engine):
    """Cancelling the whole queue must not send one notification per file."""
    engine.db.execute("""UPDATE telegram_outbox SET status='filtered' WHERE status='pending' AND members!='[]'
        AND NOT EXISTS (SELECT 1 FROM json_each(members) AS member JOIN jobs ON jobs.id=member.value
                        WHERE jobs.state!='cancelled')""")


def queue_welcome(engine, language):
    engine.db.execute(
        "INSERT INTO telegram_outbox(id,members,created,welcome_locale) VALUES (?,'[]',?,?)",
        (uuid.uuid4().hex, time.time(), language))


def welcome(config, language):
    logo = Path(__file__).with_name('static') / 'telegram.png'
    return send(config, WELCOME[language.split('-')[0]], logo.read_bytes(), filename='HWEncoderX.png')


def send(config, text, image=None, *, filename='cover'):
    """Upload a local image directly. Only the chat, message and image leave the server."""
    fields = {'chat_id': config['chat_id']}
    if image:
        method = 'sendPhoto'
        boundary = uuid.uuid4().hex
        fields['caption'] = text[:1024]
        body = bytearray()
        for key, value in fields.items():
            body.extend(f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode())
        mime = 'image/png' if image.startswith(b'\x89PNG') else 'image/jpeg'
        body.extend(f'--{boundary}\r\nContent-Disposition: form-data; name="photo"; filename="{filename}"\r\n'
                    f'Content-Type: {mime}\r\n\r\n'.encode())
        body.extend(image)
        body.extend(f'\r\n--{boundary}--\r\n'.encode())
        content_type = 'multipart/form-data; boundary=' + boundary
    else:
        method = 'sendMessage'
        fields['text'] = text[:4096]
        body = urllib.parse.urlencode(fields).encode()
        content_type = 'application/x-www-form-urlencoded'
    request = urllib.request.Request(f"https://api.telegram.org/bot{config['token']}/{method}",
                                     data=bytes(body), headers={'Content-Type': content_type})
    try:
        with urllib.request.urlopen(request, timeout=12) as result:
            if json.loads(result.read(65536)).get('ok') is True:
                return bool(image)
    except urllib.error.HTTPError as error:
        # A rejected photo can safely be replaced by a single text notification.
        if image and error.code in (400, 413):
            return send(config, text)
    except (OSError, ValueError):
        pass
    raise ValueError('Telegram no pudo entregar el aviso. Comprueba el bot y el chat.')


def size(value):
    unit, divisor = ('GB', 1024**3) if value >= 1024**3 else ('MB', 1024**2)
    return f'{value / divisor:.2f}'.replace('.', ',') + ' ' + unit


def video_format(job):
    def video(info):
        return ' '.join(v for v in ((info.get('codec') or '').upper(),
            f"{info['height']}p" if info.get('height') else '', info.get('hdr')) if v)
    source = job['info']
    return f"{video(source)} → {video(source.get('output', {}))} · {Path(job['output']).suffix[1:].upper()}"


def summary(jobs, metadata):
    completed = [j for j in jobs if j['state'] == 'completed']
    first = completed[0] if completed else jobs[0]
    value, status = metadata.get(first['id'], ({}, 'unmatched'))
    disc = first['settings'].get('_iso')
    batch = bool(disc and len(jobs) > 1)
    title = value.get('title') if status == 'matched' else None
    title = title or Path(first['source']).stem
    if status == 'matched' and value.get('year'):
        title += f" ({value['year']})"
    if not batch and value.get('season') is not None and value.get('episode') is not None:
        title += f" · S{value['season']:02d}E{value['episode']:02d}"
        if value.get('episode_title'):
            title += ' · ' + value['episode_title']
    lines = [title[:240]]
    if batch:
        lines.append(f'ISO · {len(completed)} de {len(jobs)} títulos completados')
    elif completed:
        operation = first['settings'].get('operation')
        lines.append('Extracción completada' if disc and disc['action'] == 'extract' else
                     'Copia completada' if operation == 'copy' else
                     'Recompresión completada' if operation == 'recompress' else 'Conversión completada')
    if completed:
        source_bytes = sum(j['input_size'] for j in completed)
        output_bytes = sum(j['output_size'] for j in completed)
        if source_bytes:
            delta = source_bytes - output_bytes
            label = 'Ahorro' if delta >= 0 else 'Aumento de tamaño'
            lines.append(f'{size(source_bytes)} → {size(output_bytes)}')
            percent = f'{abs(delta) * 100 / source_bytes:.1f}'.replace('.', ',')
            lines.append(f'{label} · {size(abs(delta))} ({percent} %)')
        formats = list(dict.fromkeys(video_format(j) for j in completed))
        lines.extend(formats[:3])
        if len(formats) > 3:
            lines.append(f'{len(formats) - 3} formatos adicionales')
        devices = list(dict.fromkeys(j['gpu_name'] for j in completed if j['gpu_name']))
        seconds = sum(max(0, int(j['finished'] - j['started'])) for j in completed if j['finished'] and j['started'])
        lines.append(' · '.join([*devices, f'{seconds // 3600:02d}:{seconds // 60 % 60:02d}:{seconds % 60:02d}']))
        if not batch:
            lines.append(Path(first['output']).name[:180])
        pending = sum(metadata.get(j['id'], ({}, 'unmatched'))[1] == 'unmatched' for j in completed)
        if pending:
            lines.append(f'Identificación pendiente · {pending} de {len(completed)}')
    for state, caption in (('failed', 'Errores'), ('interrupted', 'Interrumpidos'),
                           ('cancelled', 'Cancelados'), ('skipped', 'Omitidos')):
        count = sum(j['state'] == state for j in jobs)
        if count:
            lines.append(f'{caption} · {count}')
    return '\n'.join(lines)


def cover(engine, job, value, status):
    if status == 'matched':
        image = library.ensure_artwork(engine, job) or library.cached_artwork(engine, job)
    else:
        # Review mode may have a cached thumbnail. Prefer an exact catalogue poster.
        image = None
        if catalog.configured() and value.get('category') != 'personal':
            try:
                ident = library.candidate_id(value)
                if ident:
                    match = catalog.details(ident, value['media_type'], value.get('season'), value.get('episode'))
                    image = engine.data / 'artwork' / (job['id'] + '-telegram.jpg')
                    if not image.is_file() and not catalog.download_poster(match, image):
                        image = None
            except ValueError:
                pass
        image = image or library.cached_artwork(engine, job)
    if image:
        try:
            with image.open('rb') as stream:
                data = stream.read(10_000_001)
            if len(data) <= 10_000_000 and data.startswith((b'\xff\xd8', b'\x89PNG')):
                return data
        except OSError:
            pass
    return None


def deliver(engine, config, jobs):
    completed = [job for job in jobs if job['state'] == 'completed']
    metadata = {j['id']: library.metadata_for(engine, j) for j in completed}
    pending = any(status == 'unmatched' for _, status in metadata.values())
    if not ((completed and config['completed']) or (len(completed) < len(jobs) and config['incidents'])
            or (pending and config['review'])):
        return False
    image = None
    if completed:
        first = next((j for j in completed if metadata[j['id']][1] == 'matched'), completed[0])
        try:
            image = cover(engine, first, *metadata[first['id']])
        except (OSError, ValueError):
            image = None
    send(config, summary(jobs, metadata), image)
    return True


def process(engine):
    with engine.lock:
        config = engine.providers.get('telegram', {})
        if not config.get('enabled'):
            return
        batches = engine.db.execute(
            "SELECT id,members,welcome_locale,message FROM telegram_outbox WHERE status='pending' ORDER BY rowid"
        ).fetchall()
        for batch in batches:
            ids = json.loads(batch['members'])
            if any(ident in engine.active or ident in engine.enriching for ident in ids):
                continue
            jobs = [dict(row) for row in engine.db.execute(
                'SELECT jobs.* FROM json_each(?) AS members JOIN jobs ON jobs.id=members.value ORDER BY members.key',
                (batch['members'],))]
            if len(jobs) != len(ids):
                engine.db.execute("UPDATE telegram_outbox SET status='failed',detail='Faltan trabajos del lote' WHERE id=?",
                                  (batch['id'],))
                engine.db.commit()
                continue
            if any(j['state'] in ('queued', 'running') for j in jobs):
                continue
            engine.db.execute("UPDATE telegram_outbox SET status='sending' WHERE id=?", (batch['id'],))
            engine.db.commit()
            break
        else:
            return
    try:
        if batch['welcome_locale']:
            photo = welcome(config, batch['welcome_locale'])
            result = ('sent', 'Bienvenida con logo enviada' if photo else 'Bienvenida enviada sin imagen')
        elif batch['message']:
            send(config, batch['message'])
            result = ('sent', 'Último aviso entregado')
        else:
            for item in jobs:
                item['settings'] = json.loads(item['settings'])
                item['info'] = json.loads(item['info'])
            sent = deliver(engine, config, jobs)
            result = ('sent', 'Último aviso entregado') if sent else ('filtered', '')
    except Exception:
        log.exception('Could not deliver a notification')
        result = ('failed', 'No se pudo entregar el último aviso')
    with engine.lock:
        engine.db.execute('UPDATE telegram_outbox SET status=?,detail=? WHERE id=?', (*result, batch['id']))
        engine.db.commit()


def work(engine):
    while not engine.stop.wait(1):
        try:
            process(engine)
        except Exception:
            log.exception('Notification worker failed; trying again')
            engine.stop.wait(5)
