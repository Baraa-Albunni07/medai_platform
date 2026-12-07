// Pure grouping logic for the patient record, kept out of the components
// so it can be unit tested without rendering.

import type { Condition, Medication } from "@/lib/api";
import { withoutSemanticTag } from "@/lib/format";

// SNOMED tags Synthea uses for social and administrative entries, as opposed
// to diseases ("disorder"): e.g. "Stress (finding)", "Medication review due (situation)".
export const NON_DISEASE_KINDS = new Set(["finding", "situation"]);

export const isNonDisease = (condition: Condition) => NON_DISEASE_KINDS.has(condition.kind ?? "");

export type MedicationGroup = {
  display: string;
  orders: number;
  latest: Medication;
  /** Date of the first (oldest) order of this drug. */
  firstOrdered: string | null;
  active: boolean;
};

/**
 * One row per drug: Synthea writes a new order for every refill.
 * Expects medications sorted newest first (as the backend returns them),
 * so the first order seen per drug is its latest, the last one its oldest.
 */
export function groupByDrug(medications: Medication[]): MedicationGroup[] {
  const groups = new Map<string, MedicationGroup>();
  for (const med of medications) {
    const key = med.code.code ?? med.display;
    const active = med.status === "active";
    const group = groups.get(key);
    if (group) {
      group.orders += 1;
      group.active ||= active;
      group.firstOrdered = med.authored_on ?? group.firstOrdered;
    } else {
      groups.set(key, {
        display: med.display,
        orders: 1,
        latest: med,
        firstOrdered: med.authored_on,
        active,
      });
    }
  }
  return [...groups.values()];
}

export type ConditionGroup = {
  display: string;
  latest: Condition;
  /** Onset of the first (oldest) episode. */
  firstOnset: string | null;
  episodes: number;
  active: boolean;
};

/**
 * Recurring diagnoses (e.g. repeated viral sinusitis) become one row.
 * Expects conditions sorted by onset, newest first.
 */
export function groupByCode(conditions: Condition[]): ConditionGroup[] {
  const groups = new Map<string, ConditionGroup>();
  for (const condition of conditions) {
    const key = condition.code.code ?? condition.display;
    const active = condition.clinical_status === "active";
    const group = groups.get(key);
    if (group) {
      group.episodes += 1;
      group.active ||= active;
      group.firstOnset = condition.onset ?? group.firstOnset;
    } else {
      groups.set(key, {
        display: withoutSemanticTag(condition.display),
        latest: condition,
        firstOnset: condition.onset,
        episodes: 1,
        active,
      });
    }
  }
  return [...groups.values()];
}
