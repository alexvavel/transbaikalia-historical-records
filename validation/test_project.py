"""Offline regression cases. Names used in examples are fictitious."""

import unittest
from collections import Counter
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from ai.review import prompts
from metrics import audit, compare, evidence, human, sampling
from metrics import scoring as q
from validation import book, checks, manifest, privacy
from website import inventory, publish, reader, report, templates


def example_book(slug="example-1880"):
    rows = []
    for i in range(5):
        key = str(i + 1)
        rows.append(
            book.Row(
                "I-" + key,
                "I",
                "",
                ["1", "∅", "1", "Иванъ *Петровъ*", "20", "∅", "∅", "∅", "∅"],
                {key: None},
                "test",
            )
        )
    frames = {str(i): {"files": [{"sha256": str(i)}]} for i in range(1, 6)}
    return SimpleNamespace(
        slug=slug,
        pending=[],
        frames=frames,
        rows=rows,
        docs=[],
        confession=True,
        data=dict(year="1880", church="Церковь", ref="Фонд 1"),
    )


class Edition(unittest.TestCase):
    def test_coverage_distinguishes_archive_references_from_publications(self):
        reference = "https://predistoria.ru/forums/index.php?msg=81655"
        publication = "https://predistoria.ru/forums/index.php?msg=78335"
        row = dict(
            y="1880", years=[1880], kind="Метрические книги", title="Книга",
            scope="g", ref="ГАЗК 1-1-1", pfs=False,
            links={reference: ["forumlist", "Опись на форуме"]},
        )
        article = dict(row, ref="Журнал", years=[1880, 1882], links={
            publication: ["forum", "Форум"],
        })
        page = inventory.render([], "", [row, article])
        self.assertIn('aria-expanded="false" aria-controls="overview"', page)
        self.assertIn('<div id="overview" hidden>', page)
        self.assertIn('data-access="reference" data-archive>', page)
        self.assertIn('data-years="1880 1882"', page)
        self.assertIn('data-access="records text">', page)
        # A local reader makes a source available online even with only an inventory link.
        b = example_book()
        b.confession = False
        b.data["ref"] = "Ф. 1, оп. 1, д. 1"
        page = inventory.render([b], "", [row])
        self.assertIn('data-access="records text" data-archive>', page)

    def test_manuscript_number_order_and_household_punctuation(self):
        b = book.Book("gorbitsa-1864")
        page = reader.render(b)
        self.assertIn('>№ м</th><th scope="col">№ ж</th>', page)
        self.assertIn('data-number="м25. ж20."', page)
        self.assertIn('data-house="79" data-start', page)
        self.assertIn("<div>79,</div>", page)
        self.assertEqual(page.count('data-house="79"'), 8)
        self.assertEqual(page.count('data-house="126"'), 8)
        self.assertIn('>№ ж</th><th scope="col">№ м</th>', reader.render(book.Book("gorbitsa-1860")))

    def test_readme_tracks_new_book_and_inventory(self):
        b = example_book()
        pages = {"quality.html": "<h1>Проверка</h1>", "license.html": "<h1>Лицензия</h1>"}
        with patch.dict(templates.EDITION, title="Учебный пример"):
            text = publish.readme([b], [{"years": [1880, 1881]}], pages)
        self.assertTrue(text.startswith("# Учебный пример\n"))
        self.assertIn("1 источник · 1880–1881", text)
        self.assertIn("example-1880.html)", text)
        self.assertIn("5 именных строк", text)
        self.assertIn("[Проверка]", text)
        self.assertNotIn("1886–1891", text)

    def test_manual_edits_are_rejected_without_overwriting(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            for name in ("README.md", "books.html"):
                with self.subTest(name=name):
                    p = root / name
                    p.write_text("old", encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, "Out of date"):
                        checks.synchronized({name: "new"}, root)
                    self.assertEqual(p.read_text(encoding="utf-8"), "old")

    def test_relative_paths_are_reversible(self):
        sample = '<a href="demo.html#rec-1">1</a> ["demo.html#rec-1"]'
        changed = publish.offline("books.html", sample, ["demo.html"])
        self.assertEqual(changed.count("../sources/demo.html"), 2)
        self.assertEqual(checks.flat({"website/pages/books.html": changed})["books.html"], sample)
        with self.assertRaises(ValueError):
            publish.offline("books.html", "{% include bad %}", [])

    def test_staged_files_must_match_the_pages_and_readme(self):
        names = {"README.md", "website/pages/index.html"}
        old = b"100644 a 0\tREADME.md\0"
        both = old + b"100644 b 0\twebsite/pages/index.html\0"
        for index, hashes, problem in [
            (old, b"", "Missing required"),
            (both, b"c\nb\n", "different version of README.md"),
            (both, b"a\nc\n", "different version of website/pages/index.html"),
            (both.replace(b"100644", b"120000"), b"", "Unexpected Git mode"),
        ]:
            with (
                self.subTest(problem=problem),
                patch.object(manifest.subprocess, "check_output", side_effect=[index, hashes]),
                self.assertRaisesRegex(ValueError, problem),
            ):
                manifest.check_index(Path("."), names, staged=True)
        with patch.object(manifest.subprocess, "check_output", side_effect=[both, b"a\nb\n"]):
            manifest.check_index(Path("."), names, staged=True)

    def test_old_spelling_and_blank_rendering(self):
        self.assertIn("<b>Петровъ</b>", reader.markup("*Петровъ*"))
        self.assertIn("∅", reader.markup("∅"))
        self.assertEqual(reader.markup("—"), "—")
        self.assertEqual(reader.markup("<x>"), "&lt;x&gt;")

    def test_unaudited_book_hides_percentages(self):
        b = example_book()
        base, nested, forum = evidence.snapshot(b)
        self.assertEqual(base.status, "pending")
        self.assertIsNone(nested)
        self.assertFalse(forum)
        self.assertNotIn("%", report.sample_summary([base], link=False))

    def test_no_answers_in_prompts(self):
        b = example_book()
        self.assertNotIn("Петровъ", prompts(b, "1"))
        self.assertNotIn("Иванъ", audit.locations(b))


class Safety(unittest.TestCase):
    def test_confession_metadata_and_reviewed_folios(self):
        slug = "gorbitsa-1864"
        original = book.read_metadata(slug)
        for key, value in (("number_order", "unknown"), ("format", None), ("frames", original["frames"][1:])):
            with self.subTest(key=key), patch.object(book, "load_json", return_value={**original, key: value}):
                with self.assertRaises(ValueError):
                    book.read_metadata(slug)

    def test_unapproved_paths_are_not_printed(self):
        with self.assertRaises(ValueError) as err:
            manifest.compare_files({"index.html"}, {"index.html", "private-example.bin"})
        self.assertNotIn("private-example", str(err.exception))

    def test_private_content_is_not_echoed(self):
        inputs = [
            "n" + "@" + "example.invalid",
            "n" + "&#64;" + "example.invalid",
            " ".join(("на", "ваше", "обращение")),
            "file:" + "//" + "tmp/example",
            "data:" + "image/png;base64,AA",
            "!in" + "fo.jpg",
        ]
        for bad in inputs:
            with self.assertRaises(ValueError) as err:
                privacy.check_text(bad)
            self.assertNotIn(bad, str(err.exception))
        privacy.check_text("ГАЗК, ф. 282, оп. 1, д. 1783")

    def test_links_and_traversal(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            with patch.object(privacy, "ROOT", root):
                (root / "alias").symlink_to(root, target_is_directory=True)
                for p in (root / "alias" / "file", root / ".." / "file"):
                    with self.assertRaises(ValueError):
                        privacy.safe_path(p)

    def test_reject_extra_fields(self):
        with self.assertRaises(ValueError):
            privacy.unique_fields([("k", 1), ("k", 2)])
        with patch.object(
            book,
            "load_json",
            return_value={"year": 1880, "church": "A", "ref": "B", "frames": [], "archive": "hidden"},
        ):
            with self.assertRaises(ValueError):
                book.read_metadata("example-1880")


class Measures(unittest.TestCase):
    def test_distinct_denominators(self):
        pairs = [
            ("Иван", "Иванъ"),
            ("Петров", "Петровъ"),
            ("Анна", "Мария"),
            ("Орлова", "Белова"),
            ("Пётр", "Пётр"),
            ("Смирнов", "Смирнов?"),
        ]
        c = sum((q.outcome(x, y) for x, y in pairs), Counter())
        self.assertEqual((c["correct"], c["asserted"], c["expected"]), (3, 5, 6))
        self.assertEqual(q.outcome("Иван?", "Иван")["asserted"], 0)
        self.assertEqual(q.outcome("∅", "Иван")["extra"], 1)
        self.assertEqual(q.outcome("Иван", "∅")["missing"], 1)
        self.assertEqual(q.outcome("Иван", "Иван", wrong_role=True)["wrong"], 1)

    def test_endings_require_review(self):
        self.assertEqual(q.compare("Бѣлаго", "Белого"), "unchecked_ending")
        self.assertEqual(q.compare("Бѣлаго", "Белого", True), "ending")
        self.assertEqual(q.compare("Іоаннъ", "Иван"), "variant")
        self.assertEqual(q.compare("Пётр", "Петр"), "yo")

    def test_weighted_counts(self):
        first = q.Unit("a", "B", 10, Counter(correct=2, asserted=2, expected=3))
        second = q.Unit("b", "M", 2, Counter(correct=0, asserted=2, expected=5))
        self.assertAlmostEqual(q.estimate([first, second], "asserted").fraction, 20 / 24)
        self.assertAlmostEqual(q.estimate([first, second], "expected").fraction, 20 / 40)

    def test_sampling_groups_copies_and_crossings(self):
        b = example_book()
        b.frames["2"] = deepcopy(b.frames["1"])
        b.rows[1].sources["3"] = None
        self.assertIn("1+2+3", sampling.groups(b))
        self.assertEqual(sampling.draw(b), sampling.draw(b))
        self.assertLess(len(sampling.draw(b)["groups"]), len(sampling.groups(b)))

    def test_new_source_invalidates_old_scores(self):
        b = example_book()
        revision = sampling.revision(b)
        b.rows[0].cells[3] += "?"
        stored = dict(
            rules=q.RULES,
            revision=revision,
            forum={"compared": 1},
            review=None,
            base=audit.serialize(q.Result(b.slug, "pending"), {}),
        )
        with (
            patch.object(evidence, "load_json", return_value=stored),
            patch.object(Path, "exists", return_value=True),
        ):
            base, review, forum = evidence.snapshot(b)
        self.assertEqual((base.status, review, bool(forum)), ("stale", None, False))

    def test_external_answers_are_aggregated(self):
        b = example_book()
        with TemporaryDirectory() as folder:
            tsv = Path(folder) / "input.tsv"
            entries = [f"@{key}\nИванъ *Петровъ" for key in audit.plan(b)]
            tsv.write_text("\n".join(entries) + "\n", encoding="utf-8")
            output = audit.score(b, tsv, "2020-01-01")
            self.assertIn("совпало 6", output)
            self.assertNotIn("Петровъ", output)
            tsv.write_text(entries[0], encoding="utf-8")
            with self.assertRaises(ValueError):
                audit.score(b, tsv, "2020-01-01")

    def test_aggregates_are_numeric(self):
        with self.assertRaises(ValueError):
            evidence.validate_counts(Counter(correct=5, asserted=1))
        with self.assertRaises(ValueError):
            evidence.restore("example", {"private": 1}, "")

    def test_incomplete_human_sample_keeps_base(self):
        a, b = [q.Result(k, "ready", evidence="repeat") for k in ("a", "b")]
        x, y = [q.Result(k, "ready", evidence="independent") for k in ("a", "b")]
        self.assertEqual(human.primary([a, b], [x, None]), [a, b])
        self.assertEqual(human.primary([a, b], [x, y]), [x, y])

    def test_no_optimization_by_dropping_answers(self):
        self.assertIn("Есть ухудшение", compare.run(compare.EXAMPLE))
        trial = {
            "reference": "independent",
            "groups": [dict(id=1, set="pilot", fields={"given": [8, 6, 7, 7, 7]})],
        }
        self.assertIn("Недостаточно", compare.compare(trial))
        trial["groups"].append(dict(id=2, set="holdout", fields={"given": [8, 6, 7, 7, 7]}))
        self.assertIn("прошли", compare.compare(trial))
        trial["groups"][1]["id"] = 1
        with self.assertRaises(ValueError):
            compare.compare(trial)
