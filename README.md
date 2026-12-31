# Исторические источники по Горбице и Куларкам

[Опись источников](https://alexvavel.github.io/transbaikalia-historical-records/) · [Проиндексированные документы](https://alexvavel.github.io/transbaikalia-historical-records/books.html) · [Проверка имён по снимкам](https://alexvavel.github.io/transbaikalia-historical-records/quality.html) · [Условия использования](https://alexvavel.github.io/transbaikalia-historical-records/license.html)

По умолчанию тема сайта совпадает с темой устройства. Чтобы выбрать светлую или тёмную тему вручную, нажмите на значок в правом верхнем углу. Пункт «Как на устройстве» вернёт автоматическое переключение.

В описи можно найти дело по году, месту и архивному шифру. В расшифровках можно искать по имени, фамилии и номеру двора. Например, введите `двор 11` в [поиске по книгам](https://alexvavel.github.io/transbaikalia-historical-records/books.html#search).

**Опись** · 251 источник · 1766–1922 · 3 без даты. Раскройте «Что сохранилось по годам» и выберите год, чтобы увидеть шифры и ссылки. Фильтр «В архивах» показывает источники с архивным шифром. Выдачу дела уточняйте в архиве. «Онлайн» включает тексты, выписки, именные указатели и карту. Описи и обсуждения сами по себе в этот отбор не входят.

**Машинные расшифровки** · 1860, 1864, 1886–1891 · 1 294 именные строки · 1 227 записей. Сохранены дореформенные написания. Сомнительные чтения помечены знаком «?». В некоторых книгах отсутствуют листы или разделы. [Как понимать оценки качества](https://alexvavel.github.io/transbaikalia-historical-records/quality.html).

| Год | Церковь и дело | Вид источника | В расшифровке |
| --- | --- | --- | ---: |
| [1860](https://alexvavel.github.io/transbaikalia-historical-records/gorbitsa-1860.html) | Горбиченская Богоявленская церковь · ГАЗК, ф. 282, оп. 1, д. 1783 | Исповедная ведомость | 568 именных строк |
| [1864](https://alexvavel.github.io/transbaikalia-historical-records/gorbitsa-1864.html) | Горбиченская Богоявленская церковь · ГАЗК, ф. 282, оп. 1, д. 2050 | Исповедная ведомость | 726 именных строк |
| [1886](https://alexvavel.github.io/transbaikalia-historical-records/kularki-1886.html) | Куларская церковь · ГАЗК, ф. 282, оп. 3, д. 1135 | Метрическая книга | 195 записей |
| [1887](https://alexvavel.github.io/transbaikalia-historical-records/kularki-1887.html) | Куларская церковь · ГАЗК, ф. 282, оп. 3, д. 1135 | Метрическая книга | 215 записей |
| [1888](https://alexvavel.github.io/transbaikalia-historical-records/kularki-1888.html) | Куларская Богоявленская церковь · ГАЗК, ф. 282, оп. 3, д. 1139 | Метрическая книга | 238 записей |
| [1889](https://alexvavel.github.io/transbaikalia-historical-records/kularki-1889.html) | Куларская Богоявленская церковь · ГАЗК, ф. 282, оп. 3, д. 1135 | Метрическая книга | 132 записи |
| [1890](https://alexvavel.github.io/transbaikalia-historical-records/gorbitsa-1890.html) | Горбиченская Богоявленская церковь · ГАЗК, ф. 282, оп. 3, д. 1151 | Метрическая книга | 222 записи |
| [1891](https://alexvavel.github.io/transbaikalia-historical-records/gorbitsa-1891.html) | Куларская Горбиченская Богоявленская церковь · ГАЗК, ф. 282, оп. 3, д. 1151 | Метрическая книга | 225 записей |

[Скачать проект для чтения без интернета](https://github.com/alexvavel/transbaikalia-historical-records/archive/refs/heads/main.zip). Распакуйте архив и откройте [website/pages/index.html](website/pages/index.html). Браузеру не нужны сервер и установка программ. Оригиналы снимков в проект не входят.

## Как устроен проект

| Раздел | Что в нём |
| --- | --- |
| [website/pages](website/pages/) | Готовые страницы описи, поиска, проверки имён и условий использования |
| [website/sources](website/sources/) | По одной странице на каждую книгу, со ссылками на листы |
| [sources](sources/README.md) | Тексты для правки, опись, шифры и список включённых книг |
| [website](website/README.md) | Шаблоны страниц, общий поиск и сборка сайта |
| [validation](validation/README.md) | Проверки структуры записей, ссылок, состава публикации и согласованности с README |
| [metrics](metrics/README.md) | Правила сравнения имён, выборка, расчёты и обезличенные счётчики |
| [ai](ai/README.md) | Инструкции для чтения рукописи и [сравнение способов расшифровки](ai/experiments.md) |
| [AGENTS.md](AGENTS.md) | Краткие правила работы с проектом |

## Как внести изменения

Нужен Python 3.10 или новее. Все команды работают из корня проекта без интернета и внешних библиотек.

```sh
python3 -B project.py metrics
python3 -B project.py build
python3 -B project.py check
```

Правьте [данные издания](sources/edition.json), [тексты](sources/) или [шаблоны](website/templates/). Команда `build` обновит HTML и README вместе. Затем запустите `check` и проверьте изменения. [Как добавить книгу](sources/README.md#как-добавить-книгу).

[Материалы — CC BY-NC 4.0](LICENSE-CC-BY-NC-4.0.txt) · [Код страниц — PolyForm Noncommercial 1.0.0](LICENSE-PolyForm-Noncommercial-1.0.0.txt) · [Подробнее](LICENSE.md)

<!-- Создано командой python3 -B project.py build из website/templates/readme.md. -->
