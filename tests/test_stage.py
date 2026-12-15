from datetime import datetime, timedelta, timezone

import pytest

from decreta.stage import CodeState, Stage, stage_of, stage_on_main


@pytest.mark.parametrize(
    ("branch", "code", "expected"),
    [
        (None, CodeState(), "current"),
        ("feature/x", CodeState(), "local"),
        ("feature/x", CodeState(is_branch_pushed=True), "proposed"),
        ("feature/x", CodeState(is_branch_pushed=True, is_merged_into_main=True), "current"),
        ("feature/x", CodeState(is_branch_pushed=True, is_branch_deleted=True), "abandoned"),
        ("feature/x", CodeState(is_merged_into_main=True, is_branch_deleted=True), "current"),
    ],
)
def test_the_stage_follows_the_code(branch: str | None, code: CodeState, expected: Stage) -> None:
    assert stage_of(branch, code) == expected


DECIDED = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)
BEFORE, AFTER = DECIDED - timedelta(hours=1), DECIDED + timedelta(hours=1)


@pytest.mark.parametrize(
    ("has_unpushed_commits", "last_pushed", "expected"),
    [
        (False, BEFORE, "current"),
        (True, BEFORE, "local"),
        (True, None, "local"),
        (True, AFTER, "current"),
        (False, None, "current"),
    ],
)
def test_a_decision_on_main_waits_only_for_code_not_yet_pushed(
    has_unpushed_commits: bool, last_pushed: datetime | None, expected: Stage
) -> None:
    assert stage_on_main(DECIDED, has_unpushed_commits, last_pushed) == expected
