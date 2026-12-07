"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const TABS = [
  { segment: "", label: "Übersicht" },
  { segment: "/vitals", label: "Vitalwerte" },
  { segment: "/labs", label: "Labor" },
  { segment: "/imaging", label: "Bildgebung" },
  { segment: "/conditions", label: "Diagnosen" },
  { segment: "/medications", label: "Medikation" },
  { segment: "/careplans", label: "Behandlungsplan" },
  { segment: "/notes", label: "Notizen" },
  { segment: "/encounters", label: "Verlauf" },
];

export function PatientTabs({ patientId }: { patientId: string }) {
  const pathname = usePathname();
  const base = `/patients/${patientId}`;
  return (
    <nav aria-label="Bereiche der Patientenakte" className="-mb-px flex gap-1 overflow-x-auto px-4">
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
