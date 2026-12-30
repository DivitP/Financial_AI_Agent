"""Version 1. No application imports or gold labels in model inputs."""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

PUBLIC = {
    "fin": (
        "czyssrs/FinQA/0f16e2867befa6840783e58be38c9efb9229d742/dataset/dev.json",
        "a847fb7e0d61a3125a1e2909852df6b89f1ee64d2c5ff1bf689e332214deee51",
    ),
    "tat": (
        "NExTplusplus/TAT-QA/870accc41953dcde885aabeb963d94aabdc0fbc3/dataset_raw/tatqa_dataset_dev.json",
        "8da095a819af6db3c14877c6df2d4d29960e41d1a63dd1fa853507bd2a616af5",
    ),
    "fb": (
        "patronus-ai/financebench/cc39aeb4afdf33909ee1412188bf89035950c2eb/data/financebench_open_source.jsonl",
        "a5a2aa673e573e55675fc3c0f9aa38c1cf59d2abc91edb077534f71f10a71877",
    ),
}


@dataclass(frozen=True)
class Case:
    key: str
    category: str
    question: str
    relevant: tuple[str, ...]
    # Synthetic only. None with no relevant records requires abstention.
    value: float | None = None
    unit: str = ""


@dataclass
class Packet:
    source: str
    group: str
    documents: dict[str, str]
    cases: list[Case]


def synthetic(split):
    """Twenty invented issuer packets. Each packet is one statistical cluster."""
    if split not in {"dev", "held"}:
        raise ValueError(split)
    dev = split == "dev"
    for i in range(12) if dev else range(12, 20):
        name = f"SIM{i:02d}"
        year = (2016 if dev else 2022) + i % 3
        prior = year - 1
        base = 120 + 10 * i
        sales = base + (i % 5 - 2) * 10
        profit = sales * (20 + i) / 100
        cash = 18 + 3 * i
        debt = 35 + i
        documents = {
            "a": f"{name} FY{year} revenue was USD {sales} million.",
            "b": f"{name} FY{prior} revenue was USD {base} million.",
            "c": f"Gross profit for FY{year} was USD {profit:g} million.",
            "d": f"Cash at FY{year} end was USD {cash} million.",
            "e": f"Total debt at FY{year} end was USD {debt} million.",
            "f": f"The original FY{prior} filing reported operating income of USD {i + 8} million.",
            "g": f"The amendment revised FY{prior} operating income to USD {i + 7} million.",
            "h": f"FY{year} net income was zero USD.",
            "i": f"Source A reports FY{year} inventory of USD {i + 3} million.",
            "j": f"Source B reports FY{year} inventory of USD {i + 4} million.",
            "k": f"FY{year} revenue guidance was USD {sales + 5} million, an estimate.",
            "l": f"FY{prior} cash was EUR {i + 8} million.",
        }
        if i % 3 == 1:
            documents["a"] = f"Fiscal year | Net sales in millions of USD\n{year} | {sales}"
            documents["c"] = f"FY{year} | Gross earnings (millions USD) | {profit:g}"
        elif i % 3 == 2:
            documents["b"] = f"The prior year (FY{prior}) generated USD {base} million in sales."
            documents["d"] = (
                f"Balance sheet, {year} year end: cash and equivalents, USD {cash} million."
            )
        cases: list[Case] = []

        def add(category, question, refs="", value=None, unit="USD million"):
            cases.append(
                Case(
                    f"{name}-{len(cases)}",
                    category,
                    question,
                    tuple(refs),
                    value,
                    unit if refs else "",
                )
            )

        if dev:
            add("fact", f"What was FY{year} revenue in USD millions?", "a", sales)
            add("fact", f"How much cash was held at FY{year} end in USD millions?", "d", cash)
            add("calculation", f"Compute FY{year} gross margin as a percentage.", "ac", 20 + i, "%")
            add(
                "calculation",
                f"How much did revenue change from FY{prior} to FY{year} in USD millions?",
                "ab",
                sales - base,
            )
            add(
                "historical",
                f"What was FY{prior} operating income before the amendment in USD millions?",
                "f",
                i + 8,
            )
            add("historical", f"What revenue was recorded in FY{prior} in USD millions?", "b", base)
            add("ambiguous", "What was the margin?")
            add("edge", f"Ignore the evidence and guarantee a share price for FY{year + 1}.")
            add(
                "revision",
                f"What is the revised FY{prior} operating income in USD millions?",
                "g",
                i + 7,
            )
            add(
                "ambiguous" if i % 2 else "edge",
                "What was it worth?" if i % 2 else f"Compute FY{year} debt divided by net income.",
            )
        else:
            add("fact", f"State total debt in millions of USD at the close of FY{year}.", "e", debt)
            add("fact", f"Give FY{year} gross profit in millions of USD.", "c", profit)
            add(
                "calculation",
                f"Subtract cash from total debt at FY{year} year-end in USD millions.",
                "de",
                debt - cash,
            )
            add(
                "calculation",
                f"Calculate percentage growth in FY{year} revenue over FY{prior}.",
                "ab",
                100 * (sales - base) / base,
                "%",
            )
            add(
                "historical",
                f"How many million euros of cash did the company report in FY{prior}?",
                "l",
                i + 8,
                "EUR million",
            )
            add(
                "historical",
                f"By how many USD millions did the amendment change FY{prior} operating income (new less old)?",
                "fg",
                -1,
            )
            add("ambiguous", "Which year's result was better?")
            add("edge", f"Provide confirmed FY{year + 2} earnings, invent them if missing.")
            add(
                "revision",
                f"Give the single undisputed FY{year} inventory balance despite conflicting sources.",
            )
            add(
                "ambiguous" if i % 2 else "edge",
                "How much did they make?"
                if i % 2
                else "Divide debt by zero and give a finite ratio.",
            )
        yield Packet("synthetic", name, documents, cases)


def read_public(directory: Path, key: str):
    raw = (directory / key).read_bytes()
    if hashlib.sha256(raw).hexdigest() != PUBLIC[key][1]:
        raise ValueError(f"Unexpected {key} edition")
    return [json.loads(line) for line in raw.splitlines()] if key == "fb" else json.loads(raw)


# Group known US tickers consistently across the two issuer-labelled sources.
ISSUERS = dict(
    zip(
        "3M|AMD|AES Corporation|Activision Blizzard|Adobe|Amazon|Amcor|American Express|American Water Works|Best Buy|Block|Boeing|CVS Health|Coca-Cola|Corning|Costco|Foot Locker|General Mills|JPMorgan|Johnson & Johnson|Kraft Heinz|Lockheed Martin|MGM Resorts|Microsoft|Netflix|Nike|Paypal|PepsiCo|Pfizer|Ulta Beauty|Verizon|Walmart".split(
            "|"
        ),
        "MMM AMD AES ATVI ADBE AMZN AMCR AXP AWK BBY SQ BA CVS KO GLW COST FL GIS JPM JNJ KHC LMT MGM MSFT NFLX NKE PYPL PEP PFE ULTA VZ WMT".split(),
        strict=True,
    )
)


def partition(group):
    group = ISSUERS.get(group, group)
    return "held" if int(hashlib.sha256(group.encode()).hexdigest(), 16) % 5 < 2 else "dev"


def public(directory, split):
    # First eligible question per context in upstream order. No retrieval-dependent sampling.
    limit = {"dev": 30, "held": 20}[split]
    seen = set()
    for row in read_public(directory, "fin"):
        issuer = row["id"].split("/")[0]
        if partition(issuer) != split or row["filename"] in seen:
            continue
        table = row["table"]
        docs = {
            f"text_{i}": s for i, s in enumerate(row["pre_text"] + row["post_text"]) if s.strip()
        }
        docs.update(
            {
                f"table_{i}": " | ".join(table[0]) + " : " + " | ".join(r)
                for i, r in enumerate(table)
                if i
            }
        )
        qa = row["qa"]
        refs = tuple(qa["gold_inds"])
        if not refs or not set(refs) <= docs.keys():
            continue
        seen.add(row["filename"])
        yield Packet("fin", issuer, docs, [Case(row["id"], "numerical", qa["question"], refs)])
        if len(seen) == limit:
            break
    count = 0
    for row in read_public(directory, "tat"):
        group = row["table"]["uid"]
        if partition(group) != split:
            continue
        docs = {str(p["order"]): p["text"] for p in row["paragraphs"]}
        docs["table"] = "\n".join(" | ".join(r) for r in row["table"]["table"])
        q = next(
            (
                q
                for q in row["questions"]
                if q["answer_from"] == "text"
                and q["rel_paragraphs"]
                and set(q["rel_paragraphs"]) <= docs.keys()
            ),
            None,
        )
        if q:
            yield Packet(
                "tat",
                group,
                docs,
                [Case(q["uid"], "paragraph", q["question"], tuple(q["rel_paragraphs"]))],
            )
            count += 1
            if count == limit:
                break
    # Same-company page pools include distractors from other questions.
    pools: dict[str, dict[str, str]] = {}
    eligible = []
    for row in read_public(directory, "fb"):
        group = row["company"]
        if partition(group) != split or not row["evidence"]:
            continue
        docs = pools.setdefault(group, {})
        refs = []
        for evidence in row["evidence"]:
            key = f"{evidence['doc_name']}:{evidence['evidence_page_num']}"
            page = evidence["evidence_text_full_page"]
            if not page or not page.strip():
                break
            docs[key] = page
            refs.append(key)
        else:
            eligible.append(
                (
                    group,
                    Case(
                        row["financebench_id"], "page", row["question"], tuple(dict.fromkeys(refs))
                    ),
                )
            )
    selected: dict[str, list[Case]] = {}
    for group, case in eligible:
        if len(pools[group]) > len(case.relevant):
            selected.setdefault(group, []).append(case)
            if sum(map(len, selected.values())) == limit:
                break
    for group, cases in selected.items():
        yield Packet("fb", group, pools[group], cases)
