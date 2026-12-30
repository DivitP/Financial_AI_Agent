import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import axe from "axe-core";
import { App } from "./App";

const fetchMock = vi.fn();
class FakeEventSource {
  static instances: FakeEventSource[] = [];
  onmessage: ((event: MessageEvent<string>) => void) | null = null;
  onerror: (() => void) | null = null;
  close = vi.fn();
  addEventListener = vi.fn();
  constructor(_: string) {
    FakeEventSource.instances.push(this);
  }
}

function renderApp(route = "/") {
  const query = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <MemoryRouter initialEntries={[route]}>
      <QueryClientProvider client={query}>
        <App />
      </QueryClientProvider>
    </MemoryRouter>,
  );
}

describe("research workspace", () => {
  beforeEach(() => {
    vi.stubGlobal("fetch", fetchMock);
    vi.stubGlobal("EventSource", FakeEventSource);
    fetchMock.mockReset();
    FakeEventSource.instances = [];
  });
  it("validates a ticker before starting research", () => {
    renderApp();
    const input = screen.getByLabelText(/ticker or etf/i);
    fireEvent.change(input, { target: { value: "bad ticker!" } });
    expect(screen.getByRole("alert")).toHaveTextContent(/valid ticker/i);
    expect(screen.getByRole("button", { name: /start research/i })).toBeDisabled();
  });
  it("has no detectable form accessibility violations", async () => {
    renderApp();
    const results = await axe.run(document.body, {
      rules: { "color-contrast": { enabled: false } },
    });
    expect(results.violations).toEqual([]);
  });
  it("starts a research run from the form", async () => {
    fetchMock.mockResolvedValue({
      ok: true,
      json: async () => ({
        id: "new-run",
        ticker: "AAPL",
        status: "pending",
        correlation_id: "correlation",
      }),
    });
    renderApp();
    fireEvent.change(screen.getByLabelText(/ticker or etf/i), { target: { value: "aapl" } });
    fireEvent.click(screen.getByRole("button", { name: /start research/i }));
    await waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/research-runs",
        expect.objectContaining({ method: "POST" }),
      ),
    );
  });
  it("submits a routing question and shows only planned sources", async () => {
    fetchMock.mockImplementation((path: string) =>
      Promise.resolve({
        ok: true,
        json: async () =>
          path.endsWith("/snapshot") || path.endsWith("/qa")
            ? []
            : {
                id: "focused",
                ticker: "AAPL",
                status: "pending",
                collection_lanes: ["instrument", "quote"],
                routing_reason: "Question-directed research",
              },
      }),
    );
    renderApp();
    fireEvent.change(screen.getByLabelText(/ticker or etf/i), { target: { value: "AAPL" } });
    fireEvent.change(screen.getByLabelText(/research question/i), {
      target: { value: "Latest price?" },
    });
    fireEvent.click(screen.getByRole("button", { name: /start research/i }));
    expect(await screen.findByText("Question-directed research")).toBeVisible();
    expect(JSON.parse(fetchMock.mock.calls[0][1].body).research_question).toBe("Latest price?");
    const progress = within(screen.getByRole("region", { name: "Collection progress" }));
    expect(progress.getByText("quote")).toBeVisible();
    expect(progress.queryByText("statements")).toBeNull();
  });
  it("renders a completed evidence-first snapshot without an LLM", async () => {
    fetchMock.mockImplementation((path: string) =>
      Promise.resolve({
        ok: true,
        json: async () =>
          path.endsWith("/snapshot")
            ? [
                {
                  lane: "instrument",
                  status: "completed",
                  payload: {
                    name: "Apple Inc.",
                    exchange: "NASDAQ",
                    url: "https://example.com/aapl",
                  },
                  error_message: null,
                },
                {
                  lane: "quote",
                  status: "completed",
                  payload: { price: 200, retrieved_at: "2026-01-01" },
                  error_message: null,
                },
                {
                  lane: "peers",
                  status: "completed",
                  payload: { selection_rule: "same industry", symbols: ["MSFT"] },
                  error_message: null,
                },
              ]
            : { id: "test", ticker: "AAPL", status: "completed", correlation_id: "correlation" },
      }),
    );
    renderApp("/runs/test");
    await waitFor(() => expect(screen.getByRole("heading", { name: "AAPL" })).toBeInTheDocument());
    expect(screen.getByText("Apple Inc.")).toBeInTheDocument();
    expect(screen.getByText(/selection rule: same industry/i)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/add peer symbol/i), { target: { value: "GOOG" } });
    fireEvent.click(screen.getByRole("button", { name: /add peer/i }));
    expect(screen.getByRole("button", { name: "GOOG ×" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /instrument/i }));
    expect(screen.getByRole("dialog")).toHaveTextContent("https://example.com/aapl");
  });
  it("renders report findings with exact evidence links", async () => {
    fetchMock.mockImplementation((path: string) =>
      Promise.resolve({
        ok: true,
        json: async () =>
          path.endsWith("/snapshot")
            ? []
            : path.endsWith("/reports/latest")
              ? {
                  id: "report",
                  run_id: "test",
                  version: 1,
                  as_of: "2026-09-04T00:00:00Z",
                  model_configuration: { composer: "verified-pipeline-v2" },
                  decision_brief: ["Revenue evidence is available."],
                  sections: [
                    {
                      title: "Fundamentals",
                      findings: [
                        { summary: "Revenue evidence is available.", evidence_ids: ["evidence-1"] },
                      ],
                    },
                  ],
                  evidence_links: { "evidence-1": "https://www.sec.gov/example" },
                }
              : { id: "test", ticker: "AAPL", status: "completed", correlation_id: "correlation" },
      }),
    );
    renderApp("/runs/test");
    expect(await screen.findByRole("heading", { name: "Decision brief" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Source 1" })).toHaveAttribute(
      "href",
      "https://www.sec.gov/example",
    );
    expect(screen.getByRole("link", { name: "evidence-1" })).toHaveAttribute(
      "href",
      "https://www.sec.gov/example",
    );
  });
  it("uses ETF fields instead of corporate earnings fields", async () => {
    fetchMock.mockImplementation((path: string) =>
      Promise.resolve({
        ok: true,
        json: async () =>
          path.endsWith("/snapshot")
            ? [
                {
                  lane: "etf",
                  status: "completed",
                  payload: {
                    expense_ratio: "0.09%",
                    top_ten_weight: "35%",
                    tracking_difference: "-0.1%",
                  },
                  error_message: null,
                },
              ]
            : {
                id: "etf",
                ticker: "SPY",
                asset_type: "etf",
                status: "completed",
                correlation_id: "correlation",
              },
      }),
    );
    renderApp("/runs/etf");
    expect(await screen.findByText("ETF composition")).toBeInTheDocument();
    expect(screen.queryByText("Financial trends")).not.toBeInTheDocument();
    expect(screen.queryByText("Earnings and expectations")).not.toBeInTheDocument();
  });
  it.each(["failed", "cancelled"])("offers retry for a %s run", async (status) => {
    fetchMock.mockResolvedValue({
      ok: true,
      json: async () => ({ id: "test", ticker: "AAPL", status, correlation_id: "correlation" }),
    });
    renderApp("/runs/test");
    expect(await screen.findByRole("button", { name: /retry research/i })).toBeInTheDocument();
  });
  it("shows a reconnecting state when the progress stream disconnects", async () => {
    fetchMock.mockResolvedValue({
      ok: true,
      json: async () => ({
        id: "test",
        ticker: "AAPL",
        status: "running",
        correlation_id: "correlation",
      }),
    });
    renderApp("/runs/test");
    await screen.findByRole("heading", { name: "AAPL" });
    FakeEventSource.instances[0].onerror?.();
    expect(await screen.findByText(/reconnecting to progress/i)).toBeInTheDocument();
  });
});
