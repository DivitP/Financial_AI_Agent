"""Offline checks only. No access to the reserved dataset."""

import pytest

from benchmarks.final_evaluation import paired
from benchmarks.forecast_controls import controls, snapshot


def test_paired_bootstrap_checks_alignment_and_missing_values():
    def run(value):
        return {
            name: dict(
                questions=n,
                metrics={"recall": {}, "citation_precision": None},
                rows=[dict(group=str(i % 2), id=str(i), recall=value) for i in range(n)],
            )
            for name, n in (("synthetic", 80), ("fin", 20), ("tat", 20), ("fb", 20))
        }

    a, b = run(1), run(0)
    result = paired(a, b)
    assert result["fin"]["recall"]["ci95"] == [-1, -1]
    assert result["fin"]["citation_precision"] is None
    b["fin"]["rows"].reverse()
    with pytest.raises(ValueError, match="Case mismatch"):
        paired(a, b)


def test_forecast_controls_keep_future_outcomes_out_of_snapshot():
    view = snapshot([3, 4, 8, 9, 10], [20, 21])
    assert all(p.available_at <= view.as_of for p in view.prices)
    assert all(s.available_at <= view.as_of < s.opens_at for s in view.forecast_sessions)
    scores = controls()
    assert all(len(v["rows"]) == 7 for v in scores.values())
    assert scores["last_value"]["rows"]["aapl_trend"]["mae"] == 2
    assert scores["drift"]["rows"]["aapl_trend"]["mae"] == 0
