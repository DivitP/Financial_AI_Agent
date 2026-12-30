"""Separate chronological controls on authored synthetic prices, without model weights."""

from datetime import datetime
import json
from pathlib import Path
from statistics import mean
from zoneinfo import ZoneInfo

from financial_ai.analysis.backtest import Price, Snapshot, TradingSession
from financial_ai.analysis.forecast_evaluation import accuracy, baseline


def snapshot(days, training):
    zone = ZoneInfo("America/New_York")
    sessions = []
    for day in days[: len(training) + 3]:
        close = datetime(2026, 9, day, 16, tzinfo=zone)
        sessions.append(
            TradingSession(
                day=close.date(),
                available_at=datetime(2026, 9, 1, tzinfo=zone),
                opens_at=close.replace(hour=9, minute=30),
                closes_at=close,
            )
        )
    prices = tuple(
        Price(
            session=s.day,
            available_at=s.closes_at,
            open=value,
            close=value,
            evidence_id=f"fixture-{s.day}",
        )
        for s, value in zip(sessions[:-3], training, strict=True)
    )
    return Snapshot(
        as_of=prices[-1].available_at,
        prices=prices,
        actions=(),
        forecast_sessions=tuple(sessions[-3:]),
    )


def controls():
    data = json.loads(Path(__file__).with_name("kronos").joinpath("cases.json").read_text())
    result = {}
    for name in ("last_value", "drift", "linear"):
        rows = {}
        for case in data["cases"]:
            if "reject" in case:
                continue
            end = case.get("context", 8)
            training = case["prices"][:end]
            view = snapshot(data["sessions"], training)
            prediction = baseline(view, name)
            rows[case["id"]] = accuracy(training, case["prices"][end:], prediction)
        result[name] = {
            "rows": rows,
            "mean": {
                key: mean(row[key] for row in rows.values())
                for key in ("mae", "rmse", "terminal_direction_accuracy")
            },
        }
    return result


if __name__ == "__main__":
    print(json.dumps(controls(), indent=2))
