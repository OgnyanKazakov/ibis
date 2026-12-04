"""Line diffs between two versions of a settings document."""

from __future__ import annotations

import difflib
import json
from typing import Any, Literal, TypedDict


class DiffLine(TypedDict):
    op: Literal["equal", "add", "remove"]
    text: str


def as_text(content: Any) -> str:
    """Text documents as-is; the mapping as formatted JSON, one field per line."""
    return content if isinstance(content, str) else json.dumps(content, indent=2, ensure_ascii=False)


def line_diff(before: str, after: str) -> list[DiffLine]:
    a, b = before.splitlines(), after.splitlines()
    out: list[DiffLine] = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes():
        if tag == "equal":
            out.extend({"op": "equal", "text": line} for line in a[i1:i2])
            continue
        out.extend({"op": "remove", "text": line} for line in a[i1:i2])  # replace = removes then adds
        out.extend({"op": "add", "text": line} for line in b[j1:j2])
    return out
