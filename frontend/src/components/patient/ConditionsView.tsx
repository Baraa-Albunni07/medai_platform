"use client";

import Link from "next/link";
import { useState } from "react";

import { ConditionStatusBadge } from "@/components/patient/badges";
import { StatusActions } from "@/components/patient/StatusActions";
import { Empty, Panel, Segmented } from "@/components/ui";
import type { Condition } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { groupByCode, isNonDisease } from "@/lib/grouping";
import { conditionKindLabel } from "@/lib/labels";
import { IN_ERROR } from "@/lib/statusActions";
import { Can } from "@/components/auth/MeProvider";

export function ConditionsView({ conditions, patientId }: { conditions: Condition[]; patientId: string }) {
  const [scope, setScope] = useState<"active" | "all">("active");
  const [showFindings, setShowFindings] = useState(false);

  const findingCount = conditions.filter(isNonDisease).length;
  const visible = showFindings ? conditions : conditions.filter((c) => !isNonDisease(c));
  const groups = groupByCode(visible).filter((g) => scope === "all" || g.active);

  return (
    <Panel
      title="Diagnosen"
      meta={`${groups.length} ${scope === "active" ? "aktiv" : "gesamt"}`}
      action={
        <div className="flex items-center gap-3">
          {findingCount > 0 && (
            <label className="text-ink-2 flex cursor-pointer items-center gap-1.5 text-[12px]">
              <input
                type="checkbox"
                checked={showFindings}
                onChange={(e) => setShowFindings(e.target.checked)}
                className="accent-[var(--accent)]"
              />
              Soziale Befunde ({findingCount})
            </label>
          )}
          <Can area="conditions">
            <Link href={`/patients/${patientId}/document/condition`} className="text-accent text-[12px] font-medium hover:underline">
              + Diagnose
            </Link>
          </Can>
          <Segmented
            label="Umfang"
            value={scope}
            onChange={setScope}
            options={[
              { value: "active", label: "Aktiv" },
              { value: "all", label: "Alle" },
            ]}
          />
        </div>
      }
      flush
    >
      {groups.length === 0 ? (
        <Empty>{scope === "active" ? "Keine aktiven Diagnosen." : "Keine Diagnosen dokumentiert."}</Empty>
      ) : (
        <table className="kis-table">
          <thead>
            <tr>
              <th>Diagnose</th>
              <th>SNOMED CT</th>
              <th>Art</th>
              <th>Status</th>
              <th>Beginn</th>
              <th>Ende</th>
              <th className="text-right">Episoden</th>
              <th aria-label="Aktionen" />
            </tr>
          </thead>
          <tbody>
            {groups.map((g) => (
              <tr key={g.latest.id}>
                <td className="font-medium">{g.display}</td>
                <td className="text-ink-3 tabular font-mono text-[12px]">{g.latest.code.code ?? "—"}</td>
                <td className="text-ink-2">{conditionKindLabel(g.latest.kind)}</td>
                <td>
                  <ConditionStatusBadge status={g.active ? "active" : g.latest.clinical_status} />
                </td>
                <td className="tabular whitespace-nowrap">{formatDate(g.firstOnset)}</td>
                <td className="tabular whitespace-nowrap">{g.active ? "—" : formatDate(g.latest.abatement)}</td>
                <td className="tabular text-right">{g.episodes}</td>
                <td>
                  <StatusActions
                    patientId={patientId}
                    kind="conditions"
                    ids={g.active ? g.activeIds : [g.latest.id]}
                    actions={
                      g.active
                        ? [{ status: "resolved", label: "Abgeklungen" }, IN_ERROR]
                        : [{ status: "active", label: "Reaktivieren" }, IN_ERROR]
                    }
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
