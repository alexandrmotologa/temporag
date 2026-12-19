"use client";

import { CalendarBlank, Clock } from "@phosphor-icons/react";

const TIMELINE_MIN = "2024-01-01";
const TIMELINE_MAX = "2027-06-30";

function dateToDayOffset(iso: string): number {
  const minMs = Date.parse(`${TIMELINE_MIN}T00:00:00Z`);
  const curMs = Date.parse(`${iso}T00:00:00Z`);
  if (Number.isNaN(curMs)) return 0;
  return Math.round((curMs - minMs) / 86_400_000);
}

function dayOffsetToDate(offset: number): string {
  const minMs = Date.parse(`${TIMELINE_MIN}T00:00:00Z`);
  const dt = new Date(minMs + offset * 86_400_000);
  return dt.toISOString().slice(0, 10);
}

const MAX_OFFSET = dateToDayOffset(TIMELINE_MAX);

const PRESETS: { label: string; iso: string; note: string }[] = [
  { label: "2023 (Pre-v1)", iso: "2023-06-15", note: "Empty range check" },
  { label: "2024-06-15", iso: "2024-06-15", note: "v1 archive" },
  { label: "2025-03-15", iso: "2025-03-15", note: "v2 audit date" },
  { label: "2026-12-19", iso: "2026-12-19", note: "Current v3" },
  { label: "2027-03-01", iso: "2027-03-01", note: "Future preview" },
];

interface DateScrubberProps {
  value: string;
  onChange: (nextDate: string) => void;
  onCommit?: (nextDate: string) => void;
  disabled?: boolean;
}

export function DateScrubber({ value, onChange, onCommit, disabled = false }: DateScrubberProps) {
  const clampedOffset = Math.max(0, Math.min(MAX_OFFSET, dateToDayOffset(value)));

  const handleRangeChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const nextIso = dayOffsetToDate(Number(e.target.value));
    onChange(nextIso);
  };

  const handleRangeRelease = () => {
    if (onCommit) onCommit(value);
  };

  const handlePreset = (iso: string) => {
    onChange(iso);
    if (onCommit) onCommit(iso);
  };

  const handleDateInput = (e: React.ChangeEvent<HTMLInputElement>) => {
    const nextIso = e.target.value;
    if (/^\d{4}-\d{2}-\d{2}$/.test(nextIso)) {
      onChange(nextIso);
      if (onCommit) onCommit(nextIso);
    }
  };

  return (
    <section
      aria-label="As-Of Date Scrubber"
      className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4 sm:p-5"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <Clock size={18} className="text-[var(--violet)]" weight="duotone" aria-hidden="true" />
          <h2 className="font-serif text-lg font-semibold text-[var(--ink)]">
            As-Of Date Scrubber
          </h2>
        </div>

        <label className="flex items-center gap-2 text-xs font-medium text-[var(--ink-muted)]">
          <CalendarBlank size={15} aria-hidden="true" />
          <span className="sr-only">Exact as-of date</span>
          <input
            type="date"
            value={value}
            onChange={handleDateInput}
            disabled={disabled}
            aria-label="Target as-of date"
            className="rounded-md border border-[var(--border-strong)] bg-[var(--paper)] px-2.5 py-1 font-mono text-xs font-semibold tabular-nums text-[var(--ink)]"
          />
        </label>
      </div>

      <div className="mt-4">
        <input
          type="range"
          min={0}
          max={MAX_OFFSET}
          step={1}
          value={clampedOffset}
          disabled={disabled}
          onChange={handleRangeChange}
          onMouseUp={handleRangeRelease}
          onTouchEnd={handleRangeRelease}
          onKeyUp={handleRangeRelease}
          aria-label="Scrub target valid-time date between 2024 and 2027"
          className="chrono-slider"
        />
        <div className="mt-1.5 flex items-center justify-between font-mono text-[11px] tabular-nums text-[var(--ink-faint)]">
          <span>2024-01</span>
          <span className="hidden sm:inline">2025-01</span>
          <span>2026-01</span>
          <span className="hidden sm:inline">2026-12</span>
          <span>2027-06</span>
        </div>
      </div>

      <div className="mt-4 flex flex-wrap items-center gap-2">
        {PRESETS.map((preset) => {
          const active = value === preset.iso;
          return (
            <button
              key={preset.iso}
              type="button"
              disabled={disabled}
              onClick={() => handlePreset(preset.iso)}
              title={preset.note}
              className={[
                "no-wrap-control rounded-md border px-2.5 py-1.5 font-mono text-xs font-medium tabular-nums transition-colors cursor-pointer",
                active
                  ? "border-[var(--violet)] bg-[var(--violet-soft)] text-[var(--violet)]"
                  : "border-[var(--border)] bg-[var(--paper)] text-[var(--ink-muted)] hover:border-[var(--border-strong)] hover:text-[var(--ink)]",
              ].join(" ")}
            >
              {preset.label}
            </button>
          );
        })}
      </div>

      <p className="mt-3 font-mono text-xs tabular-nums text-[var(--ink-muted)]">
        SQL predicate:{" "}
        <span className="rounded bg-[var(--paper-subtle)] px-1.5 py-0.5 text-[var(--ink)]">
          WHERE valid_period @&gt; DATE &apos;{value}&apos;
        </span>
      </p>
    </section>
  );
}
