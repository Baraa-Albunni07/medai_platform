"use client";

import Link from "next/link";
import { useState } from "react";

import { EncounterClassBadge } from "@/components/patient/badges";
import { StatusActions } from "@/components/patient/StatusActions";
import { Empty, Panel, Segmented } from "@/components/ui";
import type { Encounter } from "@/lib/api";
import { formatDateTime, withoutSemanticTag } from "@/lib/format";
import { encounterClassLabel } from "@/lib/labels";
import { IN_ERROR } from "@/lib/statusActions";
import { Can } from "@/components/auth/MeProvider";

function duration(start: string | null, end: string | null): string {
  if (!start || !end) return "—";
  const minutes = Math.round((new Date(end).getTime() - new Date(start).getTime()) / 60000);
  if (minutes < 60) return `${minutes} min`;
  if (minutes < 48 * 60) return `${Math.round(minutes / 60)} h`;
  return `${Math.round(minutes / 1440)} Tage`;
}

export function EncountersView({ encounters, patientId }: { encounters: Encounter[]; patientId: string }) {
  const [filter, setFilter] = useState("all");
  const classes = [...new Set(encounters.map((e) => e.class_code ?? ""))].filter(Boolean);
  const visible = filter === "all" ? encounters : encounters.filter((e) => e.class_code === filter);

  return (
    <Panel
      title="Verlauf"
      meta={`${visible.length} Besuche`}
      action={
        <div className="flex items-center gap-3">
          <Can area="encounters">
            <Link href={`/patients/${patientId}/document/encounter`} className="text-accent text-[12px] font-medium hover:underline">
              + Besuch
            </Link>
          </Can>
          {classes.length > 1 && (
          <Segmented
            label="Art des Besuchs"
            value={filter}
            onChange={setFilter}
            options={[
              { value: "all", label: `Alle (${encounters.length})` },
              ...classes.map((c) => ({
                value: c,
                label: `${encounterClassLabel(c)} (${encounters.filter((e) => e.class_code === c).length})`,
              })),
            ]}
          />
          )}
        </div>
      }
      flush
    >
      {visible.length === 0 ? (
        <Empty>Keine Besuche dokumentiert.</Empty>
      ) : (
        <table className="kis-table">
          <thead>
            <tr>
              <th>Beginn</th>
              <th>Dauer</th>
              <th>Art</th>
              <th>Anlass</th>
              <th>Grund</th>
              <th>Behandler</th>
              <th>Einrichtung</th>
              <th aria-label="Aktionen" />
            </tr>
          </thead>
          <tbody>
            {visible.map((e) => (
              <tr key={e.id}>
                <td className="tabular whitespace-nowrap">{formatDateTime(e.start)}</td>
                <td className="tabular text-ink-2 whitespace-nowrap">{duration(e.start, e.end)}</td>
                <td>
                  <EncounterClassBadge code={e.class_code} />
                </td>
                <td>{e.type ? withoutSemanticTag(e.type) : "—"}</td>
                <td className="text-ink-2">{e.reason ? withoutSemanticTag(e.reason) : "—"}</td>
                <td className="whitespace-nowrap text-[12px]">{e.practitioner ?? "—"}</td>
                <td className="text-ink-2 text-[12px]">{e.location ?? "—"}</td>
                <td>
                  <StatusActions
                    patientId={patientId}
                    kind="encounters"
                    ids={[e.id]}
                    actions={e.status === "in-progress" ? [{ status: "finished", label: "Beenden" }, IN_ERROR] : [IN_ERROR]}
                  />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Panel>
  );
}
