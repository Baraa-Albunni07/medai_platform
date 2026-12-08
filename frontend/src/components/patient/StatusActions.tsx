"use client";

import { useState, useTransition } from "react";

import { changeStatus, type StatusKind } from "@/app/actions";
import { Can } from "@/components/auth/MeProvider";
import { type Area, areaOfStatusKind } from "@/lib/permissions";
import type { StatusAction } from "@/lib/statusActions";

type Props = {
  patientId: string;
  kind: StatusKind;
  ids: string[];
  actions: StatusAction[];
  /** Documentation area, if it differs from `kind` (observations: vitals or labs). */
  area?: Area;
};

/**
 * Small row actions such as "Absetzen" or "Fehlerhaft". Marking an entry as
 * entered in error asks for confirmation: it disappears from the record
 * (it stays in the FHIR history). Shown only to roles that may document the
 * entry's area.
 */
export function StatusActions(props: Props) {
  return (
    <Can area={props.area ?? areaOfStatusKind(props.kind)}>
      <StatusButtons {...props} />
    </Can>
  );
}

function StatusButtons({ patientId, kind, ids, actions }: Props) {
  const [pending, startTransition] = useTransition();
  const [error, setError] = useState<string | null>(null);

  function run(action: StatusAction) {
    if (
      action.status === "entered-in-error" &&
      !window.confirm("Eintrag als fehlerhaft erfasst markieren? Er wird aus der Akte ausgeblendet, bleibt aber in der Historie.")
    ) {
      return;
    }
    setError(null);
    startTransition(async () => {
      const result = await changeStatus(patientId, kind, ids, action.status);
      if (result.error) setError(result.error);
    });
  }

  return (
    <div className="flex flex-wrap items-center justify-end gap-1">
      {actions.map((action) => (
        <button
          key={action.status}
          type="button"
          disabled={pending}
          onClick={() => run(action)}
          className={`rounded border px-1.5 py-px text-[11px] disabled:opacity-50 ${
            action.status === "entered-in-error"
              ? "border-line text-ink-3 hover:border-critical/40 hover:text-critical"
              : "border-line-strong text-ink-2 hover:border-accent hover:text-accent"
          }`}
        >
          {action.label}
        </button>
      ))}
      {error && <span className="text-critical w-full text-right text-[11px]">{error}</span>}
    </div>
  );
}
