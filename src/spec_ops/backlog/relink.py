"""Keep relative Markdown links valid when a backlog file moves between buckets.

Task files move between ``proposed/``, ``refined/`` and ``complete/``; PRDs and
stories link to them by relative path. Without relinking, every transition
leaves broken links behind. Callers pass the backlog's parent (``docs/project``)
as the scan root, so a move never scans beyond the PMaC tree.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

__all__ = ["MARKDOWN_LINK", "relink_moved_file", "rewrite_links"]

# [text](target) or [text](target#anchor); target has no spaces or parentheses.
MARKDOWN_LINK = re.compile(r"(\]\()([^)\s#]+)(#[^)\s]*)?(\))")
_SKIP_DIRS = frozenset({".git", ".venv", "node_modules", ".worktrees", "dist", "site", "cdk.out", "__pycache__"})
_EXTERNAL = re.compile(r"^(?:[a-z][a-z0-9+.-]*:|/|#)", re.IGNORECASE)


def _rel(target: Path, from_dir: Path) -> str:
    return Path(os.path.relpath(target, from_dir)).as_posix()


def rewrite_links(text: str, doc_dir: Path, old: Path, new: Path, *, moved_from_dir: Path | None = None) -> str:
    """Rewrite relative links in ``text`` (a file in ``doc_dir``).

    Links resolving to ``old`` are pointed at ``new``. When ``moved_from_dir`` is
    given, the text is the moved file itself: its other relative links are
    re-based from ``moved_from_dir`` to ``doc_dir``.
    """
    old_r, new_r = old.resolve(), new.resolve()

    def sub(m: re.Match[str]) -> str:
        target = m.group(2)
        if _EXTERNAL.match(target):
            return m.group(0)
        base = moved_from_dir if moved_from_dir is not None else doc_dir
        resolved = (base / target).resolve()
        if resolved == old_r:
            replacement = _rel(new_r, doc_dir)
        elif moved_from_dir is not None and resolved.exists():
            replacement = _rel(resolved, doc_dir)
        else:
            return m.group(0)
        return f"{m.group(1)}{replacement}{m.group(3) or ''}{m.group(4)}"

    return MARKDOWN_LINK.sub(sub, text)


def relink_moved_file(docs_root: Path, old: Path, new: Path) -> list[Path]:
    """After moving ``old`` → ``new``, fix links to it under ``docs_root`` (and in it). Returns changed files."""
    changed: list[Path] = []
    if not docs_root.is_dir() or old.resolve() == new.resolve():
        return changed
    for md in sorted(docs_root.rglob("*.md")):
        if _SKIP_DIRS.intersection(md.relative_to(docs_root).parts):
            continue
        try:
            text = md.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue  # relinking is best-effort and must never abort a backlog transition
        is_moved = md.resolve() == new.resolve()
        updated = rewrite_links(text, md.parent, old, new, moved_from_dir=old.parent if is_moved else None)
        if updated != text:
            try:
                md.write_text(updated, encoding="utf-8")
            except OSError:
                continue
            changed.append(md)
    return changed
