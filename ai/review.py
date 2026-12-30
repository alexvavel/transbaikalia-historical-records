"""Location prompts without a transcription, frequency clues, or previous answers."""

from validation.book import require

CHECKS = {
    "B": "оба номера, две даты, ребёнок, родители, восприемники",
    "M": "номер, дата, стороны, возрасты, поручители по сторонам",
    "D": "оба номера, две даты, умерший, возраст, причина, погребение",
    "I": "двор, ж./м. номера, родство, м./ж. возрасты, три отметки",
}


def prompts(book, frame):
    require(frame in book.frames, "Нет такого листа в этой книге")
    ordinals = {}
    result = [f"{book.slug} · {frame}"]
    for row in book.rows:
        if frame not in row.sources:
            continue
        ordinals[row.kind] = i = ordinals.get(row.kind, 0) + 1
        cross = " · переход между листами" if len(row.sources) > 1 else ""
        result.append(f"{row.kind} {i} · {CHECKS[row.kind]}{cross}")
    count = sum(frame in d.sources for d in book.docs)
    if count:
        result.append(f"T · текстов {count} · заголовок, границы строк, подписи и печать")
    if len(result) == 1:
        result.append("Нет привязанных строк. Проверьте границы листа.")
    result.append("На снимке отдельно проверьте каждое имя, число, повтор и подпись.")
    return "\n".join(result)
