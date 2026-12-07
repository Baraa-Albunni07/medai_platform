import { Card } from "@/components/Card";
import type { Medication } from "@/lib/api";
import { formatDate } from "@/lib/format";

type MedicationGroup = {
  display: string;
  orders: number;
  latest: Medication;
  active: boolean;
};

/** One row per drug: Synthea writes a new order for every refill. */
function groupByDrug(medications: Medication[]): MedicationGroup[] {
  const groups = new Map<string, MedicationGroup>();
  // Input is sorted newest first, so the first order seen per drug is the latest.
  for (const med of medications) {
    const key = med.code.code ?? med.display;
    const group = groups.get(key);
    if (group) {
      group.orders += 1;
      group.active ||= med.status === "active";
    } else {
      groups.set(key, { display: med.display, orders: 1, latest: med, active: med.status === "active" });
    }
  }
  return [...groups.values()];
}

export function MedicationList({ medications }: { medications: Medication[] }) {
  const groups = groupByDrug(medications);
  const current = groups.filter((g) => g.active);
  const past = groups.filter((g) => !g.active);

  return (
    <Card title="Medication" aside={<span className="text-ink-muted text-xs">{groups.length} drugs</span>}>
      {groups.length === 0 ? (
        <p className="text-ink-muted text-sm">No medication orders.</p>
      ) : (
        <div className="space-y-4">
          <MedicationSection title="Current" groups={current} empty="No active medication." />
          {past.length > 0 && <MedicationSection title="Past" groups={past} muted />}
        </div>
      )}
    </Card>
  );
}

function MedicationSection({
  title,
  groups,
  empty,
  muted = false,
}: {
  title: string;
  groups: MedicationGroup[];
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
              <div className={muted ? "" : "font-medium"}>{g.display}</div>
              <div className="text-ink-muted text-xs">
                {g.latest.reason && <>{g.latest.reason} · </>}
                last {formatDate(g.latest.authored_on)}
                {g.orders > 1 && <> · {g.orders} orders</>}
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
