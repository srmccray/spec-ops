"""Automated conventional commit type derivation and RFC-822 git trailer formatting."""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

VALID_CONVENTIONAL_TYPES = {
    "feat",
    "refactor",
    "spike",
    "fix",
    "chore",
    "docs",
    "test",
    "perf",
    "style",
    "ci",
}

SLICE_TYPE_SYNONYMS = {
    "feature": "feat",
    "refactoring": "refactor",
    "bug": "fix",
    "bugfix": "fix",
    "spike_task": "spike",
}


def derive_conventional_type(task_or_meta: Any) -> str:
    """Derives conventional commit type from task vertical slice metadata or title/id."""
    raw_slice: Any = getattr(task_or_meta, "slice_type", None)
    if not raw_slice and isinstance(task_or_meta, dict):
        raw_slice = (
            task_or_meta.get("slice_type")
            or task_or_meta.get("slice")
            or task_or_meta.get("type")
        )
    elif not raw_slice:
        raw_slice = getattr(task_or_meta, "slice", None) or getattr(task_or_meta, "type", None)

    if raw_slice and isinstance(raw_slice, str):
        normalized = raw_slice.strip().lower()
        if normalized in VALID_CONVENTIONAL_TYPES:
            return normalized
        if normalized in SLICE_TYPE_SYNONYMS:
            return SLICE_TYPE_SYNONYMS[normalized]

    raw_id = str(
        getattr(task_or_meta, "canonical_id", "")
        or (task_or_meta.get("canonical_id") if isinstance(task_or_meta, dict) else "")
        or getattr(task_or_meta, "id", "")
        or (task_or_meta.get("id") if isinstance(task_or_meta, dict) else "")
    ).upper()

    if "SPIKE" in raw_id:
        return "spike"

    title = str(
        getattr(task_or_meta, "title", "")
        or (task_or_meta.get("title") if isinstance(task_or_meta, dict) else "")
    ).strip().lower()

    if title.startswith("spike:") or title.startswith("[spike]"):
        return "spike"
    if title.startswith("refactor:") or title.startswith("[refactor]"):
        return "refactor"
    if title.startswith("fix:") or title.startswith("[fix]") or title.startswith("bug:"):
        return "fix"

    return "feat"


def _normalize_task_id(task_or_meta: Any, upper: bool = False) -> str:
    """Normalizes task ID to canonical form (e.g. TASK-0018 or task-0018)."""
    raw_id = str(
        getattr(task_or_meta, "canonical_id", "")
        or (task_or_meta.get("canonical_id") if isinstance(task_or_meta, dict) else "")
        or getattr(task_or_meta, "id", "")
        or (task_or_meta.get("id") if isinstance(task_or_meta, dict) else "")
        or "TASK-0000"
    ).strip()

    is_spike = "SPIKE" in raw_id.upper()
    prefix = ("SPIKE-" if is_spike else "TASK-") if upper else ("spike-" if is_spike else "task-")
    digits = re.sub(r"[^\d]", "", raw_id)
    if digits:
        clean_num = digits.lstrip("0")
        num_str = clean_num.zfill(4) if clean_num else "0000"
        return f"{prefix}{num_str}"
    return raw_id.upper() if upper else raw_id.lower()


def build_commit_subject(task_or_meta: Any, slice_type: str | None = None) -> str:
    """Formats conventional commit subject as <type>(<task-id>): <title>."""
    c_type = slice_type.strip().lower() if slice_type else derive_conventional_type(task_or_meta)
    task_id = _normalize_task_id(task_or_meta, upper=False)

    title = str(
        getattr(task_or_meta, "title", "")
        or (task_or_meta.get("title") if isinstance(task_or_meta, dict) else "")
    ).strip()
    title = re.sub(r"^(?:feat|refactor|spike|fix)\s*:\s*", "", title, flags=re.IGNORECASE).strip()
    if not title:
        title = "update"

    return f"{c_type}({task_id}): {title}"


def build_commit_trailers(
    task_or_meta: Any,
    slice_type: str | None = None,
    provenance: str = "spec-ops-worker (autonomous)",
) -> dict[str, str]:
    """Generates standardized RFC-822 git trailers dict for task commit."""
    c_type = slice_type.strip().lower() if slice_type else derive_conventional_type(task_or_meta)
    task_id = _normalize_task_id(task_or_meta, upper=True)

    trailers: dict[str, str] = {
        "SpecOps-Task": task_id,
        "SpecOps-Slice": c_type,
    }

    # Governing Stories
    stories = (
        getattr(task_or_meta, "governing_stories", None)
        or getattr(task_or_meta, "governing_story", None)
        or (task_or_meta.get("governing_stories") if isinstance(task_or_meta, dict) else None)
        or (task_or_meta.get("governing_story") if isinstance(task_or_meta, dict) else None)
    )
    if stories:
        if isinstance(stories, str):
            val = stories.strip()
        else:
            val = ", ".join(str(s).strip() for s in stories if str(s).strip())
        if val:
            trailers["SpecOps-Story"] = val

    # Governing PRDs
    prds = (
        getattr(task_or_meta, "governing_prds", None)
        or getattr(task_or_meta, "governing_prd", None)
        or (task_or_meta.get("governing_prds") if isinstance(task_or_meta, dict) else None)
        or (task_or_meta.get("governing_prd") if isinstance(task_or_meta, dict) else None)
    )
    if prds:
        if isinstance(prds, str):
            val = prds.strip()
        else:
            val = ", ".join(str(p).strip() for p in prds if str(p).strip())
        if val:
            trailers["SpecOps-PRD"] = val

    # Governing ADRs
    adrs = (
        getattr(task_or_meta, "governing_adrs", None)
        or getattr(task_or_meta, "governing_adr", None)
        or (task_or_meta.get("governing_adrs") if isinstance(task_or_meta, dict) else None)
        or (task_or_meta.get("governing_adr") if isinstance(task_or_meta, dict) else None)
    )
    if adrs:
        if isinstance(adrs, str):
            val = adrs.strip()
        else:
            val = ", ".join(str(a).strip() for a in adrs if str(a).strip())
        if val:
            trailers["SpecOps-ADR"] = val

    # Provenance
    prov_val = str(provenance).strip() if provenance else "spec-ops-worker (autonomous)"
    trailers["Provenance"] = prov_val

    # Optional signed off by
    signer = (
        getattr(task_or_meta, "signed_off_by", None)
        or (task_or_meta.get("signed_off_by") if isinstance(task_or_meta, dict) else None)
    )
    if signer and str(signer).strip():
        trailers["SpecOps-Signed-By"] = str(signer).strip()

    return trailers


def format_task_commit_message(
    task_or_meta: Any,
    body: str = "",
    provenance: str = "spec-ops-worker (autonomous)",
) -> str:
    """Formats full squash commit message with Conventional Commit subject and RFC-822 trailers."""
    subject = build_commit_subject(task_or_meta)
    trailers = build_commit_trailers(task_or_meta, provenance=provenance)
    trailer_block = "\n".join(f"{k}: {v}" for k, v in trailers.items())

    clean_body = body.strip()
    if clean_body:
        return f"{subject}\n\n{clean_body}\n\n{trailer_block}\n"
    return f"{subject}\n\n{trailer_block}\n"


def parse_commit_trailers(commit_text: str) -> dict[str, str]:
    """Parses RFC-822 trailers from commit message or git log output."""
    trailers: dict[str, str] = {}
    for line in commit_text.strip().splitlines():
        line_clean = line.strip()
        m = re.match(r"^([A-Za-z0-9][A-Za-z0-9_-]*)\s*:\s*(.+)$", line_clean)
        if m:
            key, val = m.group(1), m.group(2).strip()
            trailers[key] = val
    return trailers


_TRAILER_LINE = re.compile(r"^([A-Za-z0-9][A-Za-z0-9-]*):\s+(\S.*)$")
_CONVENTIONAL_SUBJECT = re.compile(r"^[a-z]+(?:\([^)]+\))?!?:\s+\S")


def split_commit_message(message: str) -> tuple[str, str, list[tuple[str, str]]]:
    """Split a commit message into (subject, body, trailers).

    Trailers are the final paragraph when every line in it is ``Key: value``
    (git's trailer convention); otherwise the message has no trailers.
    """
    lines = message.strip("\n").splitlines()
    if not lines:
        return "", "", []
    subject = lines[0].strip()
    paragraphs = "\n".join(lines[1:]).strip("\n").split("\n\n")
    trailers: list[tuple[str, str]] = []
    last = [ln for ln in paragraphs[-1].splitlines() if ln.strip()] if paragraphs else []
    if last and all(_TRAILER_LINE.match(ln.strip()) for ln in last):
        for ln in last:
            m = _TRAILER_LINE.match(ln.strip())
            assert m is not None
            trailers.append((m.group(1), m.group(2).strip()))
        paragraphs = paragraphs[:-1]
    body = "\n\n".join(p.strip("\n") for p in paragraphs if p.strip())
    return subject, body, trailers


def compose_squash_commit_message(task_or_meta: Any, branch_messages: Sequence[str]) -> str:
    """Compose the squash-merge message for a task branch from its own commits.

    - Subject: the first branch commit with a Conventional subject naming the
      task (keeps ``ci(...)``/``docs(...)`` types); otherwise the generated subject.
    - Body: that commit's body; other commits contribute ``* <subject>`` plus body.
    - Trailers: ordered union of every branch trailer, with exactly one
      ``SpecOps-Task`` naming the integrated task, placed first.
    """
    task_id = _normalize_task_id(task_or_meta, upper=True)
    parsed = [split_commit_message(m) for m in branch_messages if m and m.strip()]

    lead_idx = next(
        (
            i
            for i, (subj, _, _) in enumerate(parsed)
            if _CONVENTIONAL_SUBJECT.match(subj) and task_id.lower() in subj.lower()
        ),
        None,
    )
    subject = parsed[lead_idx][0] if lead_idx is not None else build_commit_subject(task_or_meta)

    sections: list[str] = []
    if lead_idx is not None and parsed[lead_idx][1]:
        sections.append(parsed[lead_idx][1])
    for i, (subj, body, _) in enumerate(parsed):
        if i == lead_idx:
            continue
        sections.append(f"* {subj}" + (f"\n\n{body}" if body else ""))

    trailers: list[tuple[str, str]] = [("SpecOps-Task", task_id)]
    for _, _, items in parsed:
        for key, value in items:
            if key.lower() == "specops-task":
                continue
            if (key, value) not in trailers:
                trailers.append((key, value))
    trailer_block = "\n".join(f"{k}: {v}" for k, v in trailers)

    body_text = "\n\n".join(sections)
    return f"{subject}\n\n{body_text}\n\n{trailer_block}\n" if body_text else f"{subject}\n\n{trailer_block}\n"


def branch_commit_messages(repo_root: Any, branch: str, base: str = "main") -> list[str]:
    """Full messages of ``base..branch`` commits, oldest first (empty on error)."""
    import subprocess

    res = subprocess.run(
        ["git", "log", "--reverse", "--format=%B%x00", f"{base}..{branch}"],
        cwd=repo_root,
        capture_output=True,
        text=True,
    )
    if res.returncode != 0:
        return []
    return [m.strip() for m in res.stdout.split("\x00") if m.strip()]
