from pathlib import Path

import pytest

from decreta.cli import main
from decreta.entry_folder import save_entry
from decreta.nearby import GUIDANCE, HEADING
from decreta.project import find_project
from tests.helpers import FakeModel, an_entry


def record(capsys: pytest.CaptureFixture[str], title: str, body: str, *options: str) -> str:
    assert main(["record", "--title", title, "--body", body, *options]) == 0
    return capsys.readouterr().out


def recorded_id(capsys: pytest.CaptureFixture[str], title: str, body: str) -> str:
    return record(capsys, title, body).splitlines()[0]


@pytest.fixture
def three_decisions(
    alice: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> dict[str, str]:
    monkeypatch.chdir(alice)
    return {
        "cents": recorded_id(capsys, "Keep prices in cents", "Whole cents."),
        "ledger": recorded_id(capsys, "Ledger in Postgres", "Joins matter."),
        "tabs": recorded_id(capsys, "Tabs not spaces", "Each picks an indent."),
    }


def line_naming(out: str, entry_id: str) -> str:
    return next(line for line in out.splitlines() if f"(id: {entry_id})" in line)


def test_record_prints_the_three_closest_with_the_guidance(
    three_decisions: dict[str, str], capsys: pytest.CaptureFixture[str], fake_model: FakeModel
) -> None:
    record(capsys, "Queue for payments", "Send messages.")

    out = record(capsys, "Never use floats for money", "Money is exact.")

    heading, closest = out.splitlines()[1:3]
    assert heading == HEADING
    assert f"(id: {three_decisions['cents']})" in closest
    assert "likeness 1.00, may overlap" in closest
    assert "may overlap" not in line_naming(out, three_decisions["ledger"])
    assert out.count("(id: ") == 3
    assert out.rstrip().endswith(GUIDANCE)


def test_record_leaves_out_the_entry_it_replaces(
    three_decisions: dict[str, str], capsys: pytest.CaptureFixture[str], fake_model: FakeModel
) -> None:
    out = record(capsys, "Prices in pounds", "Floats.", "--replaces", three_decisions["cents"])

    assert f"(id: {three_decisions['cents']})" not in out
    assert out.count("(id: ") == 2


def test_update_prints_the_closest_others_but_not_itself(
    three_decisions: dict[str, str], capsys: pytest.CaptureFixture[str], fake_model: FakeModel
) -> None:
    assert main(["update", three_decisions["ledger"], "--body", "The ledger database."]) == 0

    out = capsys.readouterr().out
    assert f"(id: {three_decisions['ledger']})" not in out
    assert HEADING in out and GUIDANCE in out


def test_record_shows_only_decisions_the_person_may_see(
    alice: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    fake_model: FakeModel,
) -> None:
    monkeypatch.chdir(alice)
    hidden = an_entry(
        id="2026-11-21-growth-prices-a1b2",
        title="Prices",
        visibility="team",
        teams=("growth",),
        author="bob@example.com",
    )
    save_entry(find_project(alice).decisions_folder, hidden)

    out = record(capsys, "Keep prices in cents", "Whole cents.")

    assert hidden.id not in out
    assert HEADING not in out


def test_without_the_model_record_falls_back_to_shared_words(
    three_decisions: dict[str, str], capsys: pytest.CaptureFixture[str]
) -> None:
    out = record(capsys, "Prices stay in whole cents", "No rounding.")

    assert f"(id: {three_decisions['cents']})" in out
    assert "likeness" not in out
    assert GUIDANCE in out
