"""Local checks for public inputs and outputs. Never echo flagged text."""

import json
import re
import unicodedata
from hashlib import sha256
from html import unescape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_checked = set()
CONTACT = re.compile(
    r"(?<![\w.+%-])[\w.+%-]+@[\w.-]+\.[a-zа-я]{2,}\b"
    r"|(?<!\d)\+7(?:[ ().-]*\d){10}(?!\d)"
    r"|(?<!\d)8[ (.-]*\d{3,5}[ )-]+(?:\d[ .-]*){5,7}(?!\d)"
    r"|(?:телефон|тел\.|факс|e-?mail)\s*[:.]\s*[+\d(]",
    re.I,
)
LETTER = re.compile(
    r"сопроводительн\w*[\s._-]+письм\w*"
    r"|(?:ответ|письмо)[\s._(-]+(?:из[\s._-]+|от[\s._-]+)?(?:гку[\s._-]+)?газк"
    r"|газк[\s._-]+(?:сопроводительн\w*[\s._-]+)?(?:ответ|письмо)"
    r"|(?:на|в ответ на)\s+ваш(?:е|у)?\s+(?:обращение|заявление|запрос)"
    r"|(?:^|[^\w])!?info(?:[\s._()-]*\d+)?\.(?:jxl|jpe?g|png|tiff?|pdf|webp)\b",
    re.I,
)
LOCAL = re.compile(
    r"file:/{2}|/(?:home|Users|mnt|Volumes|private/var|tmp)/[^/\s]+/|[a-z]:[\\/]Users[\\/]"
    r"|data:(?:image|application)/|-----BEGIN [\w ]*PRIVATE KEY-----"
    r"|\b(?:gh[pousr]_|github_pat_|sk-proj-)[A-Za-z0-9_-]{20,}",
    re.I,
)


def check_text(text):
    # A check rebuilds the pages, then reads them back. Avoid rescanning identical bytes.
    digest = sha256(text.encode("utf-8")).digest()
    if digest in _checked:
        return
    s = unicodedata.normalize("NFKC", unescape(text))
    if "\x00" in s or LOCAL.search(s) or LETTER.search(s) or CONTACT.search(s):
        raise ValueError("Potential private content. Inspect the input locally.")
    _checked.add(digest)


def safe_path(path):
    """Reject directory links too. Output paths may not yet exist."""
    path = Path(path)
    relative = path.relative_to(ROOT)
    if ".." in relative.parts:
        raise ValueError("Unexpected path")
    p = ROOT
    for part in relative.parts:
        p = p / part
        if p.is_symlink():
            raise ValueError("Unexpected symbolic link")
    return p


def public_file(path):
    p = safe_path(path)
    if not p.is_file():
        raise ValueError("Missing public input")
    return p


def read_text(path):
    text = public_file(path).read_text(encoding="utf-8")
    check_text(text)
    return text


def unique_fields(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("Duplicate JSON key")
    return dict(pairs)


def load_json(path):
    obj = json.loads(read_text(path), object_pairs_hook=unique_fields)
    check_text(json.dumps(obj, ensure_ascii=False))
    return obj
