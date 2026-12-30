from metrics import scoring as q
from validation.book import require

KINDS = {"I": "Исповедная ведомость", "B": "Рождения и крещения", "M": "Браки", "D": "Умершие"}
PARTS = {"given": "Имена", "patronymic": "Отчества", "surname": "Фамилии"}
FIELDS = {
    "entry": "Имена и родство / запись целиком",
    "child": "Дети",
    "parents": "Родители",
    "sponsors": "Восприемники",
    "groom": "Жених и родные",
    "bride": "Невеста и родные",
    "sureties": "Поручители",
    "deceased": "Умершие и родные",
}
STATUS = {
    "pending": "Ожидает сверки",
    "stale": "Нужна новая сверка",
    "incompatible": "Изменились условия отбора",
}
COUNTS = set(q.CREDIT) | set(
    """records expected correct asserted unresolved unverified tentative missing
    choices first any extra extra_uncertain wrong role yo unchecked_ending variant different
    open clear conflicts obscured shared damaged_fields omitted_rows added_rows mentions
    mention_unknown complete omitted_people added_people""".split()
)


def validate(result):
    """Reject stray strings, keys and labels before formatting any audit results."""
    require(result.status in (*STATUS, "ready"), "Неизвестный статус")
    if result.status != "ready":
        require(not result.units, "Незавершённая выборка")
        return
    require(
        result.evidence in ("repeat", "independent")
        and len(result.units) == result.selected > 0
        and type(result.separate) is int
        and result.separate >= 0,
        "Нет данных о проверке",
    )
    q.validate_date(result.checked)
    q.validate_date(result.started)
    for u in result.units:
        require(
            u.slug == result.slug
            and u.section
            and set(u.section) <= KINDS.keys()
            and type(u.population) is int
            and u.population > 0
            and set(u.by) <= KINDS.keys() | FIELDS.keys() | PARTS.keys() | {"unknown"},
            "Неизвестная группа",
        )
        for c in (u.total, *u.by.values()):
            require(
                c.keys() <= COUNTS and all(type(v) is int and v >= 0 for v in c.values()),
                "Неизвестные данные сверки",
            )
            require(c["correct"] <= min(c["asserted"], c["expected"]), "Неверные итоги сверки")
