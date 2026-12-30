"""One edition for GitHub, offline reading, and stable GitHub Pages URLs."""

import re
from collections import Counter

from metrics.evidence import snapshot
from validation.book import ROOT, Book, require
from validation.privacy import check_text, safe_path
from website import catalogue, inventory
from website.report import count
from website.templates import EDITION, REPOSITORY, SECTIONS, read

PAGES = ("index.html", "books.html", "quality.html", "license.html", "sources.html")
LICENCES = ("LICENSE-CC-BY-NC-4.0.txt", "LICENSE-PolyForm-Noncommercial-1.0.0.txt")
PREFIXES = ("../pages/", "../sources/", "../../LICENSE-")


def books():
    e = EDITION
    require(set(e) == {"title", "handle", "url", "books", "notes"}, "Invalid edition fields")
    require(re.fullmatch(r"[А-ЯЁа-яё –-]+", e["title"]), "Check the public title")
    require(
        re.fullmatch(r"[a-z0-9-]+", e["handle"])
        and e["url"] == "https://alexvavel.github.io/" + e["handle"] + "/",
        "Check the project URL",
    )
    require(
        e["books"]
        and len(set(e["books"])) == len(e["books"])
        and not set(e["books"]) & {p[:-5] for p in PAGES},
        "Duplicate book or page ID",
    )
    require(
        set(e["notes"]) <= set(e["books"]) and all(type(t) is str for t in e["notes"].values()),
        "Check the coverage notes",
    )
    return [Book(slug) for slug in e["books"]]


def entry_count(confession, n):
    if confession:
        return count(n, "именная строка", "именные строки", "именных строк")
    return count(n, "запись", "записи", "записей")


def readme(items, rows, pages):
    years = [y for row in rows for y in row["years"]]
    scope = count(len(rows), "источник", "источника", "источников")
    dated = f"{min(years)}–{max(years)}" if years else ""
    undated = sum(not row["years"] for row in rows)
    scope += f" · {dated}" if dated else ""
    if undated:
        scope += f" · {undated} без даты"
    table = ["| Год | Церковь и дело | Вид источника | В расшифровке |", "| --- | --- | --- | ---: |"]
    counts = Counter()
    for book in items:
        d = book.data
        kind = "Исповедная ведомость" if book.confession else "Метрическая книга"
        counts[book.confession] += len(book.rows)
        link = f"[{d['year']}]({EDITION['url']}{book.slug}.html)"
        place = f"{d['church']} · {d['ref']}"
        table.append(f"| {link} | {place} | {kind} | {entry_count(book.confession, len(book.rows))} |")
    coverage = " · ".join([catalogue.year_list(items)] + [entry_count(k, n) for k, n in counts.items()])
    links = list(SECTIONS)
    for name in ("quality.html", "license.html"):
        links.append((name, re.search(r"<h1>([^<]+)</h1>", pages[name])[1]))
    nav = " · ".join(
        f"[{label}]({EDITION['url']}{name if name != 'index.html' else ''})" for name, label in links
    )
    fields = dict(
        TITLE=EDITION["title"],
        NAV=nav,
        URL=EDITION["url"],
        REPOSITORY=REPOSITORY,
        INVENTORY=scope,
        COVERAGE=coverage,
        BOOKS="\n".join(table),
    )
    return re.sub(r"%([A-Z]+)%", lambda m: fields[m[1]], read("readme.md"))


def offline(name, html, readers):
    """Adapt only the links crossing directories, including indexed search destinations."""
    require(not any(k in html for k in (*PREFIXES, "{{", "{%")), "Reserved path or template delimiter")
    if name in PAGES:
        for reader in readers:
            html = html.replace('"' + reader, '"../sources/' + reader)
        if name == "license.html":
            html = html.replace('href="LICENSE-', 'href="../../LICENSE-')
    else:
        for page in PAGES:
            html = html.replace('href="' + page, 'href="../pages/' + page)
    return html


def route(name, folder):
    """A tiny Jekyll page publishes each ready file at its original flat address."""
    return (
        "---\nlayout: null\npermalink: /" + name + "\n---\n"
        "{% capture body %}{% include " + folder + "/" + name + " %}{% endcapture %}"
        "{{ body | replace: '../pages/', '' | replace: '../sources/', '' "
        "| replace: '../../LICENSE-', 'LICENSE-' }}"
    )


def render():
    items = books()
    snapshots = [snapshot(b) for b in items]
    records = inventory.rows()
    pages = catalogue.build(items, snapshots, records)
    readers = [book.slug + ".html" for book in items]
    require(pages.keys() == set(PAGES) | set(readers), "Wrong page set")
    generated = {
        "README.md": readme(items, records, pages),
        "LICENSE.md": read("license.md").replace("@PROJECT_TITLE@", EDITION["title"]),
    }
    for name, html in pages.items():
        folder = "pages" if name in PAGES else "sources"
        generated[f"website/{folder}/{name}"] = offline(name, html, readers)
        generated[f"routes/{name}"] = route(name, folder)
    for text in generated.values():
        check_text(text)
        require(not re.search(r"@[A-Z_]+@|%LIMITS%", text), "Unresolved template field")
    return generated


def write(outputs):
    """Validate every destination before writing any output."""
    for name in outputs:
        p = safe_path(ROOT / name)
        require(not p.exists() or p.is_file(), "Invalid output")
    for name, text in outputs.items():
        p = ROOT / name
        p.parent.mkdir(parents=True, exist_ok=True)
        if not p.exists() or p.read_bytes() != text.encode("utf-8"):
            p.write_bytes(text.encode("utf-8"))
