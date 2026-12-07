import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "MedAI Patient Record", template: "%s · MedAI" },
  description: "Research prototype of a FHIR-based patient record with synthetic data.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased">
        <div className="bg-notice text-notice-ink px-4 py-1.5 text-center text-xs">
          Research prototype with synthetic data (Synthea). Not a medical device, not for
          diagnosis or treatment.
        </div>
        <header className="border-line bg-surface border-b">
          <div className="mx-auto flex max-w-6xl items-center gap-6 px-4 py-3">
            <Link href="/patients" className="font-semibold tracking-tight">
              MedAI <span className="text-ink-muted font-normal">Patient Record</span>
            </Link>
            <nav className="text-ink-muted text-sm">
              <Link href="/patients" className="hover:text-ink">
                Patients
              </Link>
            </nav>
          </div>
        </header>
        <main className="mx-auto max-w-6xl px-4 py-6">{children}</main>
      </body>
    </html>
  );
}
