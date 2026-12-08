import { Suspense } from "react";

import { MeProvider } from "@/components/auth/MeProvider";
import { Sidebar } from "@/components/shell/Sidebar";
import { SidebarBackdrop } from "@/components/shell/SidebarDrawer";
import { Topbar } from "@/components/shell/Topbar";
import { getMe } from "@/lib/api";

// App shell of a clinical information system: fixed module sidebar, header with
// quick search and the logged-in user, and a scrolling work area. Below the xl
// breakpoint (tablets) the sidebar turns into a drawer (see SidebarDrawer).
// Every page in this group requires a login (proxy.ts redirects to /login).
export default function ClinicLayout({ children }: LayoutProps<"/">) {
  // Started once, not awaited: components that need the user unwrap it
  // behind their own Suspense boundary, the shell renders immediately.
  const me = getMe();
  return (
    <MeProvider me={me}>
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
    </MeProvider>
  );
}
