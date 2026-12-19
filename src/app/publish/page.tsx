"use client";

import { useEffect, useState } from "react";
import { CheckCircle, Eye, ShieldCheck, UploadSimple, WarningCircle } from "@phosphor-icons/react";
import { ClauseDiffViewer } from "@/components/ClauseDiffViewer";
import { commitPublish, fetchTimeline, previewPublish } from "@/lib/api";
import type { PolicyDocument, PublishCommitResponse, PublishPreviewResponse } from "@/lib/types";

function computeNextEffectiveDate(latestValidFrom?: string): string {
  const todayIso = new Date().toISOString().slice(0, 10);
  const baseIso = latestValidFrom && latestValidFrom > todayIso ? latestValidFrom : todayIso;
  const dt = new Date(`${baseIso}T00:00:00Z`);
  dt.setUTCDate(dt.getUTCDate() + 1);
  return dt.toISOString().slice(0, 10);
}

export default function PublishPage() {
  const [docs, setDocs] = useState<PolicyDocument[]>([]);
  const [docSlug, setDocSlug] = useState("api-limits-warranty");
  const [title, setTitle] = useState("API Rate Caps and Hardware Warranty");
  const [category, setCategory] = useState("Product & Hardware");
  const [ownerTeam, setOwnerTeam] = useState("Infrastructure Engineering");
  const [effectiveDate, setEffectiveDate] = useState(() => computeNextEffectiveDate());
  const [authorName, setAuthorName] = useState("");
  const [summary, setSummary] = useState("Raised standard API cap to 1,000 RPM and added 48-month warranty option.");
  const [changeNote, setChangeNote] = useState("Scheduled FY2027 infrastructure capacity expansion.");
  const [bodyMarkdown, setBodyMarkdown] = useState("");
  const [confirmCutover, setConfirmCutover] = useState(false);

  const [preview, setPreview] = useState<PublishPreviewResponse | null>(null);
  const [committed, setCommitted] = useState<PublishCommitResponse | null>(null);
  const [loadingPreview, setLoadingPreview] = useState(false);
  const [committing, setCommitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchTimeline()
      .then((res) => {
        setDocs(res.documents);
        const match = res.documents.find((d) => d.doc_slug === "api-limits-warranty") ?? res.documents[0];
        if (match) {
          setDocSlug(match.doc_slug);
          setTitle(match.title);
          setCategory(match.category);
          setOwnerTeam(match.owner_team);
          const latest = match.versions[match.versions.length - 1];
          if (latest) {
            setBodyMarkdown(latest.body_markdown);
            setEffectiveDate(computeNextEffectiveDate(latest.valid_from));
          }
        }
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : "Failed to load policy families.");
      });
  }, []);

  const handleSelectExisting = (slug: string) => {
    setDocSlug(slug);
    setPreview(null);
    setCommitted(null);
    const match = docs.find((d) => d.doc_slug === slug);
    if (match) {
      setTitle(match.title);
      setCategory(match.category);
      setOwnerTeam(match.owner_team);
      const latest = match.versions[match.versions.length - 1];
      if (latest) {
        setBodyMarkdown(latest.body_markdown);
      }
    }
  };

  const handlePreview = async () => {
    setLoadingPreview(true);
    setError(null);
    setCommitted(null);
    setConfirmCutover(false);
    try {
      const res = await previewPublish({
        doc_slug: docSlug.trim(),
        title: title.trim(),
        category: category.trim(),
        owner_team: ownerTeam.trim(),
        effective_date: effectiveDate,
        summary: summary.trim(),
        change_note: changeNote.trim(),
        body_markdown: bodyMarkdown,
      });
      setPreview(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Cutover preview failed.");
    } finally {
      setLoadingPreview(false);
    }
  };

  const handleCommit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!confirmCutover) {
      setError("Check the human sign-off box before committing the atomic cutover.");
      return;
    }
    if (authorName.trim().length < 2) {
      setError("Enter the reviewer name signing off on this version cutover.");
      return;
    }
    setCommitting(true);
    setError(null);
    try {
      const res = await commitPublish({
        doc_slug: docSlug.trim(),
        title: title.trim(),
        category: category.trim(),
        owner_team: ownerTeam.trim(),
        effective_date: effectiveDate,
        summary: summary.trim(),
        change_note: changeNote.trim(),
        body_markdown: bodyMarkdown,
        author_name: authorName.trim(),
        confirm_cutover: confirmCutover,
      });
      setCommitted(res);
      const updated = await fetchTimeline();
      setDocs(updated.documents);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to publish version.");
    } finally {
      setCommitting(false);
    }
  };

  return (
    <div className="space-y-6">
      <section className="space-y-2 pt-2">
        <h1 className="font-serif text-[clamp(1.65rem,3vw,2.35rem)] font-semibold leading-tight tracking-tight text-[var(--ink)]">
          Publish Policy Version and Atomic Cutover
        </h1>
        <p className="max-w-[70ch] text-sm leading-relaxed text-[var(--ink-muted)]">
          Preview how publishing a new revision closes the previous open-ended{" "}
          <code className="rounded bg-[var(--paper-subtle)] px-1 py-0.5 font-mono text-[13px] text-[var(--ink)]">
            daterange
          </code>{" "}
          at the new effective date inside a single transaction. Committing requires explicit human
          sign-off and writes directly to your isolated workspace.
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

      {committed && (
        <div
          role="status"
          className="flex items-start gap-2.5 rounded-lg border border-[var(--sage-border)] bg-[var(--sage-soft)] px-4 py-3 text-sm text-[var(--sage)]"
        >
          <CheckCircle size={20} className="mt-0.5 shrink-0" weight="duotone" aria-hidden="true" />
          <div>
            <p className="font-semibold">
              Published {docSlug} {committed.published.version_label} effective{" "}
              {committed.published.valid_from}
            </p>
            <p className="mt-0.5 text-xs text-[var(--ink)]">
              {committed.published.closed_version_label
                ? `Closed prior active version ${committed.published.closed_version_label} at ${committed.published.valid_from}. `
                : ""}
              Indexed {committed.published.chunk_count} vector chunk(s) into workspace{" "}
              <code className="font-mono">{committed.workspace_id}</code>.
            </p>
          </div>
        </div>
      )}

      <form
        onSubmit={handleCommit}
        className="space-y-5 rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4 sm:p-6"
      >
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="space-y-1.5 text-xs font-medium text-[var(--ink-muted)]">
            <span>Existing Policy Family (or type new slug below)</span>
            <select
              value={docs.some((d) => d.doc_slug === docSlug) ? docSlug : ""}
              onChange={(e) => {
                if (e.target.value) handleSelectExisting(e.target.value);
              }}
              className="w-full rounded-md border border-[var(--border-control)] bg-[var(--paper)] px-3 py-2 text-sm text-[var(--ink)]"
            >
              {docs.map((d) => (
                <option key={d.doc_slug} value={d.doc_slug}>
                  {d.title} ({d.doc_slug})
                </option>
              ))}
              <option value="">Custom new slug...</option>
            </select>
          </label>

          <label className="space-y-1.5 text-xs font-medium text-[var(--ink-muted)]">
            <span>Effective Date (valid_from)</span>
            <input
              type="date"
              required
              value={effectiveDate}
              onChange={(e) => setEffectiveDate(e.target.value)}
              className="w-full rounded-md border border-[var(--border-control)] bg-[var(--paper)] px-3 py-2 font-mono text-sm tabular-nums text-[var(--ink)]"
            />
          </label>

          <label className="space-y-1.5 text-xs font-medium text-[var(--ink-muted)]">
            <span>Document Slug</span>
            <input
              type="text"
              required
              value={docSlug}
              onChange={(e) => setDocSlug(e.target.value.toLowerCase())}
              placeholder="enterprise-sla"
              className="w-full rounded-md border border-[var(--border-control)] bg-[var(--paper)] px-3 py-2 font-mono text-sm text-[var(--ink)]"
            />
          </label>

          <label className="space-y-1.5 text-xs font-medium text-[var(--ink-muted)]">
            <span>Policy Title</span>
            <input
              type="text"
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              className="w-full rounded-md border border-[var(--border-control)] bg-[var(--paper)] px-3 py-2 text-sm text-[var(--ink)]"
            />
          </label>

          <label className="space-y-1.5 text-xs font-medium text-[var(--ink-muted)]">
            <span>Category</span>
            <input
              type="text"
              required
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="w-full rounded-md border border-[var(--border-control)] bg-[var(--paper)] px-3 py-2 text-sm text-[var(--ink)]"
            />
          </label>

          <label className="space-y-1.5 text-xs font-medium text-[var(--ink-muted)]">
            <span>Owner Team</span>
            <input
              type="text"
              required
              value={ownerTeam}
              onChange={(e) => setOwnerTeam(e.target.value)}
              className="w-full rounded-md border border-[var(--border-control)] bg-[var(--paper)] px-3 py-2 text-sm text-[var(--ink)]"
            />
          </label>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <label className="space-y-1.5 text-xs font-medium text-[var(--ink-muted)]">
            <span>Revision Summary</span>
            <input
              type="text"
              maxLength={280}
              value={summary}
              onChange={(e) => setSummary(e.target.value)}
              className="w-full rounded-md border border-[var(--border-control)] bg-[var(--paper)] px-3 py-2 text-sm text-[var(--ink)]"
            />
          </label>

          <label className="space-y-1.5 text-xs font-medium text-[var(--ink-muted)]">
            <span>Change Note</span>
            <input
              type="text"
              maxLength={500}
              value={changeNote}
              onChange={(e) => setChangeNote(e.target.value)}
              className="w-full rounded-md border border-[var(--border-control)] bg-[var(--paper)] px-3 py-2 text-sm text-[var(--ink)]"
            />
          </label>
        </div>

        <label className="block space-y-1.5 text-xs font-medium text-[var(--ink-muted)]">
          <span>Markdown Policy Body (max 20,000 chars)</span>
          <textarea
            rows={10}
            required
            maxLength={20000}
            value={bodyMarkdown}
            onChange={(e) => setBodyMarkdown(e.target.value)}
            className="w-full rounded-md border border-[var(--border-control)] bg-[var(--paper)] p-3 font-mono text-xs leading-relaxed text-[var(--ink)]"
          />
        </label>

        <div className="flex flex-wrap items-center gap-3 border-t border-[var(--border)] pt-4">
          <button
            type="button"
            disabled={loadingPreview}
            onClick={() => void handlePreview()}
            className="no-wrap-control inline-flex cursor-pointer items-center gap-2 rounded-md border border-[var(--violet)] bg-[var(--violet-soft)] px-4 py-2 text-sm font-medium text-[var(--violet)] hover:bg-[#e7dcfd] disabled:opacity-60"
          >
            <Eye size={16} aria-hidden="true" />
            <span>{loadingPreview ? "Checking..." : "Preview Cutover & Diff"}</span>
          </button>
        </div>

        {preview && (
          <div className="space-y-4 rounded-md border border-[var(--border-strong)] bg-[var(--paper)] p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <ShieldCheck
                  size={18}
                  className={preview.collision ? "text-[var(--crimson)]" : "text-[var(--sage)]"}
                  weight="duotone"
                  aria-hidden="true"
                />
                <span className="font-serif text-base font-semibold text-[var(--ink)]">
                  Cutover Verification: {preview.next_version_label}
                </span>
              </div>
              <span
                className={[
                  "no-wrap-control rounded px-2 py-0.5 font-mono text-xs font-semibold",
                  preview.collision
                    ? "bg-[var(--crimson-soft)] text-[var(--crimson)]"
                    : "bg-[var(--sage-soft)] text-[var(--sage)]",
                ].join(" ")}
              >
                {preview.collision ? "COLLISION BLOCKED" : "ZERO OVERLAP"}
              </span>
            </div>

            {preview.collision && preview.collision_reason && (
              <p className="text-sm text-[var(--crimson)]">{preview.collision_reason}</p>
            )}

            {!preview.collision && preview.closes_version && (
              <p className="font-mono text-xs tabular-nums text-[var(--ink-muted)]">
                Closing prior revision{" "}
                <strong className="text-[var(--ink)]">
                  {preview.closes_version.version_label}
                </strong>
                : {preview.closes_version.previous_range} -&gt;{" "}
                <span className="text-[var(--amber)]">{preview.closes_version.closed_range}</span>
              </p>
            )}

            {preview.diff && (
              <ClauseDiffViewer docSlug={preview.doc_slug} diff={preview.diff} compact />
            )}

            {!preview.collision && (
              <div className="space-y-3 border-t border-[var(--border)] pt-4">
                <label className="block max-w-sm space-y-1 text-xs font-medium text-[var(--ink-muted)]">
                  <span>Reviewer / Approver Name</span>
                  <input
                    type="text"
                    required
                    value={authorName}
                    onChange={(e) => setAuthorName(e.target.value)}
                    placeholder="e.g. Alexandr Motologa"
                    className="w-full rounded-md border border-[var(--border-control)] bg-[var(--surface)] px-3 py-2 text-sm text-[var(--ink)]"
                  />
                </label>

                <label className="flex cursor-pointer items-start gap-2.5 text-sm text-[var(--ink)]">
                  <input
                    type="checkbox"
                    checked={confirmCutover}
                    onChange={(e) => setConfirmCutover(e.target.checked)}
                    className="mt-1 h-4 w-4 accent-[var(--sage)]"
                  />
                  <span>
                    I confirm this version cutover should close the active range on{" "}
                    <code className="font-mono">{preview.effective_date}</code> and publish{" "}
                    <code className="font-mono">{preview.next_version_label}</code>.
                  </span>
                </label>

                <button
                  type="submit"
                  disabled={committing || !confirmCutover}
                  className="no-wrap-control inline-flex cursor-pointer items-center gap-2 rounded-md bg-[var(--sage)] px-5 py-2.5 text-sm font-medium text-white hover:bg-[#166534] disabled:cursor-not-allowed disabled:opacity-50"
                >
                  <UploadSimple size={16} aria-hidden="true" />
                  <span>{committing ? "Publishing..." : "Publish & Supersede Prior Version"}</span>
                </button>
              </div>
            )}
          </div>
        )}
      </form>
    </div>
  );
}
