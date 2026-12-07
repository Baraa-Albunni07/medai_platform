import { Badge } from "@/components/ui";
import { conditionStatusLabel, encounterClassLabel, medicationStatusLabel } from "@/lib/labels";

export function EncounterClassBadge({ code }: { code: string | null }) {
  const tone = code === "EMER" ? "critical" : code === "IMP" ? "warning" : "neutral";
  return <Badge tone={tone}>{encounterClassLabel(code)}</Badge>;
}

export function ConditionStatusBadge({ status }: { status: string | null }) {
  const tone = status === "active" || status === "recurrence" || status === "relapse" ? "accent" : "neutral";
  return <Badge tone={tone}>{conditionStatusLabel(status)}</Badge>;
}

export function MedicationStatusBadge({ active, status }: { active: boolean; status: string | null }) {
  return <Badge tone={active ? "ok" : "neutral"}>{active ? "aktiv" : medicationStatusLabel(status)}</Badge>;
}
