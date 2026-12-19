"use client";

import { useCallback, useEffect, useState } from "react";
import { GitDiff, WarningCircle } from "@phosphor-icons/react";
import { ClauseDiffViewer } from "@/components/ClauseDiffViewer";
import { fetchDiff, fetchTimeline } from "@/lib/api";
import type { DiffApiResponse, PolicyDocument } from "@/lib/types";

const RANGE_START_MS = Date.parse("2024-01-01T00:00:00Z");
const RANGE_END_MS = Date.parse("2027-06-30T00:00:00Z");
const RANGE_SPAN_MS = RANGE_END_MS - RANGE_START_MS;

function clampPct(iso: string | null): number {
  if (!iso) return 100;
  const ms = Date.parse(`${iso}T00:00:00Z`);
  if (Number.isNaN(ms)) return 100;
  return Math.max(0, Math.min(100, ((ms - RANGE_START_MS) / RANGE_SPAN_MS) * 100));
}

export default function TimelinePage() {
  const [docs, setDocs] = useState<PolicyDocument[]>([]);
  const [selectedSlug, setSelectedSlug] = useState<string>("");
  const [fromVer, setFromVer] = useState<string>("");
  const [toVer, setToVer] = useState<string>("");
  const [diffData, setDiffData] = useState<DiffApiResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [diffLoading, setDiffLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadDiff = useCallback(async (slug: string, vFrom: string, vTo: string) => {
    if (!slug || !vFrom || !vTo) return;
    setDiffLoading(true);
    setError(null);
    try {
      const resp = await fetchDiff({
        doc_slug: slug,
        from_version: vFrom,
        to_version: vTo,
      });
      setDiffData(resp);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to compute diff.");
    } finally {
      setDiffLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    fetchTimeline()
      .then((res) => {
        if (!active) return;
        setDocs(res.documents);
        if (res.documents.length > 0) {
          const first = res.documents[0];
          const vStart = first.versions[0]?.version_label ?? "v1";
          const vEnd = first.versions[first.versions.length - 1]?.version_label ?? vStart;
          setSelectedSlug(first.doc_slug);
          setFromVer(vStart);
          setToVer(vEnd);
          void loadDiff(first.doc_slug, vStart, vEnd);
        }
      })
      .catch((err) => {
        if (active) setError(err instanceof Error ? err.message : "Failed to load timeline.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [loadDiff]);

  const selectedDoc = docs.find((d) => d.doc_slug === selectedSlug) ?? null;

  const handleSelectDoc = (doc: PolicyDocument) => {
    const vStart = doc.versions[0]?.version_label ?? "v1";
    const vEnd = doc.versions[doc.versions.length - 1]?.version_label ?? vStart;
    setSelectedSlug(doc.doc_slug);
    setFromVer(vStart);
    setToVer(vEnd);
    void loadDiff(doc.doc_slug, vStart, vEnd);
  };

  return (
    <div className="space-y-6">
      <section className="space-y-2 pt-2">
        <h1 className="font-serif text-[clamp(1.65rem,3vw,2.35rem)] font-semibold leading-tight tracking-tight text-[var(--ink)]">
          Policy Evolution Timeline and Clause Diff
        </h1>
        <p className="max-w-[70ch] text-sm leading-relaxed text-[var(--ink-muted)]">
          Every bar represents a half-open{" "}
          <code className="rounded bg-[var(--paper-subtle)] px-1 py-0.5 font-mono text-[13px] text-[var(--ink)]">
            [valid_from, valid_to)
          </code>{" "}
          revision guaranteed non-overlapping by PostgreSQL GiST exclusion. Select any policy
          family and compare two revisions line by line.
        </p>
      </section>

      {error && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-lg border border-[var(--crimson-border)] bg-[var(--crimson-soft)] px-4 py-3 text-sm text-[var(--crimson)]"
        >
          <WarningCircle size={18} className="mt-0.5 shrink-0" aria-hidden="true" />
          <span>{error}</span>
        </div>
      )}

      {loading ? (
        <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-8 text-center text-sm text-[var(--ink-muted)]">
          Loading version timeline...
        </div>
      ) : (
        <>
          <section className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4 sm:p-5">
            <div className="mb-3 flex items-center justify-between font-mono text-[11px] tabular-nums text-[var(--ink-faint)]">
              <span>2024-01</span>
              <span className="hidden sm:inline">2025-01</span>
              <span>2026-01</span>
              <span>2027-06</span>
            </div>

            <div className="space-y-3">
              {docs.map((doc) => {
                const isSelected = doc.doc_slug === selectedSlug;
                return (
                  <button
                    key={doc.doc_slug}
                    type="button"
                    onClick={() => handleSelectDoc(doc)}
                    className={[
                      "block w-full cursor-pointer rounded-md border p-3 text-left transition-colors",
                      isSelected
                        ? "border-[var(--violet)] bg-[var(--violet-soft)]/40"
                        : "border-[var(--border)] bg-[var(--paper)] hover:border-[var(--border-strong)]",
                    ].join(" ")}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <span className="font-serif text-base font-semibold text-[var(--ink)]">
                          {doc.title}
                        </span>
                        <span className="ml-2 font-mono text-xs text-[var(--ink-faint)]">
                          {doc.doc_slug}
                        </span>
                      </div>
                      <span className="no-wrap-control font-mono text-[11px] tabular-nums text-[var(--ink-muted)]">
                        {doc.versions.length} revisions
                      </span>
                    </div>

                    <div className="relative mt-2.5 h-6 w-full overflow-hidden rounded bg-[var(--paper-subtle)]">
                      {doc.versions.map((ver, idx) => {
                        const left = clampPct(ver.valid_from);
                        const right = clampPct(ver.valid_to);
                        const width = Math.max(4, right - left);
                        const isOpen = ver.valid_to === null;
                        return (
                          <div
                            key={ver.id}
                            title={`${ver.version_label}: [${ver.valid_from}, ${ver.valid_to ?? "open"})`}
                            style={{ left: `${left}%`, width: `${width}%` }}
                            className={[
                              "absolute top-0 bottom-0 flex items-center justify-center border-r border-[var(--surface)] px-1 font-mono text-[10px] font-semibold tabular-nums",
                              isOpen
                                ? "bg-[var(--sage)] text-[var(--surface)]"
                                : idx % 2 === 0
                                  ? "bg-[#92400e] text-[var(--surface)]"
                                  : "bg-[#b45309] text-[var(--surface)]",
                            ].join(" ")}
                          >
                            <span className="truncate">{ver.version_label}</span>
                          </div>
                        );
                      })}
                    </div>
                  </button>
                );
              })}
            </div>
          </section>

          {selectedDoc && (
            <section className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-2">
                  <GitDiff size={20} className="text-[var(--violet)]" weight="duotone" aria-hidden="true" />
                  <h2 className="font-serif text-xl font-semibold text-[var(--ink)]">
                    {selectedDoc.title}
                  </h2>
                </div>

                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <label className="inline-flex items-center gap-1.5 font-mono text-[var(--ink-muted)]">
                    <span>From</span>
                    <select
                      value={fromVer}
                      onChange={(e) => {
                        const v = e.target.value;
                        setFromVer(v);
                        void loadDiff(selectedDoc.doc_slug, v, toVer);
                      }}
                      className="rounded border border-[var(--border-strong)] bg-[var(--surface)] px-2 py-1 font-mono text-xs text-[var(--ink)]"
                    >
                      {selectedDoc.versions.map((v) => (
                        <option
                          key={v.id}
                          value={v.version_label}
                          disabled={v.version_label === toVer}
                        >
                          {v.version_label} ({v.valid_from})
                        </option>
                      ))}
                    </select>
                  </label>

                  <label className="inline-flex items-center gap-1.5 font-mono text-[var(--ink-muted)]">
                    <span>To</span>
                    <select
                      value={toVer}
                      onChange={(e) => {
                        const v = e.target.value;
                        setToVer(v);
                        void loadDiff(selectedDoc.doc_slug, fromVer, v);
                      }}
                      className="rounded border border-[var(--border-strong)] bg-[var(--surface)] px-2 py-1 font-mono text-xs text-[var(--ink)]"
                    >
                      {selectedDoc.versions.map((v) => (
                        <option
                          key={v.id}
                          value={v.version_label}
                          disabled={v.version_label === fromVer}
                        >
                          {v.version_label} ({v.valid_from})
                        </option>
                      ))}
                    </select>
                  </label>
                </div>
              </div>

              {diffLoading ? (
                <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-6 text-center text-sm text-[var(--ink-muted)]">
                  Computing clause diff...
                </div>
              ) : (
                diffData && (
                  <ClauseDiffViewer docSlug={diffData.doc_slug} diff={diffData.diff} />
                )
              )}
            </section>
          )}
        </>
      )}
    </div>
  );
}
