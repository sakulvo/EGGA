from __future__ import annotations

from datetime import datetime, timezone

import pytest

from egga.ledger import ClaimStatus, EvidenceLedger, EvidenceSourceType, LedgerEntry


def make_entry(entry_id: str, content: str = "claim", value: object = "value") -> LedgerEntry:
    return LedgerEntry(
        id=entry_id,
        content=content,
        node_id="node",
        field_path="field",
        value=value,
        evidence_links=(),
        source_type=EvidenceSourceType.MODEL_INFERENCE,
        status=ClaimStatus.VERIFIED,
        ts=datetime.now(timezone.utc),
    )


def test_ledger_is_append_only_and_entries_are_frozen() -> None:
    ledger = EvidenceLedger()
    entry = ledger.add_entry(make_entry("entry-1", value=["a"]))

    assert not hasattr(ledger, "delete")
    assert not hasattr(ledger, "remove")
    assert ledger.entries == (entry,)
    assert entry.value == ("a",)

    with pytest.raises(Exception):
        entry.content = "edited"  # type: ignore[misc]

    with pytest.raises(ValueError):
        ledger.add_entry(make_entry("entry-1"))


def test_supersede_preserves_audit_trail_and_excludes_old_active_entry() -> None:
    ledger = EvidenceLedger()
    old = ledger.add_entry(make_entry("old", "old claim"))
    new = ledger.supersede("old", make_entry("new", "new claim"))

    assert old in ledger.entries
    assert new in ledger.entries
    assert old not in ledger.active_entries()
    assert new in ledger.active_entries()
    assert new.supersedes == "old"
    assert "old" in ledger.superseded_ids


def test_supersede_is_strict() -> None:
    ledger = EvidenceLedger()
    ledger.add_entry(make_entry("old"))
    ledger.supersede("old", make_entry("new"))

    with pytest.raises(ValueError):
        ledger.supersede("old", make_entry("newer"))

    with pytest.raises(ValueError):
        ledger.supersede("missing", make_entry("other"))
