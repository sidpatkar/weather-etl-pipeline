from datetime import date

import pytest

from scripts import backfill


def test_dates_between_includes_both_ends_and_crosses_months():
    days = backfill.dates_between(date(2026, 11, 30), date(2026, 12, 1))
    assert days == ["2026-11-30", "2026-12-01"]


def test_dates_between_rejects_a_reversed_range():
    with pytest.raises(ValueError):
        backfill.dates_between(date(2026, 12, 2), date(2026, 12, 1))


def test_backfill_tries_every_date_but_skips_dbt_after_a_failure(monkeypatch):
    seen = []

    def fake_run(day, run_id):
        seen.append(day)
        if day == "2026-12-01":
            raise RuntimeError("boom")
        return 120

    monkeypatch.setattr(backfill, "run", fake_run)
    monkeypatch.setattr(backfill.subprocess, "run", lambda *a, **k: pytest.fail("dbt was run"))
    with pytest.raises(RuntimeError, match="2026-12-01"):
        backfill.backfill(date(2026, 12, 1), date(2026, 12, 3))
    assert len(seen) == 3
