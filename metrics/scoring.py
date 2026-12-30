"""Score a small, fixed, locally reviewed sample. Never infer a name from frequency."""

import math
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date

from metrics import sampling as sample
from validation.book import LOST, UNCLEAR, require
from validation.privacy import check_text

RULES = 2
FORMAT = 1
FIELDS = dict(
    B=("child", "parents", "sponsors"), M=("groom", "bride", "sureties"), D=("deceased",), I=("entry",)
)
PART = {"": "given", "+": "patronymic", "*": "surname"}
EMPTY = "∅"
FOLD = str.maketrans("іѣѳ", "иеф")
TOKEN = re.compile(r"(?:\[[^\[\]]+\]|[^\s\[\]])+")
WORD = re.compile(r"\b\w\.(?!\w)|(?:\[[^\[\]]+\]|[\w\u0300-\u036f’'\-]|(?<=\w)\.(?=\w))+\??")
CREDIT = ("literal", "case", "dots", "reform", "ending")
# Only whole, explicitly listed forms. These are diagnostics, never matches.
VARIANTS = (
    {"яков", "иаков"},
    {"илья", "илия"},
    {"семен", "семён", "симеон"},
    {"феодор", "федор", "фёдор"},
    {"сергий", "сергей"},
    {"иоанн", "иван"},
)


def dotted(s):
    # The Russian books use І and І with a diaeresis for decimal i.
    # NFC composes the latter as Ї. Keep ё, й and unrelated marks distinct.
    return unicodedata.normalize("NFC", s).casefold().replace("ї", "і")


def folded(s):
    return re.sub(r"(?<=[бвгджзйклмнпрстфхцчшщ])ъ$", "", dotted(s).translate(FOLD))


def compare(a, b, adjective=False):
    """Classify whole aligned components. Only explicitly reviewed endings qualify."""
    a, b = (unicodedata.normalize("NFC", s) for s in (a, b))
    if a == b:
        return "literal"
    if a.casefold() == b.casefold():
        return "case"
    if dotted(a) == dotted(b):
        return "dots"
    a, b = folded(a), folded(b)
    if a == b:
        return "reform"

    def modern(s):
        return re.sub("яго$", "его", re.sub("аго$", "ого", s))

    if modern(a) == modern(b):
        return "ending" if adjective else "unchecked_ending"
    if a.replace("ё", "е") == b.replace("ё", "е"):
        return "yo"
    if any(a in group and b in group for group in VARIANTS):
        return "variant"
    return "different"


def uncertain(s):
    return bool(UNCLEAR.search(s) or LOST.search(s))


def alternatives(s):
    if LOST.search(s) or (UNCLEAR.search(s) and "?" not in s) or not any(c.isalpha() for c in s):
        return []
    if s.startswith("[") and s.endswith("?]"):
        return s[1:-2].split(" / ")
    return [re.sub(r"\[([\w-]+)\?\]", r"\1", s).rstrip("?")]


def outcome(reference, answer, *, adjective=False, wrong_role=False):
    """Return additive counters so equal numerators use two different denominators."""
    c = Counter()
    if reference == EMPTY:
        if answer != EMPTY:
            c["extra_uncertain" if uncertain(answer) else "extra"] += 1
    elif uncertain(reference):
        c["unresolved"] += 1
        if answer != EMPTY and not uncertain(answer):
            c["unverified"] += 1
    elif answer == EMPTY:
        c["missing"] += 1
    elif uncertain(answer):
        c["tentative"] += 1
        hits = [
            compare(reference, x, adjective) in CREDIT and not wrong_role for x in alternatives(answer)
        ]
        c["first"] += int(bool(hits and hits[0]))
        c["any"] += int(any(hits))
        c["choices"] += len(hits)
    else:
        reason = "role" if wrong_role else compare(reference, answer, adjective)
        c[reason] += 1
        c["correct" if reason in CREDIT else "wrong"] += 1
    c["asserted"] = c["correct"] + c["wrong"] + c["extra"]
    c["expected"] = c["correct"] + c["wrong"] + c["tentative"] + c["missing"]
    return c


def tokens(text):
    items = TOKEN.findall(text)
    require(" ".join(items) == text and items, "Неверная разметка выборки")
    return items


def words_in(cell):
    cell = re.sub(r"\[исп:([^\]]+)\]", r"\1", cell)
    return [(m[0], cell[: m.start()].count("*") % 2 == 1) for m in WORD.finditer(cell)]


def components(marked, cell):
    """Align manually identified parts in order. Never fuzzy-match candidate text."""
    if marked in ("-", "×"):
        require("*" not in cell, "Пропущена фамилия")
        if marked == "×":
            yield "unknown", Counter(obscured=1)
        else:
            require(cell in ("", "∅", "—", "〃", "[нет графы]"), "В графе есть текст")
        return
    # Preserve brackets around uncertain alternatives and keep the surname mark.
    words = words_in(cell)
    pos = 0
    for token in tokens(marked):
        prefix = token[:1] if token[:1] in ("+", "*") else ""
        token = token[len(prefix) :]
        adj = token.startswith("^")
        token = token.removeprefix("^")
        ref, sep, answer = token.partition("=")
        role = answer.startswith("!")
        answer = answer.removeprefix("!")
        require(
            ref
            and (not sep or answer)
            and not re.search(r"[=!*+^<>]", ref + answer)
            and not (role and answer == EMPTY),
            "Проверьте пару",
        )
        require(not (ref == EMPTY and (not sep or answer == EMPTY)), "Пустая пара")
        if answer != EMPTY:

            def fits(word):
                if sep:
                    return word == answer
                return not uncertain(ref) and not uncertain(word) and compare(ref, word) in CREDIT

            found = next(
                (
                    j
                    for j in range(pos, len(words))
                    if fits(words[j][0]) and (role or words[j][1] == (prefix == "*"))
                ),
                None,
            )
            require(found is not None, "Нужна явная привязка к графе")
            require(not any(s for _, s in words[pos:found]), "Фамилия вне сопоставления")
            answer = words[found][0]
            pos = found + 1
        yield PART[prefix], outcome(ref, answer, adjective=adj, wrong_role=role)
    require(not any(s for _, s in words[pos:]), "Осталась фамилия")


def mention(c):
    """A mention is the written sequence in one field, never a person ID."""
    if c["unresolved"] or c["obscured"]:
        return Counter(mention_unknown=1)
    if c["expected"]:
        return Counter(
            mentions=1,
            complete=int(c["correct"] == c["expected"] and not c["extra"] and not c["extra_uncertain"]),
            omitted_people=int(c["missing"] == c["expected"]),
        )
    return Counter(added_people=int(bool(c["extra"])))


def parse_rows(path):
    require(not path.is_symlink(), "Недопустимая ссылка на сверку")
    text = path.read_text(encoding="utf-8")
    check_text(text)
    rows = {}
    current = None
    for line in text.splitlines():
        if line.startswith("@"):
            current = line[1:]
            require(current and current not in rows, "Повтор группы")
            rows[current] = []
        elif line:
            require(current, "Нет группы")
            rows[current].append(line.split("\t"))
    return rows


def cells(row):
    mapping = dict(zip((k for k, _ in row.columns), row.cells))
    return [("entry", mapping["entry"])] if row.prose else [(k, mapping[k]) for k in FIELDS[row.kind]]


def markers(book):
    """Whole-column warning counts are available even without an audit."""
    fields = [text for row in book.rows for _, text in cells(row)]
    return (
        len(fields),
        sum(bool(UNCLEAR.search(t)) for t in fields),
        sum(bool(LOST.search(t)) for t in fields),
    )


def marker_summary(book):
    columns, doubts, losses = markers(book)
    return f"Графы с именами · всего {columns} · с сомнением {doubts} · с утратой или обрезкой {losses}"


@dataclass
class Unit:
    slug: str
    section: str
    population: int
    total: Counter = field(default_factory=Counter)
    by: dict = field(default_factory=lambda: defaultdict(Counter))
    key: str = ""


def aligned_rows(key, rows, checks):
    """A -B line inserts a birth absent from the text. +B tags an extra row."""
    pos = 0
    for i, fields in enumerate(checks, 1):
        flag = fields[0] if re.fullmatch(r"[+-][BMDI]", fields[0]) else ""
        if flag:
            fields = fields[1:]
        if flag.startswith("-"):
            kind = flag[1]
            require(any(r.kind == kind for r in rows), f"{key}.{i} · другой раздел")
            prose = all(r.prose for r in rows if r.kind == kind)
            targets = [(name, "") for name in (("entry",) if prose else FIELDS[kind])]
        else:
            require(pos < len(rows), f"{key}.{i} · лишняя строка")
            kind = rows[pos].kind
            require(not flag or flag[1] == kind, f"{key}.{i} · другой раздел")
            targets = cells(rows[pos])
            pos += 1
        require(len(fields) == len(targets), f"{key}.{i} · проверьте число граф")
        yield i, kind, flag, targets, fields
    require(pos == len(rows), f"{key} · проверьте число строк")


def assess(book, selected, checks):
    available = sample.groups(book)
    require(set(checks) <= set(selected), "Лишняя группа в сверке")
    result = []
    for key, spec in selected.items():
        if key not in checks:
            continue
        unit = Unit(book.slug, spec["section"], spec["population"], key=key)
        previous = {}
        for i, kind, flag, targets, fields in aligned_rows(key, available[key], checks[key]):
            record = Counter(records=1)
            for marked, (name, cell) in zip(fields, targets):
                if marked == "〃":
                    require(
                        not flag and name in ("parents", "sponsors") and previous.get(name) == cell,
                        "Повтор допустим только для проверенной общей графы близнецов",
                    )
                    record["shared"] += 1
                    continue
                if LOST.search(cell):
                    record["damaged_fields"] += 1
                try:
                    person = Counter()
                    for part, c in components(marked, cell):
                        if part == "given" and person:
                            record.update(mention(person))
                            person.clear()
                        person.update(c)
                        record.update(c)
                        for label in (name, part):
                            unit.by[label].update(c)
                    if person:
                        record.update(mention(person))
                except ValueError as e:
                    raise ValueError(f"{key}.{i} · {name} · {e}") from None
            if flag.startswith("-"):
                require(
                    record["missing"] or record["unresolved"] or record["obscured"],
                    f"{key}.{i} · не указаны пропущенные имена",
                )
                record["omitted_rows"] += 1
            if flag.startswith("+"):
                require(
                    not (record["expected"] or record["unresolved"])
                    and (record["extra"] or record["extra_uncertain"]),
                    f"{key}.{i} · лишняя строка",
                )
                record["added_rows"] += 1
            record["conflicts"] = int(
                bool(flag or record["wrong"] or record["missing"] or record["extra"])
            )
            record["open"] = int(
                bool(
                    record["tentative"]
                    or record["unresolved"]
                    or record["obscured"]
                    or record["extra_uncertain"]
                )
            )
            record["clear"] = int(
                not record["conflicts"] and not record["open"] and record["expected"] > 0
            )
            unit.total.update(record)
            unit.by[kind].update(record)
            previous = dict(targets) if not flag else {}
        result.append(unit)
    return result


@dataclass
class Result:
    slug: str
    status: str
    selected: int = 0
    units: list = field(default_factory=list)
    checked: str = ""
    evidence: str = ""
    revision: str = ""
    remaining: bool = False
    started: str = ""
    pending_draw: bool = False
    separate: int = 0


def validate_date(checked):
    try:
        parsed = date.fromisoformat(checked)
    except (ValueError, TypeError):
        raise ValueError("Неверная дата проверки") from None
    require(parsed.isoformat() == checked, "Неверная дата проверки")


@dataclass(frozen=True)
class Estimate:
    fraction: float | None
    interval: tuple | None = None


def strata_for(units):
    strata = defaultdict(list)
    for u in units:
        strata[u.slug, u.section].append(u)
    for group in strata.values():
        size = group[0].population
        require(size >= len(group) and all(u.population == size for u in group), "Неверный объём группы")
    return strata


def weighted(units):
    """Return estimated totals, never an average of subgroup percentages."""
    counts = Counter()
    for group in strata_for(units).values():
        weight = group[0].population / len(group)
        counts.update({k: weight * v for k, v in totals(group).items()})
    return counts


def sensitivity(units, denominator):
    """Extreme scenarios if all unresolved positions existed and were legible."""
    c = weighted(units)
    n = c[denominator] + (c["unverified"] if denominator == "asserted" else c["unresolved"])
    if n:
        return c["correct"] / n, (c["correct"] + c["unverified"]) / n


def leave_one_out(units, denominator):
    """Delete one sampled cluster at a time and recompute its stratum weight."""
    groups = strata_for(units)
    if not groups or any(len(group) < 2 for group in groups.values()):
        return None
    ratios = []
    c = weighted(units)
    for group in groups.values():
        subtotal = totals(group)
        n, N = len(group), group[0].population
        for u in group:

            def reduced(key):
                return c[key] + N * (subtotal[key] / n - u.total[key]) / (n - 1)

            if reduced(denominator) <= 1e-12:
                return None
            ratios.append(reduced("correct") / reduced(denominator))
    return min(ratios), max(ratios)


def estimate(units, denominator, numerator="correct"):
    """Stratified cluster ratio and logit interval via linearized spread residuals.

    Sampling is without replacement within book × section. Residuals are
    calculated at the spread level, including units with zero denominators.
    """
    strata = strata_for(units)
    c = weighted(units)
    x, y = c[denominator], c[numerator]
    if not x:
        return Estimate(None)
    p = y / x
    if p <= 0 or p >= 1 or len(units) < 6:
        return Estimate(p)
    variances = []
    for group in strata.values():
        n, N = len(group), group[0].population
        if n == N:
            continue
        if n < 2:
            return Estimate(p)
        residuals = [u.total[numerator] - p * u.total[denominator] for u in group]
        mean = sum(residuals) / n
        v = N * (N - n) / n * sum((r - mean) ** 2 for r in residuals) / (n - 1)
        variances.append((v, n - 1))
    return interval_estimate(p, x, variances)


def interval_estimate(p, x, variances):
    """Logit interval using independent stratum variance contributions and df."""
    v = sum(a for a, _ in variances)
    if v < 1e-12:
        return Estimate(p)
    # Conservative t critical values at the lower end of each df band.
    df = v * v / sum(a * a / d for a, d in variances)
    if df < 4:
        return Estimate(p)
    t = next(
        t
        for lo, t in (
            (60, 2.001),
            (30, 2.043),
            (20, 2.086),
            (15, 2.132),
            (10, 2.229),
            (8, 2.307),
            (6, 2.447),
            (5, 2.571),
            (4, 2.777),
        )
        if df >= lo
    )
    width = t * math.sqrt(v) / (x * p * (1 - p))
    if width > 30:
        return Estimate(p)
    z = math.log(p / (1 - p))
    return Estimate(p, tuple(1 / (1 + math.exp(-a)) for a in (z - width, z + width)))


def included(results):
    """Keep independent checks and provisional agreements in distinct populations."""
    ready = [r for r in results if r.status == "ready" and not r.remaining]
    return [r for r in ready if r.evidence == "independent"] or ready


def combined(results):
    return [u for r in included(results) for u in r.units]


def totals(units, group=None):
    result = Counter()
    for u in units:
        result.update(u.total if group is None else u.by.get(group, {}))
    return result


def summary(units):
    c = totals(units)
    return (
        f"записей {c['records']} · совпало {c['correct']} из {c['asserted']} уверенных "
        f"и из {c['expected']} читаемых · не решено {c['unresolved']}"
    )
