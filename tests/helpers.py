import re
from dataclasses import replace
from datetime import datetime, timezone

from decreta.entry import Entry

A_MOMENT = datetime(2026, 11, 21, 13, 0, tzinfo=timezone.utc)

AN_ENTRY = Entry(
    id="2026-11-21-use-the-queue-for-payments-a1b2",
    type="decision",
    title="Use the queue for payments",
    body="Never call the payments API directly. Send a message to the queue.\n",
    visibility="company",
    author="alice@example.com",
    decided_at=A_MOMENT,
    updated_at=A_MOMENT,
)


def an_entry(**changes: object) -> Entry:
    return replace(AN_ENTRY, **changes)  # type: ignore[arg-type]


class FakeModel:
    """Stands in for the embedding model: each word counts towards the one topic it belongs to, so
    texts about the same topic are alike even with no word in common."""

    TOPICS = (
        ("money", "cents", "prices", "floats", "pounds"),
        ("postgres", "ledger", "database", "joins"),
        ("queue", "payments", "messages"),
        ("tabs", "spaces", "indent"),
    )

    def __init__(self) -> None:
        self.texts_encoded: list[str] = []

    def embed(self, texts: list[str]) -> list[list[float]]:
        self.texts_encoded += texts
        return [self.vector_for(text) for text in texts]

    def vector_for(self, text: str) -> list[float]:
        words = re.findall(r"[a-z]+", text.lower())
        return [float(sum(word in topic for word in words)) for topic in self.TOPICS]
