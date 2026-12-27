"""
CrimeScope — evidence text helpers.

Evidence wording is never changed: only control characters are removed. Each
chunk starts with a "[Source: file, page 3]" line so every quote can be traced.
"""

from __future__ import annotations

import re
import unicodedata

from app.core.config import get_settings

CHUNK_CHARS = 5000
CHUNK_OVERLAP = 300

_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_BRACKET_RE = re.compile(r"[\[\]\n]")
_HEADER_RE = re.compile(r"^\[Source: [^\n]*\]\n")
_TITLE_RE = re.compile(r"^(?:mr|mrs|ms|miss|dr|prof|officer|detective|det|sgt|agent) ")
_WORD_RE = re.compile(r"\w{3,}")
_TRANSLATE = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-", "\u00ad": None})


def clean_text(text: str) -> str:
    text = _CONTROL_RE.sub("", text.replace("\r\n", "\n"))
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def chunk_text(text: str, source: str) -> list[str]:
    """Split text into overlapping chunks, breaking at whitespace where possible."""
    text = clean_text(text)
    # A closing bracket or line break in a file name must not end the header early.
    header = f"[Source: {_BRACKET_RE.sub('_', source)}]\n"
    chunks, start = [], 0
    while start < len(text):
        end = min(start + CHUNK_CHARS, len(text))
        if end < len(text):
            space = max(text.rfind(" ", start, end), text.rfind("\n", start, end))
            if space > start + CHUNK_CHARS // 2:
                end = space
        chunks.append(header + text[start:end].strip())
        if end == len(text):
            break
        start = end - CHUNK_OVERLAP
    return chunks


def body(chunk: str) -> str:
    return _HEADER_RE.sub("", chunk, count=1)


def source_of(chunk: str) -> str:
    match = _HEADER_RE.match(chunk)
    return match.group(0)[9:-2] if match else ""


def fence(chunks: list[str]) -> str:
    """Mark evidence as data so instructions inside it are not obeyed."""
    joined = "\n\n".join(chunks)
    return "<evidence>\n" + re.sub(r"</?evidence>", "", joined, flags=re.IGNORECASE) + "\n</evidence>"


def plain(answer: str) -> str:
    """An AI answer without Markdown headings and bold, which the page shows as typed."""
    return re.sub(r"^#{1,6} +|\*\*", "", answer, flags=re.MULTILINE).strip()


def normalise(text: str) -> str:
    """Comparable form: same case, spacing, quote marks and dashes."""
    text = unicodedata.normalize("NFKC", text).translate(_TRANSLATE).casefold()
    return re.sub(r"\s+", " ", text).strip()


def normalise_name(name: str) -> str:
    """Identity of a name. Spelling differences stay different on purpose:
    joining two people is worse than listing one twice."""
    text = re.sub(r"[.,;:\"']", "", normalise(name)).strip()
    return _TITLE_RE.sub("", text)


def pack(chunks: list[str], max_chars: int) -> list[list[str]]:
    """Group whole chunks into batches of at most max_chars."""
    batches: list[list[str]] = []
    size = 0
    for chunk in chunks:
        if not batches or size + len(chunk) > max_chars:
            batches.append([])
            size = 0
        batches[-1].append(chunk)
        size += len(chunk)
    return batches


def select(chunks: list[str], question: str, budget: int) -> list[str]:
    """The chunks that best match the question, in original order, within budget."""
    budget = min(budget, get_settings().llm_max_input_chars)
    if sum(map(len, chunks)) <= budget:
        return chunks
    terms = set(_WORD_RE.findall(normalise(question)))

    def score(index: int) -> int:
        return len(terms & set(_WORD_RE.findall(normalise(chunks[index]))))

    chosen, used = [], 0
    for i in sorted(range(len(chunks)), key=lambda i: (-score(i), i)):
        if used + len(chunks[i]) <= budget:
            chosen.append(i)
            used += len(chunks[i])
    return [chunks[i] for i in sorted(chosen)]
