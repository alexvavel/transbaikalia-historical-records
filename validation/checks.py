"""Validate both layouts, including links inserted by the search script."""

import json
import posixpath
import re
from html import unescape
from pathlib import Path
from urllib.parse import unquote, urlsplit

from validation import manifest
from validation.book import ROOT, require
from validation.privacy import safe_path
from website.publish import LICENCES, render
from website.templates import EDITION, SECTIONS, TITLE


def expected_outputs():
    out = render()
    out[".gitignore"] = manifest.ignore()
    return out


def synchronized(expected, root=ROOT):
    for name, text in expected.items():
        p = root / name
        if root == ROOT:
            safe_path(p)
        require(
            p.is_file() and not p.is_symlink() and p.read_bytes() == text.encode("utf-8"),
            f"Out of date: {name}. Run python3 -B project.py build.",
        )


def flat(site):
    """Mirror the three prefix changes in the generated Pages routes."""
    pages = {
        Path(path).name: body.replace("../pages/", "")
        .replace("../sources/", "")
        .replace("../../LICENSE-", "LICENSE-")
        for path, body in site.items()
    }
    require(len(site) == len(pages), "Ambiguous page filename")
    return pages


def check_links(site, licence_prefix):
    anchors = {}
    for path, body in site.items():
        ids = re.findall(r'\bid="([^"]+)"', body)
        require(len(ids) == len(set(ids)), f"Duplicate anchor in {path}")
        anchors[path] = set(ids)
        docs = re.findall(r'<details data-group="([^"]+)"', body)
        if docs:
            require("copy.id='text-'+key" in body, "Missing document resolver")
            anchors[path].update("text-" + key for key in docs)
        if Path(path).name == "sources.html":
            continue
        header = body.partition('<header class="site-header">')[2].partition("</header>")[0]
        require(
            TITLE in header and all(label in header for _, label in SECTIONS),
            f"Header mismatch in {path}",
        )
        require("<svg" not in header and 'class="edition"' not in body, "Old navigation")
        require(body.count("<h1>") == 1 and body.count("<main") == 1, "Missing page heading or content")
    licences = {licence_prefix + name for name in LICENCES}

    def target(path, href):
        url = urlsplit(unescape(href))
        if url.scheme or url.netloc:
            require(url.scheme == "https" and url.hostname, "Unsafe or malformed external link")
            return None
        name = (
            posixpath.normpath(posixpath.join(posixpath.dirname(path), url.path)) if url.path else path
        )
        require(name in site or name in licences, f"Missing destination in {path}")
        if url.fragment:
            require(unquote(url.fragment) in anchors[name], f"Missing fragment in {path}")
        return name

    for path, body in site.items():
        for link in re.findall(r'<a\b[^>]*?\bhref="([^"]+)"', body):
            target(path, link)
    path = next(p for p in site if Path(p).name == "books.html")
    books = site[path]
    require(
        "<h1>Церковные записи</h1>" in books
        and "<title>Церковные записи · Горбица и Куларки</title>" in books,
        "Unexpected catalogue title",
    )
    require(
        books.index('href="quality.html"') < books.index('id="search"') < books.index('id="catalogue"'),
        "Missing report or catalogue link",
    )
    raw = books.partition('id="index">')[2].partition("</script>")[0]
    groups = json.loads(raw)
    require(len(groups) == len(EDITION["books"]), "Missing search group")
    keys = set()
    for slug, group in zip(EDITION["books"], groups, strict=True):
        file = slug + ".html"
        for link, *_ in group["items"]:
            dest = target(path, link)
            require(dest and Path(dest).name == file and "#" in link, "Wrong search destination")
            require(link not in keys, "Duplicate search destination")
            keys.add(link)
        reader = next(p for p in site if Path(p).name == file)
        expected = {i for i in anchors[reader] if i.startswith("rec-")}
        actual = {i[0].split("#")[-1] for i in group["items"] if "#rec-" in i[0]}
        require(actual == expected, f"Missing or extra records in {file}")
    return len(keys)


def readme_links(text, files, pages):
    require(text.startswith("# " + EDITION["title"] + "\n"), "Wrong README title")
    for href in re.findall(r"\]\(([^)]+)\)", text):
        url = urlsplit(href)
        if href.startswith(EDITION["url"]):
            name = href[len(EDITION["url"]) :].split("#", 1)[0] or "index.html"
            require(
                name in pages and (not url.fragment or f'id="{url.fragment}"' in pages[name]),
                "Missing published destination in README",
            )
        elif url.scheme:
            require(url.scheme == "https", "Unexpected README link")
        else:
            require(
                url.path in files
                or (url.path.endswith("/") and any(n.startswith(url.path) for n in files)),
                "Missing repository link in README",
            )
    for slug in EDITION["books"]:
        require(
            text.count(EDITION["url"] + slug + ".html)") == 1, "Missing or duplicated book in README"
        )


def verify(out):
    site = {p: s for p, s in out.items() if p.startswith("website/")}
    pages = flat(site)
    n = check_links(site, "")
    require(n == check_links(pages, ""), "Different search counts")
    readme_links(out["README.md"], manifest.paths(), pages)
    return pages, n


def published(directory, pages):
    """Compare the actual Jekyll result with what was tested locally."""
    names = set(pages) | set(LICENCES)
    actual = {p.relative_to(directory).as_posix() for p in directory.rglob("*") if p.is_file()}
    manifest.compare_files(names, actual)
    for name in names:
        body = pages[name].encode() if name in pages else (ROOT / name).read_bytes()
        require((directory / name).read_bytes() == body, f"Unexpected Pages output: {name}")


def check(published_dir=None, staged=False):
    out = expected_outputs()
    synchronized(out)
    files = manifest.checks(staged=staged)
    pages, n = verify(out)
    if published_dir:
        published(published_dir, pages)
    suffix = " · Git index verified" if staged else ""
    return f"{len(files)} files · {len(pages)} pages · {n} search destinations{suffix}"
