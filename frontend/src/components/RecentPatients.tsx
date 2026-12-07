"use client";

import Link from "next/link";
import { useSyncExternalStore } from "react";

import { Empty } from "@/components/ui";
import { formatDate, formatDateTime } from "@/lib/format";
import { genderShort } from "@/lib/labels";
import { RECENT_KEY, readRecent } from "@/lib/recentPatients";

// localStorage as an external store: re-renders when another tab changes it.
const subscribe = (onChange: () => void) => {
  window.addEventListener("storage", onChange);
  return () => window.removeEventListener("storage", onChange);
};
const getSnapshot = () => window.localStorage.getItem(RECENT_KEY) ?? "[]";
const getServerSnapshot = () => null; // no localStorage on the server

export function RecentPatients() {
  const raw = useSyncExternalStore(subscribe, getSnapshot, getServerSnapshot);
  if (raw === null) return <div className="h-24" aria-busy="true" />;
  const patients = readRecent({ getItem: () => raw });
  if (patients.length === 0) return <Empty>Noch keine Akte geöffnet.</Empty>;
  return (
    <ul className="divide-line divide-y">
      {patients.map((p) => (
        <li key={p.id}>
          <Link href={`/patients/${p.id}`} className="hover:bg-surface-2 flex items-baseline gap-2 px-3 py-1.5">
            <span className="text-accent flex-1 font-medium">{p.name}</span>
            <span className="text-ink-3 tabular text-[12px]">
              {genderShort(p.gender)} · {formatDate(p.birthDate)}
            </span>
            <span className="text-ink-3 tabular w-32 text-right text-[11.5px]">{formatDateTime(p.openedAt)}</span>
          </Link>
        </li>
      ))}
    </ul>
  );
}
