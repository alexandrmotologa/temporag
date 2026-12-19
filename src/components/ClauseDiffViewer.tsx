"use client";

import { useState } from "react";
import type { ClauseDiffPayload, DiffRow } from "@/lib/types";
import { exportDiffCsv } from "@/lib/export";
import { DownloadSimple } from "@phosphor-icons/react";

interface ClauseDiffViewerProps {
  docSlug: string;
  diff: ClauseDiffPayload;
  compact?: boolean;
}

function renderTokens(tokens: { text: string; kind: "equal" | "added" | "removed" }[]) {
  return tokens.map((tok, i) => {
    if (tok.kind === "added") {
      return (
        <mark
          key={i}
          className="rounded-[2px] bg-[#bbf7d0] px-0.5 text-[#14532d]"
        >
          {tok.text}
        </mark>
      );
    }
    if (tok.kind === "removed") {
      return (
        <mark
          key={i}
          className="rounded-[2px] bg-[#fecaca] px-0.5 text-[#7f1d1d] line-through"
        >
          {tok.text}
        </mark>
      );
    }
    return <span key={i}>{tok.text}</span>;
  });
}

function rowBg(op: DiffRow["op"]): string {
  if (op === "insert") return "bg-[var(--sage-soft)]";
  if (op === "delete") return "bg-[var(--crimson-soft)]";
  if (op === "replace") return "bg-[var(--amber-soft)]/70";
  return "bg-transparent";
}

export function ClauseDiffViewer({ docSlug, diff, compact = false }: ClauseDiffViewerProps) {
  const [viewMode, setViewMode] = useState<"split" | "unified">("unified");
  const [changesOnly, setChangesOnly] = useState(compact);

  const visibleRows = changesOnly ? diff.rows.filter((r) => r.op !== "equal") : diff.rows;

  return (
    <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)]">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border)] px-4 py-3">
        <div className="flex flex-wrap items-center gap-2">
          <span className="no-wrap-control rounded border border-[var(--violet-border)] bg-[var(--violet-soft)] px-2 py-0.5 font-mono text-xs font-semibold tabular-nums text-[var(--violet)]">
            {diff.from_label} -&gt; {diff.to_label}
          </span>
          <span className="no-wrap-control font-mono text-xs tabular-nums text-[var(--sage)]">
            +{diff.stats.added} added
          </span>
          <span className="no-wrap-control font-mono text-xs tabular-nums text-[var(--amber)]">
            ~{diff.stats.modified} modified
          </span>
          <span className="no-wrap-control font-mono text-xs tabular-nums text-[var(--crimson)]">
            -{diff.stats.removed} removed
          </span>
        </div>

        <div className="no-print flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setChangesOnly((prev) => !prev)}
            className={[
              "no-wrap-control cursor-pointer rounded-md border px-2.5 py-1 text-xs font-medium transition-colors",
              changesOnly
                ? "border-[var(--violet)] bg-[var(--violet-soft)] text-[var(--violet)]"
                : "border-[var(--border)] bg-[var(--paper)] text-[var(--ink-muted)] hover:text-[var(--ink)]",
            ].join(" ")}
          >
            {changesOnly ? "Changed only" : "Show all lines"}
          </button>

          <div className="inline-flex rounded-md border border-[var(--border)] bg-[var(--paper)] p-0.5">
            <button
              type="button"
              onClick={() => setViewMode("unified")}
              className={[
                "no-wrap-control cursor-pointer rounded px-2 py-0.5 text-xs font-medium",
                viewMode === "unified"
                  ? "bg-[var(--surface)] text-[var(--ink)] shadow-xs"
                  : "text-[var(--ink-muted)]",
              ].join(" ")}
            >
              Unified
            </button>
            <button
              type="button"
              onClick={() => setViewMode("split")}
              className={[
                "no-wrap-control cursor-pointer rounded px-2 py-0.5 text-xs font-medium",
                viewMode === "split"
                  ? "bg-[var(--surface)] text-[var(--ink)] shadow-xs"
                  : "text-[var(--ink-muted)]",
              ].join(" ")}
            >
              Split
            </button>
          </div>

          <button
            type="button"
            onClick={() => exportDiffCsv(docSlug, diff)}
            className="no-wrap-control inline-flex cursor-pointer items-center gap-1 rounded-md border border-[var(--border)] bg-[var(--paper)] px-2.5 py-1 text-xs font-medium text-[var(--ink-muted)] hover:text-[var(--ink)]"
          >
            <DownloadSimple size={14} aria-hidden="true" />
            <span>CSV</span>
          </button>
        </div>
      </div>

      {visibleRows.length === 0 ? (
        <div className="p-6 text-center text-sm text-[var(--ink-muted)]">
          No textual differences detected between these two versions.
        </div>
      ) : viewMode === "unified" ? (
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-left font-mono text-xs">
            <thead>
              <tr className="border-b border-[var(--border)] bg-[var(--paper-subtle)] text-[11px] text-[var(--ink-faint)]">
                <th className="w-10 px-2 py-1.5 text-right font-normal">Old</th>
                <th className="w-10 px-2 py-1.5 text-right font-normal">New</th>
                <th className="w-6 px-1 py-1.5 text-center font-normal">
                  <span className="sr-only">Change</span>
                </th>
                <th className="px-3 py-1.5 font-normal">Clause Text</th>
              </tr>
            </thead>
            <tbody>
              {visibleRows.map((row, idx) => {
                const isReplace = row.op === "replace";
                return isReplace ? (
                  <tr key={idx} className="border-b border-[var(--border)]/60">
                    <td colSpan={4} className="p-0">
                      <div className="grid grid-cols-[2.5rem_2.5rem_1.5rem_1fr] bg-[var(--crimson-soft)]/70">
                        <span className="px-2 py-1 text-right tabular-nums text-[var(--ink-faint)]">
                          {row.old_line_no ?? ""}
                        </span>
                        <span className="px-2 py-1 text-right tabular-nums text-[var(--ink-faint)]" />
                        <span className="px-1 py-1 text-center font-bold text-[var(--crimson)]">-</span>
                        <span className="px-3 py-1 whitespace-pre-wrap break-words text-[var(--ink)]">
                          {renderTokens(row.old_tokens)}
                        </span>
                      </div>
                      <div className="grid grid-cols-[2.5rem_2.5rem_1.5rem_1fr] bg-[var(--sage-soft)]/80">
                        <span className="px-2 py-1 text-right tabular-nums text-[var(--ink-faint)]" />
                        <span className="px-2 py-1 text-right tabular-nums text-[var(--ink-faint)]">
                          {row.new_line_no ?? ""}
                        </span>
                        <span className="px-1 py-1 text-center font-bold text-[var(--sage)]">+</span>
                        <span className="px-3 py-1 whitespace-pre-wrap break-words text-[var(--ink)]">
                          {renderTokens(row.new_tokens)}
                        </span>
                      </div>
                    </td>
                  </tr>
                ) : (
                  <tr key={idx} className={`border-b border-[var(--border)]/60 ${rowBg(row.op)}`}>
                    <td className="px-2 py-1 text-right align-top tabular-nums text-[var(--ink-faint)]">
                      {row.old_line_no ?? ""}
                    </td>
                    <td className="px-2 py-1 text-right align-top tabular-nums text-[var(--ink-faint)]">
                      {row.new_line_no ?? ""}
                    </td>
                    <td className="px-1 py-1 text-center align-top font-bold text-[var(--ink-muted)]">
                      {row.op === "insert" ? "+" : row.op === "delete" ? "-" : " "}
                    </td>
                    <td className="px-3 py-1 whitespace-pre-wrap break-words text-[var(--ink)]">
                      {row.op === "insert"
                        ? renderTokens(row.new_tokens)
                        : row.op === "delete"
                          ? renderTokens(row.old_tokens)
                          : row.new_text || "\u00a0"}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[640px] border-collapse text-left font-mono text-xs">
            <thead>
              <tr className="border-b border-[var(--border)] bg-[var(--paper-subtle)] text-[11px] text-[var(--ink-faint)]">
                <th className="w-10 px-2 py-1.5 text-right font-normal">#</th>
                <th className="w-1/2 border-r border-[var(--border)] px-3 py-1.5 font-normal">
                  {diff.from_label}
                </th>
                <th className="w-10 px-2 py-1.5 text-right font-normal">#</th>
                <th className="w-1/2 px-3 py-1.5 font-normal">{diff.to_label}</th>
              </tr>
            </thead>
            <tbody>
              {visibleRows.map((row, idx) => (
                <tr key={idx} className="border-b border-[var(--border)]/60">
                  <td className="bg-[var(--paper-subtle)]/50 px-2 py-1 text-right align-top tabular-nums text-[var(--ink-faint)]">
                    {row.old_line_no ?? ""}
                  </td>
                  <td
                    className={[
                      "border-r border-[var(--border)] px-3 py-1 align-top whitespace-pre-wrap break-words",
                      row.op === "delete" || row.op === "replace"
                        ? "bg-[var(--crimson-soft)]/70"
                        : "",
                    ].join(" ")}
                  >
                    {row.old_tokens.length > 0 ? renderTokens(row.old_tokens) : "\u00a0"}
                  </td>
                  <td className="bg-[var(--paper-subtle)]/50 px-2 py-1 text-right align-top tabular-nums text-[var(--ink-faint)]">
                    {row.new_line_no ?? ""}
                  </td>
                  <td
                    className={[
                      "px-3 py-1 align-top whitespace-pre-wrap break-words",
                      row.op === "insert" || row.op === "replace"
                        ? "bg-[var(--sage-soft)]/80"
                        : "",
                    ].join(" ")}
                  >
                    {row.new_tokens.length > 0 ? renderTokens(row.new_tokens) : "\u00a0"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
