"""Hypothesis invariants for squash message composition."""

from __future__ import annotations

import string
from types import SimpleNamespace

from hypothesis import given
from hypothesis import strategies as st

from spec_ops.worker.commits import compose_squash_commit_message, split_commit_message

TASK = SimpleNamespace(canonical_id="TASK-0042", id="0042", title="Thing", governing_stories=[], governing_prds=[])

word = st.text(alphabet=string.ascii_letters, min_size=1, max_size=8)
key = st.sampled_from(["Co-Authored-By", "Reviewed-by", "Signed-off-by", "SpecOps-Task", "Refs"])
trailer = st.tuples(key, st.lists(word, min_size=1, max_size=3).map(" ".join))
message = st.tuples(
    st.lists(word, min_size=1, max_size=5).map(" ".join),
    st.lists(word, max_size=6).map(" ".join),
    st.lists(trailer, max_size=3),
).map(lambda t: t[0] + (f"\n\n{t[1]}" if t[1] else "") + ("\n\n" + "\n".join(f"{k}: {v}" for k, v in t[2]) if t[2] else ""))


@given(st.lists(message, max_size=4))
def test_exactly_one_task_trailer_and_every_other_trailer_survives(messages: list[str]) -> None:
    _, _, trailers = split_commit_message(compose_squash_commit_message(TASK, messages))
    assert [v for k, v in trailers if k == "SpecOps-Task"] == ["TASK-0042"]
    expected: list[tuple[str, str]] = []
    for m in messages:
        for item in split_commit_message(m)[2]:
            if item[0] != "SpecOps-Task" and item not in expected:
                expected.append(item)
    assert [t for t in trailers if t[0] != "SpecOps-Task"] == expected
