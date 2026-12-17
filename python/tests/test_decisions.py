"""Every reason code has a template, and records render plain-English explanations."""

from __future__ import annotations

import string
from datetime import UTC, datetime

import pytest

from tradealgo.core.decisions import TEMPLATES, DecisionRecord, ReasonCode, Status, explain


def test_every_reason_code_has_a_template() -> None:
    assert set(TEMPLATES) == set(ReasonCode)


@pytest.mark.parametrize("code", list(ReasonCode))
def test_every_template_renders_with_its_own_fields(code: ReasonCode) -> None:
    fields = {f for _, f, _, _ in string.Formatter().parse(TEMPLATES[code]) if f}
    sample = {f: 1.5 for f in fields}
    assert explain(code, sample)


def test_below_min_lot_record_explains_the_gold_case() -> None:
    rec = DecisionRecord(
        signal_time_utc=datetime(2024, 3, 5, 14, tzinfo=UTC), symbol="XAUUSD", direction="long",
        strategy="trend_breakout", setup="D1 up + H1 48-bar breakout",
        status=Status.SKIPPED, reason_code=ReasonCode.BELOW_MIN_LOT,
        values={"lots": 0.0066, "min_lot": 0.01, "min_lot_risk_aud": 37.9,
                "account_needed_aud": 7580.0})
    assert "below the minimum 0.01" in rec.explanation
    assert "A$7,580" in rec.explanation
    row = rec.to_row()
    assert row["status"] == "SKIPPED" and row["reason_code"] == "BELOW_MIN_LOT"
