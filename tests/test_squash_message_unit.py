"""worktree finish squash messages keep the branch's subject, body and trailers."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from spec_ops.worker.commits import compose_squash_commit_message, parse_commit_trailers, split_commit_message

TASK = SimpleNamespace(canonical_id="TASK-0021", id="0021", title="Add widget", governing_stories=[], governing_prds=[])

BRANCH_COMMIT = """ci(task-0021): Dogfood the widget gates

Pin the widget and wire CI.

SpecOps-Task: TASK-0021
Co-Authored-By: Bot <bot@example.invalid>
"""


def test_single_commit_branch_is_preserved_verbatim() -> None:
    msg = compose_squash_commit_message(TASK, [BRANCH_COMMIT])
    assert msg == BRANCH_COMMIT


def test_multi_commit_branch_keeps_lead_subject_lists_others_and_unions_trailers() -> None:
    later = "fix: address review\n\nTighten a check.\n\nCo-Authored-By: Bot <bot@example.invalid>\nReviewed-by: Ada <ada@example.invalid>"
    msg = compose_squash_commit_message(TASK, [BRANCH_COMMIT, later])
    subject, body, trailers = split_commit_message(msg)
    assert subject == "ci(task-0021): Dogfood the widget gates"
    assert body.startswith("Pin the widget and wire CI.")
    assert "* fix: address review\n\nTighten a check." in body
    assert trailers == [
        ("SpecOps-Task", "TASK-0021"),
        ("Co-Authored-By", "Bot <bot@example.invalid>"),
        ("Reviewed-by", "Ada <ada@example.invalid>"),
    ]


def test_falls_back_to_generated_subject_and_forces_the_task_trailer() -> None:
    msg = compose_squash_commit_message(TASK, ["wip", "more wip\n\nSpecOps-Task: TASK-9999"])
    subject, body, trailers = split_commit_message(msg)
    assert subject.endswith("(task-0021): Add widget")
    assert body == "* wip\n\n* more wip"
    assert trailers == [("SpecOps-Task", "TASK-0021")]
    assert parse_commit_trailers(msg)["SpecOps-Task"] == "TASK-0021"


def test_empty_branch_yields_subject_and_trailer() -> None:
    assert compose_squash_commit_message(TASK, []).endswith("\n\nSpecOps-Task: TASK-0021\n")


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("feat: x", ("feat: x", "", [])),
        ("feat: x\n\nbody", ("feat: x", "body", [])),
        ("feat: x\n\nbody\n\nKey: v", ("feat: x", "body", [("Key", "v")])),
        ("feat: x\n\nNot a trailer line\nKey: v", ("feat: x", "Not a trailer line\nKey: v", [])),
        ("", ("", "", [])),
    ],
)
def test_split_commit_message(message: str, expected: tuple[str, str, list[tuple[str, str]]]) -> None:
    assert split_commit_message(message) == expected
