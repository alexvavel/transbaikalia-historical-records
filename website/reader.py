"""Render a self-contained annual reader from exactly the entered text."""

from __future__ import annotations

import re
import unicodedata
from html import escape
from itertools import groupby

from validation.book import HEADS
from website.templates import template

EMPTY = '<span class="empty" role="img" aria-label="Пустая графа" title="Пустая графа">∅</span>'
DITTO = '<span class="ditto" title="Повторный знак">〃</span>'
MONTH_HEADINGS = {
    m: m
    for m in "Январь Февраль Мартъ Апрѣль Май Іюнь Іюль Августъ Сентябрь Октябрь Ноябрь Декабрь".split()
}
MONTH_HEADINGS.update(
    {
        "Март": "Мартъ",
        "Апрель": "Апрѣль",
        "Август": "Августъ",
        "Июнь": "Іюнь",
        "Июль": "Іюль",
        "Їюнь": "Іюнь",
        "Їюль": "Іюль",
    }
)
MARK = re.compile(r"(?:\*([^*]+)\*|([~^])\{([^{}]+)\}|(\{двойня\}))")


def markup(text):
    if text == "∅":
        return EMPTY

    def sub(m):
        if m[4]:
            return '<small class="twin">двойня</small>'
        if m[1]:
            return "<b>" + markup(m[1]) + "</b>"
        tag = "sup" if m[2] == "^" else "s"
        return f"<{tag}>" + markup(m[3]) + f"</{tag}>"

    # Escape untrusted content before adding the few allowed elements.
    return "".join(escape(text[p:q]) if m is None else sub(m) for p, q, m in parts(text))


def parts(text):
    last = 0
    for m in MARK.finditer(text):
        yield last, m.start(), None
        yield 0, 0, m
        last = m.end()
    yield last, len(text), None


def month_heading(raw, year):
    """Group clear month names only. Keep the original for search and row signatures."""
    m = re.fullmatch(
        r"(\w+)[.,]?(?:\s+(\d{4})(?:\^\{й\})?[.,]?)?", unicodedata.normalize("NFC", raw.strip())
    )
    if not m or (m[2] and m[2] != str(year)):
        return raw
    return MONTH_HEADINGS.get(m[1].capitalize(), raw)


def confession_rows(rows):
    """Carry headings and explicit household numbers across folios, never sections."""
    heading = house = ""
    for r in rows:
        if r.heading:
            heading, house = r.heading, ""
        if r.cells[0] not in ("∅", "〃"):
            raw = r.cells[0].strip(".,")
            house = raw if raw.isdigit() else ""
        yield r, heading, house


def confession_reader(shell):
    """Keep the MK reader's search, documents, source links and history."""
    shell = shell.replace("Метрическая книга", "Исповедная ведомость")
    shell = re.sub(r'<button data-filter="(?:B|M|D)">.*?</button>', "", shell)
    shell = shell.replace("all('#B,#M,#D')", "all('#I')")
    shell = shell.replace("{B:'Рождение'", "{I:'Запись',B:'Рождение'")
    shell = shell.replace("Справки и тексты", "Тексты").replace("Другие тексты книги", "Тексты и пометы")
    # An exact household query includes continuation rows across a page turn.
    # The search index has its own delimiters, absent from normalized manuscript text.
    shell = shell.replace("Фамилия, место, снимок…", "Фамилия, двор, снимок…")
    shell = shell.replace(
        " tr.note=tr.nextElementSibling",
        """ if(tr.dataset.house)tr.words+=' #'+tr.dataset.house+'#'
 if(tr.hasAttribute('data-uncertain-heading'))tr.words+=' ?'
 tr.note=tr.nextElementSibling""",
    )
    shell = shell.replace(
        "const q=norm(box.value).split(' ')",
        r"""const query=norm(box.value)
 const q=(mode==='all'?query.replace(/(^| )двор (\d+)(?= |$)/g,'$1#$2#'):query).split(' ')""",
    )
    shell = shell.replace(
        "Даты по книге. Цифры в конце строки ведут к источнику.",
        "Для поиска по номеру двора введите «двор» и номер через пробел. "
        "Скобка передаёт общую отметку на листе. Границы скобок местами неясны. "
        "Номер снимка ведёт к источнику.",
    ).replace("〃", DITTO)
    return shell.replace(
        "</style>",
        """
#I h2{display:flex;flex-wrap:wrap;align-items:baseline;gap:0 8px}
#I h2 a{margin-left:auto}
#I .lead{display:block;color:var(--muted);font-size:.91em}
#I .brace{display:inline-block;width:4em;text-align:left}
.ditto{font-size:0}
.ditto::after{content:"″";font:17px/1 Arial,sans-serif;vertical-align:middle}
@media(min-width:901px){
 #I tr[data-start] td{border-top:1px solid var(--control)}
 #I tr.record td{padding-block:6px;vertical-align:middle}
 #I tr.record td:not(.entry),#I thead th:not(:nth-child(4)){text-align:center;padding-inline:3px;font-variant-numeric:tabular-nums}
 #I td:not(.entry):not(.source){font-size:.94em}
 #I thead th{white-space:normal}
}
@media(max-width:900px){#I tr[data-start]{border-top:1px solid var(--control)}}
@media(max-width:760px){
 nav{grid-template-columns:repeat(3,1fr)}
 nav button[data-filter=texts],nav button[data-filter=sources]{grid-column:span 1}
 nav button[data-filter=sources]:before{display:none}
}
</style>""",
        1,
    )


def render(b):
    shell = template("reader.html")

    def pointers(sources):
        links = []
        for key, box in sources.items():
            names = " · ".join(src["name"] for src in b.frames[key]["files"])
            area = ",".join(map(str, box or []))
            links.append(
                f'<a class="scan" href="#source-{key}" data-file="{escape(names)}" '
                f'data-focus="" data-box="{area}" title="{escape(names)}" '
                f'aria-label="Снимок {key}, к источнику">{key}</a>'
            )
        return " ".join(links)

    def item(doc):
        body = ""
        for kind, line in doc.lines:
            txt = markup(line)
            body += {
                "!": f"<h3>{txt}</h3>",
                "?": f'<div class="caution">{txt}</div>',
                ">": f"<p>{txt}</p>",
            }[kind]
        src = pointers(doc.sources)
        label = '<i class="tag">' + escape(doc.label) + "</i>" if doc.label else ""
        caption = ("Снимок " if len(doc.sources) == 1 else "Снимки ") + " · ".join(doc.sources)
        return (
            f'<details data-group="{doc.key}"><summary><span>{escape(doc.title)}{label}</span>'
            f'<small>{caption}</small></summary><div class="letter">{body}'
            f'<div class="originals">Снимки {src}</div></div></details>'
        )

    def record(r, heading="", house=""):
        cols = r.columns
        files = " ".join(b.blocks.get(key, "") for key in r.sources)
        search = " ".join([r.key, r.number, heading or r.month, files])
        attrs = f' data-house="{house}"' if house else ""
        if house and r.cells[0] not in ("∅", "〃"):
            attrs += " data-start"
        if "?" in r.heading:
            attrs += " data-uncertain-heading"
        row = f'<tr id="rec-{r.key}" class="record" data-kind="{r.kind}" data-number="{escape(r.number)}" data-search="{escape(search)}"{attrs}>'
        for i in (iv_order[:-1] if r.kind == "I" else range(len(r.cells))):
            (col, title), cell = cols[i], r.cells[i]
            value = markup(cell)
            if r.kind == "I" and col == "entry" and "↵" in cell:
                lead, entry = cell.rsplit("↵", 1)
                value = (
                    '<span class="lead">'
                    + markup(lead).replace("↵", "<br>")
                    + "</span> "
                    + markup(entry)
                )
            if r.kind == "I":
                value = value.replace("〃", DITTO)
                if col in ("communion", "confession_only", "absent") and cell.startswith(
                    ("⎧", "⎪", "⎩")
                ):
                    value = '<span class="brace">' + value + "</span>"
            row += f'<td class="{col}" data-label="{title}"><div>{value}</div></td>'
        row += '<td class="source" data-label="Снимок"><div>' + pointers(r.sources) + "</div></td></tr>"
        if r.key in b.attached:
            row += f'<tr class="attachment"><td colspan="{len(cols)}">'
            row += "".join(item(d) for d in b.attached[r.key]) + "</td></tr>"
        return row

    def source(key):
        srcs = b.frames[key]["files"]
        primary = next(
            (s for s in srcs if s["name"].lower().endswith((".jxl", ".tiff", ".tif"))), srcs[0]
        )
        alt = [s["name"] for s in srcs if s is not primary]
        hashes = " ".join(s["sha256"] for s in srcs)
        folio = b.blocks.get(key, "")
        hint = f'<small class="leaf">{escape(folio)}</small>' if folio else ""
        return (
            f'<tr id="source-{key}" tabindex="-1" data-hashes="{hashes}"><td><span>{key}</span></td>'
            f'<td class="filename">{escape(primary["name"])}{hint}</td>'
            f'<td class="filename">{escape(" · ".join(alt)) or "—"}</td>'
            "</tr>"
        )

    stats = b.stats()
    vals = {
        "CHURCH": escape(b.data["church"]),
        "YEAR": str(b.data["year"]),
        "REFERENCE": escape(b.data["ref"]),
        "N_all": str(stats["rows"]),
        "N_texts": str(stats["texts"]),
        "N_sources": str(stats["frames"]),
        "MORE": "\n".join(item(doc) for doc in b.docs if not doc.links),
        "FILES": "\n".join(source(key) for key in b.frames),
    }
    tables = []
    if b.confession:
        cols = HEADS["I"]["columns"]
        iv_order = (0, *b.number_indices, *range(3, len(cols)))
        widths = "".join(f'<col style="width:{HEADS["I"]["widths"][i]}%">' for i in iv_order)
        labels = "".join(f'<th scope="col">{escape(cols[i][1])}</th>' for i in iv_order)
        totals = next((d for d in b.docs if d.key == "totals"), None)
        jump = f'<a class="jump" href="#text-totals">{escape(totals.title)}</a>' if totals else ""
        tables.append(
            f'<section id="I"><h2>Записи по дворам <small>{len(b.rows)}</small>{jump}</h2>'
            f"<table><colgroup>{widths}</colgroup><thead><tr>{labels}</tr></thead>"
        )
        for i, (r, heading, house) in enumerate(confession_rows(b.rows)):
            if not i or r.heading:
                if i:
                    tables.append("</tbody>")
                tables.append("<tbody>")
                if heading:
                    title = markup(heading).replace("↵", "<br>")
                    tables.append(
                        f'<tr class="month"><th scope="rowgroup" colspan="{len(cols)}">{title}</th></tr>'
                    )
            tables.append(record(r, heading, house))
        if b.rows:
            tables.append("</tbody>")
        tables.append("</table></section>")
    for kind, title in zip("" if b.confession else "BMD", ("Рождения и крещения", "Браки", "Умершие")):
        rows = [r for r in b.rows if r.kind == kind]
        vals["N_" + kind] = str(len(rows)) if rows else "—"
        if not rows:
            msg = b.data.get("absent", {}).get(
                kind,
                "В этом разделе пока нет расшифрованных записей."
                if b.pending
                else "В представленном материале нет записей этого раздела.",
            )
            tables.append(f'<section id="{kind}"><h2>{title}</h2><p>{escape(msg)}</p></section>')
            continue
        head = HEADS[kind]
        section, table = head["start"].replace("@COUNT@", str(len(rows))).split("<table>", 1)
        tables.append(section)
        for prose, run in groupby(rows, key=lambda r: r.prose):
            if prose:
                tables.append(
                    '<table class="prose"><colgroup><col style="width:7%"><col><col style="width:10%"></colgroup>'
                    "<thead><tr><th>№</th><th>Текст записи</th><th>Снимок</th></tr></thead>"
                )
            else:
                tables.append("<table>" + table)
            width = 3 if prose else len(head["columns"])
            for month, group in groupby(run, key=lambda r: month_heading(r.month, b.data["year"])):
                tables.append(
                    f'<tbody><tr class="month"><th colspan="{width}">{escape(month)}</th></tr>'
                )
                tables.extend(record(r) for r in group)
                tables.append("</tbody>")
            tables.append("</table>")
        tables.append("</section>")
    vals["ENTRIES"] = "\n".join(tables)
    if b.confession:
        shell = confession_reader(shell)
    return re.sub(r"@(\w+)@", lambda m: vals[m[1]], shell)
