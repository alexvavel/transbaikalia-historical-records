"""Single-entry book format. No reference data are read at build time."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from validation.privacy import check_text, load_json, public_file

ROOT = Path(__file__).resolve().parents[1]
MONTHS = [
    "Без месяца"
] + "Январь Февраль Март Апрель Май Июнь Июль Август Сентябрь Октябрь Ноябрь Декабрь".split()
HEADS = load_json(ROOT / "sources/columns.json")
IV_NUMBER_PREFIX = {1: "ж", 2: "м"}
APPROVED_FOLIOS = {
    "gorbitsa-1860": [f"{i:03}{side}" for i in range(1, 10) for side in ("", "об")] + ["010"],
    "gorbitsa-1864": ["001", "002", "003", "129"] + [str(i) for i in range(469, 483)],
}
PROSE = [("number", "№"), ("entry", "Текст записи"), ("source", "Снимок")]
KEY = r"[\w.-]+"
SLUG = r"[a-z0-9][a-z0-9_-]{0,79}"
UNCLEAR = re.compile(r"\?|\[(?:нрзб|неразб|сомн|нечитаем)", re.I)
LOST = re.compile(r"\[(?:утр|вне|повр|…\])", re.I)
SPLIT_CHOICE = re.compile(r"\w\[[^\[\]]+ / [^\[\]]+\?\]|\[[^\[\]]+ / [^\[\]]+\?\]\w")


def split_name(value, field=None):
    """Only diagnose explicit names. Free text may contain dates and partial place names."""
    parts = [value] if field == "child" else value.split("*")[1::2]
    return any(SPLIT_CHOICE.search(s) for s in parts)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def directory(slug):
    require(re.fullmatch(SLUG, slug), "Invalid book ID")
    return ROOT / "sources" / slug


def read_metadata(slug):
    data = load_json(directory(slug) / "book.json")
    required = {"year", "church", "ref", "frames"}
    require(
        required <= data.keys() and data.keys() <= required | {"format", "number_order", "absent"},
        "Invalid book fields",
    )
    require(re.fullmatch(r"[0-9]{4}", str(data["year"])), "Expected a year")
    require(data.get("format") in (None, "confession"), "Unknown register type")
    if "number_order" in data:
        require(
            data.get("format") == "confession" and data["number_order"] in ("fm", "mf"),
            "Invalid confession number order",
        )
    require(
        all(type(data[k]) is str and data[k] for k in ("church", "ref")), "Missing parish or shelfmark"
    )
    seen = set()
    for frame in data["frames"]:
        key = frame["id"]
        require(not re.fullmatch(r"info[\d_.-]*", key, re.I), "Unreviewed attachment")
        require(
            set(frame) == {"id", "files"}
            and re.fullmatch(KEY, key)
            and key not in seen
            and frame["files"],
            "Invalid or duplicate folio",
        )
        seen.add(key)
        for src in frame["files"]:
            require(
                set(src) == {"name", "sha256"} and re.fullmatch("[0-9a-f]{64}", src["sha256"]),
                "Unexpected image metadata",
            )
            require(
                re.fullmatch(r"[^/\\:\n\r]+[.](?:jxl|jpe?g|png|tiff?|webp)", src["name"], re.I),
                "Expected a historical file label without a path",
            )
    require(seen, "Empty register")
    if slug in APPROVED_FOLIOS:
        require(
            data.get("format") == "confession"
            and [f["id"] for f in data["frames"]] == APPROVED_FOLIOS[slug],
            "Check the approved historical folios",
        )
    return data


def region(s):
    b = [int(x) for x in s.split(",")]
    require(
        len(b) == 4 and 0 <= b[0] < b[2] <= 1000 and 0 <= b[1] < b[3] <= 1000,
        f"Область слева, сверху, справа, снизу в тысячных долях — {s}",
    )
    return b


def addresses(raw, frames):
    out = {}
    for spec in raw.split("+"):
        key, sep, rect = spec.partition(":")
        require(key in frames and key not in out, f"Неизвестный или повторный снимок {key!r}")
        out[key] = region(rect) if sep else None
    return out


@dataclass
class Row:
    key: str
    kind: str
    month: str
    cells: list
    sources: dict
    loc: str

    prose: bool = False
    heading: str = ""
    number_indices: tuple = (1, 2)

    @property
    def columns(self):
        return PROSE if self.prose else HEADS[self.kind]["columns"]

    @property
    def number(self):
        if self.prose:
            return "б/н" if self.cells[0] in ("—", "∅") else self.cells[0]
        if self.kind == "M":
            return self.cells[0]
        if self.kind == "I":
            return (
                " ".join(
                    IV_NUMBER_PREFIX[i] + self.cells[i]
                    for i in self.number_indices
                    if self.cells[i] not in ("—", "∅", "〃", "[нет графы]", "[вне]")
                )
                or "б/н"
            )
        return (
            " ".join(p + s for p, s in zip("мж", self.cells) if s not in ("—", "∅", "〃", "[нет графы]"))
            or "б/н"
        )


@dataclass
class Text:
    key: str
    title: str
    links: list
    label: str
    sources: dict
    loc: str
    lines: list = field(default_factory=list)


def parse_month(m):
    if m.isdigit() and 0 <= int(m) < len(MONTHS):
        return MONTHS[int(m)]
    require(
        not m.isdigit(),
        "Число месяца вне 0–12. Передайте его точное написание в скобках, если так в источнике",
    )
    return m


class Book:
    def __init__(self, slug):
        self.slug, self.path = slug, directory(slug)
        self.data = read_metadata(slug)
        self.confession = self.data.get("format") == "confession"
        # Keep the input fields stable when the manuscript has № м before № ж.
        self.number_indices = (2, 1) if self.data.get("number_order") == "mf" else (1, 2)
        self.frames = {f["id"]: f for f in self.data["frames"]}
        self.rows, self.docs, self.blocks, self.done = [], [], {}, {}
        self.attached = defaultdict(list)
        self.warnings = []
        self._serial = Counter()
        self._read(public_file(self.path / "text.txt"))
        require(not self.pending, "Unfinished folios")
        self._check()

    @property
    def pending(self):
        return [k for k in self.frames if k not in self.done]

    def _read(self, f):
        here = doc = None
        heading = ""
        contents = f.read_text(encoding="utf-8-sig")
        check_text(contents)
        for line, raw in enumerate(contents.splitlines(), 1):
            s = raw.strip()
            if not s:
                continue
            loc = f"{f.name}:{line}"
            try:
                if heading:
                    require(re.match(r"I(?:\s|\|)", s), "После H нужна строка ведомости I")
                if s[0] == "@":
                    here, _, folio = s[1:].partition("|")
                    here = here.strip()
                    require(here in self.frames, f"Нет снимка {here}")
                    require(here not in self.blocks, f"Два начала @{here}")
                    self.blocks[here] = folio.strip()
                    doc = None
                    continue
                require(here is not None, "Сначала укажите @кадр")
                if s[0] == "=":
                    require(s in ("=", "= empty"), "Unreviewed closing note")
                    self.done[here] = s[1:].strip()
                    here = doc = None
                    continue
                if s[0] in ">?!":
                    require(doc is not None and s[1:].strip(), "Абзац вне текста либо пуст")
                    doc.lines.append((s[0], s[1:].strip()))
                    continue
                cells = [v.strip() for v in s.split("|")]
                header = cells.pop(0).split()
                if self.confession and header == ["H"]:
                    require(
                        len(cells) == 1 and cells[0] and cells[0].count("*") % 2 == 0,
                        "Укажите заголовок раздела H|текст",
                    )
                    heading = cells[0]
                    heading_loc = loc
                    continue
                kinds = ("I", "T") if self.confession else ("B", "M", "D", "T", "B0", "M0", "D0")
                require(1 <= len(header) <= 2 and header[0] in kinds, "Ожидается " + ", ".join(kinds))
                kind = header[0][0]
                prose = header[0].endswith("0")
                self._serial[here, kind] += 1
                key = header[1] if len(header) == 2 else f"{kind}-{here}-{self._serial[here, kind]}"
                require(re.fullmatch(KEY, key), f"Неверная метка {key}")
                src = addresses(
                    cells.pop()[1:] if cells and cells[-1].startswith("@") else here, self.frames
                )
                if kind == "T":
                    require(1 <= len(cells) <= 3 and cells[0], "Формат T|заголовок|метки строк|оговорка")
                    title, refs, flag = (cells + ["", ""])[:3]
                    doc = Text(key, title, refs.split(), flag, src, loc)
                    self.docs.append(doc)
                else:
                    doc = None
                    require(
                        not any(v.startswith("=") for v in cells),
                        "Запишите проверенные повторы полностью",
                    )
                    columns = PROSE if prose else HEADS[kind]["columns"]
                    titles = ([] if kind == "I" else ["Месяц"]) + [c[1] for c in columns[:-1]]
                    require(
                        len(cells) == len(titles),
                        f"{kind}: нужно {len(titles)} полей, получено {len(cells)}. "
                        + " | ".join(titles),
                    )
                    for name, val in zip(titles, cells):
                        require(val, f"Пустое поле «{name}». Укажите ∅, [вне], [утр] или [нрзб]")
                    month = "" if kind == "I" else parse_month(cells.pop(0))
                    self.rows.append(
                        Row(key, kind, month, cells, src, loc, prose, heading, self.number_indices)
                    )
                    heading = ""
            except ValueError as ex:
                raise ValueError(f"{loc}  {ex}") from ex
        if heading:
            raise ValueError(f"{heading_loc} После H нужна строка ведомости I")

    def _check_confession(self, row, seen):
        """Track the three counters separately, even when two numbers share a row."""
        house, woman, man, _, age_m, age_f = row.cells[:6]
        if any(
            re.search(r"\d", x) and re.search(r"\d", y)
            for x, y in ((woman, man), (age_m, age_f), (woman, age_m), (man, age_f))
        ):
            self.warnings.append(f"{row.loc} Сверьте столбцы номеров (ж, м) и лет (м, ж)")
        if row.number == "б/н":
            self.warnings.append(f"{row.loc} Нет номера в обеих графах. Сверьте по снимку")
        for label, raw in (("Двор", house), ("Iж", woman), ("Iм", man)):
            if raw in ("∅", "—", "〃"):
                continue
            num = re.fullmatch(r"\.?(\d+)[.,]?", re.sub(r"~\{[^}]*\}", "", raw))
            if not num:
                seen.pop(label, None)
                continue
            n = int(num[1])
            if label in seen and n != seen[label] + 1:
                self.warnings.append(
                    f"{row.loc} {label} {seen[label]} → {n}. Сверьте номер, не перенумеровывайте источник"
                )
            seen[label] = n

    def _check(self):
        ids, seen, fingerprints = set(), {}, {}
        used = set()
        counts = Counter()
        for row in self.rows:
            require(row.key not in ids, f"{row.loc} Повтор метки {row.key}")
            ids.add(row.key)
            used.update(row.sources)
            counts[row.kind] += 1
            sig = (row.kind, tuple(row.cells), row.month)
            if sig in fingerprints:
                self.warnings.append(
                    f"{row.loc} Строка совпадает с {fingerprints[sig]}. Проверьте повторный снимок"
                )
            fingerprints[sig] = row.loc
            if (
                not row.prose
                and row.kind in ("B", "D")
                and all(v not in ("∅", "—", "〃", "[нет графы]") for v in row.cells[:2])
            ):
                self.warnings.append(f"{row.loc} Заполнены оба счётчика. Сверьте, нет ли двойни")
            for (name, label), value in zip(row.columns, row.cells):
                require(value.count("*") % 2 == 0, f"{row.loc} Непарный * в графе")
                if split_name(value, name):
                    self.warnings.append(
                        f"{row.loc} {row.key} · {label} · запишите каждый вариант имени или фамилии целиком"
                    )
                if name in ("birth", "baptism", "wedding", "death", "burial"):
                    day = re.match(r"^\s*\[?\s*(\d{1,2})(?!\d)", re.sub(r"~\{[^}]*\}", "", value))
                    if day and not 1 <= int(day[1]) <= 31:
                        self.warnings.append(
                            f"{row.loc} {row.key} · {label} · проверьте день на снимке. Написанное оставьте как есть"
                        )
            if row.kind == "I":
                self._check_confession(row, seen)
                continue
            num = re.fullmatch(r"([мж]?)(\d+)(?:\^\{[яй]\})?\.?", re.sub(r"~\{[^}]*\}", "", row.number))
            if num:
                mark = row.kind + ("0" if row.prose else num[1])
                n = int(num[2])
                if mark in seen and n != seen[mark] + 1:
                    self.warnings.append(
                        f"{row.loc} {mark} {seen[mark]} → {n}. Сверьте номер, не перенумеровывайте источник"
                    )
                seen[mark] = n
            else:
                if row.prose:
                    seen.pop(row.kind + "0", None)
                elif row.kind == "M":
                    seen.pop("M", None)
                elif row.number.startswith(("м", "ж")):
                    seen.pop(row.kind + row.number[0], None)
                else:
                    for sex in "мж":
                        seen.pop(row.kind + sex, None)
        text_keys = set()
        for doc in self.docs:
            require(
                (doc.key, tuple(doc.links)) not in text_keys,
                f"{doc.loc} Повтор метки текста с теми же строками",
            )
            text_keys.add((doc.key, tuple(doc.links)))
            require(doc.lines, f"{doc.loc} Нет текста под T")
            require(doc.key not in ids, f"{doc.loc} Метка совпала с записью")
            require(len(doc.links) == len(set(doc.links)), f"{doc.loc} Повтор ссылки в T")
            used.update(doc.sources)
            for ref in doc.links:
                require(ref in ids, f"{doc.loc} Неизвестная строка {ref}")
                self.attached[ref].append(doc)
            for i, (_, value) in enumerate(doc.lines, 1):
                require(value.count("*") % 2 == 0, f"{doc.loc} Непарный * в тексте")
                if split_name(value):
                    self.warnings.append(
                        f"{doc.loc} {doc.key} · строка {i} · запишите каждый вариант фамилии целиком"
                    )
        for key, note in self.done.items():
            require(
                key in used or note,
                f"@{key} без записей. После = укажите пустой лист, повтор или другое основание",
            )
        for kind, msg in self.data.get("absent", {}).items():
            require(
                kind in ("B", "M", "D") and not counts[kind] and msg,
                f"Неверная помета об отсутствии раздела {kind}",
            )
        groups = defaultdict(set)
        for f in self.frames.values():
            for image in f["files"]:
                groups[image["sha256"]].add(f["id"])
        for grp in {tuple(sorted(s)) for s in groups.values() if len(s) > 1}:
            self.warnings.append(
                "Одинаковые байты у кадров "
                + " и ".join(grp)
                + ". Оставьте обе ссылки, проверьте границы"
            )

    def stats(self):
        fields = [v for row in self.rows for v in row.cells]
        headings = [r.heading for r in self.rows if r.heading]
        paragraphs = [v for d in self.docs for k, v in d.lines if k != "?"]
        c = Counter(r.kind for r in self.rows)
        return dict(
            rows=len(self.rows),
            births=c["B"],
            marriages=c["M"],
            deaths=c["D"],
            texts=len({d.key for d in self.docs}),
            frames=len(self.frames),
            checked=len(self.done),
            headings=len(headings),
            heading_uncertain=sum(bool(UNCLEAR.search(v)) for v in headings),
            uncertain=sum(bool(UNCLEAR.search(v)) for v in fields),
            paragraphs=len(paragraphs),
            text_uncertain=sum(bool(UNCLEAR.search(v)) for v in paragraphs),
            text_lost=sum(bool(LOST.search(v)) for v in paragraphs),
            lost=sum(bool(LOST.search(v)) for v in fields),
            fields=len(fields),
        )
