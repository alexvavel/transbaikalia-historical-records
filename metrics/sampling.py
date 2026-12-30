"""Reproducible, local sampling of historical register entries. No image access."""

import json
from collections import defaultdict
from hashlib import sha256

from validation.book import require

SEED = 20261230
DESIGN = 1
PER_SECTION = 3


def digest(obj):
    return sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def revision(book):
    # Include source order and identity but never store archive paths in a sample.
    return digest(
        [
            book.slug,
            book.data["year"],
            book.data["church"],
            book.data["ref"],
            [(k, [s["sha256"] for s in v["files"]]) for k, v in book.frames.items()],
            [(r.kind, r.key, list(r.sources.items()), r.month, r.cells, r.heading) for r in book.rows],
        ]
    )


def groups(book):
    """Join all sides of one row and byte-identical copies before sampling."""
    parent = {f: f for f in book.frames}

    def root(x):
        while parent[x] != x:
            x = parent[x]
        return x

    seen = {}
    for f, frame in book.frames.items():
        for src in frame["files"]:
            other = seen.setdefault(src["sha256"], f)
            parent[root(f)] = root(other)
    for row in book.rows:
        for f in row.sources:
            parent[root(f)] = root(next(iter(row.sources)))
    frames = defaultdict(list)
    rows = defaultdict(list)
    for f in book.frames:
        frames[root(f)].append(f)
    for row in book.rows:
        rows[root(next(iter(row.sources)))].append(row)
    return {"+".join(frames[f]): rows[f] for f in frames if rows[f]}


def section(rows):
    return "".join(sorted({r.kind for r in rows}))


def draw(book, excluded=()):
    require(not book.pending, "Сначала завершите проверку книги")
    units = groups(book)
    buckets = defaultdict(list)
    for key, rows in units.items():
        if set(key.split("+")).isdisjoint(excluded):
            buckets[section(rows)].append(key)
    selected = {}
    available = sum(map(len, buckets.values()))
    for kind, keys in buckets.items():
        order = sorted(keys, key=lambda k: digest([SEED, book.slug, kind, k]))
        # Keep a holdout even for a short run of entries.
        n = min(PER_SECTION, max(1, len(keys) - 1))
        for key in order[:n]:
            selected[key] = dict(section=kind, population=len(keys), rows=len(units[key]))
    if len(selected) == available:
        selected.clear()
    return dict(
        design=DESIGN,
        seed=SEED,
        revision=revision(book),
        groups={k: selected[k] for k in units if k in selected},
    )
