"""Compare two readings on the same slots. No text, paths or names in the trial."""

import json
from collections import Counter, defaultdict
from fractions import Fraction

from validation.book import ROOT, require
from validation.privacy import check_text, unique_fields

EXAMPLE = ROOT / "metrics/examples/trial.json"
FIELDS = {
    "number": "Номер и пол",
    "date": "Дата",
    "age": "Возраст",
    "role": "Роль",
    "given": "Имя",
    "surname": "Фамилия",
    "patronymic": "Отчество",
}
PHASE = {"pilot": "Проба", "holdout": "Новые группы"}


def compare(trial):
    """Treat each field as a guard. A better pooled score cannot erase a regression."""
    require(
        set(trial) == {"reference", "groups"} and trial["reference"] in {"draft", "independent"},
        "Нужен тип сверки и набор групп",
    )
    totals = {key: defaultdict(Counter) for key in PHASE}
    seen = set()
    for row in trial["groups"]:
        require(
            set(row) == {"id", "set", "fields"}
            and row["set"] in PHASE
            and type(row["id"]) is int
            and row["id"] > 0
            and row["id"] not in seen,
            "Группы должны быть разными в обеих частях",
        )
        seen.add(row["id"])
        require(row["fields"] and row["fields"].keys() <= FIELDS.keys(), "Неверная группа полей")
        for name, counts in row["fields"].items():
            require(
                len(counts) == 5 and all(type(n) is int and n >= 0 for n in counts),
                "Ожидаются пять неотрицательных целых чисел",
            )
            n, a, x, b, y = counts
            require(n > 0 and a <= min(x, n) and b <= min(y, n), "Невозможное число совпадений")
            totals[row["set"]][name].update(n=n, a=a, x=x, b=b, y=y)
    require(totals["pilot"], "Нет исходной пробы")
    report = []
    regression = missing = False
    improved = set()
    for phase, buckets in totals.items():
        if not buckets:
            continue
        report.append(PHASE[phase])
        for key, c in buckets.items():
            pairs = []
            for metric, d1, d2 in [("точность", "x", "y"), ("полнота", "n", "n")]:
                if not c[d1] or not c[d2]:
                    pairs.append(f"{metric} —")
                    missing = True
                    continue
                old, new = Fraction(c["a"], c[d1]), Fraction(c["b"], c[d2])
                regression |= new < old
                if new > old:
                    improved.add(phase)
                pairs.append(
                    f"{metric} {100 * float(old):.1f}% → {100 * float(new):.1f}%".replace(".", ",")
                )
            report.append(FIELDS[key] + " · " + " · ".join(pairs))
    if regression:
        verdict = "Есть ухудшение. Сохранить прежний метод."
    elif (
        trial["reference"] != "independent"
        or missing
        or totals["pilot"].keys() != totals["holdout"].keys()
    ):
        verdict = "Недостаточно независимых данных. Сохранить прежний метод."
    elif improved != PHASE.keys():
        verdict = "Улучшение не повторилось на обеих частях. Сохранить прежний метод."
    else:
        verdict = (
            "Обе части прошли численную проверку. Разберите новые ошибки по снимкам перед решением."
        )
    label = "Сравнение с прежним черновиком" if trial["reference"] == "draft" else "Независимая сверка"
    return "\n".join([label, *report, verdict])


def run(path):
    require(path.is_file() and not path.is_symlink(), "Укажите файл сравнения")
    text = path.read_text(encoding="utf-8")
    check_text(text)
    return compare(json.loads(text, object_pairs_hook=unique_fields))
