import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { ResearchChat } from "./ResearchChat";

afterEach(() => vi.unstubAllGlobals());

it("streams validated excerpts and opens their exact citation", async () => {
  const claim = {
    text: "Revenue faces pressure.",
    citation: {
      url: "https://example.com/filing#risks",
      evidence_id: "e1",
      section: "Risks",
      excerpt: "Revenue faces pressure.",
      published_at: "2026-01-01",
    },
  };
  const turn = {
    id: 1,
    question: "Revenue?",
    answer: {
      status: "answered",
      message: "Source excerpts",
      claims: [claim],
      inference: {
        provider: "ollama",
        model: "test",
        input_tokens: 192,
        output_tokens: null,
        prompt_bytes: 740,
        passages: 2,
      },
    },
  };
  const bytes = new TextEncoder().encode(
    `event: claim\ndata: ${JSON.stringify(claim)}\n\nevent: complete\ndata: ${JSON.stringify(turn)}\n\n`,
  );
  vi.stubGlobal(
    "fetch",
    vi
      .fn()
      .mockResolvedValueOnce({ ok: true, json: async () => [] })
      .mockResolvedValueOnce({
        ok: true,
        body: new ReadableStream({
          start(c) {
            c.enqueue(bytes.slice(0, 30));
            c.enqueue(bytes.slice(30));
            c.close();
          },
        }),
      }),
  );
  render(<ResearchChat runId="run" />);
  fireEvent.change(screen.getByLabelText("Research question"), { target: { value: "Revenue?" } });
  fireEvent.click(screen.getByRole("button", { name: "Ask question" }));
  expect(await screen.findByText("Source excerpts")).toBeInTheDocument();
  fireEvent.click(screen.getByText("Model usage"));
  expect(screen.getByText("Input tokens 192 · Output tokens unreported")).toBeVisible();
  expect(screen.getByText("Revenue faces pressure.", { selector: "blockquote" })).toBeVisible();
  fireEvent.mouseEnter(screen.getByRole("button", { name: "Source: Risks" }));
  expect(await screen.findByRole("link", { name: "Open exact source" })).toHaveAttribute(
    "href",
    "https://example.com/filing#risks",
  );
});

it("restores insufficient-evidence history", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue({
      ok: true,
      json: async () => [
        {
          id: 1,
          question: "Unknown?",
          answer: {
            status: "insufficient_evidence",
            message: "Insufficient evidence",
            claims: [],
          },
        },
      ],
    }),
  );
  render(<ResearchChat runId="run" />);
  expect(await screen.findByText("Insufficient evidence")).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: "Open exact source" })).not.toBeInTheDocument();
});

it("shows quota exhaustion without retrying the model request", async () => {
  const fetcher = vi
    .fn()
    .mockResolvedValueOnce(new Response(JSON.stringify([])))
    .mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          error: {
            code: "quota_exceeded",
            message: "Model budget reached. Saved results remain available.",
          },
        }),
        { status: 429 },
      ),
    );
  vi.stubGlobal("fetch", fetcher);
  render(<ResearchChat runId="fixture-run" />);
  fireEvent.change(screen.getByRole("textbox"), { target: { value: "What changed?" } });
  fireEvent.submit(screen.getByRole("textbox").closest("form")!);
  expect(
    await screen.findByText("Model budget reached. Saved results remain available."),
  ).toBeVisible();
  expect(fetcher).toHaveBeenCalledTimes(2);
});

it("sends UTC and reporting filters separately and restores hybrid fallback warnings", async () => {
  const turn = {
    id: 4,
    question: "Revenue?",
    answer: {
      status: "passages",
      message: "Search matches only.",
      as_of: "2025-12-31T21:00:00Z",
      filters: { period_end: "2024-12-31", kind: "statement", hybrid: true },
      warnings: ["Using keyword search."],
      claims: [],
    },
  };
  const fetcher = vi
    .fn()
    .mockResolvedValueOnce(new Response("[]"))
    .mockResolvedValueOnce(new Response("event: complete\ndata: " + JSON.stringify(turn) + "\n\n"));
  vi.stubGlobal("fetch", fetcher);
  render(<ResearchChat runId="run" />);
  fireEvent.change(screen.getByLabelText("Research question"), { target: { value: "Revenue?" } });
  fireEvent.click(screen.getByText("Evidence filters and search method"));
  fireEvent.change(screen.getByLabelText("Source type"), { target: { value: "statement" } });
  fireEvent.change(screen.getByLabelText("Reporting period end"), {
    target: { value: "2024-12-31" },
  });
  fireEvent.change(screen.getByLabelText("Available by (UTC)"), {
    target: { value: "2025-12-31T21:00" },
  });
  fireEvent.click(screen.getByLabelText(/Include local vector/));
  fireEvent.click(screen.getByText("Find passages without a model"));
  expect(await screen.findByText("Using keyword search.")).toBeVisible();
  expect(screen.getByText(/Period ending 2024-12-31/)).toBeVisible();
  expect(JSON.parse(fetcher.mock.calls[1][1].body)).toEqual({
    question: "Revenue?",
    period_end: "2024-12-31",
    kind: "statement",
    as_of: "2025-12-31T21:00:00.000Z",
    passages_only: true,
    hybrid: true,
  });
});
