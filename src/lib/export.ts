import type { ClauseDiffPayload, QueryResponse } from "./types";

function escapeCsvCell(value: string | number | null | undefined): string {
  const str = value === null || value === undefined ? "" : String(value);
  if (str.includes(",") || str.includes('"') || str.includes("\n")) {
    return `"${str.replace(/"/g, '""')}"`;
  }
  return str;
}

function downloadCsv(filename: string, headers: string[], rows: (string | number | null | undefined)[][]): void {
  const lines = [
    headers.map(escapeCsvCell).join(","),
    ...rows.map((r) => r.map(escapeCsvCell).join(",")),
  ];
  const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.setAttribute("download", filename);
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}

export function exportQueryAuditCsv(data: QueryResponse): void {
  const headers = [
    "status",
    "doc_slug",
    "version",
    "valid_from",
    "valid_to",
    "section",
    "cosine_sim",
    "recency_decay",
    "combined_score",
    "age_days",
    "excerpt",
  ];
  const rows: (string | number | null)[][] = [];
  for (const c of data.active_chunks) {
    rows.push([
      "ACTIVE",
      c.doc_slug,
      c.version_label,
      c.valid_from,
      c.valid_to ?? "open",
      c.section_heading,
      c.cosine_sim.toFixed(4),
      c.recency_decay.toFixed(4),
      c.combined_score.toFixed(4),
      c.age_days,
      c.content.replace(/\s+/g, " "),
    ]);
  }
  for (const c of data.suppressed_chunks) {
    rows.push([
      "SUPPRESSED",
      c.doc_slug,
      c.version_label,
      c.valid_from,
      c.valid_to ?? "open",
      c.section_heading,
      c.cosine_sim.toFixed(4),
      c.recency_decay.toFixed(4),
      c.combined_score.toFixed(4),
      c.age_days,
      c.content.replace(/\s+/g, " "),
    ]);
  }
  downloadCsv(`temporag-audit-${data.as_of_date}.csv`, headers, rows);
}

export function exportDiffCsv(docSlug: string, diff: ClauseDiffPayload): void {
  const headers = ["operation", "section", "old_line", "new_line", "old_text", "new_text"];
  const rows = diff.rows
    .filter((r) => r.op !== "equal")
    .map((r) => [r.op, r.section, r.old_line_no, r.new_line_no, r.old_text, r.new_text]);
  downloadCsv(`temporag-diff-${docSlug}-${diff.from_label}-to-${diff.to_label}.csv`, headers, rows);
}
