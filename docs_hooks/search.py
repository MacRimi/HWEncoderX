"""Use a separate Material search index for each documentation language."""

import json
from pathlib import Path

from mkdocs.plugins import event_priority
from mkdocs.utils import get_relative_url


def on_page_context(context, *, page, config, nav):
    # Material resolves the index and its result links from the page's base URL.
    i18n = config.plugins["i18n"]
    if not i18n.is_default_language_build:
        context["base_url"] = get_relative_url(f"{i18n.current_language}/", page.url)
    return context


@event_priority(-100)
def on_post_build(*, config):
    # Wait until mkdocs-static-i18n has merged the entries from its nested builds.
    i18n = config.plugins["i18n"]
    if i18n.building:
        return

    site = Path(config.site_dir)
    index_path = Path("search/search_index.json")
    index = json.loads((site / index_path).read_text(encoding="utf-8"))
    entries = {locale: [] for locale in i18n.build_languages}
    for doc in index["docs"]:
        prefix, _, location = doc["location"].partition("/")
        if prefix in entries:
            entries[prefix].append({**doc, "location": location})
        else:
            entries[i18n.default_language].append(doc)

    for locale, docs in entries.items():
        root = site if locale == i18n.default_language else site / locale
        path = root / index_path
        path.parent.mkdir(parents=True, exist_ok=True)
        # Lunr has no Slovak stemmer. Use its standard tokenizer without stemming.
        options = {**index["config"], "lang": [locale]}
        if locale not in index["config"]["lang"]:
            options.update(lang=["en"], pipeline=[])
        path.write_text(json.dumps({"config": options, "docs": docs}, ensure_ascii=False), encoding="utf-8")
