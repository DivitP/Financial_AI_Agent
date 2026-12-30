import { fireEvent, render, screen } from "@testing-library/react";
import { it, expect } from "vitest";
import { ReportSections } from "./ReportSections";

it("exposes filing dates, exact accession and period alongside the evidence", () => {
  render(
    <ReportSections
      report={{
        id: "report",
        run_id: "run",
        version: 1,
        as_of: "2026-02-04",
        decision_brief: [],
        model_configuration: { composer: "verified-pipeline-v2" },
        evidence_links: { record: "https://example.test/facts" },
        sections: [
          {
            title: "fundamentals",
            findings: [
              {
                summary: "Reported revenue",
                evidence_ids: ["record"],
                numeric_claims: [
                  {
                    metric_name: "revenue",
                    inputs: [
                      {
                        tag: "Revenues",
                        period_start: "2025-01-01",
                        period_end: "2025-12-31",
                        form: "10-K/A",
                        accession_number: "sample-1",
                        filed_at: "2026-02-01",
                        accepted_at: null,
                        unit: "USD",
                        value: "330",
                      },
                    ],
                  },
                ],
              },
            ],
          },
        ],
      }}
    />,
  );
  fireEvent.click(screen.getByText("Filing inputs for revenue"));
  expect(screen.getByText("Revenues")).toBeVisible();
  const item = screen.getByText("Revenues").closest("li");
  expect(item).toHaveTextContent("330 USD");
  expect(item).toHaveTextContent("2025-01-01 to 2025-12-31");
  expect(item).toHaveTextContent("10-K/A · accession sample-1");
  expect(item).toHaveTextContent("Filed 2026-02-01 · Acceptance time unavailable");
  expect(screen.getByRole("link")).toHaveAttribute("href", "https://example.test/facts");
});
