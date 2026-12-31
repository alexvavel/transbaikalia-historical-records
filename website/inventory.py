"""Render the reviewed public inventory and check external destinations."""

import re
from html import escape
from pathlib import Path
from urllib.parse import urlsplit

from validation.book import require
from validation.privacy import load_json
from website.templates import template

DATA = Path(__file__).resolve().parents[1] / "sources/inventory.json"
ARCHIVES = {
    "https://gku-gazk.ru/Opisi/f_19_zabaikalskii_oblastnoy_statisticheskii_komitet.php": "Опись фонда 19",
    "https://gku-gazk.ru/Opisi/f_282_Tserkvi_Zabaykalya_Vnutrenniye_opisi_del.php": "Опись (ГАЗК)",
    "https://gku-gazk.ru/Opisi/f_282_Tserkvi_Zabaykalya_opis_1.php": "Опись фонда 282",
    "https://gku-gazk.ru/Opisi/revizii_Dokumenty_baza.php": "Опись ревизских сказок",
    "https://www.zabarchives.ru/funds/Units?inventoryuid=00000000-0200-0000-0000-020000224387": "Опись ГАЗК",
    "https://velikie.org/podvornye-vedomosti-zabajkalskoj-oblasti-1897-goda-rgia-f-1290-op-6/": "Перечень дел РГИА",
}
FORUM = {"forum": "Форум", "forumlist": "Опись на форуме", "discussion": "Обсуждение"}
# These messages point to other sources or discuss dating. The imported
# inventory also marked them as publications, sometimes on the very same row.
REFERENCE_POSTS = {
    "89334": "Каталоги архивов",
    "100471": "О датировке",
    "100480": "О датировке",
    "109895": "О датировке",
    "115273": "Ссылки на указатели",
    "116772": "Обзор работ",
}
INDEX_POSTS = {
    "57463": "Указатель фамилий",
    "98883": "Краткий перечень записей",
    "98844": "Краткий перечень записей",
    "98845": "Краткий перечень записей",
    "90194": "Фамилии",
    "96842": "Фамилии",
    "104900": "Главы дворов",
    "98315": "Главы дворов",
    "98316": "Главы дворов",
}
TEXT_POSTS = {
    "61336": "Выборка рождений",
    "73530": "Отрывок из очерка",
    "113600": "Сокращённая выписка",
    "113601": "Сокращённая выписка",
    "117730": "Рождения за январь и февраль",
    "117765": "Рождения за январь и февраль",
    "98507": "Рождения и браки",
    "100347": "Рождения и смерти",
    "100348": "Рождения и смерти",
}
PRIVATE = re.compile(
    r"чат|сним|фотогр|скач|файл|архиве zip|участник|https?://|file:|\.pdf|\.zip|\.jpe?g", re.I
)


def label(group, url, title=""):
    if group in FORUM:
        if re.fullmatch(r"https://predistoria.ru/forums/index.php\?msg=\d+", url):
            number = re.search(r"№ (\d+)$", title)
            return FORUM[group] + (" № " + number[1] if number else "")
        if url == "https://predistoria.org/forums/index.php?topic=5131.0":
            return "Приходы Забайкалья"
    if group == "inventory":
        return ARCHIVES.get(url)
    if group == "text":
        page = re.fullmatch(r"https://inv.velikie.org/doc/did(?:2017|2065)/(?:page([23])\.htm)?", url)
        if page:
            return "Великие описи · стр. " + (page[1] or "1")
        if (
            url.startswith("https://novaya-sloboda.ru/")
            and urlsplit(url).path
            == "/%d0%b0%d1%80%d1%85%d0%b8%d0%b2/%d0%b1%d0%b4-%d0%bf%d1%80%d0%b0%d0%b2%d0%be%d1%81%d0%bb%d0%b0%d0%b2%d0%bd%d1%8b%d0%b5-%d1%86%d0%b5%d1%80%d0%ba%d0%b2%d0%b8/%d0%ba%d0%b0%d1%80%d1%82%d0%b0"
            and not urlsplit(url).query
            and not urlsplit(url).fragment
        ):
            return "Карта церквей"


def destination(row, group, url):
    """Classify the material at the link, independently of where it is hosted."""
    post = urlsplit(url).query.removeprefix("msg=")
    if group in FORUM and post in REFERENCE_POSTS:
        return "reference", REFERENCE_POSTS[post]
    if group == "forum":
        if post in INDEX_POSTS:
            return "index", INDEX_POSTS[post]
        status = row.get("index")
        descriptions = {
            "Частично": "Часть записей",
            "Завершена": "Записи на форуме",
            "По дворам": "Записи по дворам",
        }
        return "text", TEXT_POSTS.get(post, descriptions.get(status, status or "Выписка"))
    if group == "text":
        if urlsplit(url).hostname == "novaya-sloboda.ru":
            return "map", "Карта"
        if "/did2065/" in url:
            return "index", "Главы семей"
        if "/did2017/" in url:
            return "index", "Состав семей"
        raise ValueError("Unclassified publication")
    return "reference", ""


def link_columns(row, slug):
    available, publications, references = set(), [], []
    if slug:
        available.add("text")
        noun = "ведомость" if row["kind"] == "Исповедные ведомости" else "книгу"
        publications.append(
            f'<a class="book" href="{slug}.html">Читать {noun} за {escape(row["y"])} год →</a>'
        )
    sections = {}
    for url, (group, caption) in row["links"].items():
        if not label(group, url, caption) or PRIVATE.search(caption):
            raise ValueError("Unapproved public link")
        kind, description = destination(row, group, url)
        if kind == "reference" and description:
            caption = description + " · № " + caption.split("№ ")[-1]
        link = f'<a href="{escape(url)}" target="_blank" rel="noopener noreferrer">{escape(caption)}</a>'
        if kind == "reference":
            references.append(link)
        else:
            available.add(kind)
            sections.setdefault(description, []).append(link)
    for description, links in sections.items():
        heading = f"<strong>{escape(description)}</strong>" if description != "Карта" else ""
        publications.append(f"{heading}<div>{''.join(links)}</div>")
    if not available:
        available.add("reference")
    if available & {"text", "index"}:
        available.add("records")
    return " ".join(sorted(available)), "".join(publications), "".join(references)


def rows():
    data = load_json(DATA)
    required = set("y years kind place scope ref title pfs links".split())
    allowed = required | {"folios", "church", "note", "index"}
    for row in data:
        require(required <= row.keys() <= allowed, "Unknown inventory fields")
        require(
            row["scope"] in {"g", "k", "gk"} and type(row["pfs"]) is bool, "Check the inventory flags"
        )
        require(
            type(row["years"]) is list
            and all(type(y) is int and 1000 <= y < 2000 for y in row["years"]),
            "Check inventory years",
        )
        require(
            all(
                type(row[k]) is str and not PRIVATE.search(row[k])
                for k in row.keys() - {"links", "years", "pfs"}
            ),
            "Unreviewed metadata",
        )
        require(type(row["links"]) is dict and row["links"], "Missing inventory link")
        for url, meta in row["links"].items():
            require(
                type(meta) is list and len(meta) == 2 and label(meta[0], url, meta[1]) == meta[1],
                "Unexpected inventory destination or label",
            )
    return data


def render(books, rights, records):
    targets = {}
    for book in books:
        ref = "ГАЗК " + "-".join(re.findall(r"\d+", book.data["ref"]))
        kind = "Исповедные ведомости" if book.confession else "Метрические книги"
        key = (str(book.data["year"]), ref, kind)
        if key in targets:
            raise ValueError(f"Two editions for {key}")
        targets[key] = book.slug
    rendered = []
    for r in records:
        slug = targets.pop((r["y"], r["ref"], r["kind"]), None)
        access, publications, references = link_columns(r, slug)

        def lines(*keys):
            return "".join(f"<small>{escape(r[k])}</small>" for k in keys if r.get(k))

        flags = '<abbr class="pfs" title="Плохое физическое состояние">ПФС</abbr>' if r["pfs"] else ""
        years = " ".join(map(str, r["years"]))
        archive = " data-archive" if re.match(r"^(ГАЗК|ГАИО|РГИА) \d", r["ref"]) else ""
        rendered.append(
            f'<tr data-years="{years}" data-kind="{escape(r["kind"])}" data-place="{r["scope"]}" data-access="{access}"{archive}>'
            f'<th scope="row">{escape(r["y"])}</th>'
            f"<td>{escape(r['title'])}{lines('place', 'church')}</td>"
            f"<td>{escape(r['ref'])}{flags}{lines('folios', 'note')}</td>"
            f'<td class="publications">{publications}</td>'
            f'<td class="references">{references}</td></tr>'
        )
    if targets:
        raise ValueError(f"Missing inventory links for {targets}")
    kinds = sorted(set(r["kind"] for r in records))
    options = "".join(f"<option>{escape(k)}</option>" for k in kinds)
    years = [y for r in records for y in r["years"]]
    page = template("inventory.html")
    return (
        page.replace("@RIGHTS@", rights)
        .replace("@ROWS@", "\n".join(rendered))
        .replace("@KINDS@", options)
        .replace("@MIN@", str(min(years)))
        .replace("@MAX@", str(max(years)))
    )
