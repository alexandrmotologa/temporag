import type { Metadata } from "next";
import { Inter, JetBrains_Mono, Source_Serif_4 } from "next/font/google";
import "./globals.css";
import { NavBar } from "@/components/NavBar";

const inter = Inter({
  subsets: ["latin"],
  variable: "--font-inter",
  display: "swap",
});

const sourceSerif = Source_Serif_4({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-source-serif",
  display: "swap",
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  weight: ["400", "500", "600"],
  variable: "--font-jetbrains-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: "temporag | Bi-Temporal Versioned RAG Ledger",
  description:
    "Point-in-time RAG retrieval on PostgreSQL daterange (GiST) and pgvector with recency decay scoring, superseded chunk suppression, and automated clause diffs.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      className={`${inter.variable} ${sourceSerif.variable} ${jetbrainsMono.variable}`}
    >
      <body className="min-h-screen bg-[var(--paper)] text-[var(--ink)]">
        <NavBar />
        <main className="mx-auto w-full max-w-[1280px] px-4 pb-16 pt-6 sm:px-6 lg:px-8">
          {children}
        </main>
        <footer className="no-print border-t border-[var(--border)] bg-[var(--paper-subtle)]/70">
          <div className="mx-auto flex w-full max-w-[1280px] flex-wrap items-center justify-between gap-3 px-4 py-5 text-xs text-[var(--ink-muted)] sm:px-6 lg:px-8">
            <p className="font-mono tabular-nums">
              temporag · PostgreSQL daterange [valid_from, valid_to) + GiST + pgvector(384)
            </p>
            <p>
              Archival Chrono-Ledger · Deterministic fallback active when LLM key is unset
            </p>
          </div>
        </footer>
      </body>
    </html>
  );
}
