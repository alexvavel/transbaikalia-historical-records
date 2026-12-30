"""Static Russian summaries for the catalogue and the detailed audit page."""

from datetime import date
from html import escape

from metrics import human
from metrics import scoring as q
from metrics._validation import FIELDS, KINDS, PARTS, STATUS, validate
from validation.book import MONTHS, require
from website.templates import template

MEASURES = [("Точность", "asserted"), ("Полнота", "expected")]


def percent(x):
    return f"{100 * x:.1f}".replace(".", ",") + "%"


def interval(pair):
    return percent(pair[0])[:-1] + "–" + percent(pair[1])


def num(n):
    return f"{n:,}".replace(",", "\u202f")


def count(n, one, few, many):
    form = many if 11 <= n % 100 <= 14 else one if n % 10 == 1 else few if 2 <= n % 10 <= 4 else many
    return f"{num(n)} {form}"


def period(start, end):
    def html(iso):
        return f'<time datetime="{iso}">{date.fromisoformat(iso):%d.%m.%Y}</time>'

    return html(start) if start == end else html(start) + " – " + html(end)


def sample_summary(results, *, link):
    ready = q.included(results)
    units = q.combined(results)
    partial = len(ready) < len(results)
    c = q.totals(units)
    readings = [q.estimate(units, den) for _, den in MEASURES]
    report = '<a href="quality.html">Пример расчёта и данные →</a>' if link else ""
    if not ready or not all(est.interval for est in readings):
        text = "Для общей оценки имён пока недостаточно проверенных данных."
        return f'<section class="quality" aria-label="Проверка имён"><p>{text} {report}</p></section>'
    start = min(r.started for r in ready)
    end = max(r.checked for r in ready)
    evidence = (
        "Сравнили две машинные расшифровки. Ошибка могла повториться."
        if ready[0].evidence == "repeat"
        else "Независимая сверка по снимкам"
    )
    heading = "Имена, отчества и фамилии"
    if partial:
        heading = "Оценка только для проверенных книг · " + heading
    notes = [
        ("Как часто имя без «?» совпадает при сверке?", "Иванъ = Иван. «Иван?» не учитываем."),
        (
            "Какая доля разборчивых имён совпадает без знака вопроса?",
            "«Иван?» снижает полноту, как и пропуск.",
        ),
    ]
    measures = ""
    for (label, _), est, (question, example) in zip(MEASURES, readings, notes):
        measures += f"""<div class="measure">
<p class="value">{label} <strong>{percent(est.fraction)}</strong></p>
<p class="question">{question}<span class="example">{example}</span></p></div>"""
    rows = count(c["records"], "запись", "записи", "записей")
    books = (
        f"{len(ready)} из {count(len(results), 'книги', 'книг', 'книг')}"
        if partial
        else count(len(ready), "книга", "книги", "книг")
    )
    scope = f"{rows} · {books} · {period(start, end)}"
    return f"""<section class="quality" aria-label="Сверка имён по снимкам">
<p class="scope"><strong>{heading}</strong><span>{evidence}</span></p>
<div class="measures">{measures}</div>
<p class="foot"><span>{scope}</span>{report}</p></section>"""


def table(caption, columns, rows):
    head = "".join(f'<th scope="col">{name}</th>' for name in columns)
    body = ""
    for row in rows:
        require(len(row) == len(columns), "Проверьте таблицу сверки")
        body += f'<tr><th scope="row">{row[0]}</th>'
        for label, value in zip(columns[1:], row[1:]):
            body += f'<td data-label="{label}">{value}</td>'
        body += "</tr>\n"
    return (
        f"<table><caption>{caption}</caption><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"
    )


def fraction(c, key):
    return f"{num(c['correct'])} / {num(c[key])}" if c[key] else "—"


def summary_row(label, c):
    return [label, fraction(c, "asserted"), fraction(c, "expected"), num(c["unresolved"])]


def breakdown(units, labels, title):
    data = [summary_row(name, c) for key, name in labels.items() if (c := q.totals(units, key))]
    if not data:
        return ""
    return table(title, ["Группа", "Точность", "Полнота", "Не разобрано"], data)


def label(b):
    church = b.data["church"].removesuffix(" церковь")
    return f'<a href="{b.slug}.html">{b.data["year"]}</a> <span>{escape(church)}</span>'


def by_book(books, results):
    rows = []
    details = []
    for b, r in zip(books, results):
        title = label(b)
        if r.status != "ready":
            rows.append([title, STATUS[r.status], "—", "—", "—"])
            continue
        info = "Повторное чтение" if r.evidence == "repeat" else "Независимая проверка"
        if r.remaining:
            info += " · только новые группы, вне общей оценки"
        if r.pending_draw:
            info += " · идёт новая сверка"
        if r.separate:
            info += f" · отдельно проверено групп — {r.separate}"
        title += f"<small>{info} · {period(r.started, r.checked)}</small>"
        c = q.totals(r.units)
        sample = f"{num(c['records'])}<small>Групп — {len(r.units)}</small>"
        values = []
        for _, den in MEASURES:
            est = q.estimate(r.units, den)
            measure = fraction(c, den)
            if est.interval:
                measure += f"<small>{percent(est.fraction)} ({interval(est.interval)})</small>"
            values.append(measure)
        rows.append([title, sample, *values, num(c["unresolved"])])
        for code, kind in KINDS.items():
            section = q.totals(r.units, code)
            if section:
                details.append(
                    [
                        f'<a href="{b.slug}.html#{code}">{b.data["year"]} · {kind}</a>',
                        num(section["records"]),
                        *summary_row("", section)[1:],
                    ]
                )
    columns = ["Книга", "Записей", "Точность", "Полнота", "Не разобрано"]
    html = table("Сверка по книгам", columns, rows)
    if details:
        html += (
            "<details><summary>По годам и разделам</summary>"
            + table("Записи в выборке", columns, details)
            + "</details>"
        )
    return html


def counters(units):
    c = q.totals(units)
    if not units:
        return ""
    blocks = breakdown(units, PARTS, "Части имени")
    blocks += "<details><summary>По графам и разделам книг</summary>"
    blocks += breakdown(units, FIELDS, "Графы книги") + breakdown(units, KINDS, "Разделы") + "</details>"
    ctext = f"""<details><summary>По именам, отчествам и фамилиям</summary>
<p>Совпали <b>{num(c["correct"])}</b> из {num(c["asserted"])} уверенных чтений, которые удалось проверить.
При сверке удалось разобрать {num(c["expected"])} частей имени.
Под вопросом осталось ещё {num(c["unresolved"])}, из них {num(c["unverified"])} в расшифровке даны уверенно.
Эти случаи не входят в расчёт. Граф, где нельзя установить даже число имён, — {c["obscured"]}.</p>
{blocks}</details>
<details><summary>Написание, варианты и роли</summary>
<p>Буква в букву совпали {num(c["literal"])}. Ещё {num(c["correct"] - c["literal"])} совпали с учётом написания.
Из них различаются только регистром — {c["case"]}, точками над «і» — {c["dots"]}.
Дореформенных написаний — {c["reform"]}, подтверждённых форм окончаний — {c["ending"]}.</p>
<p>Уверенных расхождений — {num(c["wrong"])}. Отдельно отмечены варианты имени
({c["variant"]}), различия «е» и «ё» ({c["yo"]}), непроверенные окончания ({c["unchecked_ending"]})
и несовпадения роли ({c["role"]}). Остальных расхождений — {c["different"]}.</p>
<p>В расшифровке под сомнением {c["tentative"]} из разобранных при сверке частей имени.
Предложено вариантов — {c["choices"]}. Первое чтение совпало в {c["first"]} случаях,
хотя бы одно — в {c["any"]}. Сомнительные чтения не увеличивают ни один показатель.</p></details>
<details><summary>Целые имена и записи с расхождениями</summary>
<p>Все части имени совпали в {c["complete"]} из {c["mentions"]} полностью разборчивых упоминаний.
Ещё {c["mention_unknown"]} нельзя проверить целиком. Один человек может упоминаться несколько раз.</p>
<p>Пропущено частей имени — {c["missing"]}, добавлено без основания — {c["extra"]}.
Полностью пропущенных упоминаний — {c["omitted_people"]}, добавленных — {c["added_people"]}.
Целых строк без пары на снимке — {c["added_rows"]}, в расшифровке — {c["omitted_rows"]}.</p>
<p>Записей хотя бы с одним уверенным расхождением, пропуском или лишним именем — <b>{c["conflicts"]} из {c["records"]}</b>.
Несколько расхождений в одной записи считаются один раз. Записей с открытыми вопросами — {c["open"]},
в том числе с расхождениями. Полностью совпали без сомнений — {c["clear"]}.</p></details>"""
    return ctext


def uncertainty(units):
    if not units:
        return ""
    c = q.totals(units)
    rows = []
    for label_, den in MEASURES:
        est = q.estimate(units, den)
        if not est.interval:
            continue
        drop = q.leave_one_out(units, den)
        bounds = q.sensitivity(units, den) if c["unresolved"] else None
        rows.append(
            [
                label_,
                interval(est.interval),
                interval(drop) if drop else "—",
                interval(bounds) if bounds else "—",
            ]
        )
    if not rows:
        return ""
    data = table(
        "Как меняется результат",
        ["Показатель", "Интервал 95%", "Без одной группы", "Все спорные места"],
        rows,
    )
    return f"""<details><summary>Насколько устойчивы оценки и что означают интервалы 95%</summary>{data}
<p>Приблизительные 95%-е интервалы отражают случайный отбор разворотов.
Общие ошибки чтения и трудность неразобранных мест в эти интервалы не входят.
Во втором расчёте по очереди убрали каждую группу и заново рассчитали веса.</p>
<p>Последний столбец показывает два крайних сценария. Представим, что все {num(c["unresolved"])}
спорных мест удалось разобрать. В одном случае ни одно из {num(c["unverified"])} уверенных чтений на этих
местах не совпало, в другом совпали все. Для полноты учитываем также места без уверенного ответа.
Это иллюстрация влияния исключений. Она не предсказывает исход новой проверки.</p></details>"""


def sources(books, notes):
    rows = []
    for b in books:
        rows.append([label(b), *map(num, q.markers(b))])
    data = table(
        "Пометы во всех доступных записях",
        ["Книга", "Всего граф", "С сомнением", "С утратой или обрезкой"],
        rows,
    )
    limits = "".join(
        f"<p><b>{b.data['year']}</b> · {escape(notes[b.slug])}</p>" for b in books if b.slug in notes
    )
    return f"""<details><summary>Пробелы в книгах и пометы в тексте</summary>
{data}<p>Здесь посчитаны целые графы, где встречаются имена, включая остальные слова в этих графах.
Сомнение и утрата могут относиться к одной графе. Закрытый край снимка или
отсутствующий лист не считаются пропуском при расшифровке.</p>{limits}</details>"""


def linked_summary(year, c):
    """Report matched positions once. Consecutive readings are selected evidence."""
    months = [name.lower() for i, name in enumerate(MONTHS) if c[f"month_{i}"]]
    scope = " · " + ", ".join(months) if months else ""
    uncertain = c["выбор"] - c["choice_compared"]
    measurements = table(
        "Совпадения с расшифровкой",
        ["С чем сравниваем", "Совпало", "Сопоставимо"],
        [
            ["С выпиской на форуме", num(c["correct"]), num(c["compared"])],
            ["С выпиской с учётом решений проверяющего", num(c["with_choices"]), num(c["compared"])],
            [
                "Только с определёнными решениями проверяющего",
                num(c["choice_match"]),
                num(c["choice_compared"]),
            ],
        ],
    )
    same = c["machine_match"]
    different = c["triple"] - same
    conflicts = c["contrary"]
    choices = c["contrary_choice"]
    neither = different - c["supports_edition"] - c["supports_repeat"]
    support = (
        (
            f"Проверяющий дал однозначный ответ в {num(choices)} из {num(conflicts)} спорных мест. "
            f"С расшифровкой совпало {num(c['contrary_support'])} из {num(choices)} ответов."
        )
        if choices
        else ""
    )
    return f"""<p><b>{year} · рождения{scope}.</b> В отдельной сверке {count(c["records"], "запись", "записи", "записей")}.</p>
{measurements}
<p>В первых двух строках сравниваем одни и те же места. Меняется только источник сверки.
Из {c["выбор"]} мест с определённым решением в расшифровке осталось под вопросом {uncertain}.</p>
<details><summary>Где разошлись чтения · {year}</summary>
<p>В {num(conflicts)} из {num(same)} мест, где оба машинных чтения совпали, на форуме написано иначе.
Из них {c["contrary_form"]} могут объясняться формой имени, окончанием отчества или буквой «ё».
{support}</p>
<p>Для каждого имени сверили лист, соседние строки, графу и роль человека.
Выписка и замечания относятся к одним и тем же записям. Дважды их не считаем.
Среди {conflicts} расхождений с общим машинным чтением осталось {c["other_open"]},
где нет ни явного варианта написания, ни однозначного решения проверяющего.
Это повод вернуться к снимку. Кто ошибся, пока неизвестно.</p>
<p>Проверяющий и автор выписки одинаково прочли {c["humans_match"]} из {c["humans"]} мест.
Ещё в {c["humans_form"]} местах возможны разные формы имени или отчества.
Предпочтения ({c["склоняется"]}), отдельные буквы ({c["буква"]}) и вопросы ({c["вопрос"]})
не считаем решениями.</p>
<p>Из {c["positions"]} мест без пары в выписке осталось {c["unpaired"]}, с сомнениями в одном из текстов — {c["unresolved"]}.
Буквально совпали {c["literal"]}, ещё {c["correct"] - c["literal"]} совпали с учётом написания.
Среди остальных возможных вариантов имени — {c["variant"] + c["form_И"]}, изменений окончания отчества — {c["form_П"]},
различий «е» и «ё» — {c["yo"]}, непроверенных окончаний прилагательных — {c["unchecked_ending"]},
других расхождений — {c["different"]}. Например, «Ивановъ» и «Иванович» могут быть двумя формами отчества.
Без проверки по снимку такое отличие совпадением не считаем.</p>
<p>В {c["triple"]} местах ясны все три чтения. Из них с расшифровкой совпало {same} повторных машинных чтений,
{c["triple_forum"]} чтений на форуме и {c["triple_choices"]} при замене по решениям проверяющего.
Там, где разошлись два машинных чтения ({different}), выписка совпала с расшифровкой в {c["supports_edition"]}
случаях, с повторным чтением — в {c["supports_repeat"]}, ни с одним — в {neither}.
Совпадение нескольких чтений само по себе не устанавливает, что написано на листе.</p></details>"""


def human_results(books, base, reviews):
    target = sum(h.selected for h in reviews if h)
    pairs = human.completed(base, reviews)
    checked = [u for _, h in pairs for u in h.units]
    machine = [u for r, _ in pairs for u in r.units]
    text = ""
    if target:
        text = f"""<p>Для независимой проверки человеком отобрали {count(target, "группу", "группы", "групп")} снимков."""
        if not checked:
            text += " Проверка этой выборки ещё не завершена."
        else:
            text += f" В завершённых проверках — {len(checked)} из {target}."
            if len(checked) < target:
                text += " Пока проверены не все книги, общую оценку по этой выборке не приводим."
        text += """</p>
<details><summary>Как по выборке оценить все книги</summary>
<p>Человек сначала читает выбранные страницы по снимкам, не видя готовых ответов.
После сверки можно посчитать точность и полноту по его чтению. Чем больше раздел книги,
тем больше его вклад в общую оценку.</p>
<p>Для сравнения можно учесть и машинные чтения. Возьмём условный пример с одинаковым числом проверяемых имён
на каждой странице. Во всей выборке машина дважды прочла одинаково 90% имён.
На страницах, которые проверил человек, два машинных чтения совпали в 92 случаях из 100,
а с человеком расшифровка совпала в 88. Разница — 4 имени из 100.
С такой поправкой получилось бы <b>90 − 4 = 86 из 100, или 86%</b>.</p>
<p>Это пример дополнительного расчёта. Поправка может увеличить разброс.
Для основных показателей после завершения проверки берём результаты прямой сверки с человеком.</p></details>"""
    if any(h and h.status == "stale" for h in reviews):
        text += "<p>Часть проверок устарела и исключена из расчёта.</p>"
    if pairs:

        def value(estimate):
            if not estimate.interval:
                return "—"
            return f"{percent(estimate.fraction)} ({interval(estimate.interval)})"

        rows = []
        for name, den in MEASURES:
            rows.append(
                [name, value(q.estimate(checked, den)), value(human.adjusted(machine, checked, den))]
            )
        data = table(
            "Оценки для книг с завершённой проверкой",
            ["Показатель", "По проверке человеком", "С машинной поправкой"],
            rows,
        )
        counts = []
        for b, h in zip(books, reviews):
            if h and h.status == "ready":
                counts.append(
                    summary_row(
                        label(b) + "<small>" + period(h.started, h.checked) + "</small>",
                        q.totals(h.units),
                    )
                )
        data += table("Проверено человеком", ["Книга", "Точность", "Полнота", "Не разобрано"], counts)
        text += f"""<details><summary>Проверенные книги и влияние машинной поправки</summary>{data}
<p>Первый расчёт опирается на независимое чтение случайно выбранных снимков из каждого раздела.
Во втором учли и остальные машинные чтения. Для каждого раздела берём средние числа совпадений и проверяемых
мест по всем машинным чтениям. Вносим среднюю разницу между проверкой человеком и машиной на тех же снимках.
Сначала поправляем числа, затем делим. Интервалы учитывают оба этапа отбора.</p>
<p>Поправка может увеличить разброс. Вверху показываем оценку по независимым чтениям только после проверки
всех представленных разделов. Прочерк означает, что данных для интервала недостаточно.</p></details>"""
    return text


def forum_results(books, totals):
    parts = []
    for b, c in zip(books, totals, strict=True):
        if c["stale"]:
            parts.append(f"<p>{b.data['year']} · выписку нужно сопоставить заново.</p>")
        elif c["positions"]:
            parts.append(linked_summary(b.data["year"], c))
        elif c["records"]:
            parts.append(f"""<p><b>{b.data["year"]}</b> · записей в отдельной сверке — {c["records"]}.
Из {c["compared"]} сопоставимых частей имени буквально совпали {c["literal"]}.
Ещё {c["correct"] - c["literal"]} совпали с учётом написания. Осталось расхождений — {c["compared"] - c["correct"]}.
Из них вариантов имени — {c["variant"]}, различий «е» и «ё» — {c["yo"]},
непроверенных окончаний — {c["unchecked_ending"]}, других расхождений — {c["different"]}.
Не удалось сравнить из-за сомнений — {c["unresolved"]}.</p>""")
    if not parts:
        return ""
    return (
        "".join(parts)
        + """<p>Выписки охватывают только часть книги, а для обсуждения часто выбирают трудные места.
Эти чтения могли повлиять на саму расшифровку. На другие записи такое сравнение не переносим.</p>"""
    )


def render(books, notes, snapshots):
    """Make both pages from one validated snapshot. Return no private readings."""
    require(len({b.slug for b in books}) == len(books), "Повтор книги в сверке")
    base, reviews, forum = zip(*snapshots, strict=True)
    for r in [*base, *(v for v in reviews if v)]:
        validate(r)
    results = human.primary(base, reviews)
    people = forum_results(books, forum) + human_results(books, base, reviews)
    if people:
        people = (
            "<details><summary>Ручная сверка и сравнение с форумом</summary>" + people + "</details>"
        )
    units = q.combined(results)
    included = q.included(results)
    groups = q.strata_for(units)
    population = sum(group[0].population for group in groups.values())
    if included:
        if included[0].evidence == "repeat":
            role = """<p><b>Пока ручные расшифровки не влияют на расчёт точности и полноты.</b>
Если программа дважды прочитала «Сидоров», а на форуме написано «Смирнов», мы засчитаем совпадение.
Выяснить, какая фамилия записана в книге, поможет снимок.</p>
<p>Для записей с форума считаем совпадения отдельно. Сначала сравниваем с выпиской.
Затем пересчитываем, заменяя спорное чтение на вариант проверяющего, если он дал однозначный ответ.
Для общей оценки нужна независимая проверка случайно выбранных страниц из каждой книги.</p>"""
            evidence = (
                "<b>Оценка предварительная.</b> Два машинных чтения могут повторить одну ошибку. "
                "Независимой оценки для всей выборки пока нет."
            )
        else:
            role = """<p><b>В расчёт вошла независимая проверка по снимкам.</b>
Имена в расшифровке сравниваем с тем, что удалось разобрать при этой проверке.
Выписки с форума и отдельные замечания учитываем только в дополнительном сравнении.</p>"""
            evidence = "В общей оценке использована независимая проверка по снимкам."
        if len(included) < len(results):
            years = ", ".join(str(b.data["year"]) for b, r in zip(books, results) if r in included)
            evidence += f" В общую оценку вошли только книги за следующие годы — {years}."
        evidence += f" Проверено групп снимков — {len(units)} из {population}."
        c = q.totals(units)
        evidence += f" Разобрано частей имени — {num(c['expected'])}. Вне расчёта осталось {num(c['unresolved'])}."
        surnames = q.totals(units, "surname")
        if surnames["unresolved"]:
            evidence += (
                f" Среди фамилий не удалось проверить <b>{num(surnames['unresolved'])} "
                f"из {num(surnames['expected'] + surnames['unresolved'])}</b>."
            )
    else:
        role = "<p>Для общей оценки пока недостаточно данных. Одних выписок с форума и замечаний к отдельным именам для неё мало.</p>"
        evidence = "Пока нет завершённой проверки, подходящей для общей оценки."
    page = template("quality.html")
    for key, value in dict(
        QUALITY=sample_summary(results, link=False),
        EVIDENCE=evidence,
        ROLE=role,
        BOOKS=by_book(books, results),
        DETAILS=counters(units) + uncertainty(units),
        HUMAN=people,
        GAPS=sources(books, notes),
        RULES=str(q.RULES),
    ).items():
        page = page.replace("@" + key + "@", value)
    return sample_summary(results, link=True), page
