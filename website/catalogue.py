"""Catalogue, search destinations and annual readers from the same parsed books."""

import json
import re
from html import escape, unescape

from validation.book import require
from website import inventory, report
from website import reader as render
from website.templates import EDITION, RIGHTS, template

NOTES = EDITION["notes"]
LABELS = {"B": "Рождения", "M": "Браки", "D": "Умершие", "T": "Документы"}


def annual_page(b):
    limits = f'<p class="limits">{escape(NOTES[b.slug])}</p>' if b.slug in NOTES else ""
    doc = render.render(b).replace("%LIMITS%", limits)
    if not b.confession:
        doc = re.sub(
            r"(?<=>)[^<]*〃[^<]*(?=<)",
            lambda m: m[0].replace("〃", '<span class="ditto" title="Повтор">〃</span>'),
            doc,
        )
    require(doc.count('class="record"') == len(b.rows), f"Missing records in {b.slug}")
    return doc


def plain(s):
    return unescape(re.sub("<[^>]+>", "", render.markup(s)))


def reported_totals(b):
    """The clerk's totals and the number of surviving rows are distinct."""
    lines = [
        plain(line) for doc in b.docs if doc.key == "totals" for kind, line in doc.lines if kind == ">"
    ]
    houses = next((m[1] for s in lines if (m := re.match(r"^(\d+)\.?\s*∣", s))), None)
    souls = next(
        (m[1] for s in lines if (m := re.search(r"(\d+)\s+душ\b", s.replace("ъ", ""), re.I))), None
    )
    return houses, souls


def catalogue_row(b):
    year = b.data["year"]
    link = f"{b.slug}.html"
    short = b.data["church"].removesuffix(" церковь")
    row = (
        f'<tr><th scope="row"><a href="{link}">{year}</a></th><td><a href="{link}">{escape(short)}</a>'
        f"<small>{escape(b.data['ref'])}</small></td>"
    )
    if b.confession:
        parts = [
            (value, "text-totals", label)
            for value, label in zip(reported_totals(b), ("Дворов по итогу", "Душ по итогу"))
        ]
        target = "#I"
    else:
        stats = b.stats()
        parts = [(stats[key], k, LABELS[k]) for k, key in zip("BMD", ("births", "marriages", "deaths"))]
        target = ""
    for value, anchor, label in parts:
        cell = (
            f'<a href="{link}#{anchor}" aria-label="{label}, {year}, {value}">{value}</a>'
            if value
            else '<span aria-label="нет данных">—</span>'
        )
        row += f'<td data-label="{label}">{cell}</td>'
    total = "Именных строк" if b.confession else "Всего"
    return (
        row
        + f'<td data-label="{total}"><a href="{link}{target}" aria-label="{total}, {year}, {len(b.rows)}">'
        f"{len(b.rows)} <span>→</span></a></td></tr>"
    )


def number(r):
    num = plain(r.number)
    return "№ " + num if r.kind == "M" else re.sub(r"(^| )([мж])(?=\S)", r"\1\2. № ", num)


def iv_entries(b):
    for r, heading, house in render.confession_rows(b.rows):
        folio = " · ".join(b.blocks[k] for k in r.sources)
        title = " · ".join(
            x
            for x in (
                str(b.data["year"]),
                "Исповедная ведомость",
                "Двор " + house if house else "",
                number(r),
                folio,
            )
            if x
        )
        fields = [plain(r.cells[3])]
        for (_, label), s in zip(r.columns[4:9], r.cells[4:]):
            if s not in ("∅", "—", "〃", "⎪", "⎩", "⎧"):
                fields.append(label + " — " + plain(s).lstrip("⎧⎪⎩ "))
        if heading:
            fields.append(plain(heading))
        body = " · ".join(fields).replace("↵", " ")
        # An editorial comparison belongs to the row. Keep its text distinct
        # from the manuscript, and do not index the note as a second person.
        notes = " ".join(plain(s) for d in b.attached.get(r.key, []) for _, s in d.lines)
        yield [f"{b.slug}.html#rec-{r.key}", title, body, house, notes]


def search_index(b):
    year = str(b.data["year"])
    index = []
    if b.confession:
        index.extend(iv_entries(b))
    else:
        for r in b.rows:
            month = render.month_heading(r.month, year)
            head = f"{year} · {LABELS[r.kind]} · {month} · {number(r)}"
            body = " ".join(plain(c) for c in r.cells if c not in ("∅", "〃", "—"))
            index.append([f"{b.slug}.html#rec-{r.key}", head, body])
    docs = {}
    for d in b.docs:
        if b.confession and d.links and all(k == "?" for k, _ in d.lines):
            continue
        key = f"{b.slug}.html#text-{d.key}"
        title = d.title
        if b.confession:
            title += " · " + " · ".join(b.blocks[k] for k in d.sources)
        docs.setdefault(key, []).extend([title, d.label] + [plain(s) for _, s in d.lines])
    index.extend(
        [key, year + " · Документы · " + values[0], " ".join(dict.fromkeys(values[1:]))]
        for key, values in docs.items()
    )
    return dict(kind="ИВ" if b.confession else "МК", year=year, church=b.data["church"], items=index)


def year_list(books):
    years = sorted({int(b.data["year"]) for b in books})
    ranges = []
    for year in years:
        if ranges and year == ranges[-1][1] + 1:
            ranges[-1][1] = year
        else:
            ranges.append([year, year])
    return ", ".join(str(a) if a == z else f"{a}–{z}" for a, z in ranges)


def build(books, snapshots, records):
    pages = {b.slug + ".html": annual_page(b) for b in books}
    quality, pages["quality.html"] = report.render(books, NOTES, snapshots)
    index = [search_index(b) for b in books]
    page = template("catalogue.html").replace("@QUALITY@", quality)
    for code, iv in [("IV", True), ("MK", False)]:
        rows = "\n".join(catalogue_row(b) for b in books if b.confession == iv)
        page = page.replace("@" + code + "_ROWS@", rows)
    limits = "".join(
        f"<p><b>{b.data['year']}</b> {escape(NOTES[b.slug])}</p>" for b in books if b.slug in NOTES
    )
    data = (
        json.dumps(index, ensure_ascii=False, separators=(",", ":"))
        .replace("〃", "[повтор]")
        .replace("<", r"\u003c")
    )
    pages["books.html"] = (
        page.replace("@LIMITS@", limits).replace("@YEARS@", year_list(books)).replace("@INDEX@", data)
    )
    pages["index.html"] = inventory.render(books, RIGHTS, records)
    pages["license.html"] = template("license.html")
    pages["sources.html"] = """<!doctype html>
<html lang="ru"><head><meta charset="utf-8"><meta name="color-scheme" content="light dark">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Опись источников · Горбица и Куларки</title>
<script>location.replace('index.html'+location.search+location.hash)</script>
<noscript><meta http-equiv="refresh" content="0;url=index.html"></noscript>
</head><body><a href="index.html">Опись источников</a></body></html>
"""
    return pages
