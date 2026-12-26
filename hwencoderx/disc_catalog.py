"""Identify Blu-ray titles locally and verify episode names against TMDB."""
import json
import re
import shutil
import subprocess
from pathlib import Path

from . import catalog, library, media, metadata

SEASON = re.compile(r'(?i)\b(?:temporada|season|s)\s*(\d{1,2})(?:\b|(?=e\d))')
DISC = re.compile(r'(?i)\b(?:disc[oa]?|disk|bd|d)\s*\d+\b')
GENERIC = re.compile(r'(?i)^(?:disc[oa]?|disk|bd|blu[ -]?ray|uhd|iso|volume|volumen|series?|pel[ií]culas?|documentales|episodios?|\d+)$')


def disc_name(source, label):
    value = catalog.identify(str(source))
    stem = re.sub(r'[._]+', ' ', source.stem)
    season = SEASON.search(stem) or SEASON.search(source.parent.name)
    if season:
        value['season'] = int(season[1])
    if value['episode'] is not None:
        return value
    for name in (stem, label, source.parent.name, source.parent.parent.name):
        name = re.sub(r'[._]+', ' ', name)
        name = DISC.sub('', SEASON.sub('', name))
        name = re.sub(r'(?i)\b(?:fulluhd|uhd|4k|bd\d+|dolby vision)\b|\[[^]]*\]', '', name)
        name = catalog.clean_title(name)
        if name and not GENERIC.fullmatch(name):
            value['title'] = name
            break
    return value


def destination(source, disc):
    info = disc.get('metadata', {})
    documentary = info.get('category') == 'documentary'
    if info.get('media_type') != 'tv':
        if documentary:
            return Path('Documentales', 'Películas', source.name)
        return source
    name = library.safe_name(info['title'])
    if info.get('year'):
        name += f" ({info['year']})"
    folder = Path('Documentales/Series' if documentary else 'Series') / name
    season = info.get('season')
    if season is not None:
        folder /= f'Temporada {season:02d}'
    if info.get('episode') is not None:
        stem = f"{name} S{season:02d}E{info['episode']:02d}"
        if info.get('episode_title'):
            stem += ' - ' + info['episode_title']
        return folder / (library.safe_name(stem, 210) + '.mkv')
    # Preserve the disc label to distinguish identical playlist numbers across discs.
    stem = library.safe_name(source.stem, 175)
    return folder / f"{stem} - Título {disc['playlist']:05d}.mkv"


def read_cards(path, duration):
    """Bound the work to a few frames. Only recognized text stays in memory."""
    if not shutil.which('tesseract'):
        return []
    lines = []
    for second in (2, 10, 20, 35, 50, 65, 85, 110, 140, 175):
        if second >= duration:
            break
        try:
            frame = subprocess.run(
                [media.FFMPEG, '-v', 'error', '-ss', str(second), '-threads', '2', '-i', str(path),
                 '-map', '0:v:0', '-frames:v', '1', '-vf', 'scale=960:-2,format=gray',
                 '-threads', '1', '-f', 'image2pipe', '-c:v', 'png', '-'],
                capture_output=True, timeout=10, check=True).stdout
            if not frame:
                continue
            result = subprocess.run(
                ['tesseract', 'stdin', 'stdout', '-l', 'eng+spa', '--psm', '11'],
                input=frame, capture_output=True, timeout=6, check=True)
            lines.extend(line.strip() for line in result.stdout.decode('utf-8', 'replace').splitlines()
                         if 4 <= len(line.strip()) <= 100)
        except (OSError, subprocess.SubprocessError):
            break
    return list(dict.fromkeys(lines))


def lookup(value, kinds):
    title = library.normalized_title(value['title'])
    matches = []
    for kind in kinds:
        for item in catalog.search(value['title'], kind, value.get('year')):
            if title not in (library.normalized_title(item['title']), library.normalized_title(item.get('original_title'))):
                continue
            if value.get('year') and str(value['year']) != str(item['year']):
                continue
            matches.append((kind, item['id']))
    if len(matches) == 1:
        return matches[0]
    # A film and a series may share a title. Only an episode card can resolve this tie.
    shows = [item for item in matches if item[0] == 'tv']
    if len(shows) == 1:
        return 'ambiguous', shows[0][1]
    return None


def card_episode(ident, seasons, cards, show, cache):
    """Match a unique season and episode from a local title card."""
    names = {library.normalized_title(line) for line in cards}
    names = {name for name in names if len(name) >= 5}
    if not names:
        return None
    languages = dict.fromkeys((show.get('catalog_language', 'es-ES'), 'es-ES'))
    if show.get('original_language') == 'en':
        languages['en-US'] = None
    matches = set()
    for season in seasons:
        for language in languages:
            key = ('episodes', ident, season, language)
            if key not in cache:
                cache[key] = catalog.get(f'tv/{ident}/season/{season}', language=language).get('episodes', [])
            for episode in cache[key]:
                title = library.normalized_title(episode.get('name'))
                if title in names and not re.fullmatch(r'(?:episodio|episode|capitulo)\d+', title):
                    matches.add((season, episode['episode_number']))
            if len(seasons) == 1 and matches:
                break
    return next(iter(matches)) if len(matches) == 1 else None


def indexed_episode(index_dir, ident, seasons, disc, duration):
    """Match a local, verified disc index by title structure, never by playlist alone."""
    if index_dir is None or not disc.get('size'):
        return None
    try:
        index = json.loads((index_dir / f'{int(ident)}.json').read_text())
        if index['tmdb_id'] != ident:
            return None
        matches = {(item['season'], item['episode']) for item in index['titles']
                   if item['season'] in seasons and item['playlist'] == disc['playlist']
                   and item['size'] == disc['size'] and abs(item['duration'] - duration) <= 1
                   and isinstance(item['episode'], int) and item['episode'] > 0}
        return next(iter(matches)) if len(matches) == 1 else None
    except (OSError, ValueError, TypeError, KeyError):
        return None


def identify(source, disc, path, duration, cache, *, assistant=None, index_dir=None):
    options = {'language': disc['language']} if disc.get('language') else {}
    value = disc_name(source, disc.get('label', ''))
    series = value['season'] is not None or disc['multiple']
    value.update(media_type='tv' if series else 'movie', category=None)
    value['category'] = catalog.category(value, str(source))
    if disc['multiple']:
        value['episode'] = None
    cards = None
    if not catalog.configured():
        return value
    try:
        kinds = ('tv',) if series else ('movie', 'tv')
        if 'match' not in cache:
            cache['match'] = None if GENERIC.fullmatch(value['title']) else lookup(value, kinds)
        if not cache['match']:
            cards = read_cards(path, duration)
            for line in cards[:6]:
                if len(library.normalized_title(line)) < 5:
                    continue
                match = lookup({'title': line}, kinds)
                if match:
                    cache['match'] = match
                    break
        if not cache['match'] and assistant and not cache.get('ai_attempted'):
            cache['ai_attempted'] = True
            suggestion = metadata.suggest(source.name, assistant)
            # A catalogue match for another edition cannot override the disc's year.
            if value.get('year') is not None:
                if suggestion.get('year') not in (None, value['year']):
                    return value
                suggestion = {**suggestion, 'year': value['year']}
            cache['match'] = lookup(suggestion, kinds)
        if not cache['match']:
            return value
        kind, ident = cache['match']
        number = value['episode']
        if kind == 'movie':
            if 'movie' not in cache:
                cache['movie'] = catalog.details(ident, kind, **options)
            return cache['movie']
        if 'show' not in cache:
            cache['show'] = catalog.details(ident, 'tv', **options)
        show = cache['show']
        season = value['season']
        if season is None:
            if 'seasons' not in cache:
                cache['seasons'] = [s['season_number'] for s in catalog.get(f'tv/{ident}').get('seasons', [])
                                    if s['season_number'] > 0]
            seasons = cache['seasons']
            if len(seasons) == 1:
                season = seasons[0]
        else:
            seasons = [season]
        if kind != 'ambiguous':
            value = {**show, 'season': season, 'episode': None}
        if number is None and kind == 'tv':
            match = indexed_episode(index_dir, ident, seasons, disc, duration)
            if match:
                season, number = match
        if number is None and seasons:
            if cards is None:
                cards = read_cards(path, duration)
            match = card_episode(ident, seasons, cards, show, cache)
            if match:
                season, number = match
        if season is None or number is None:
            return value
        assigned = cache.setdefault('assigned', {})
        key = (season, number)
        if key in assigned and assigned[key] != disc['playlist']:
            return value
        episode = catalog.details(ident, 'tv', season, number, **options)
        assigned[key] = disc['playlist']
        return episode
    except (ValueError, KeyError, TypeError):
        return value
