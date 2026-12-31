"""Every text a user can read has a correct translation in each language.

The texts are read from the sources: index.html, app.js and the messages of the Python
code. A value inserted in a text becomes {v1}, {v2}..., and each branch of a condition is a
text of its own. Each text is then looked up like static/i18n.js does it.

List the texts that one language needs, as JSON with the English translation of each one:

    python -B tests/test_locales.py de
"""
import ast
import itertools
import json
import re
import sys
import unicodedata
import unittest
from html.parser import HTMLParser
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent.parent / 'hwencoderx'
STATIC = PACKAGE / 'static'
SPANISH = 'áéíóúüñÁÉÍÓÚÜÑ¿¡'
ATTRIBUTES = ('aria-label', 'placeholder', 'title')
# An inserted value, and markup that splits a text in two.
VALUE, BREAK = '\ue000', '\ue001'
MARKUP = re.compile(r'</?[a-z]')

# Names and units that are written the same in every language.
NAMES = """Chat Completions|Dolby Vision|DRM PRIME|Full HD|Quick Sync|HWEncoderX|libplacebo|nvidia-smi|libbluray
    |MPEG-2|MPEG-4|Blu-ray|OpenCL|Vulkan|FFmpeg|ProRes|Lanczos|Mobius|Reinhard|Telegram|GitHub|NVIDIA|Intel|WebM
    |Annex B|ffmpeg|CEA-608|Compute|Blitter|BT\\.2020|BT\\.2390|BT\\.709|HDR10\\+|HDR10|H\\.264|H\\.265|VC-1|HEVC|MJPEG|NVENC|VAAPI|MKV|MP4
    |MPEG|MPG|M2TS|M4V|MOV|AVI|TS|AV1|AVC|VP8|VP9|QSV|CUDA|VMAF|TMDB|HDR|HLG|SDR|RPU|FEL|MEL|SEI|NAL|DTS|ISO|NFO|QHD
    |UHD|HD|4K|VRAM|RAM|GPU|CPU|iGPU|FPS|VBR|CQ|AQ|PQ|DV|DRM|PCI|PID|PGS|HTTPS|URL|API|DVB|TTML|XSUB
    |Mbps|MHz|GiB|MiB|GB|MB""".replace('\n    ', '')
NAME = re.compile(rf'(?<![\w.])(?:{NAMES})(?![\w+])')
UNIT = re.compile(r'(?<=[\d\ue010-\ue0ff])(?: ?(?:min|°C|W|s|m)|p)(?!\w)|\bv(?=\d)|\bS(?=[\d\ue010-\ue0ff])|(?<=[\d\ue010-\ue0ff])E(?=[\d\ue010-\ue0ff])')

# Without a capital letter or an accent they look like identifiers, but they are shown.
WORDS = {'suave', 'medio', 'alto', 'predeterminado', 'forzado', 'teletexto', 'desconocido',
         'sin idioma', 'valor {v1}', 'tone mapping {v1}'}
# Strings that look like texts and never reach the interface.
IGNORED = {
    # Web platform.
    'DELETE', 'NFD', 'UTC', 'Content-Type',
    # Output of other programs that the code recognizes.
    'Mastering display metadata', 'Content light level metadata', 'Dolby Vision Metadata', 'Non-monotonic DTS',
    'File doesn\'t contain dynamic metadata', 'Package id', 'Device Minor', 'Not Supported', 'DOLBY VISION',
    'RateControlMethod: VBR', 'ExtBRC: ON', 'LookAheadDepth: 24',
    # Caught by the caller, which shows its own message.
    'Model catalogue too large', 'Invalid model catalogue',
    # Names of files and folders, and the title that a connection test sends.
    '{v1} - Título {v2}.mkv', '{v1} - Versión {v2}{v3}', 'Documentales/Películas', 'CHAPTER{v1}NAME=Capítulo {v2}',
    'The Matrix (1999).mkv', 'Season', 'Season {v1}', '[CHAPTER] TIMEBASE=1/90000 START={v1} END={v2}',
    # Part of a list of formats, which is shown as it is.
    '{v1} {v2} bits',
    # Stored with the hardware or the job, and only compared.
    'Dedicada', 'No expuesta', 'Matroska',
    # It stops the start and is only written to the container log.
    'Entrada y salida deben ser carpetas independientes, sin anidación',
}
# Functions whose texts go to Telegram or, like the one above, to the container log.
IGNORED_FUNCTIONS = {'telegram.summary', 'auth.__init__', 'auth._load'}


def canonical(text):
    """The text as a key of the locale files."""
    number = itertools.count(1)
    return re.sub(VALUE, lambda _: f'{{v{next(number)}}}', ' '.join(text.split()))


def has_words(text):
    return any(character.isalpha() for character in text)


class Markup(HTMLParser):
    """The texts and attributes that i18n.js translates in a document or a fragment."""
    VOID = {'area', 'br', 'col', 'hr', 'img', 'input', 'link', 'meta', 'source', 'track', 'use', 'path', 'circle'}

    def __init__(self, source):
        super().__init__(convert_charrefs=True)
        self.texts, self.open, self.text = [], [], ''
        self.feed(source)
        self.close()
        self.end_text()

    def end_text(self):
        if self.text and not any(hidden for _, hidden in self.open):
            self.texts.append(self.text)
        self.text = ''

    def handle_data(self, data):
        self.text += data

    def handle_starttag(self, tag, attributes):
        self.end_text()
        values = dict(attributes)
        hidden = 'data-i18n-ignore' in values or tag in ('script', 'style', 'textarea', 'code')
        if not hidden and not any(hidden for _, hidden in self.open):
            self.texts += [values[name] for name in ATTRIBUTES
                           if values.get(name) and f'data-i18n-ignore-{name}' not in values]
            if tag == 'meta' and values.get('name') == 'description':
                self.texts.append(values['content'])
        if tag not in self.VOID:
            self.open.append((tag, hidden))

    def handle_startendtag(self, tag, attributes):
        self.handle_starttag(tag, attributes)
        if tag not in self.VOID:
            self.open.pop()

    def handle_endtag(self, tag):
        self.end_text()
        if any(tag == name for name, _ in self.open):
            while self.open.pop()[0] != tag:
                pass


def tokenize(source, at=0, closing=None):
    """JavaScript tokens (kind, value, position). A group or a template holds its own tokens."""
    operators = ('===', '!==', '...', '=>', '==', '!=', '?.', '??', '||', '&&', '+=', '<=', '>=', '++', '--')
    tokens = []
    while at < len(source):
        character = source[at]
        if character.isspace():
            at += 1
        elif source.startswith('//', at):
            at = source.find('\n', at) if '\n' in source[at:] else len(source)
        elif source.startswith('/*', at):
            at = source.index('*/', at) + 2
        elif character == closing:
            return tokens, at + 1
        elif character in '([{':
            inner, end = tokenize(source, at + 1, {'(': ')', '[': ']', '{': '}'}[character])
            tokens.append((character, inner, at))
            at = end
        elif character in '"\'':
            end = re.compile(rf'(?:\\[\s\S]|[^\\{character}])*').match(source, at + 1).end()
            tokens.append(('text', unescape(source[at + 1:end]), at))
            at = end + 1
        elif character == '`':
            parts, start, at = [], at, at + 1
            while source[at] != '`':
                if source.startswith('${', at):
                    inner, at = tokenize(source, at + 2, '}')
                    parts.append(inner)
                else:
                    end = re.compile(r'(?:\\[\s\S]|\$(?!\{)|[^\\`$])+').match(source, at).end()
                    parts.append(unescape(source[at:end]))
                    at = end
            tokens.append(('template', parts, start))
            at += 1
        elif character == '/' and (not tokens or tokens[-1][0] == 'operator' or tokens[-1][1] == 'return'):
            at = re.compile(r'/(?:\\.|\[(?:\\.|[^\]\\])*\]|[^/\\\[\n])+/\w*').match(source, at).end()
            tokens.append(('regex', '', at))
        elif match := re.compile(r'[\w$]+').match(source, at):
            tokens.append(('word', match[0], at))
            at = match.end()
        else:
            operator = next((item for item in operators if source.startswith(item, at)), character)
            tokens.append(('operator', operator, at))
            at += len(operator)
    return tokens, at


def unescape(text):
    def character(match):
        code = match[1] or match[2] or match[3]
        return chr(int(code, 16)) if code else {'n': '\n', 't': '\t', 'r': '\r', '\n': ''}.get(match[4], match[4])
    return re.sub(r'\\(?:u\{([\da-fA-F]+)\}|u([\da-fA-F]{4})|x([\da-fA-F]{2})|([\s\S]))', character, text)


def split(tokens, separators):
    parts = [[]]
    for token in tokens:
        if token[0] in ('operator', 'word') and token[1] in separators:
            parts.append([])
        else:
            parts[-1].append(token)
    return parts


def combine(options):
    """Every way of joining one option of each part."""
    if all(option == [VALUE] for option in options):  # An addition.
        return [VALUE]
    return [''.join(choice) for choice in itertools.product(*[list(dict.fromkeys(option)) for option in options])]


class Script:
    """The texts of a script: strings, templates, concatenations and the markup in them."""
    SEPARATORS = {',', ';', '=>', '=', '+=', 'return', 'throw', 'const', 'let', 'var', 'await', 'else'}
    COMPARISONS = {'===', '!==', '==', '!=', '<', '>', '<=', '>=', 'in', 'instanceof', '!'}
    # Functions that take identifiers, selectors, addresses or separators.
    IDENTIFIERS = set('''$ querySelector querySelectorAll getElementById addEventListener removeEventListener add remove
        toggle contains closest api fetch includes startsWith endsWith join split replace getItem setItem createElement
        icon hasOwn setAttribute getAttribute hasAttribute removeAttribute presentModal'''.split())

    def __init__(self, source):
        self.source, self.texts = source, []
        self.walk(tokenize(source)[0])

    def add(self, text, at, visible=False):
        line = self.source.count('\n', 0, at) + 1
        self.texts += [(part, f'app.js:{line}', visible) for part in text.split(BREAK)]

    def walk(self, tokens, identifiers=False):
        """Find the expressions of a list of tokens."""
        expression, conditions = [], 0

        def finish(key=False):
            single = len(expression) == 1 and expression[0][0] == 'text'
            if expression and not (single and (key or identifiers)):
                for text in self.options(expression):
                    self.add(text, expression[0][2])
            expression.clear()

        for token in tokens:
            operator = token[1] if token[0] in ('operator', 'word') else None
            if operator == '?':
                conditions += 1
            if operator == ':' and not conditions:
                finish(key=True)
            elif operator in self.SEPARATORS:
                finish()
                conditions = 0
            else:
                conditions -= operator == ':'
                expression.append(token)
        finish()

    def options(self, tokens):
        """The texts an expression can give."""
        if not tokens:
            return ['']
        operators = [token[1] if token[0] == 'operator' else None for token in tokens]
        if '?' in operators:
            start = operators.index('?')
            depth = 0
            for end in range(start + 1, len(operators)):
                if operators[end] == ':' and not depth:
                    break
                depth += (operators[end] == '?') - (operators[end] == ':')
            self.inside(tokens[:start])
            return self.options(tokens[start + 1:end]) + self.options(tokens[end + 1:])
        if '||' in operators or '??' in operators:
            return [text for part in split(tokens, {'||', '??'}) for text in self.options(part)]
        if '&&' in operators:
            *conditions, result = split(tokens, {'&&'})
            for condition in conditions:
                self.inside(condition)
            return self.options(result) + ['']
        if any(token[0] in ('operator', 'word') and token[1] in self.COMPARISONS for token in tokens):
            return self.inside(tokens)
        if '+' in operators:
            return combine([self.options(part) for part in split(tokens, {'+'})])
        if len(tokens) == 1:
            kind, value, at = tokens[0]
            if kind in ('text', 'template'):
                parts = [value] if kind == 'text' else value
                if any(isinstance(part, str) and MARKUP.search(part) for part in parts):
                    self.markup(parts, at)
                    return [BREAK]
                return combine([[part] if isinstance(part, str) else self.options(part) for part in parts])
            if kind == '(':
                return self.options(value)
        if len(tokens) == 2 and tokens[0][1] in ('esc', 'translate', 'String') and tokens[1][0] == '(':
            return self.options(tokens[1][1])
        return self.inside(tokens)

    def inside(self, tokens):
        """An expression with a value that is only known when it runs. It can hold other texts."""
        for index, token in enumerate(tokens):
            before = tokens[index - 1][1] if index and tokens[index - 1][0] == 'word' else ''
            after = tokens[index + 1][1] if index + 1 < len(tokens) else ''
            if token[0] in ('(', '[', '{'):
                names = token[0] == '(' and before in self.IDENTIFIERS
                if before == 'setAttribute' and token[1][0][1] in ATTRIBUTES:
                    names = False
                self.walk(token[1], names)
            elif token[0] == 'template' or token[0] == 'text' and after == '.':
                for text in self.options([token]):
                    self.add(text, token[2])
        return [BREAK if self.has_markup(tokens) else VALUE]

    def has_markup(self, tokens):
        for kind, value, _ in tokens:
            if kind == 'text' and MARKUP.search(value) or kind == 'word' and value == 'icon':
                return True
            if kind in ('(', '[', '{') and self.has_markup(value):
                return True
            if kind == 'template' and any(MARKUP.search(part) if isinstance(part, str) else self.has_markup(part)
                                          for part in value):
                return True
        return False

    def markup(self, parts, at):
        """Texts of a template with markup. Its expressions are marked, and expanded in each text."""
        source, values = '', []
        for part in parts:
            if isinstance(part, str):
                source += part
                continue
            tag = source[source.rfind('<'):] if source.rfind('<') > source.rfind('>') else ''
            attribute = re.search(r'([\w-]+)="[^"]*$', tag)
            if attribute and attribute[1] not in ATTRIBUTES:
                continue
            options = self.options(part)
            if tag and not attribute:
                # A complete attribute that depends on a condition.
                for text in options:
                    for value in re.findall(rf'(?:{"|".join(ATTRIBUTES)})="([^"]*)"', text):
                        self.add(value, at, True)
                continue
            source += chr(0xe100 + len(values))
            values.append(options)
        for text in Markup(source).texts:
            for option in combine([values[ord(mark) - 0xe100] if 0xe100 <= ord(mark) < 0xe100 + len(values) else [mark]
                                   for mark in text]):
                self.add(option, at, True)


class Server(ast.NodeVisitor):
    """The messages of a Python module."""
    IDENTIFIERS = {'compile', 'sub', 'match', 'search', 'fullmatch', 'findall', 'warning', 'exception', 'info',
                   'startswith', 'endswith', 'replace', 'split', 'strip', 'getenv', 'pop', 'setdefault'}

    def __init__(self, path):
        self.module, self.scope, self.constants, self.texts = path.stem, [], [{}], []
        self.visit(ast.parse(path.read_text()))

    def add(self, node):
        for text in self.options(node):
            # A query can store a message.
            if re.match(r'\s*(?:SELECT|INSERT|UPDATE|DELETE|CREATE|ALTER|PRAGMA|WHERE|CASE|COALESCE|TEXT|INTEGER)\b', text):
                texts = re.findall(r"detail='([^']+)'", text)
            else:
                texts = [text]
            if f'{self.module}.{self.scope[-1] if self.scope else ""}' not in IGNORED_FUNCTIONS:
                self.texts += [(text, f'{self.module}.py:{node.lineno}', False) for text in texts]

    def options(self, node):
        if isinstance(node, ast.Constant):
            return [node.value if isinstance(node.value, str) else VALUE]
        if isinstance(node, ast.IfExp):
            self.visit(node.test)
            return self.options(node.body) + self.options(node.orelse)
        if isinstance(node, ast.BoolOp):
            return [text for value in node.values for text in self.options(value)]
        if isinstance(node, ast.JoinedStr):
            return combine([self.options(value) for value in node.values])
        if isinstance(node, ast.FormattedValue):
            return self.options(node.value)
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            return combine([self.options(node.left), self.options(node.right)])
        if isinstance(node, ast.Name) and node.id in self.constants[-1]:
            return self.constants[-1][node.id]
        self.visit(node)
        return [VALUE]

    def visit_FunctionDef(self, node):
        # A message can include another one that was chosen before.
        constants = {}
        for item in ast.walk(node):
            if isinstance(item, ast.Assign) and len(item.targets) == 1 and isinstance(item.targets[0], ast.Name):
                values = [item.value.body, item.value.orelse] if isinstance(item.value, ast.IfExp) else [item.value]
                constants.setdefault(item.targets[0].id, []).extend(
                    value.value if isinstance(value, ast.Constant) and isinstance(value.value, str) else None
                    for value in values)
            if isinstance(item, (ast.For, ast.comprehension)):
                constants.update({name.id: [None] for name in ast.walk(item.target) if isinstance(name, ast.Name)})
        self.constants.append({name: values for name, values in constants.items() if None not in values})
        self.scope.append(node.name)
        self.generic_visit(node)
        self.scope.pop()
        self.constants.pop()

    visit_Constant = visit_JoinedStr = visit_IfExp = lambda self, node: self.add(node)

    def visit_BinOp(self, node):
        self.add(node) if isinstance(node.op, ast.Add) else self.generic_visit(node)

    def visit_Expr(self, node):
        if not isinstance(node.value, ast.Constant):  # Documentation.
            self.generic_visit(node)

    def visit_Assign(self, node):
        target = node.targets[0]
        key = target.slice if isinstance(target, ast.Subscript) else None
        # The first Telegram message has its own translations.
        if getattr(key, 'value', None) != 'basis' and getattr(target, 'id', None) != 'WELCOME':
            self.visit(node.value)

    def visit_Compare(self, node):
        pass

    def visit_Subscript(self, node):
        self.visit(node.value)

    def visit_Dict(self, node):
        for key, value in zip(node.keys, node.values):
            # The origin of a quality value is stored with the job and not shown.
            if not isinstance(key, ast.Constant) or key.value not in ('basis', 'scope') or self.module == 'media':
                self.visit(value)

    def visit_Call(self, node):
        name = getattr(node.func, 'attr', getattr(node.func, 'id', ''))
        self.visit(node.func)
        for value in node.args[name == 'get':]:  # The first value is a key.
            if name not in self.IDENTIFIERS:
                self.visit(value)
        for keyword in node.keywords:
            if keyword.arg != 'basis':
                self.visit(keyword.value)


def readable(text, visible):
    """Whether a string is a text, and not an identifier, an address, a selector or a pattern."""
    if text in IGNORED or not has_words(re.sub(r'\{v\d+\}', '', text)):
        return False
    # The last two are parts of the request to the AI provider.
    if re.match(r'https?://|/[a-z]|[.\[#][a-z]|\(\?|[a-z-]+=|Bearer |Identify a movie ', text):
        return False
    if visible or text in WORDS:
        return True
    spanish = any(character in SPANISH for character in text)
    if ' ' in text:
        return text[0].isupper() or text[0].isdigit() or text[0] == '{' or spanish or bool(NAME.match(text))
    return spanish or bool(re.fullmatch(r'[A-Z][a-z]+(?::|…)?', text))


def source_texts():
    """Every text of the interface with the first place that uses it."""
    found = {}
    page = Markup((STATIC / 'index.html').read_text()).texts
    script = Script((STATIC / 'app.js').read_text()).texts
    server = [text for path in sorted(PACKAGE.glob('*.py')) for text in Server(path).texts]
    for text, place, visible in [(text, 'index.html', True) for text in page] + script + server:
        # Some texts are added after another one, which already has its own translation.
        text = canonical(text).removeprefix('· ')
        if readable(text, visible):
            found.setdefault(text, place)
    return found


class Dictionary:
    """The search of static/i18n.js."""
    LETTERS = r'[^\W\d_]'
    FIGURE = (r'((?:[-−+≈<>≤≥] ?)?\d[\d.,:–-]*(?: ?(?:%|×|°C|[KMGT]i?B|[KMG]?bps|FPS|MHz|W|s|m))?|—)')

    def __init__(self, messages):
        self.messages, self.templates, self.used = messages, [], set()
        for source, translation in messages.items():
            if '{v' not in source:
                continue
            parts = re.split(r'(\{v\d+\})', source)
            fixed = parts[::2]
            words = re.findall(rf'{self.LETTERS}+', ' '.join(fixed))
            figures = all(re.fullmatch(rf'{self.LETTERS}{{1,3}}|Mbps', word) for word in words)
            expression = ''.join(
                re.escape(part) if index % 2 == 0
                else self.FIGURE if figures or len(words) == 1 and index == 1 and not parts[0] else '(.*?)'
                for index, part in enumerate(parts))
            if len(''.join(fixed)) >= 2:
                self.templates.append((len(''.join(fixed)), re.compile(expression), fixed, parts[1::2], source, translation))
        self.templates.sort(key=lambda template: -template[0])

    def translate(self, text, missing):
        """The translation of a text. The parts that have none are added to `missing`."""
        if text in self.messages:
            self.used.add(text)
            return self.messages[text]
        for _, expression, fixed, positions, source, translation in self.templates:
            if all(part in text for part in fixed) and (match := expression.fullmatch(text)):
                self.used.add(source)
                values = {name: self.translate(value.strip(), missing) for name, value in zip(positions, match.groups())}
                return re.sub(r'\{v\d+\}', lambda name: values.get(name[0], ''), translation)
        if ' · ' in text:
            return ' · '.join(self.translate(part, missing) for part in text.split(' · '))
        sentences = re.sub(r'([.!?…]) (?=[¿¡A-ZÁÉÍÓÚÑ])', r'\1\n', text).split('\n')
        if len(sentences) > 1:
            parts = []
            result = ' '.join(self.translate(sentence, parts) for sentence in sentences)
            # Without any of its sentences, the whole text is the one to translate.
            missing += [text] if len(parts) == len(sentences) else parts
            return result
        if has_words(re.sub(r'[\ue010-\ue0ff]', '', UNIT.sub('', NAME.sub('', text)))):
            missing.append(text)
        return text

    def look_up(self, source):
        """Try a text with names and with figures as its values. Return what has no translation."""
        count = len(re.findall(r'\{v\d+\}', source))
        best = None
        for kinds in itertools.islice(itertools.product((True, False), repeat=count), 64):
            values = [chr(0xe010 + index) if name else str(99001 + index) for index, name in enumerate(kinds)]
            text = source
            for index, value in enumerate(values, 1):
                text = text.replace(f'{{v{index}}}', value)
            missing = []
            result = self.translate(text, missing)
            missing = [re.sub(r'[\ue010-\ue0ff]|990\d\d', VALUE, part) for part in missing]
            if not missing:
                lost = [value for value in values if value not in result]
                return [f'{source} (loses a value)'] if lost else []
            if best is None or len(missing) < len(best):
                best = missing
        return [canonical(part) for part in best]


def load(language):
    def unique(pairs):
        repeated = {key for key, _ in pairs if sum(key == other for other, _ in pairs) > 1}
        if repeated:
            raise ValueError(f'{language}.json repeats {sorted(repeated)}')
        return dict(pairs)
    return json.loads((STATIC / 'locales' / f'{language}.json').read_text(), object_pairs_hook=unique)


def coverage(messages, texts):
    """The texts without a translation, and the keys that no text uses."""
    dictionary = Dictionary(messages)
    missing = {part: place for text, place in reversed(texts.items()) for part in dictionary.look_up(text)}
    return dict(reversed(missing.items())), [key for key in messages if key not in dictionary.used]


def pending(language):
    """The keys that a language needs, with their English translation."""
    messages, english, keys = Dictionary(load(language)), Dictionary(load('en')), {}
    for text in source_texts():
        if messages.look_up(text):
            english.used.clear()
            without = english.look_up(text)
            keys.update({key: english.messages[key] for key in sorted(english.used) if key not in messages.messages})
            keys.update(dict.fromkeys(without, ''))
    return keys


def faults(source, text):
    """What is wrong in the form of one translation."""
    found = []
    if not text.strip():
        return ['it is empty']
    placeholders = re.compile(r'\{v\d+\}')
    if sorted(placeholders.findall(source)) != sorted(placeholders.findall(text)):
        found.append('its values do not match')
    if re.search(r'[{}]', placeholders.sub('', text)):
        found.append('it has a broken placeholder')
    if re.search(r'&(?:\w+|#\w+);', text):
        found.append('it has an HTML entity')
    if text != text.strip() or '  ' in text or re.search(r'[\n\t]', text):
        found.append('it has stray spaces')
    if re.search(r' [,.)](?!\w)|\( ', text):
        found.append('it has a space in the wrong place')
    plain = placeholders.sub('', text)
    stray = {character for character in plain if character not in source and not character.isspace() and (
        'LATIN' not in unicodedata.name(character, '') if character.isalpha()
        else not character.isdigit() and character not in '.,;:!?…()%/+-–—\'’‘‚"“”„«»‹›·&')}
    if stray:
        found.append(f'it has stray symbols: {" ".join(sorted(stray))}')
    if set(plain) & set('¿¡ñ'):
        found.append('it is still in Spanish')
    # A plural mark or an ending after a colon can follow a name.
    names = {name for name in NAME.findall(source) if not re.search(rf'(?<![\w.]){re.escape(name)}(?:s\b|(?![\w+]))', text)}
    if names:
        found.append(f'it changes a name: {", ".join(sorted(names))}')

    def ending(value):
        return value.rstrip('"”“«»’) \u00a0\u202f')[-1:] if value.rstrip()[-1:] in '.…:?' else ''
    if ending(source) != ending(text):
        found.append('its final punctuation does not match')
    if source.lstrip('¿¡«')[:1].isupper() and not NAME.match(source) and text.lstrip('«“„"')[:1].islower():
        found.append('it starts in lower case')
    if len(re.findall(r'[^\W\d_]{4,}', NAME.sub('', plain))) > 3 and source == text:
        found.append('it is the Spanish text')
    return found


class LocaleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.texts = source_texts()
        page = (STATIC / 'index.html').read_text()
        cls.languages = sorted(set(re.findall(r'<button[^>]*role="menuitemradio"[^>]*\blang="(\w+)"', page)) - {'es'})

    def test_the_texts_are_found(self):
        """One example of each way of writing a text, so that a change in the search is noticed."""
        for text in ('Fichas y carátulas de', 'Buscar un archivo…', 'HWEncoderX · Control de vídeo',
                     'Regla guardada', '{v1} vídeos retirados de la cola', 'Ver resultado de {v1}', '{v1} AJUSTES',
                     'Crea una nueva versión con el perfil vigente', 'La salida ya existe. No se sobrescribirá.',
                     'No hay permiso para leer el archivo. {v1}', 'Cancelado por el usuario',
                     'Recompresión a {v1} verificada'):
            self.assertIn(text, self.texts)

    def test_each_language_has_a_file(self):
        self.assertEqual(self.languages, sorted(path.stem for path in (STATIC / 'locales').glob('*.json')))
        self.assertGreater(len(self.languages), 1)

    def test_every_text_has_a_translation(self):
        for language in self.languages:
            with self.subTest(language=language):
                missing, _ = coverage(load(language), self.texts)
                if missing:
                    self.fail(f'{language}.json has no translation for {len(missing)} texts:\n'
                              + '\n'.join(f'  {place}  {text}' for text, place in missing.items()))

    def test_no_key_is_unused(self):
        for language in self.languages:
            with self.subTest(language=language):
                _, unused = coverage(load(language), self.texts)
                self.assertFalse(unused, f'{language}.json has {len(unused)} keys that no text uses:\n' + '\n'.join(unused))

    def test_translations_are_well_formed(self):
        for language in self.languages:
            with self.subTest(language=language):
                wrong = [f'  {source}\n    {text}\n    {"; ".join(found)}'
                         for source, text in load(language).items() if (found := faults(source, text))]
                if wrong:
                    self.fail(f'{language}.json has {len(wrong)} wrong translations:\n' + '\n'.join(wrong))


if __name__ == '__main__':
    if len(sys.argv) == 2 and re.fullmatch(r'[a-z]{2}', sys.argv[1]):
        print(json.dumps(pending(sys.argv[1]), ensure_ascii=False, indent=2))
    else:
        unittest.main()
