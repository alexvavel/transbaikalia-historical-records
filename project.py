"""Build, validate and measure the offline edition. Python 3.10+, standard library only."""

import argparse
import sys
import unittest
from datetime import date
from pathlib import Path

from ai.review import prompts
from metrics import audit, compare, evidence
from validation import checks, manifest
from validation.book import ROOT, Book, require
from website import publish
from website.templates import EDITION


def parser():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    commands.add_parser("build", help="Rebuild the website, README, licence and stable routes")
    check = commands.add_parser(
        "check", help="Validate files, links and generated content without editing them"
    )
    check.add_argument("--published", type=Path, help="Also compare a local GitHub Pages build")
    check.add_argument("--staged", action="store_true", help="Also verify the exact files staged in Git")
    export = commands.add_parser("export", help="Write a website-only copy to a new directory")
    export.add_argument("directory", type=Path)
    metrics = commands.add_parser("metrics", help="Recompute the two measures for all books or just one")
    metrics.add_argument("book", choices=EDITION["books"], nargs="?")
    trial = commands.add_parser("compare", help="Compare two methods on matched positions")
    trial.add_argument("file", type=Path, nargs="?", default=compare.EXAMPLE)
    review = commands.add_parser("review", help="Show location prompts without expected answers")
    review.add_argument("book", choices=EDITION["books"])
    review.add_argument("frame")
    for name, help in [
        ("sample", "Select a small set of page groups"),
        ("score", "Score an external reading locally"),
    ]:
        command = commands.add_parser(name, help=help)
        command.add_argument("book", choices=EDITION["books"])
        command.add_argument(
            "--human", action="store_true", help="Use the independent second-phase sample"
        )
        if name == "score":
            command.add_argument("file", type=Path, help="Aligned TSV outside this repository")
            command.add_argument(
                "--date", default=date.today().isoformat(), help="Check date YYYY-MM-DD"
            )
            command.add_argument(
                "--save", action="store_true", help="Replace only the numeric snapshot for this book"
            )
    return cli


def run(args):
    if args.command == "check":
        note = checks.check(args.published, args.staged)
        suite = unittest.defaultTestLoader.loadTestsFromName("validation.test_project")
        require(unittest.TextTestRunner().run(suite).wasSuccessful(), "Regression checks failed")
        return note
    if args.command == "build":
        out = checks.expected_outputs()
        pages, n = checks.verify(out)
        publish.write(out)
        return f"{len(pages)} pages · {n} search destinations · README.md"
    if args.command == "export":
        out = checks.expected_outputs()
        checks.synchronized(out)
        manifest.checks()
        pages, _ = checks.verify(out)
        target = args.directory.resolve()
        require(
            not target.exists() and not target.is_relative_to(ROOT),
            "Choose a new folder outside this project",
        )
        target.mkdir(parents=True)
        for name, html in pages.items():
            (target / name).write_bytes(html.encode("utf-8"))
        for name in publish.LICENCES:
            (target / name).write_bytes((ROOT / name).read_bytes())
        checks.published(target, pages)
        return "Open index.html in the exported directory"
    if args.command == "compare":
        return compare.run(args.file)
    if args.command == "metrics":
        slugs = [args.book] if args.book else EDITION["books"]
        return evidence.summary([evidence.snapshot(Book(slug)) for slug in slugs])
    book = Book(args.book)
    if args.command == "review":
        return prompts(book, args.frame)
    if args.command == "sample":
        return audit.locations(book, args.human)
    if args.command == "score":
        return audit.score(book, args.file, args.date, args.human, args.save)


if __name__ == "__main__":
    try:
        print(run(parser().parse_args()))
    except ValueError as err:
        sys.exit(str(err))
    except (OSError, KeyError, TypeError, IndexError):
        sys.exit("Check the format and location of the public inputs.")
