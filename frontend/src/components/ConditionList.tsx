"use client";

import { useState } from "react";

import { Card } from "@/components/Card";
import type { Condition } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { type ConditionGroup, groupByCode, isNonDisease, NON_DISEASE_KINDS } from "@/lib/grouping";

export function ConditionList({ conditions }: { conditions: Condition[] }) {
  const [showFindings, setShowFindings] = useState(false);
  const findingCount = conditions.filter(isNonDisease).length;
  const visible = showFindings ? conditions : conditions.filter((c) => !isNonDisease(c));
  const groups = groupByCode(visible);
  const active = groups.filter((g) => g.active);
  const history = groups.filter((g) => !g.active);

  return (
    <Card
      title="Diagnoses"
      aside={
        findingCount > 0 && (
          <label className="text-ink-muted flex cursor-pointer items-center gap-1.5 text-xs">
            <input
              type="checkbox"
              checked={showFindings}
              onChange={(e) => setShowFindings(e.target.checked)}
              className="accent-[var(--accent)]"
            />
            Social findings ({findingCount})
          </label>
        )
      }
    >
      {groups.length === 0 ? (
        <p className="text-ink-muted text-sm">No diagnoses recorded.</p>
      ) : (
        <div className="space-y-4">
          <ConditionSection title="Active" groups={active} empty="No active diagnoses." />
          {history.length > 0 && <ConditionSection title="History" groups={history} muted />}
        </div>
      )}
    </Card>
  );
}

function ConditionSection({
  title,
  groups,
  empty,
  muted = false,
}: {
  title: string;
  groups: ConditionGroup[];
  empty?: string;
  muted?: boolean;
}) {
  return (
    <div>
      <h3 className="text-ink-muted mb-1.5 text-xs font-medium uppercase tracking-wide">{title}</h3>
      {groups.length === 0 ? (
        <p className="text-ink-muted text-sm">{empty}</p>
      ) : (
        <ul className="space-y-2">
          {groups.map((g) => (
            <li key={g.latest.id} className={`text-sm ${muted ? "text-ink-muted" : ""}`}>
              <div className={muted ? "" : "font-medium"}>
                {g.display}
                {g.latest.kind && NON_DISEASE_KINDS.has(g.latest.kind) && (
                  <span className="border-line text-ink-muted ml-1.5 rounded border px-1 text-[10px] font-normal">
                    {g.latest.kind}
                  </span>
                )}
              </div>
              <div className="text-ink-muted text-xs">
                since {formatDate(g.latest.onset)}
                {g.latest.abatement && <> · resolved {formatDate(g.latest.abatement)}</>}
                {g.episodes > 1 && <> · {g.episodes} episodes</>}
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
