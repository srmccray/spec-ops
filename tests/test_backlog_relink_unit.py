"""Relative links to backlog task files follow the file across bucket transitions."""

from __future__ import annotations

from pathlib import Path

from hypothesis import given
from hypothesis import strategies as st

from spec_ops.backlog.queue import BacklogQueue
from spec_ops.backlog.relink import relink_moved_file, rewrite_links

TASK_BODY = """---
id: '0007'
title: Widget
status: {status}
dependencies: []
governing_prds:
- PRD-0001
governing_stories:
- US-0001
target_bc: core
---

# TASK-0007: Widget

See [the PRD](../../product/accepted/prd-0001.md).
"""


def _project(tmp_path: Path, bucket: str = "refined") -> tuple[Path, Path, Path]:
    docs = tmp_path / "docs"
    backlog = docs / "project" / "backlog"
    for b in ("proposed", "refined", "complete"):
        (backlog / b).mkdir(parents=True)
    task = backlog / bucket / "0007-widget.md"
    task.write_text(TASK_BODY.format(status=bucket.capitalize()))
    prd = docs / "project" / "product" / "accepted" / "prd-0001.md"
    prd.parent.mkdir(parents=True)
    prd.write_text(
        "# PRD\n\n## Implementing Backlog Tasks\n\n"
        f"- [`TASK-0007`: Widget](../../backlog/{bucket}/0007-widget.md)\n"
        f"- [anchor](../../backlog/{bucket}/0007-widget.md#summary) and [web](https://example.com/x.md)\n"
        "- [other](../../backlog/refined/0008-other.md)\n"
    )
    (backlog / "PRIORITY.md").write_text("# Priority\n")
    return docs, backlog, prd


def test_complete_task_rewrites_prd_links_to_the_complete_bucket(tmp_path: Path) -> None:
    docs, backlog, prd = _project(tmp_path)
    queue = BacklogQueue(backlog)
    task = next(t for t in queue.list_all_tasks() if t.canonical_id == "TASK-0007")
    queue.complete_task(task, cascade=False, repo_root=tmp_path)
    text = prd.read_text()
    assert "(../../backlog/complete/0007-widget.md)" in text
    assert "(../../backlog/complete/0007-widget.md#summary)" in text
    assert "(https://example.com/x.md)" in text
    assert "(../../backlog/refined/0008-other.md)" in text, "links to other files are untouched"
    moved = (backlog / "complete" / "0007-widget.md").read_text()
    assert "(../../product/accepted/prd-0001.md)" in moved, "same-depth move keeps the task's own links valid"


def test_refine_task_rewrites_proposed_links(tmp_path: Path) -> None:
    _, backlog, prd = _project(tmp_path, bucket="proposed")
    queue = BacklogQueue(backlog)
    task = next(t for t in queue.list_all_tasks() if t.canonical_id == "TASK-0007")
    queue.refine_task(task)
    assert "(../../backlog/refined/0007-widget.md)" in prd.read_text()


def test_moved_file_rebases_its_own_links_when_depth_changes(tmp_path: Path) -> None:
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "b").mkdir()
    (tmp_path / "target.md").write_text("t")
    old, new = tmp_path / "a" / "doc.md", tmp_path / "a" / "b" / "doc.md"
    old.write_text("[t](../target.md)")
    old.rename(new)
    relink_moved_file(tmp_path, old, new)
    assert new.read_text() == "[t](../../target.md)"


def test_dependency_dirs_are_never_rewritten(tmp_path: Path) -> None:
    (tmp_path / "node_modules").mkdir()
    vendored = tmp_path / "node_modules" / "readme.md"
    vendored.write_text("[x](../old.md)")
    relink_moved_file(tmp_path, tmp_path / "old.md", tmp_path / "new.md")
    assert vendored.read_text() == "[x](../old.md)"


bucket = st.sampled_from(["proposed", "refined", "complete"])


@given(bucket, bucket)
def test_relinking_is_idempotent_and_only_touches_the_moved_target(src: str, dst: str) -> None:
    doc_dir = Path("/repo/docs/project/product/accepted")
    old = Path(f"/repo/docs/project/backlog/{src}/0007-widget.md")
    new = Path(f"/repo/docs/project/backlog/{dst}/0007-widget.md")
    text = f"[a](../../backlog/{src}/0007-widget.md) [b](../../backlog/{src}/0009-other.md) [c](http://x/y.md)"
    once = rewrite_links(text, doc_dir, old, new)
    assert rewrite_links(once, doc_dir, old, new) == once
    assert f"(../../backlog/{dst}/0007-widget.md)" in once
    assert f"(../../backlog/{src}/0009-other.md)" in once
    assert "(http://x/y.md)" in once


def test_undecodable_markdown_never_aborts_a_transition(tmp_path: Path) -> None:
    docs, backlog, prd = _project(tmp_path)
    (docs / "project" / "binary.md").write_bytes(b"\x80\x81\x82")
    queue = BacklogQueue(backlog)
    task = next(t for t in queue.list_all_tasks() if t.canonical_id == "TASK-0007")
    queue.complete_task(task, cascade=False, repo_root=tmp_path)
    assert "(../../backlog/complete/0007-widget.md)" in prd.read_text()
    assert (docs / "project" / "binary.md").read_bytes() == b"\x80\x81\x82"
