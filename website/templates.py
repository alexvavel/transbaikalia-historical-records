"""Inline the shared site layout, colours and search for the offline edition."""

from html import escape
from pathlib import Path

from validation.book import ROOT
from validation.privacy import load_json, read_text

EDITION = load_json(ROOT / "sources/edition.json")
TITLE = escape(EDITION["title"])
REPOSITORY = "https://github.com/alexvavel/" + EDITION["handle"]
PROJECT_LINK = f'<a href="{escape(REPOSITORY)}">Проект на GitHub</a>'
RIGHTS = (
    """<a href="https://creativecommons.org/licenses/by-nc/4.0/deed.ru" rel="license">CC BY-NC 4.0</a> · <a href="license.html">Условия использования</a> · """
    + PROJECT_LINK
)
SECTIONS = (("index.html", "Опись источников"), ("books.html", "Проиндексированные документы"))


def read(filename):
    return read_text(Path(__file__).parent / "templates" / filename)


def site_layout(page, current=None):
    """One masthead for published pages."""
    links = "".join(
        f'<span aria-current="page">{label}</span>'
        if href == current
        else f'<a href="{href}">{label}</a>'
        for href, label in SECTIONS
    )
    header = f"""<header class="site-header"><span>{TITLE}</span>
<div role="navigation" aria-label="Разделы сайта">{links}</div>
<div class="theme-picker" hidden>
<select id="theme" autocomplete="off" aria-label="Тема оформления">
<option value="auto">Как на устройстве</option>
<option value="light">Светлая</option>
<option value="dark">Тёмная</option>
</select></div></header>"""
    styles = read("site.css") + """</style>
<style id="dark-palette" media="screen and (prefers-color-scheme: dark)">
""" + read("dark.css") + "</style>\n<script>\n" + read("theme.js") + "</script>"
    return page.replace("</style>", styles, 1).replace("@SITE_HEADER@", header)


def template(name):
    page = read(name).replace("@COLOURS@", read("colours.css").rstrip())
    page = (
        page.replace("@PROJECT_TITLE@", TITLE)
        .replace("@RIGHTS@", RIGHTS)
        .replace("@PROJECT_LINK@", PROJECT_LINK)
    )
    if "@SITE_HEADER@" in page:
        current = {"inventory.html": "index.html", "catalogue.html": "books.html"}.get(name)
        page = site_layout(page, current)
    if "@QUALITY_CSS@" in page:
        page = page.replace("@QUALITY_CSS@", read("quality.css").rstrip())
    if "@SEARCH_HELPER@" in page:
        page = page.replace("@SEARCH_HELPER@", read("search.js").rstrip())
    return page
