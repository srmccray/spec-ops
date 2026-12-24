"""Hypothesis invariants for SRI skipping and exclusion globs."""

from __future__ import annotations

import base64
import string

from hypothesis import given
from hypothesis import strategies as st

from spec_ops.security.secrets.allowlist import filter_excluded_paths, is_excluded_path, is_sri_hash
from spec_ops.security.secrets.models import SecretViolation
from spec_ops.security.secrets.scanner import scan_line

DIGEST_BYTES = {"sha256": 32, "sha384": 48, "sha512": 64}


@given(st.sampled_from(sorted(DIGEST_BYTES)), st.data())
def test_any_sri_digest_never_yields_a_violation(algo: str, data: st.DataObject) -> None:
    digest = data.draw(st.binary(min_size=DIGEST_BYTES[algo], max_size=DIGEST_BYTES[algo]))
    token = f"{algo}-{base64.b64encode(digest).decode()}"
    assert is_sri_hash(token)
    assert scan_line(f'"integrity": "{token}"', file_path="package-lock.json") == []


@given(st.binary(min_size=64, max_size=64))
def test_the_same_payload_outside_sri_form_is_still_evaluated(digest: bytes) -> None:
    payload = base64.b64encode(digest).decode()
    assert not is_sri_hash(payload)
    assert not is_sri_hash(f"sha512x-{payload}")


segment = st.text(alphabet=string.ascii_lowercase + string.digits + "_-", min_size=1, max_size=8)
paths = st.lists(segment, min_size=1, max_size=4).map("/".join)
globs = st.lists(st.one_of(paths, paths.map(lambda p: p + "/*"), paths.map(lambda p: "**/" + p)), max_size=4)


@given(st.lists(paths, max_size=8), globs)
def test_exclusions_only_remove_violations(files: list[str], patterns: list[str]) -> None:
    violations = [SecretViolation(file_path=f, line_number=1, secret_type="x", masked_token="x", raw_snippet="x") for f in files]
    kept = filter_excluded_paths(violations, patterns)
    assert all(v in violations for v in kept)
    assert all(not is_excluded_path(v.file_path, patterns) for v in kept)
    assert filter_excluded_paths(violations, []) == violations
