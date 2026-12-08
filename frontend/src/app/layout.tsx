import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "MedAI · Patientenakte", template: "%s · MedAI" },
  description: "Forschungsprototyp einer FHIR-basierten Patientenakte mit synthetischen Daten.",
};

// Root layout: document and body only. The clinic shell (sidebar, header)
// lives in (clinic)/layout.tsx, so the login page renders without it.
export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="de">
      <body className="group/shell flex h-screen overflow-hidden antialiased">{children}</body>
    </html>
  );
}
