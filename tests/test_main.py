from __future__ import annotations

from types import SimpleNamespace


def test_search_agent_extracts_exact_urls(import_main, monkeypatch) -> None:
    main = import_main

    class FakeExecutor:
        def invoke(self, _payload):
            return {
                "output": "Research summary\n- https://example.com/one\nhttps://example.com/two"
            }

    monkeypatch.setattr(main, "search_agent_executor", FakeExecutor())

    result = main.run_search_agent("aapl")

    assert result.name == "research"
    assert result.ticker == "aapl"
    assert result.sources == ["https://example.com/one", "https://example.com/two"]


def test_unverified_executor_cannot_cite_provider_homepages(import_main, monkeypatch) -> None:
    main = import_main

    class FakeExecutor:
        def invoke(self, _payload):
            return {"output": "Fundamental summary"}

    monkeypatch.setattr(main, "fundamental_agent_executor", FakeExecutor())

    result = main.run_fundamental_agent("MSFT")

    assert result.name == "fundamental"
    assert result.content == "Fundamental summary"
    assert result.sources == []


def test_research_and_fundamental_run_persists_offline_results(
    import_main, monkeypatch, tmp_path
) -> None:
    main = import_main
    search = main.AgentResult("research", "AAPL", "News evidence", ["https://example.com/news"])
    fundamental = main.AgentResult(
        "fundamental", "AAPL", "Financial evidence", ["https://example.com/financials"]
    )
    monkeypatch.setattr(
        "financial_ai.reporting_legacy.build_live_research",
        lambda _ticker, _path, **_kwargs: [
            (r.name, r.content, r.sources) for r in (search, fundamental)
        ],
    )

    output = main.run_research_and_fundamental_agents("AAPL", str(tmp_path / "runtime"))
    stored = output["vectorstore"].similarity_search_with_relevance_scores("AAPL evidence", k=5)

    assert "Research Analysis" in output["report_md"]
    assert output["report_md"].startswith("## Fundamental Analysis")
    assert not (tmp_path / "runtime" / "vectorstore.db").exists()
    assert len(stored) == 2


def test_legacy_cli_uses_historical_data_and_omits_forecasts(import_main, monkeypatch):
    monkeypatch.setattr(
        "financial_ai.analysis.legacy_technical.build_technical_report",
        lambda ticker: dict(
            text="Historical RSI 55", tech_image="image", sources=["https://example.test/prices"]
        ),
    )
    technical = import_main.run_technical_agent("AAPL")
    assert technical.sources == ["https://example.test/prices"]
    assert "<<IMAGE:TECH_ANALYSIS>>" in technical.content
    assert "<<IMAGE:FORECAST>>" not in technical.content
    monkeypatch.setattr(
        import_main, "run_research_and_fundamental_agents", lambda *_: {"report_md": "Facts"}
    )
    report = import_main.run_all_agents_and_store("AAPL")["report_md"]
    assert "Historical RSI 55" in report and "Facts" in report
    assert "Confidence" not in report and "<<IMAGE:" not in report


def test_unscoped_legacy_rag_is_refused(import_main):
    import pytest
    from financial_ai.storage.report_evidence import ReportScopeError

    with pytest.raises(ReportScopeError, match="report_id"):
        import_main.answer_question_with_rag(object(), "GOOG", "What news?")


def test_legacy_indicators_are_descriptive_on_extreme_inputs():
    import pandas as pd
    from agents.technical_analysis_agent import TechnicalAnalysisAgent
    from agents.ultra_fast_technical_agent import UltraFastTechnicalAnalysisAgent

    for cls in (TechnicalAnalysisAgent, UltraFastTechnicalAnalysisAgent):
        agent = cls.__new__(cls)
        agent.data = pd.DataFrame({"Close": [80.0, 90.0, 100.0]})
        agent.indicators = {
            key: pd.Series([v])
            for key, v in {
                "RSI": 85,
                "MACD": 5,
                "Signal": 3,
                "SMA_20": 90,
                "SMA_50": 70,
                "BB_Upper": 95,
                "BB_Lower": 65,
                "BB_Position": 0.95,
            }.items()
        }
        labels = agent.generate_signals()
        assert labels["RSI"] == "Overbought"
        assert all("BUY" not in v and "SELL" not in v for v in labels.values())
        assert "confidence" not in agent.simple_forecast()
