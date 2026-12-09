import { Suspense } from "react";

import {
  ActivityIcon,
  BookIcon,
  BrainIcon,
  DocumentIcon,
  HeartPulseIcon,
  HomeIcon,
  ImageIcon,
  UsersIcon,
} from "@/components/icons";
import { NavLink, StaticNavLink } from "@/components/shell/NavLink";
import { SidebarClose } from "@/components/shell/SidebarDrawer";
import { navLinkClass } from "@/components/shell/styles";

type NavItem = {
  label: string;
  href?: string; // no href: module planned, shown disabled
  code?: string; // roadmap code, e.g. "R1"
  /** Module in use without a page of its own: where to find it. */
  inUse?: string;
  icon: (p: { className?: string }) => React.ReactNode;
};

const CLINIC: NavItem[] = [
  { label: "Arbeitsplatz", href: "/", icon: HomeIcon },
  { label: "Patienten", href: "/patients", icon: UsersIcon },
  { label: "Bildarchiv", href: "/imaging", icon: ImageIcon },
];

// The AI modules from the roadmap (docs/ROADMAP.md), in build order.
const AI_MODULES: NavItem[] = [
  { label: "Hirntumor-Segmentierung", code: "R1", icon: BrainIcon },
  { label: "Befund-Erklärer", code: "P1", icon: DocumentIcon, href: "/explanations", inUse: "Befund-Erklärer (P1)" },
  { label: "Leitlinien-Assistent", code: "A6", icon: BookIcon },
  { label: "EKG-Analyse", code: "K1", icon: HeartPulseIcon, inUse: "EKG-Analyse (K1): im Reiter „EKG“ der Patientenakte" },
  { label: "Sepsis-Frühwarnung", code: "K2", icon: ActivityIcon },
];

// Server component: only the links' active state needs the URL (see NavLink).
// Below xl it is an off-canvas drawer; <body data-sidebar="open"> slides it in.
// While closed it is also invisible, so its links cannot be reached by Tab.
// Visibility flips at once on open (links focusable immediately) and only
// after the slide on close.
const drawer =
  "max-xl:fixed max-xl:inset-y-0 max-xl:left-0 max-xl:z-40 max-xl:shadow-2xl " +
  "max-xl:invisible max-xl:-translate-x-full max-xl:[transition:translate_200ms,visibility_0s_200ms] " +
  "max-xl:group-data-[sidebar=open]/shell:visible max-xl:group-data-[sidebar=open]/shell:translate-x-0 " +
  "max-xl:group-data-[sidebar=open]/shell:[transition:translate_200ms,visibility_0s]";

export function Sidebar() {
  return (
    <aside
      id="app-sidebar"
      aria-label="Hauptnavigation"
      className={`bg-sidebar text-sidebar-ink flex w-64 shrink-0 flex-col ${drawer}`}
    >
      <div className="flex h-12 items-center gap-2.5 border-b border-white/10 px-4">
        <div className="bg-accent grid size-7 place-items-center rounded-md text-[13px] font-bold text-white">
          M
        </div>
        <div className="leading-tight">
          <div className="text-[14px] font-semibold text-white">MedAI</div>
          <div className="text-sidebar-ink-2 text-[11px]">Klinische Plattform</div>
        </div>
        <SidebarClose />
      </div>

      <nav className="flex-1 overflow-y-auto px-2 py-3">
        <NavSection title="Klinik" items={CLINIC} />
        <NavSection title="KI-Module" items={AI_MODULES} />
      </nav>

      <div className="text-sidebar-ink-2 border-t border-white/10 px-4 py-3 text-[11px] leading-snug">
        Forschungsprototyp mit synthetischen Daten. Kein Medizinprodukt, nicht für Diagnose oder
        Therapie.
      </div>
    </aside>
  );
}

function NavSection({ title, items }: { title: string; items: NavItem[] }) {
  return (
    <div className="mb-4">
      <div className="text-sidebar-ink-2 px-2 pb-1.5 text-[10.5px] font-semibold uppercase tracking-wider">
        {title}
      </div>
      <ul className="space-y-0.5">
        {items.map((item) => {
          const Icon = item.icon;
          const content = (
            <>
              <Icon className="size-4 shrink-0" />
              <span className="flex-1 truncate">{item.label}</span>
              {(!item.href || item.inUse) && (
                <span
                  className={`rounded border px-1 text-[10px] ${
                    item.inUse ? "border-emerald-400/40 text-emerald-300" : "text-sidebar-ink-2 border-white/10"
                  }`}
                >
                  {item.code} · {item.inUse ? "aktiv" : "geplant"}
                </span>
              )}
            </>
          );
          return (
            <li key={item.label}>
              {item.href ? (
                <Suspense fallback={<StaticNavLink href={item.href}>{content}</StaticNavLink>}>
                  <NavLink href={item.href}>{content}</NavLink>
                </Suspense>
              ) : (
                <span
                  className={`${navLinkClass} cursor-default ${item.inUse ? "" : "text-sidebar-ink-2"}`}
                  title={item.inUse ?? "Modul in Planung"}
                >
                  {content}
                </span>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
