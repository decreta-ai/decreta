"""Level 4b (TESTING.md): the two-agent context evaluation.

Marked `live`: runs evals/two_agent.py for real, which drives three headless Claude Code
sessions (Alice, Bob, and Bob again with the plugin left out as a baseline). Needs a
signed-in Claude Code and costs money, so it is excluded from CI the same way
tests/test_live_claude.py is. Run it by hand with:

    python3 -m pytest -m live tests/test_live_two_agent_eval.py
"""

import shutil

import pytest

from evals.two_agent import run

pytestmark = pytest.mark.live


@pytest.fixture(autouse=True)
def _claude_is_installed() -> None:
    if not shutil.which("claude"):
        pytest.skip("claude is not installed")


def test_bob_sees_what_he_should_and_nothing_he_should_not() -> None:
    results = run()
    with_decreta = results["with_decreta"]
    assert isinstance(with_decreta, dict)

    # Alice recording her own decision is part of the scenario, not a score Decreta's code
    # could get wrong by itself; asserted directly so a failed or refused live session
    # shows up as a clear failure here, not as recall quietly scored over fewer entries.
    assert results["alice_recorded_her_own_decision"] is True, results

    # Recall, boundaries and freshness are governed by Decreta's own selection code, not by
    # what the model chooses to do, so they are asserted exactly. behaviour_respected
    # depends on a real model following a real instruction; it is written to
    # evals/results/ for comparison over time rather than asserted here, so this test does
    # not go red on ordinary model variance.
    assert with_decreta["recall"] == 1.0, results
    assert with_decreta["boundaries_leaked"] == 0, results
    assert with_decreta["freshness_stale_shown"] == 0, results
