"""Create a small review plan or score an external reading locally."""

import json
from dataclasses import replace
from datetime import date
from pathlib import Path

from metrics import evidence, human, sampling
from metrics import scoring as q
from validation.book import ROOT, require
from validation.privacy import safe_path


def plan(book, nested=False):
    first = sampling.draw(book)
    require(first["groups"], "Слишком мало групп для малой выборки")
    if not nested:
        return first["groups"]
    base, _, _ = evidence.snapshot(book)
    require(human.eligible(base), "Сначала нужна завершённая машинная сверка")
    require(len(first["groups"]) == len(base.units), "Изменился план проверки")
    units = []
    for unit, (key, meta) in zip(base.units, first["groups"].items(), strict=True):
        require(
            meta["section"] == unit.section and meta["population"] == unit.population,
            "Нельзя связать выборки после изменения состава",
        )
        units.append(replace(unit, key=key))
    return human.draw(replace(base, units=units))["groups"]


def locations(book, nested=False):
    selected = plan(book, nested)
    return "\n".join(f"@{k} · {s['section']}" for k, s in selected.items())


def serialize(result, numbers):
    if result is None:
        return None
    raw = {key: getattr(result, key) for key in evidence.RESULT - {"units"}}
    raw["units"] = [
        dict(
            id=numbers[u.key],
            section=u.section,
            population=u.population,
            total=dict(u.total),
            by={k: dict(c) for k, c in u.by.items()},
        )
        for u in result.units
    ]
    evidence.restore(result.slug, raw, result.revision)
    return raw


def score(book, path, checked, nested=False, save=False):
    """An explicit --human run attests blind adjudication, never inferred from the file."""
    path = Path(path).absolute()
    require(
        not path.is_symlink() and not path.resolve().is_relative_to(ROOT) and path.is_file(),
        "Храните лист сверки отдельно от проекта",
    )
    q.validate_date(checked)
    require(date.fromisoformat(checked) <= date.today(), "Укажите фактическую дату сверки")
    selected = plan(book, nested)
    checks = q.parse_rows(path)
    require(checks.keys() == selected.keys(), "Нужны все и только отобранные группы")
    revision = sampling.revision(book)
    result = q.Result(
        book.slug,
        "ready",
        len(selected),
        q.assess(book, selected, checks),
        checked,
        "independent" if nested else "repeat",
        revision,
        started=checked,
    )
    base, review, forum = evidence.snapshot(book)
    if save:
        keys = {k: i for i, k in enumerate(plan(book), 1)}
        if nested:
            raw_base = serialize(base, {str(i): i for i in keys.values()})
            raw_review = serialize(result, keys)
        else:
            require(not (review and review.status == "ready"), "Сохраните независимую проверку")
            raw_base = serialize(result, keys)
            planned = human.draw(result)["groups"]
            raw_review = serialize(q.Result(book.slug, "pending", len(planned)), {})
        payload = dict(
            rules=q.RULES, revision=revision, base=raw_base, review=raw_review, forum=dict(forum)
        )
        dest = safe_path(ROOT / "metrics" / "counts" / (book.slug + ".json"))
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(
            json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8"
        )
    return evidence.summary([(result, None, {})])
