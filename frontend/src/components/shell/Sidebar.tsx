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
import { navLinkClass } from "@/components/shell/styles";

type NavItem = {
  label: string;
  href?: string; // no href: module planned, shown disabled
  code?: string; // roadmap code, e.g. "R1"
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
  { label: "Befund-Erklärer", code: "P1", icon: DocumentIcon },
  { label: "Leitlinien-Assistent", code: "A6", icon: BookIcon },
  { label: "EKG-Analyse", code: "K1", icon: HeartPulseIcon },
  { label: "Sepsis-Frühwarnung", code: "K2", icon: ActivityIcon },
];

// Server component: only the links' active state needs the URL (see NavLink).
export function Sidebar() {
  return (
    <aside className="bg-sidebar text-sidebar-ink flex w-64 shrink-0 flex-col">
      <div className="flex h-12 items-center gap-2.5 border-b border-white/10 px-4">
        <div className="bg-accent grid size-7 place-items-center rounded-md text-[13px] font-bold text-white">
          M
        </div>
        <div className="leading-tight">
          <div className="text-[14px] font-semibold text-white">MedAI</div>
          <div className="text-sidebar-ink-2 text-[11px]">Klinische Plattform</div>
        </div>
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
              {!item.href && (
                <span className="text-sidebar-ink-2 rounded border border-white/10 px-1 text-[10px]">
                  {item.code} · geplant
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
                <span className={`${navLinkClass} text-sidebar-ink-2 cursor-default`} title="Modul in Planung">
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
