"""Read public group counts. Keep human comparisons and probability samples separate."""

import re
from collections import Counter

from metrics import human, sampling
from metrics import scoring as q
from metrics._validation import FIELDS, KINDS, PARTS, validate
from validation.book import ROOT, require
from validation.privacy import load_json, safe_path

FORUM = set(
    """choice_compared choice_match compared contrary contrary_choice contrary_form
contrary_support correct different form_И form_П humans humans_form humans_match literal machine_match
other_open positions readable records reform supports_edition supports_repeat triple triple_choices
triple_forum unpaired unresolved variant with_choices yo буква вопрос выбор склоняется stale
case dots ending unchecked_ending""".split()
) | {f"month_{i}" for i in range(13)}
RESULT = set("status selected checked started evidence remaining pending_draw separate units".split())
RATIOS = ("correct", "asserted", "expected")


def validate_counts(c):
    require(c["correct"] == sum(c[key] for key in q.CREDIT), "Incorrect match count")
    require(c["asserted"] == c["correct"] + c["wrong"] + c["extra"], "Incorrect precision denominator")
    require(
        c["expected"] == c["correct"] + c["wrong"] + c["tentative"] + c["missing"],
        "Incorrect recall denominator",
    )
    require(c["unverified"] <= c["unresolved"], "Incorrect exclusion count")


def restore(slug, raw, revision):
    require(set(raw) == RESULT, "Unexpected check fields")
    require(
        type(raw["selected"]) is int
        and raw["selected"] >= 0
        and type(raw["separate"]) is int
        and raw["separate"] >= 0
        and all(type(raw[k]) is bool for k in ("remaining", "pending_draw")),
        "Invalid sample metadata",
    )
    if raw["status"] != "ready":
        require(raw["evidence"] == raw["checked"] == raw["started"] == "", "Unexpected evidence")
    result = q.Result(slug, **{k: raw[k] for k in RESULT - {"units"}}, revision=revision)
    seen = set()
    for group in raw["units"]:
        require(set(group) == {"section", "population", "total", "by", "id"}, "Unexpected group fields")
        key = group["id"]
        require(type(key) is int and key > 0 and key not in seen, "Repeated or invalid sample group")
        seen.add(key)
        result.units.append(
            q.Unit(
                slug,
                group["section"],
                group["population"],
                Counter(group["total"]),
                {k: Counter(v) for k, v in group["by"].items()},
                str(key),
            )
        )
    validate(result)
    for unit in result.units:
        validate_counts(unit.total)
        for row in unit.by.values():
            validate_counts(row)
        for groups in (KINDS, FIELDS, {*PARTS, "unknown"}):
            for key in RATIOS:
                require(
                    sum(c[key] for k, c in unit.by.items() if k in groups) == unit.total[key],
                    "The breakdown does not match the sample total",
                )
    return result


def snapshot(book):
    path = safe_path(ROOT / "metrics" / "counts" / (book.slug + ".json"))
    if not path.exists():
        return q.Result(book.slug, "pending"), None, Counter()
    data = load_json(path)
    require(
        set(data) == {"rules", "revision", "base", "review", "forum"}
        and re.fullmatch("[a-f0-9]{64}", data["revision"]),
        "Unexpected evidence format",
    )
    require(type(data["rules"]) is int, "Invalid rule version")
    forum = Counter(data["forum"])
    require(
        forum.keys() <= FORUM and all(type(n) is int and n >= 0 for n in forum.values()),
        "Only numeric forum totals are public",
    )
    require(
        0 <= forum["literal"] <= forum["correct"] <= forum["compared"]
        and forum["with_choices"] <= forum["compared"],
        "Incorrect forum counts",
    )
    base = restore(book.slug, data["base"], data["revision"])
    review = restore(book.slug, data["review"], data["revision"]) if data["review"] is not None else None
    if data["revision"] != sampling.revision(book) or data["rules"] != q.RULES:
        return q.Result(book.slug, "stale"), None, Counter()
    if base.status == "ready":
        population = Counter(sampling.section(rows) for rows in sampling.groups(book).values())
        require(
            all(u.population == population[u.section] for u in base.units),
            "Sample weight does not match the book",
        )
        q.strata_for(base.units)
        if review and review.status == "ready":
            require(human.eligible(base) and review.evidence == "independent", "Unpaired human evidence")
            list(human.paired_groups(base.units, review.units))
    else:
        require(not review or review.status != "ready", "Human comparison without a base")
    return base, review, forum


def primary(snapshots):
    base, reviews, _ = zip(*snapshots, strict=True)
    return human.primary(base, reviews)


def summary(snapshots):
    results = primary(snapshots)
    ready = q.included(results)
    if not ready:
        return "Нет пригодных сверок"
    units = q.combined(results)
    label = "Повторное машинное чтение" if ready[0].evidence == "repeat" else "Независимая сверка"
    fields = [f"{label} · книг {len(ready)}/{len(results)} · групп {len(units)} · {q.summary(units)}"]
    for name, den in [("Точность", "asserted"), ("Полнота", "expected")]:
        estimate = q.estimate(units, den)
        if estimate.fraction is None:
            fields.append(f"{name} —")
            continue
        value = f"{100 * estimate.fraction:.1f}%"
        if estimate.interval:
            low, high = estimate.interval
            value += f" (95% · {100 * low:.1f}–{100 * high:.1f}%)"
        else:
            value += " (интервал не определён)"
        fields.append(f"{name} {value}".replace(".", ","))
    return "\n".join(fields)
