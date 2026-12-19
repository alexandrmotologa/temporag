"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  CheckCircle,
  DownloadSimple,
  MagnifyingGlass,
  Printer,
  Scales,
  WarningCircle,
} from "@phosphor-icons/react";
import { DateScrubber } from "@/components/DateScrubber";
import { SupersededPanel } from "@/components/SupersededPanel";
import { ClauseDiffViewer } from "@/components/ClauseDiffViewer";
import { fetchHealth, runQuery } from "@/lib/api";
import { exportQueryAuditCsv } from "@/lib/export";
import type { QueryResponse } from "@/lib/types";

const EXAMPLE_QUERIES = [
  {
    label: "Warranty & API Cap",
    text: "What is our standard hardware warranty and API rate cap?",
  },
  {
    label: "SLA & Sev-1 Response",
    text: "What is our enterprise SLA uptime guarantee and Sev-1 response time?",
  },
  {
    label: "Refund Window",
    text: "What are the SaaS pricing tiers and annual refund window?",
  },
  {
    label: "Compare 2024 vs 2026",
    text: "Compare 2024 vs 2026 hardware warranty and API rate cap",
  },
];

export default function HomePage() {
  const initialToday = new Date().toISOString().slice(0, 10);
  const [question, setQuestion] = useState(EXAMPLE_QUERIES[0].text);
  const [asOfDate, setAsOfDate] = useState(initialToday);
  const [compareNaive, setCompareNaive] = useState(true);
  const [alpha, setAlpha] = useState(0.8);
  const [halfLifeDays, setHalfLifeDays] = useState(365);
  const [knownAt, setKnownAt] = useState("");
  const [storageBackend, setStorageBackend] = useState<string>("");
  const [result, setResult] = useState<QueryResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showSql, setShowSql] = useState(false);
  const mountedRef = useRef(false);

  const executeQuery = useCallback(
    async (opts?: {
      overrideQuestion?: string;
      overrideDate?: string;
      ignoreTextAnchor?: boolean;
      overrideKnownAt?: string;
    }) => {
      const q = (opts?.overrideQuestion ?? question).trim();
      const targetDate = opts?.overrideDate ?? asOfDate;
      const effectiveKnownAt = opts?.overrideKnownAt !== undefined ? opts.overrideKnownAt : knownAt;
      if (q.length < 2) {
        setError("Enter at least 2 characters to search the bi-temporal archive.");
        return;
      }

      setLoading(true);
      setError(null);
      try {
        const res = await runQuery({
          question: q,
          as_of_date: targetDate,
          ignore_text_anchor: opts?.ignoreTextAnchor ?? false,
          compare_naive: compareNaive,
          alpha,
          half_life_days: halfLifeDays,
          known_at: effectiveKnownAt.trim() ? new Date(effectiveKnownAt).toISOString() : null,
        });
        setResult(res);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Query failed.");
      } finally {
        setLoading(false);
      }
    },
    [question, asOfDate, compareNaive, alpha, halfLifeDays, knownAt],
  );

  useEffect(() => {
    fetchHealth()
      .then((h) => {
        setStorageBackend(h.storage_backend);
        if (/^\d{4}-\d{2}-\d{2}$/.test(h.today)) {
          setAsOfDate(h.today);
          void executeQuery({
            overrideQuestion: EXAMPLE_QUERIES[0].text,
            overrideDate: h.today,
          });
          return;
        }
        void executeQuery({ overrideQuestion: EXAMPLE_QUERIES[0].text });
      })
      .catch(() => {
        void executeQuery({ overrideQuestion: EXAMPLE_QUERIES[0].text });
      });
    // Initial archival load only
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Re-run query automatically (debounced) when scoring/comparison controls change
  useEffect(() => {
    if (!mountedRef.current) {
      mountedRef.current = true;
      return;
    }
    const timer = window.setTimeout(() => {
      void executeQuery();
    }, 220);
    return () => window.clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [compareNaive, alpha, halfLifeDays, knownAt]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    void executeQuery();
  };

  return (
    <div className="space-y-6">
      {/* Compact Archival Heading */}
      <section className="space-y-2 pt-2">
        <h1 className="font-serif text-[clamp(1.75rem,3.4vw,2.6rem)] font-semibold leading-tight tracking-tight text-[var(--ink)]">
          Query policy truth on any calendar date.
        </h1>
        <p className="max-w-[70ch] text-sm leading-relaxed text-[var(--ink-muted)] sm:text-[15px]">
          Every vector chunk carries a non-overlapping PostgreSQL{" "}
          <code className="rounded bg-[var(--paper-subtle)] px-1 py-0.5 font-mono text-[13px] text-[var(--ink)]">
            daterange
          </code>{" "}
          interval enforced by GiST exclusion. Scrub backward to inspect historical revisions or
          compare against naive cosine retrieval to see which expired clauses were blocked.
        </p>
      </section>

      {/* Query Composer */}
      <form
        onSubmit={handleSubmit}
        className="no-print rounded-lg border border-[var(--border-strong)] bg-[var(--surface)] p-4 shadow-[0_1px_4px_rgba(28,25,23,0.04)] sm:p-5"
      >
        <div className="flex flex-col gap-3 sm:flex-row sm:items-stretch">
          <div className="relative flex-1">
            <MagnifyingGlass
              size={18}
              className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[var(--ink-faint)]"
              aria-hidden="true"
            />
            <label htmlFor="temporal-question" className="sr-only">
              Ask a temporal policy question
            </label>
            <input
              id="temporal-question"
              type="text"
              maxLength={600}
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="Ask about SLA uptime, warranty, pricing, or type 'Compare 2024 vs 2026'..."
              className="w-full rounded-md border border-[var(--border)] bg-[var(--paper)] py-2.5 pl-10 pr-3 text-sm text-[var(--ink)] placeholder:text-[var(--ink-faint)]"
            />
          </div>

          <button
            type="submit"
            disabled={loading}
            className="no-wrap-control inline-flex cursor-pointer items-center justify-center gap-2 rounded-md bg-[var(--ink)] px-5 py-2.5 text-sm font-medium text-[var(--paper)] transition-colors hover:bg-[#34302d] disabled:opacity-60"
          >
            {loading ? "Querying..." : "Run Query"}
          </button>
        </div>

        <div className="mt-3 flex flex-wrap items-center gap-2">
          {EXAMPLE_QUERIES.map((ex) => (
            <button
              key={ex.label}
              type="button"
              disabled={loading}
              onClick={() => {
                setQuestion(ex.text);
                void executeQuery({ overrideQuestion: ex.text });
              }}
              className="no-wrap-control cursor-pointer rounded-md border border-[var(--border)] bg-[var(--paper-subtle)] px-2.5 py-1 text-xs font-medium text-[var(--ink-muted)] transition-colors hover:border-[var(--border-strong)] hover:text-[var(--ink)]"
            >
              {ex.label}
            </button>
          ))}
        </div>

        {/* Scoring and comparison controls */}
        <div className="mt-4 flex flex-wrap items-center gap-x-5 gap-y-2 border-t border-[var(--border)] pt-3 text-xs text-[var(--ink-muted)]">
          <label className="inline-flex cursor-pointer items-center gap-2 font-medium text-[var(--ink)]">
            <input
              type="checkbox"
              checked={compareNaive}
              onChange={(e) => setCompareNaive(e.target.checked)}
              className="h-4 w-4 accent-[var(--violet)]"
            />
            <span>Compare Naive vs Temporal SQL</span>
          </label>

          <label className="inline-flex items-center gap-2 font-mono tabular-nums">
            <span>alpha {alpha.toFixed(2)}</span>
            <input
              type="range"
              min={0.5}
              max={0.95}
              step={0.05}
              value={alpha}
              onChange={(e) => setAlpha(Number(e.target.value))}
              aria-label="Semantic weight alpha"
              className="w-20 accent-[var(--ink)]"
            />
          </label>

          <label className="inline-flex items-center gap-2 font-mono tabular-nums">
            <span>half-life</span>
            <select
              value={halfLifeDays}
              onChange={(e) => setHalfLifeDays(Number(e.target.value))}
              aria-label="Recency decay half-life in days"
              className="rounded border border-[var(--border)] bg-[var(--paper)] px-1.5 py-0.5 font-mono text-xs text-[var(--ink)]"
            >
              <option value={90}>90d</option>
              <option value={180}>180d</option>
              <option value={365}>365d</option>
              <option value={730}>730d</option>
            </select>
          </label>

          <label className="inline-flex items-center gap-2 font-mono tabular-nums">
            <span>recorded &lt;=</span>
            <input
              type="datetime-local"
              value={knownAt}
              onChange={(e) => setKnownAt(e.target.value)}
              aria-label="Transaction time cutoff"
              className="rounded border border-[var(--border)] bg-[var(--paper)] px-1.5 py-0.5 font-mono text-xs text-[var(--ink)]"
            />
          </label>
          {knownAt && (
            <button
              type="button"
              onClick={() => {
                setKnownAt("");
                void executeQuery({ overrideKnownAt: "" });
              }}
              className="no-wrap-control cursor-pointer rounded border border-[var(--border)] bg-[var(--paper-subtle)] px-2 py-0.5 font-mono text-[11px] text-[var(--ink-muted)] hover:text-[var(--ink)]"
            >
              Clear
            </button>
          )}
        </div>
      </form>

      {/* Horizontal As-Of Date Scrubber */}
      <DateScrubber
        value={asOfDate}
        disabled={loading}
        onChange={setAsOfDate}
        onCommit={(nextDate) =>
          void executeQuery({ overrideDate: nextDate, ignoreTextAnchor: true })
        }
      />

      {result && result.anchor.scrubber_overridden && (
        <div
          role="status"
          className="no-print flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[var(--violet-border)] bg-[var(--violet-soft)]/70 px-4 py-2.5 text-xs text-[var(--ink)]"
        >
          <span>
            Date anchor in question (<strong className="font-mono">{result.as_of_date}</strong>)
            overrode scrubber date (<strong className="font-mono">{asOfDate}</strong>).
          </span>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setAsOfDate(result.as_of_date)}
              className="no-wrap-control cursor-pointer rounded border border-[var(--violet-border)] bg-[var(--surface)] px-2.5 py-1 font-medium text-[var(--violet)]"
            >
              Sync scrubber
            </button>
            <button
              type="button"
              onClick={() =>
                void executeQuery({ overrideDate: asOfDate, ignoreTextAnchor: true })
              }
              className="no-wrap-control cursor-pointer rounded bg-[var(--violet)] px-2.5 py-1 font-medium text-white"
            >
              Use scrubber date
            </button>
          </div>
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-lg border border-[var(--crimson-border)] bg-[var(--crimson-soft)] px-4 py-3 text-sm text-[var(--crimson)]"
        >
          <WarningCircle size={18} className="mt-0.5 shrink-0" aria-hidden="true" />
          <span>{error}</span>
        </div>
      )}

      {result && (
        <div className="ledger-enter space-y-6">
          {/* Status bar & export actions */}
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border)] pb-3">
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="no-wrap-control rounded border border-[var(--sage-border)] bg-[var(--sage-soft)] px-2 py-0.5 font-mono font-semibold tabular-nums text-[var(--sage)]">
                as_of {result.as_of_date}
              </span>
              <span className="no-wrap-control rounded border border-[var(--border)] bg-[var(--surface)] px-2 py-0.5 font-mono tabular-nums text-[var(--ink-muted)]">
                {result.anchor.source}
              </span>
              <span className="no-wrap-control rounded border border-[var(--border)] bg-[var(--surface)] px-2 py-0.5 font-mono tabular-nums text-[var(--ink-muted)]">
                {result.active_chunks.length} active
              </span>
              <span className="no-wrap-control rounded border border-[var(--amber-border)] bg-[var(--amber-soft)] px-2 py-0.5 font-mono tabular-nums text-[var(--amber)]">
                {result.suppressed_chunks.length} blocked
              </span>
              {compareNaive && (
                <span className="no-wrap-control rounded border border-[var(--crimson-border)] bg-[var(--crimson-soft)] px-2 py-0.5 font-mono tabular-nums text-[var(--crimson)]">
                  naive leaks: {result.naive_stale_leaks}/{result.naive_chunks.length}
                </span>
              )}
              <span className="no-wrap-control rounded border border-[var(--border)] bg-[var(--paper-subtle)] px-2 py-0.5 font-mono text-[11px] tabular-nums text-[var(--ink-muted)]">
                {storageBackend || "db"} · {result.workspace_id}
              </span>
            </div>

            <div className="no-print flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => setShowSql((prev) => !prev)}
                className="no-wrap-control cursor-pointer rounded-md border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1 font-mono text-xs text-[var(--ink-muted)] hover:text-[var(--ink)]"
              >
                {showSql ? "Hide SQL" : "Inspect SQL"}
              </button>
              <button
                type="button"
                onClick={() => exportQueryAuditCsv(result)}
                className="no-wrap-control inline-flex cursor-pointer items-center gap-1 rounded-md border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1 text-xs font-medium text-[var(--ink-muted)] hover:text-[var(--ink)]"
              >
                <DownloadSimple size={14} aria-hidden="true" />
                <span>Export CSV</span>
              </button>
              <button
                type="button"
                onClick={() => window.print()}
                className="no-wrap-control inline-flex cursor-pointer items-center gap-1 rounded-md border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1 text-xs font-medium text-[var(--ink-muted)] hover:text-[var(--ink)]"
              >
                <Printer size={14} aria-hidden="true" />
                <span>Print A4</span>
              </button>
            </div>
          </div>

          {showSql && (
            <pre className="overflow-x-auto rounded-lg border border-[var(--border-strong)] bg-[#1f1c19] p-4 font-mono text-xs leading-relaxed text-[#f5efe6]">
              {result.sql_preview}
            </pre>
          )}

          {/* Split View: Active Grounded Answer vs Suppressed Out-of-Range Chunks */}
          <div className="grid gap-6 lg:grid-cols-[minmax(0,1.45fr)_minmax(0,1fr)]">
            <section
              aria-label="Active grounded answer and evidence"
              className="print-flat rounded-lg border border-[var(--sage-border)] bg-[var(--surface)] p-4 sm:p-5"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <CheckCircle
                    size={18}
                    className="text-[var(--sage)]"
                    weight="duotone"
                    aria-hidden="true"
                  />
                  <h3 className="font-serif text-lg font-semibold text-[var(--ink)]">
                    Active Grounded Answer
                  </h3>
                </div>
                <span className="no-wrap-control rounded border border-[var(--border)] bg-[var(--paper-subtle)] px-2 py-0.5 font-mono text-[11px] text-[var(--ink-muted)]">
                  {result.synthesis.mode.replaceAll("_", " ")}
                </span>
              </div>

              <div className="mt-3 rounded-md border border-[var(--border)] bg-[var(--paper)] p-3.5 font-serif text-[15px] leading-relaxed text-[var(--ink)] whitespace-pre-line">
                {result.synthesis.answer}
              </div>

              {result.synthesis.citations.length > 0 && (
                <div className="mt-3 flex flex-wrap gap-1.5">
                  {result.synthesis.citations.map((cit) => (
                    <span
                      key={cit}
                      className="no-wrap-control rounded border border-[var(--sage-border)] bg-[var(--sage-soft)] px-2 py-0.5 font-mono text-[11px] tabular-nums text-[var(--sage)]"
                    >
                      {cit}
                    </span>
                  ))}
                </div>
              )}

              <h4 className="mt-5 font-mono text-[11px] font-semibold uppercase tracking-wide text-[var(--ink-faint)]">
                Retrieved Chunks Valid on {result.as_of_date}
              </h4>

              {result.active_chunks.length === 0 ? (
                <p className="mt-2 text-sm text-[var(--ink-muted)]">
                  No document version covers {result.as_of_date}. Try moving the scrubber to
                  2024-06-15, 2025-03-15, or 2026-12-19.
                </p>
              ) : (
                <ul className="mt-3 space-y-3">
                  {result.active_chunks.map((chunk) => (
                    <li
                      key={chunk.chunk_id}
                      className="rounded-md border border-[var(--border)] bg-[var(--paper)] p-3.5"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="no-wrap-control rounded bg-[var(--ink)] px-1.5 py-0.5 font-mono text-[11px] font-medium text-[var(--paper)]">
                            {chunk.doc_slug}
                          </span>
                          <span className="no-wrap-control rounded border border-[var(--sage-border)] bg-[var(--sage-soft)] px-1.5 py-0.5 font-mono text-[11px] font-semibold text-[var(--sage)]">
                            {chunk.version_label}
                          </span>
                          <span className="no-wrap-control font-mono text-[11px] tabular-nums text-[var(--ink-muted)]">
                            [{chunk.valid_from}, {chunk.valid_to ?? "open"})
                          </span>
                        </div>
                        <span className="no-wrap-control font-mono text-[11px] font-semibold tabular-nums text-[var(--ink)]">
                          score {chunk.combined_score.toFixed(3)}
                        </span>
                      </div>

                      <p className="mt-1.5 text-sm font-medium text-[var(--ink)]">
                        {chunk.section_heading}
                      </p>
                      <p className="mt-1 font-serif text-[14px] leading-relaxed text-[var(--ink-muted)]">
                        {chunk.content}
                      </p>

                      <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 font-mono text-[11px] tabular-nums text-[var(--ink-faint)]">
                        <span>cos {chunk.cosine_sim.toFixed(3)}</span>
                        <span>decay {chunk.recency_decay.toFixed(3)}</span>
                        <span>age {chunk.age_days}d</span>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <SupersededPanel
              asOfDate={result.as_of_date}
              chunks={result.suppressed_chunks}
            />
          </div>

          {/* Compare A vs B natural-language snapshot diff */}
          {result.compare && result.compare.diff && (
            <section className="space-y-3">
              <div className="flex flex-wrap items-center gap-2">
                <Scales size={18} className="text-[var(--violet)]" weight="duotone" aria-hidden="true" />
                <h3 className="font-serif text-xl font-semibold text-[var(--ink)]">
                  Snapshot Comparison: {result.compare.doc_title ?? result.compare.doc_slug}
                </h3>
                <span className="no-wrap-control font-mono text-xs tabular-nums text-[var(--ink-muted)]">
                  {result.compare.date_a} vs {result.compare.date_b}
                </span>
              </div>
              <ClauseDiffViewer
                docSlug={result.compare.doc_slug ?? "policy"}
                diff={result.compare.diff}
                compact
              />
            </section>
          )}

          {/* Naive vs Temporal Side-by-Side Proof */}
          {compareNaive && result.naive_chunks.length > 0 && (
            <section className="print-flat rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4 sm:p-5">
              <h3 className="font-serif text-lg font-semibold text-[var(--ink)]">
                Naive Cosine Retrieval Check (Temporal Guard Disabled)
              </h3>
              <p className="mt-1 text-xs text-[var(--ink-muted)]">
                Without <code className="font-mono text-[var(--ink)]">WHERE valid_period @&gt; DATE &apos;{result.as_of_date}&apos;</code>,
                pure vector similarity returned{" "}
                <strong className="font-semibold text-[var(--crimson)]">
                  {result.naive_stale_leaks} out-of-range chunk(s)
                </strong>{" "}
                inside the top {result.naive_chunks.length} results.
              </p>

              <div className="mt-3 overflow-x-auto">
                <table className="w-full min-w-[600px] border-collapse text-left text-xs">
                  <thead>
                    <tr className="border-b border-[var(--border)] bg-[var(--paper-subtle)] font-mono text-[11px] text-[var(--ink-faint)]">
                      <th className="px-3 py-2 font-normal">Status</th>
                      <th className="px-3 py-2 font-normal">Policy / Version</th>
                      <th className="px-3 py-2 font-normal">Valid Interval</th>
                      <th className="px-3 py-2 font-normal">Section</th>
                      <th className="px-3 py-2 text-right font-normal">Cosine</th>
                    </tr>
                  </thead>
                  <tbody>
                    {result.naive_chunks.map((c) => (
                      <tr key={c.chunk_id} className="border-b border-[var(--border)]/60">
                        <td className="px-3 py-2">
                          <span
                            className={[
                              "no-wrap-control rounded px-1.5 py-0.5 font-mono text-[11px] font-semibold",
                              c.is_active_on_date
                                ? "bg-[var(--sage-soft)] text-[var(--sage)]"
                                : "bg-[var(--crimson-soft)] text-[var(--crimson)]",
                            ].join(" ")}
                          >
                            {c.is_active_on_date ? "VALID" : "STALE LEAK"}
                          </span>
                        </td>
                        <td className="px-3 py-2 font-mono text-[var(--ink)]">
                          {c.doc_slug} {c.version_label}
                        </td>
                        <td className="px-3 py-2 font-mono tabular-nums text-[var(--ink-muted)]">
                          [{c.valid_from}, {c.valid_to ?? "open"})
                        </td>
                        <td className="px-3 py-2 text-[var(--ink)]">{c.section_heading}</td>
                        <td className="px-3 py-2 text-right font-mono tabular-nums text-[var(--ink)]">
                          {c.cosine_sim.toFixed(3)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}
        </div>
      )}
    </div>
  );
}
