"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { ClockCounterClockwise, GitDiff, UploadSimple } from "@phosphor-icons/react";

const NAV_ITEMS = [
  { href: "/", label: "Time-Travel Query", shortLabel: "Query", icon: ClockCounterClockwise },
  { href: "/timeline", label: "Timeline & Diff", shortLabel: "Timeline", icon: GitDiff },
  { href: "/publish", label: "Publish Version", shortLabel: "Publish", icon: UploadSimple },
];

export function NavBar() {
  const pathname = usePathname();

  return (
    <header className="no-print sticky top-0 z-30 border-b border-[var(--border)] bg-[var(--paper)]/95 backdrop-blur-sm">
      <div className="mx-auto flex w-full max-w-[1280px] flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6 lg:px-8">
        <Link href="/" className="flex items-center gap-2.5 text-[var(--ink)] no-underline">
          <span
            aria-hidden="true"
            className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md border border-[var(--border-strong)] bg-[var(--surface)] font-mono text-xs font-semibold text-[var(--ink)]"
          >
            @&gt;
          </span>
          <span className="flex flex-col leading-tight">
            <span className="font-serif text-lg font-semibold tracking-tight text-[var(--ink)]">
              temporag
            </span>
            <span className="hidden font-mono text-[11px] text-[var(--ink-faint)] sm:inline">
              bi-temporal policy ledger
            </span>
          </span>
        </Link>

        <nav
          aria-label="Primary"
          className="flex items-center gap-1"
        >
          {NAV_ITEMS.map(({ href, label, shortLabel, icon: Icon }) => {
            const active = pathname === href;
            return (
              <Link
                key={href}
                href={href}
                aria-current={active ? "page" : undefined}
                className={[
                  "no-wrap-control inline-flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-sm font-medium transition-colors sm:px-3",
                  active
                    ? "border border-[var(--border-strong)] bg-[var(--surface)] text-[var(--ink)] shadow-[0_1px_2px_rgba(28,25,23,0.06)]"
                    : "border border-transparent text-[var(--ink-muted)] hover:bg-[var(--paper-subtle)] hover:text-[var(--ink)]",
                ].join(" ")}
              >
                <Icon size={16} weight={active ? "bold" : "regular"} aria-hidden="true" />
                <span className="hidden sm:inline">{label}</span>
                <span className="sm:hidden">{shortLabel}</span>
              </Link>
            );
          })}
        </nav>
      </div>
    </header>
  );
}
