"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef } from "react";

const TABS = [
  { segment: "", label: "Übersicht" },
  { segment: "/vitals", label: "Vitalwerte" },
  { segment: "/labs", label: "Labor" },
  { segment: "/reports", label: "Befunde" },
  { segment: "/imaging", label: "Bildgebung" },
  { segment: "/ecg", label: "EKG" },
  { segment: "/conditions", label: "Diagnosen" },
  { segment: "/medications", label: "Medikation" },
  { segment: "/careplans", label: "Behandlungsplan" },
  { segment: "/notes", label: "Notizen" },
  { segment: "/encounters", label: "Verlauf" },
];

export function PatientTabs({ patientId }: { patientId: string }) {
  const pathname = usePathname();
  const base = `/patients/${patientId}`;
  const navRef = useRef<HTMLElement>(null);

  // On narrow screens the tab row scrolls sideways: keep the active tab in view.
  useEffect(() => {
    navRef.current
      ?.querySelector<HTMLElement>("[aria-current=page]")
      ?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [pathname]);

  return (
    <nav
      ref={navRef}
      aria-label="Bereiche der Patientenakte"
      // The fade on the right hints that more tabs are reachable by scrolling.
      className="-mb-px flex gap-1 overflow-x-auto px-4 [scrollbar-width:none] max-xl:pr-8 max-xl:[mask-image:linear-gradient(to_right,#000_calc(100%-2rem),transparent)]"
    >
      {TABS.map((tab) => {
        const href = base + tab.segment;
        const active = pathname === href;
        return (
          <Link
            key={tab.label}
            href={href}
            aria-current={active ? "page" : undefined}
            className={`whitespace-nowrap border-b-2 px-3 py-2 text-[13px] ${
              active
                ? "border-accent text-ink font-semibold"
                : "text-ink-3 hover:text-ink border-transparent"
            }`}
          >
            {tab.label}
          </Link>
        );
      })}
    </nav>
  );
}
