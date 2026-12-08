import type { Metadata } from "next";
import { Suspense } from "react";
import "./globals.css";

import { Sidebar } from "@/components/shell/Sidebar";
import { SidebarBackdrop } from "@/components/shell/SidebarDrawer";
import { Topbar } from "@/components/shell/Topbar";

export const metadata: Metadata = {
  title: { default: "MedAI · Patientenakte", template: "%s · MedAI" },
  description: "Forschungsprototyp einer FHIR-basierten Patientenakte mit synthetischen Daten.",
};

// App shell of a clinical information system: fixed module sidebar, header with
// quick search, and a scrolling work area. Below the xl breakpoint (tablets)
// the sidebar turns into a drawer, opened from the header (see SidebarDrawer).
export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="de">
      <body className="group/shell flex h-screen overflow-hidden antialiased">
        <Sidebar />
        <Suspense fallback={null}>
          <SidebarBackdrop />
        </Suspense>
        <div className="flex min-w-0 flex-1 flex-col">
          <Topbar />
          <main id="main" className="min-h-0 flex-1 overflow-y-auto">
            {children}
          </main>
        </div>
      </body>
    </html>
  );
}
