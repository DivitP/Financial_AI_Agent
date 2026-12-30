"""Capture development prompts from a pinned pre-optimization checkout without inference."""

import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmarks.research.corpus import public, synthetic
from benchmarks.research.evaluate import create_app, index_packet
from benchmarks.research.run import ROOT, verify


class Captured(Exception):
    pass


class Capture:
    provider = "fixture"

    async def complete(self, messages, *, token_budget):
        assert token_budget == 1500
        raise Captured([m.model_dump() for m in messages])


async def capture():
    verify()
    packets = [*synthetic("dev"), *public(ROOT / "data/runtime/research/public", "dev")]
    with TemporaryDirectory() as temp:
        app = create_app(Path(temp) / "index.db")
        assert app.state.qa.provider is None
        app.state.qa.provider = Capture()
        counts = {}
        for number, packet in enumerate(packets):
            ticker, run, keys, _, _ = index_packet(app, packet, number)
            for case in packet.cases:
                try:
                    result = await app.state.qa.answer(run, ticker, case.question)
                except Captured as captured:
                    messages = captured.args[0]
                else:
                    assert result["status"] == "insufficient_evidence"
                    messages = []
                counts[packet.source] = counts.get(packet.source, 0) + 1
                print(
                    json.dumps(
                        dict(
                            source=packet.source,
                            group=packet.group,
                            key=case.key,
                            messages=messages,
                            keys=keys,
                            relevant=case.relevant,
                        )
                    )
                )
        assert counts == {"synthetic": 120, "fin": 30, "tat": 30, "fb": 30}


if __name__ == "__main__":
    asyncio.run(capture())
