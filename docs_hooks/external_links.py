"""Open links outside the published guide in a new tab, including theme links."""

from html.parser import HTMLParser
from itertools import accumulate
from urllib.parse import urljoin, urlsplit
from xml.sax.saxutils import quoteattr


class ExternalLinks(HTMLParser):
    def __init__(self, html, page_url, site_url):
        super().__init__()
        self.page_url = page_url
        self.site = urlsplit(site_url)
        self.root = self.site.path.rstrip('/')
        self.line_offsets = list(accumulate((len(line) + 1 for line in html.split('\n')), initial=0))
        self.parts = []
        self.html = html
        self.cursor = 0

    def handle_starttag(self, tag, attrs):
        if tag != 'a':
            return
        attrs = dict(attrs)
        href = attrs.get('href')
        if not href:
            return
        url = urlsplit(urljoin(self.page_url, href))
        if url.scheme not in ('http', 'https'):
            return
        if (url.scheme, url.netloc) == (self.site.scheme, self.site.netloc):
            if url.path == self.root or url.path.startswith(self.root + '/'):
                return
        attrs['target'] = '_blank'
        rel = (attrs.get('rel') or '').split()
        if 'noopener' not in rel:
            rel.append('noopener')
        attrs['rel'] = ' '.join(rel)
        attributes = ' '.join(k if v is None else f'{k}={quoteattr(v)}' for k, v in attrs.items())
        line, column = self.getpos()
        start = self.line_offsets[line - 1] + column
        self.parts.extend((self.html[self.cursor:start], f'<a {attributes}>'))
        self.cursor = start + len(self.get_starttag_text())

    def rewrite(self):
        self.feed(self.html)
        self.close()
        self.parts.append(self.html[self.cursor:])
        return ''.join(self.parts)


def on_post_page(output, *, page, config):
    return ExternalLinks(output, page.canonical_url, config.site_url).rewrite()


def on_post_template(output, *, template_name, config):
    if template_name.endswith('.html'):
        return ExternalLinks(output, urljoin(config.site_url, template_name), config.site_url).rewrite()
    return output
