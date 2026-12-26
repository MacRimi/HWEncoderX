"""Read metadata and artwork already supplied with a media file."""
import re
import time
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path
from .catalog import clean_title


def contained_file(path, root, limit):
    try:
        resolved = path.resolve()
        if root in resolved.parents and resolved.is_file() and 0 < resolved.stat().st_size <= limit:
            return resolved
    except OSError:
        pass
    return None


def read_nfo(path, root):
    path = contained_file(path, root, 512 * 1024)
    if not path:
        return None
    try:
        data = path.read_bytes()
        if re.search(rb'<!\s*(?:DOCTYPE|ENTITY)', data, re.I):
            return None
        return ET.fromstring(data)
    except (OSError, ET.ParseError):
        return None


def fields(node):
    if node is None:
        return {}
    def string(key, limit=8000):
        return (node.findtext(key) or '').strip()[:limit]
    def number(key, low, high):
        try:
            value = int(string(key))
            return value if low <= value <= high else None
        except ValueError:
            return None
    result = {key: string(tag, limit) for key, tag, limit in (
        ('title','title',250), ('original_title','originaltitle',250), ('plot','plot',8000),
        ('tagline','tagline',500), ('premiered','premiered',30), ('aired','aired',30))}
    result.update(year=number('year',1870,2100), runtime=number('runtime',1,10000),
                  season=number('season',0,9999), episode=number('episode',0,9999))
    result['genres'] = [g.text.strip()[:100] for g in node.findall('genre')[:20] if g.text and g.text.strip()]
    result['directors'] = [g.text.strip()[:250] for g in node.findall('director')[:5] if g.text and g.text.strip()]
    result['cast'] = [{'name': (actor.findtext('name') or '')[:250], 'role': (actor.findtext('role') or '')[:250]}
                      for actor in node.findall('actor')[:12] if actor.findtext('name')]
    try:
        rating = float(string('ratings/rating/value') or string('rating'))
        if 0 < rating <= 10:
            result['rating'] = rating
    except ValueError:
        pass
    ids = {x.get('type','').lower(): (x.text or '').strip() for x in node.findall('uniqueid')}
    for provider in ('tmdb','tvdb','imdb'):
        ident = ids.get(provider) or string(provider+'id') or string(provider+'_id')
        if provider == 'imdb' and re.fullmatch(r'tt\d+', ident):
            result['imdb_id'] = ident
        elif provider != 'imdb' and re.fullmatch(r'\d{1,10}', ident) and int(ident)>0:
            result[provider+'_id'] = int(ident)
    trailer = string('trailer')
    match = re.fullmatch(r'(?:https://www\.youtube\.com/watch\?v=|plugin://plugin\.video\.youtube/\?action=play_video&videoid=)([\w-]{11})', trailer, re.ASCII)
    if match:
        result['trailer_url'] = 'https://www.youtube.com/watch?v='+match[1]
    return {k:v for k,v in result.items() if v is not None and v != '' and v != []}


def images(folder, names, root):
    for name in names:
        for extension in ('.jpg','.jpeg','.png','.webp'):
            image = contained_file(folder/(name+extension), root, 20 * 1024 * 1024)
            if image:
                return image
    return None


def normalized_name(value):
    return re.sub(r'[^a-z0-9]', '', unicodedata.normalize('NFKD',value).encode('ascii','ignore').decode().lower())


def same_media(title, inferred, folder):
    name = normalized_name(title)
    return bool(name and name in (normalized_name(inferred['title']), normalized_name(clean_title(folder.name))))


def inspect_file(path, root, inferred):
    if root not in path.parents:
        return {}, {}
    folder = path.parent
    is_episode = inferred.get('media_type') == 'tv'
    specific = read_nfo(path.with_suffix('.nfo'),root)
    if specific is not None and specific.tag == 'episodedetails':
        is_episode = True
    artwork = {}
    value = {}
    if is_episode:
        season = inferred.get('season')
        season_folder = folder
        show_folder = folder.parent if re.fullmatch(r'(?i)(?:season|temporada|s) ?\d+|specials|especiales',folder.name) else folder
        show = read_nfo(show_folder/'tvshow.nfo',root)
        if show is None and folder != show_folder:
            show = read_nfo(folder/'tvshow.nfo',root)
        if show is not None and show.tag == 'tvshow' and same_media(show.findtext('title') or '',inferred,show_folder):
            value.update(fields(show))
        if specific is not None and specific.tag == 'episodedetails':
            episode = fields(specific)
            value['title'] = value.get('title') or (specific.findtext('showtitle') or '').strip()[:250] or inferred['title']
            value['series_plot'] = value.get('plot','')
            for key in ('season','episode','aired','runtime','plot'):
                if key in episode:
                    value[key] = episode[key]
            for key, target in (('title','episode_title'),('rating','episode_rating'),('tmdb_id','episode_tmdb_id'),('trailer_url','episode_trailer_url')):
                if key in episode:
                    value[target] = episode[key]
        if value:
            value['media_type'] = 'tv'
        season = value.get('season',season)
        artwork['poster'] = images(show_folder,['poster','folder','show'],root)
        artwork['backdrop'] = images(show_folder,['fanart','backdrop'],root)
        if season is not None:
            season_names = [f'season{season:02d}-poster',f'season{season:02d}']
            if season == 0:
                season_names.insert(0,'season-specials-poster')
            artwork['season'] = (images(season_folder,['poster','folder'],root) if season_folder != show_folder else None) or images(show_folder,season_names,root)
        artwork['still'] = images(folder,[path.stem+'-thumb',path.stem+'-landscape',path.stem],root)
    else:
        movie = specific if specific is not None and specific.tag == 'movie' else read_nfo(folder/'movie.nfo',root)
        if movie is not None and movie.tag == 'movie' and (movie is specific or same_media(movie.findtext('title') or '',inferred,folder)):
            value.update(fields(movie))
            value['media_type'] = 'movie'
        own_folder = normalized_name(inferred['title']) == normalized_name(clean_title(folder.name))
        generic = bool(value) or own_folder
        artwork['poster'] = images(folder,[path.stem+'-poster',path.stem+'-cover',path.stem]+(['poster','folder','cover'] if generic else []),root)
        artwork['backdrop'] = images(folder,[path.stem+'-fanart']+(['fanart','backdrop'] if generic else []),root)
    return value, {key:path for key,path in artwork.items() if path}


def inspect(e, job, inferred):
    """Only inspect the two known media paths, with a short cache for library polling."""
    key = (job['source'],job.get('output'))
    now = time.monotonic()
    entry = e.library_local_cache.get(key)
    if entry and now-entry[0] < 120:
        return entry[1],entry[2]
    value, artwork = {}, {}
    locations = [(e.source/job['source'],e.source)]
    if job.get('output'):
        locations.append((Path(job['output']),e.destination))
    for path, root in locations:
        try:
            path = path.resolve()
            local, art = inspect_file(path,root,{**inferred,**value})
            value.update(local)
            artwork.update(art)
        except (OSError,ValueError):
            continue
    if value.get('title'):
        value['provider'] = 'NFO'
    e.library_local_cache[key] = now,value,artwork
    return value,artwork
