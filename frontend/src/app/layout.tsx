import type { Metadata } from "next";
import "./globals.css";
import { Providers } from "./providers";

export const metadata: Metadata = {
  title: "CAVEAT - Oncology Regimen Red-Teamer",
  description:
    "Adversarial review of a proposed chemotherapy regimen across three vectors: FDA label rules, shortage substitution and herb-chemotherapy interference. Decision-support research prototype, clinician verification required.",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-slate-50 text-slate-900 antialiased">
        <Providers>
          <div className="flex min-h-screen flex-col">
            <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur">
              <div className="mx-auto flex max-w-[1600px] flex-wrap items-baseline gap-x-3 gap-y-1 px-4 py-3">
                <h1 className="text-base font-semibold tracking-tight text-slate-900">
                  CAVEAT
                </h1>
                <p className="text-sm text-slate-500">
                  Chemotherapy Adversarial Verification of Enzymes, Alternatives and
                  Toxicity
                </p>
              </div>
            </header>

            <main className="mx-auto w-full max-w-[1600px] flex-1 px-4 py-6">
              {children}
            </main>

            {/* Human-in-the-loop strip, on every tab. */}
            <footer className="sticky bottom-0 z-30 border-t border-slate-200 bg-white/95 backdrop-blur">
              <p className="mx-auto max-w-[1600px] px-4 py-2 text-center text-xs text-slate-500">
                Decision-Support Research Prototype — Clinician Verification Required
              </p>
            </footer>
          </div>
        </Providers>
      </body>
    </html>
  );
}
