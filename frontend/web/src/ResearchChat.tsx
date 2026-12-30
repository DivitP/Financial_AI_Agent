import { Icon } from "./Icon";
import { safeExternalUrl } from "./security";
import { FormEvent, useEffect, useId, useRef, useState } from "react";

type Citation = {
  url: string;
  evidence_id: string;
  section: string;
  excerpt: string;
  published_at: string;
  retrieved_at?: string;
  provider?: string;
  period?: string;
  kind?: string;
};
type Claim = { text: string; citation: Citation };
type Turn = {
  id: number;
  question: string;
  answer: {
    status: string;
    message: string;
    claims: Claim[];
    as_of?: string;
    warnings?: string[];
    inference?: {
      provider: string;
      model: string;
      input_tokens: number | null;
      output_tokens: number | null;
      prompt_bytes: number;
      passages: number;
    };
    filters?: { kind?: string; period_end?: string; hybrid: boolean };
  };
};

export function ResearchChat({ runId }: { runId: string }) {
  const [history, setHistory] = useState<Turn[]>([]);
  const [question, setQuestion] = useState("");
  const [pending, setPending] = useState(false);
  const [partial, setPartial] = useState<Claim[]>([]);
  const [error, setError] = useState("");
  const questionInput = useRef<HTMLTextAreaElement>(null);
  useEffect(() => {
    const controller = new AbortController();
    fetch(`/api/v1/research-runs/${runId}/qa`, { signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) throw Error();
        return response.json();
      })
      .then((data) => {
        if (Array.isArray(data))
          setHistory((current) => [
            ...data,
            ...current.filter((turn) => !data.some((saved) => saved.id === turn.id)),
          ]);
      })
      .catch(() => {
        if (!controller.signal.aborted) setError("Conversation history is unavailable.");
      });
    return () => controller.abort();
  }, [runId]);
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (pending || question.trim().length < 3) return;
    const form = new FormData(event.currentTarget as HTMLFormElement);
    const cutoff = form.get("cutoff");
    const asOf = cutoff ? new Date(String(cutoff) + "Z") : undefined;
    if (asOf && (!Number.isFinite(asOf.valueOf()) || asOf.valueOf() > Date.now())) {
      setError("Choose an evidence cutoff at or before the current UTC time.");
      return;
    }
    const searchOnly =
      (event.nativeEvent as SubmitEvent).submitter?.getAttribute("value") === "search";
    setPending(true);
    setPartial([]);
    setError("");
    try {
      const response = await fetch(`/api/v1/research-runs/${runId}/qa`, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Requested-With": "FinancialAI" },
        body: JSON.stringify({
          question,
          kind: form.get("kind") || undefined,
          period_end: form.get("period") || undefined,
          as_of: asOf?.toISOString(),
          hybrid: form.has("hybrid"),
          passages_only: searchOnly,
        }),
      });
      if (!response.ok) {
        const failure = await response.json().catch(() => null);
        throw Error(
          failure?.error?.message ??
            "The answer could not be verified or the service is unavailable.",
        );
      }
      if (!response.body) throw Error("The answer stream is unavailable.");
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      let complete = false;
      while (true) {
        const { value, done } = await reader.read();
        buffer += decoder.decode(value, { stream: !done });
        let boundary;
        while ((boundary = buffer.indexOf("\n\n")) >= 0) {
          const frame = buffer.slice(0, boundary);
          buffer = buffer.slice(boundary + 2);
          const data = frame
            .split("\n")
            .find((line) => line.startsWith("data: "))
            ?.slice(6);
          if (!data) continue;
          if (frame.startsWith("event: claim"))
            setPartial((items) => [...items, JSON.parse(data) as Claim]);
          if (frame.startsWith("event: complete")) {
            const turn = JSON.parse(data) as Turn;
            setHistory((items) => [...items.filter((item) => item.id !== turn.id), turn]);
            setPartial([]);
            setQuestion("");
            complete = true;
          }
        }
        if (done) break;
      }
      if (!complete) throw Error("Answer stream was interrupted. Reload to recover saved history.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Question failed.");
      setPartial([]);
    } finally {
      setPending(false);
    }
  }
  return (
    <section className="card" aria-label="Research chat">
      <h2>
        <Icon name="chat" />
        Ask about this research
      </h2>
      <div className="actions">
        {["What are the revenue risks?", "What changed in management guidance?"].map((text) => (
          <button
            className="secondary"
            key={text}
            disabled={pending}
            onClick={() => {
              setQuestion(text);
              questionInput.current?.focus();
            }}
          >
            {text}
          </button>
        ))}
      </div>
      {history.map((turn) => (
        <article key={turn.id}>
          <h3>{turn.question}</h3>
          {turn.answer.filters && (
            <small>
              {[
                turn.answer.filters.hybrid ? "Hybrid requested" : "Keyword search",
                turn.answer.filters.kind,
                turn.answer.filters.period_end && "Period ending " + turn.answer.filters.period_end,
                "Evidence through " + turn.answer.as_of,
              ]
                .filter(Boolean)
                .join(" · ")}
            </small>
          )}
          <p>{turn.answer.message}</p>
          {turn.answer.inference && (
            <details>
              <summary>Model usage</summary>
              <p>
                {turn.answer.inference.provider} · {turn.answer.inference.model}
              </p>
              <p>
                {turn.answer.inference.passages} passages · {turn.answer.inference.prompt_bytes}{" "}
                prompt bytes
              </p>
              <p>
                Input tokens {turn.answer.inference.input_tokens ?? "unreported"} · Output tokens{" "}
                {turn.answer.inference.output_tokens ?? "unreported"}
              </p>
            </details>
          )}
          {turn.answer.warnings?.map((w) => (
            <p key={w}>{w}</p>
          ))}
          {turn.answer.claims.map((claim, i) => (
            <CitedClaim key={i} claim={claim} />
          ))}
        </article>
      ))}
      <div>
        {partial.map((claim, i) => (
          <CitedClaim key={i} claim={claim} />
        ))}
      </div>
      <p role="status" aria-atomic="true">
        {pending ? "Checking evidence…" : history.length ? "Saved results available above." : ""}
      </p>
      {error && <p role="alert">{error}</p>}
      <form className="chat-form" onSubmit={submit}>
        <label>
          Research question
          <textarea
            ref={questionInput}
            value={question}
            maxLength={1000}
            onChange={(e) => setQuestion(e.target.value)}
            readOnly={pending}
            aria-describedby="question-help"
          />
        </label>
        <small id="question-help">
          Enter at least 3 characters. Answers require supporting evidence.
        </small>
        <details>
          <summary>Evidence filters and search method</summary>
          <fieldset disabled={pending}>
            <legend>Limit this run’s evidence</legend>
            <label>
              Source type
              <select name="kind">
                <option value="">All sources</option>
                {["statement", "filing", "article", "quote", "instrument", "report", "release"].map(
                  (kind) => (
                    <option key={kind} value={kind}>
                      {kind}
                    </option>
                  ),
                )}
              </select>
            </label>
            <label>
              Reporting period end
              <input type="date" name="period" />
            </label>
            <label>
              Available by (UTC)
              <input type="datetime-local" name="cutoff" step="1" />
            </label>
            <small>
              Both publication and collection must precede or equal the cutoff. Period end requires
              an exact match.
            </small>
            <label>
              <input type="checkbox" name="hybrid" /> Include local vector matches (hybrid)
            </label>
          </fieldset>
        </details>
        <div className="actions">
          <button disabled={pending || question.trim().length < 3}>Ask question</button>
          <button
            className="secondary"
            value="search"
            disabled={pending || question.trim().length < 3}
          >
            Find passages without a model
          </button>
        </div>
      </form>
    </section>
  );
}

function CitedClaim({ claim }: { claim: Claim }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  const button = useRef<HTMLButtonElement>(null);
  const source = claim.citation;
  return (
    <div>
      <blockquote>{claim.text}</blockquote>
      <div
        onMouseEnter={() => setOpen(true)}
        onMouseLeave={(e) => {
          if (!e.currentTarget.contains(document.activeElement)) setOpen(false);
        }}
        onKeyDown={(e) => {
          if (e.key === "Escape" && open) {
            e.preventDefault();
            setOpen(false);
            button.current?.focus();
          }
        }}
      >
        <button
          ref={button}
          className="secondary"
          aria-expanded={open}
          aria-controls={id}
          onClick={() => setOpen(!open)}
        >
          Source: {source.section}
        </button>
        <aside id={id} hidden={!open}>
          <p>{source.excerpt}</p>
          <small>
            {[
              source.provider,
              source.kind,
              source.period,
              "Published " + source.published_at,
              source.retrieved_at && "Collected " + source.retrieved_at,
              source.evidence_id,
            ]
              .filter(Boolean)
              .join(" · ")}
          </small>
          <p>
            {/^https?:\/\//i.test(source.url) && (
              <a href={safeExternalUrl(source.url)} target="_blank" rel="noopener noreferrer">
                Open exact source
              </a>
            )}
          </p>
        </aside>
      </div>
    </div>
  );
}
