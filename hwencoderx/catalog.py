"""Verified catalogue lookup. AI only helps turn a filename into a search query."""
import json
import os
import re
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path


PROJECT_TOKEN_FILE = Path('/run/secrets/tmdb_access_token')
APPLICATION_KEY_FILE = Path(__file__).with_name('.tmdb-project-api-key')
CATALOG_REVISION = 2
LANGUAGES = {'es': 'es-ES', 'en': 'en-US', 'de': 'de-DE', 'fr': 'fr-FR',
             'it': 'it-IT', 'pt': 'pt-PT', 'sk': 'sk-SK', 'sv': 'sv-SE'}


def locale(language):
    code = (language or '').lower().replace('_', '-').split('-', 1)[0]
    return LANGUAGES.get(code, LANGUAGES['es'])


def credentials():
    """Prefer administrator credentials to the public distribution's application key."""
    token = os.getenv('TMDB_ACCESS_TOKEN')
    if token:
        return token, None
    key = os.getenv('TMDB_API_KEY')
    if key:
        return None, key
    try:
        token = PROJECT_TOKEN_FILE.read_text().strip()
    except OSError:
        token = ''
    if token:
        return token, None
    key = os.getenv('TMDB_PROJECT_API_KEY')
    if key:
        return None, key
    try:
        key = APPLICATION_KEY_FILE.read_text().strip()
    except OSError:
        key = ''
    return None, key or None


def configured():
    return any(credentials())


def get(path, **params):
    token,key = credentials()
    if not token and not key:
        raise ValueError('Falta activar el acceso del proyecto a TMDB. Un administrador puede registrar su clave de aplicación; los usuarios no necesitan cuenta personal.')
    params.setdefault('language', LANGUAGES['es'])
    headers = {'Accept': 'application/json'}
    if token:
        headers['Authorization'] = 'Bearer ' + token
    else:
        params['api_key'] = key
    url = 'https://api.themoviedb.org/3/' + path + '?' + urllib.parse.urlencode(params)
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=20) as response:
            return json.loads(response.read(2_000_000))
    except Exception:
        raise ValueError('No se pudo consultar TMDB. Comprueba la clave y la conexión del servidor.') from None


RELEASE_TAG = re.compile(r'(?i)\b(?:2160p|1080p|720p|WEB[ ._-]?(?:DL|Rip)|BluRay|BDRip|BDRemux|UHDRemux|HDR|x26[45]|HEVC|AVC)\b')
YEAR = re.compile(r'\b((?:19|20)\d{2})\b')
BRACKET_YEAR = re.compile(r'[(\[]\s*((?:19|20)\d{2})\s*[)\]]')
PROVIDER_ID = re.compile(r'(?i)[\[({](tmdb|tvdb|imdb)(?:id)?[-=](tt\d+|\d+)[\])}]')
DOCUMENTARY = re.compile(r'(?i)\b(?:documental(?:es)?|documentar(?:y|ies))\b')


def category(value, filename=''):
    if value.get('category') == 'personal':
        return 'personal'
    if any(DOCUMENTARY.search(genre) for genre in value.get('genres', [])) or DOCUMENTARY.search(filename):
        return 'documentary'
    return 'tv' if value.get('media_type') == 'tv' else 'movie'


def clean_title(stem):
    stem = re.sub(r'[._]+', ' ', PROVIDER_ID.sub('',stem))
    year = BRACKET_YEAR.search(stem) or next((m for m in YEAR.finditer(stem) if m.start()>0),None)
    title = stem[:year.start()] if year else stem
    title = RELEASE_TAG.split(title)[0].strip(' -[(,')
    if title.count('(')>title.count(')'):
        title=title.rsplit('(',1)[0].strip(' -,')
    return title


def identify(filename):
    path = Path(filename)
    stem = path.stem
    normalized = re.sub(r'[._]+', ' ', stem)
    episode = re.search(r'(?i)\bS(\d{1,2})E(\d{1,3})(?!\d)', normalized) or re.search(r'(?i)\b(\d{1,2})x(\d{1,3})(?!\d)', normalized)
    parent_name = re.sub(r'[._]+',' ',str(path.parent))
    year_match = BRACKET_YEAR.search(normalized) or BRACKET_YEAR.search(parent_name) or next((m for m in YEAR.finditer(normalized) if m.start()>0),None) or YEAR.search(parent_name)
    title = clean_title(normalized[:episode.start()] if episode else normalized)
    season, number = (int(episode[1]), int(episode[2])) if episode else (None,None)
    season_folder = next((p for p in path.parents if re.fullmatch(r'(?i)(?:season|temporada|s) ?\d+',p.name)),None)
    if not episode and season_folder:
        chapter = re.search(r'(?i)^(?:E|Episode |Episodio |Cap[ií]tulo )?(\d{1,3})(?!\d)', normalized)
        if chapter:
            season = int(re.search(r'\d+',season_folder.name)[0])
            number = int(chapter[1])
            title = clean_title(season_folder.parent.name)
    if number is not None and not title:
        parent = next((p.name for p in path.parents if p.name and not re.fullmatch(r'(?i)(?:season|temporada|s) ?\d+', p.name)), '')
        title = clean_title(parent)
    kind = 'tv' if number is not None else 'movie'
    year = int(year_match[1]) if year_match else None
    value = {'title':title or stem,'year':year,'media_type':kind,'season':season,'episode':number}
    id_names = [p.name for p in path.parents if not re.match(r'(?i)^(?:season|temporada|s) ?\d+',p.name)]
    ids = PROVIDER_ID.findall(' '.join(reversed(id_names)))
    if kind=='movie':
        ids += PROVIDER_ID.findall(stem)
    for provider, ident in ids:
        provider = provider.lower()
        if provider == 'imdb' and ident.startswith('tt'):
            value['imdb_id'] = ident
        elif ident.isdigit() and provider != 'imdb':
            value[provider+'_id'] = int(ident)
    named_movie = bool(value.get('tmdb_id') or value.get('imdb_id') or value.get('tvdb_id') or re.search(r'[(\[]\s*(?:19|20)\d{2}\s*[)\]]', normalized) or RELEASE_TAG.search(normalized))
    movie_folder = any(re.fullmatch(r'(?i)(?:películas|peliculas|movies|films)', part) for part in path.parts[:-1])
    if number is not None or DOCUMENTARY.search(str(path)) or named_movie or movie_folder:
        value['category'] = category(value, str(path))
    else:
        value['category'] = 'personal'
        value['title'] = normalized.strip() or stem
        date = re.search(r'(?<!\d)((?:19|20)\d{2})[-_]?\d{2}[-_]?\d{2}(?!\d)',stem)
        if date and not year:
            value['year'] = int(date[1])
    return value


def search(query, media_type='movie', year=None, *, language=None):
    params = {'query': query, 'include_adult': 'false', 'language': locale(language)}
    if year:
        params['year' if media_type == 'movie' else 'first_air_date_year'] = year
    data = get('search/' + media_type, **params)
    return [{'id': r['id'], 'media_type': media_type, 'title': r.get('title') or r.get('name'),
             'year': (r.get('release_date') or r.get('first_air_date') or '')[:4],
             'original_title':r.get('original_title') or r.get('original_name'),
             'plot': r.get('overview', ''), 'poster': bool(r.get('poster_path'))}
            for r in data.get('results', [])[:12]]


def find_external(value):
    if value.get('tmdb_id'):
        return value['tmdb_id']
    result_type = 'tv_results' if value['media_type']=='tv' else 'movie_results'
    for key in ('imdb_id','tvdb_id'):
        ident = value.get(key)
        if ident:
            data = get('find/'+str(ident),external_source=key)
            results = data.get(result_type,[])
            if len(results)==1:
                return results[0]['id']
    return None


def trailer_url(data):
    videos = (data.get('videos') or {}).get('results', [])
    trailers = [video for video in videos if video.get('site') == 'YouTube' and video.get('type') == 'Trailer'
                and isinstance(video.get('key'), str) and re.fullmatch(r'[A-Za-z0-9_-]{11}', video['key'])]
    trailers.sort(key=lambda video: not video.get('official', False))
    return 'https://www.youtube.com/watch?v=' + trailers[0]['key'] if trailers else None


def catalogue_fields(data):
    credits = data.get('credits') or {}
    cast=[]
    for person in credits.get('cast',[])[:12]:
        if not person.get('name'):
            continue
        actor={'name':person['name'],'role':person.get('character') or ''}
        if person.get('profile_path'):
            actor['profile_path']=person['profile_path']
        cast.append(actor)
    return {'catalog_revision':CATALOG_REVISION,
            'original_title':data.get('original_title') or data.get('original_name'),
            'original_language':data.get('original_language'),
            'country_codes':[c['iso_3166_1'] for c in data.get('production_countries',[]) if c.get('iso_3166_1')] or data.get('origin_country',[]),
            'studios':[c['name'] for c in data.get('production_companies',[])[:6] if c.get('name')],
            'creators':[c['name'] for c in data.get('created_by',[])[:5] if c.get('name')],
            'tagline':data.get('tagline') or '',
            'rating':data.get('vote_average') if data.get('vote_count') else None,
            'vote_count':data.get('vote_count') or 0,
            'runtime':data.get('runtime'),
            'cast':cast,
            'directors':[person['name'] for person in credits.get('crew', []) if person.get('job')=='Director' and person.get('name')][:5],
            'imdb_id':data.get('imdb_id') or (data.get('external_ids') or {}).get('imdb_id'),
            'tvdb_id':(data.get('external_ids') or {}).get('tvdb_id'),
            'backdrop_path':data.get('backdrop_path'),
            'trailer_url':trailer_url(data),
            'premiered':data.get('release_date') or data.get('first_air_date')}


def details(ident, media_type, season=None, episode=None, *, language=None):
    language = locale(language)
    options = {'language': language, 'append_to_response': 'credits,videos,external_ids'}
    data = get(f'{media_type}/{int(ident)}', **options)
    value = {'title': data.get('title') or data.get('name') or data.get('original_title') or data.get('original_name'),
             'catalog_language': language,
             'year': int((data.get('release_date') or data.get('first_air_date') or '0000')[:4]) or None,
             'plot': data.get('overview', ''), 'genres': [g['name'] for g in data.get('genres', [])],
             'tmdb_id': int(ident), 'media_type': media_type, 'poster_path': data.get('poster_path'),
             'season': season, 'episode': episode, 'provider': 'TMDB', **catalogue_fields(data)}
    value['category'] = 'documentary' if any(g.get('id') == 99 for g in data.get('genres', [])) else category(value)
    if media_type == 'tv' and season is not None and episode is not None:
        season_data = next((s for s in data.get('seasons',[]) if s.get('season_number') == season), {})
        value.update(season_poster_path=season_data.get('poster_path'), season_title=season_data.get('name'), season_tmdb_id=season_data.get('id'))
        ep = get(f'tv/{int(ident)}/season/{int(season)}/episode/{int(episode)}', **options)
        value.update(series_plot=value['plot'],series_rating=value['rating'],
                     episode_title=ep.get('name', ''), plot=ep.get('overview') or value['plot'],
                     aired=ep.get('air_date'), episode_tmdb_id=ep.get('id'),
                     still_path=ep.get('still_path'), runtime=ep.get('runtime') or value['runtime'],
                     episode_rating=ep.get('vote_average') if ep.get('vote_count') else None,
                     episode_vote_count=ep.get('vote_count') or 0,
                     episode_trailer_url=trailer_url(ep))
    return value


def download_image(path, destination, size='w500'):
    if not isinstance(path, str) or not re.fullmatch(r'/[A-Za-z0-9_-]+\.(jpg|png)', path):
        return False
    try:
        with urllib.request.urlopen('https://image.tmdb.org/t/p/'+size+path, timeout=20) as response:
            data = response.read(5_000_001)
        if len(data) > 5_000_000 or not (data.startswith(b'\xff\xd8') or data.startswith(b'\x89PNG')):
            return False
        with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
            image=Path(temp)/destination.name
            image.write_bytes(data)
            os.replace(image,destination)
        return True
    except Exception:
        return False


def download_poster(value, destination):
    return download_image(value.get('poster_path'),destination)
