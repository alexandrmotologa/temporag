"use client";

import type { PolicyChunkResult } from "@/lib/types";
import { ShieldSlash } from "@phosphor-icons/react";

interface SupersededPanelProps {
  asOfDate: string;
  chunks: PolicyChunkResult[];
}

export function SupersededPanel({ asOfDate, chunks }: SupersededPanelProps) {
  return (
    <section
      aria-label="Superseded and out-of-range chunks blocked"
      className="print-flat rounded-lg border border-[var(--amber-border)] bg-[var(--amber-soft)]/45 p-4 sm:p-5"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <ShieldSlash size={18} className="text-[var(--amber)]" weight="duotone" aria-hidden="true" />
          <h3 className="font-serif text-lg font-semibold text-[var(--ink)]">
            Suppressed Out-of-Range Chunks
          </h3>
        </div>
        <span className="no-wrap-control rounded border border-[var(--amber-border)] bg-[var(--surface)] px-2 py-0.5 font-mono text-xs font-semibold tabular-nums text-[var(--amber)]">
          {chunks.length} blocked
        </span>
      </div>

      <p className="mt-1.5 text-xs text-[var(--ink-muted)]">
        High-similarity passages excluded by{" "}
        <code className="font-mono text-[var(--ink)]">valid_period @&gt; &apos;{asOfDate}&apos;</code>{" "}
        because they expired before or take effect after the target date.
      </p>

      {chunks.length === 0 ? (
        <p className="mt-4 text-sm text-[var(--ink-muted)]">
          No superseded or future-dated passages conflicted with this query.
        </p>
      ) : (
        <ul className="mt-4 space-y-3">
          {chunks.map((chunk) => {
            const isFuture = chunk.valid_from > asOfDate;
            const rangeText = `[${chunk.valid_from}, ${chunk.valid_to ?? "open"})`;
            return (
              <li
                key={chunk.chunk_id}
                className="rounded-md border border-[var(--amber-border)] bg-[var(--surface)] p-3"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="no-wrap-control rounded bg-[var(--paper-subtle)] px-1.5 py-0.5 font-mono text-[11px] font-semibold text-[var(--ink)]">
                      {chunk.doc_slug}
                    </span>
                    <span className="no-wrap-control rounded bg-[var(--amber-soft)] px-1.5 py-0.5 font-mono text-[11px] font-semibold text-[var(--amber)]">
                      {chunk.version_label}
                    </span>
                    <span className="no-wrap-control font-mono text-[11px] tabular-nums text-[var(--ink-faint)]">
                      {isFuture ? "future-dated" : "expired"}
                    </span>
                  </div>
                  <span className="no-wrap-control font-mono text-[11px] tabular-nums text-[var(--ink-muted)]">
                    cos {chunk.cosine_sim.toFixed(3)}
                  </span>
                </div>

                <p className="mt-1.5 font-mono text-[11px] tabular-nums text-[var(--amber)]">
                  {rangeText}
                </p>
                <p className="mt-1 text-xs font-medium text-[var(--ink)]">
                  {chunk.section_heading}
                </p>
                <p className="mt-1 line-clamp-3 font-serif text-[13px] leading-relaxed text-[var(--ink-muted)]">
                  {chunk.content}
                </p>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
