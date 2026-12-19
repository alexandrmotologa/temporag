"""Deterministic line-by-line and token-level clause differ for version transitions."""

from __future__ import annotations

import difflib
import re
from typing import Any

_TOKEN_SPLIT_RE = re.compile(r"(\s+|[.,;:!?()[\]{}\"'/])")


def _inline_token_diff(old_line: str, new_line: str) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    old_tokens = [t for t in _TOKEN_SPLIT_RE.split(old_line) if t]
    new_tokens = [t for t in _TOKEN_SPLIT_RE.split(new_line) if t]
    matcher = difflib.SequenceMatcher(a=old_tokens, b=new_tokens, autojunk=False)

    left_parts: list[dict[str, str]] = []
    right_parts: list[dict[str, str]] = []

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            text = "".join(old_tokens[i1:i2])
            left_parts.append({"text": text, "kind": "equal"})
            right_parts.append({"text": text, "kind": "equal"})
        elif tag == "delete":
            left_parts.append({"text": "".join(old_tokens[i1:i2]), "kind": "removed"})
        elif tag == "insert":
            right_parts.append({"text": "".join(new_tokens[j1:j2]), "kind": "added"})
        elif tag == "replace":
            left_parts.append({"text": "".join(old_tokens[i1:i2]), "kind": "removed"})
            right_parts.append({"text": "".join(new_tokens[j1:j2]), "kind": "added"})

    return left_parts, right_parts


def compute_clause_diff(
    old_markdown: str,
    new_markdown: str,
    from_label: str = "v1",
    to_label: str = "v2",
) -> dict[str, Any]:
    """Return structured line and inline token diffs between two markdown policy versions."""
    old_lines = old_markdown.replace("\r\n", "\n").strip().split("\n")
    new_lines = new_markdown.replace("\r\n", "\n").strip().split("\n")

    matcher = difflib.SequenceMatcher(a=old_lines, b=new_lines, autojunk=False)
    rows: list[dict[str, Any]] = []
    added = 0
    removed = 0
    modified = 0
    unchanged = 0
    current_section = "Overview"

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for offset in range(i2 - i1):
                line = old_lines[i1 + offset]
                if line.lstrip().startswith("#"):
                    current_section = line.lstrip("#").strip() or current_section
                rows.append(
                    {
                        "op": "equal",
                        "section": current_section,
                        "old_line_no": i1 + offset + 1,
                        "new_line_no": j1 + offset + 1,
                        "old_text": line,
                        "new_text": line,
                        "old_tokens": [{"text": line, "kind": "equal"}],
                        "new_tokens": [{"text": line, "kind": "equal"}],
                    }
                )
                unchanged += 1
        elif tag == "delete":
            for offset in range(i2 - i1):
                line = old_lines[i1 + offset]
                if line.lstrip().startswith("#"):
                    current_section = line.lstrip("#").strip() or current_section
                rows.append(
                    {
                        "op": "delete",
                        "section": current_section,
                        "old_line_no": i1 + offset + 1,
                        "new_line_no": None,
                        "old_text": line,
                        "new_text": "",
                        "old_tokens": [{"text": line, "kind": "removed"}],
                        "new_tokens": [],
                    }
                )
                removed += 1
        elif tag == "insert":
            for offset in range(j2 - j1):
                line = new_lines[j1 + offset]
                if line.lstrip().startswith("#"):
                    current_section = line.lstrip("#").strip() or current_section
                rows.append(
                    {
                        "op": "insert",
                        "section": current_section,
                        "old_line_no": None,
                        "new_line_no": j1 + offset + 1,
                        "old_text": "",
                        "new_text": line,
                        "old_tokens": [],
                        "new_tokens": [{"text": line, "kind": "added"}],
                    }
                )
                added += 1
        elif tag == "replace":
            span = max(i2 - i1, j2 - j1)
            for offset in range(span):
                has_old = (i1 + offset) < i2
                has_new = (j1 + offset) < j2
                old_line = old_lines[i1 + offset] if has_old else ""
                new_line = new_lines[j1 + offset] if has_new else ""
                if new_line.lstrip().startswith("#"):
                    current_section = new_line.lstrip("#").strip() or current_section
                elif old_line.lstrip().startswith("#"):
                    current_section = old_line.lstrip("#").strip() or current_section

                if has_old and has_new:
                    left_t, right_t = _inline_token_diff(old_line, new_line)
                    rows.append(
                        {
                            "op": "replace",
                            "section": current_section,
                            "old_line_no": i1 + offset + 1,
                            "new_line_no": j1 + offset + 1,
                            "old_text": old_line,
                            "new_text": new_line,
                            "old_tokens": left_t,
                            "new_tokens": right_t,
                        }
                    )
                    modified += 1
                elif has_old:
                    rows.append(
                        {
                            "op": "delete",
                            "section": current_section,
                            "old_line_no": i1 + offset + 1,
                            "new_line_no": None,
                            "old_text": old_line,
                            "new_text": "",
                            "old_tokens": [{"text": old_line, "kind": "removed"}],
                            "new_tokens": [],
                        }
                    )
                    removed += 1
                else:
                    rows.append(
                        {
                            "op": "insert",
                            "section": current_section,
                            "old_line_no": None,
                            "new_line_no": j1 + offset + 1,
                            "old_text": "",
                            "new_text": new_line,
                            "old_tokens": [],
                            "new_tokens": [{"text": new_line, "kind": "added"}],
                        }
                    )
                    added += 1

    changed_sections = sorted(
        {
            r["section"]
            for r in rows
            if r["op"] != "equal" and r["section"]
        }
    )

    return {
        "from_label": from_label,
        "to_label": to_label,
        "stats": {
            "added": added,
            "removed": removed,
            "modified": modified,
            "unchanged": unchanged,
            "total_changes": added + removed + modified,
            "similarity_ratio": round(matcher.ratio(), 4),
        },
        "changed_sections": changed_sections,
        "rows": rows,
    }


def chunk_markdown_policy(markdown: str) -> list[dict[str, str]]:
    """Split markdown policy into heading-scoped chunks suitable for temporal vector retrieval."""
    lines = markdown.replace("\r\n", "\n").split("\n")
    chunks: list[dict[str, str]] = []
    heading = "Policy Overview"
    buffer: list[str] = []

    def _flush() -> None:
        text = "\n".join(buffer).strip()
        if len(text) >= 16:
            chunks.append({"section_heading": heading, "content": text})
        buffer.clear()

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("## ") or stripped.startswith("# "):
            _flush()
            heading = stripped.lstrip("#").strip() or heading
            continue
        if stripped == "":
            # Keep short sections together, flush when a paragraph exceeds 320 chars
            if sum(len(x) for x in buffer) >= 320:
                _flush()
            elif buffer:
                buffer.append("")
            continue
        buffer.append(stripped)

    _flush()

    if not chunks:
        clean = markdown.strip()
        if clean:
            chunks.append({"section_heading": "General", "content": clean[:1200]})
    return chunks
