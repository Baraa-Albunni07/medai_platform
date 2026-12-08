import Link from "next/link";
import { Suspense } from "react";

import { RecordSkeleton } from "@/components/patient/RecordSkeleton";
import { StatusActions } from "@/components/patient/StatusActions";
import { Badge, Empty, Panel } from "@/components/ui";
import { type CarePlan, getCarePlans, getConditions } from "@/lib/api";
import { formatDate, withoutSemanticTag } from "@/lib/format";
import { orNotFound } from "@/lib/load";
import { IN_ERROR } from "@/lib/statusActions";
import { Can } from "@/components/auth/MeProvider";

const STATUS_LABEL: Record<string, string> = {
  active: "aktiv",
  "on-hold": "pausiert",
  completed: "abgeschlossen",
  revoked: "abgebrochen",
  draft: "Entwurf",
};

export default function CarePlansPage({ params }: PageProps<"/patients/[id]/careplans">) {
  return (
    <Suspense fallback={<RecordSkeleton rows={1} />}>
      <CarePlans params={params} />
    </Suspense>
  );
}

async function CarePlans({ params }: Pick<PageProps<"/patients/[id]/careplans">, "params">) {
  const { id } = await params;
  const [plans, conditions] = await orNotFound(Promise.all([getCarePlans(id), getConditions(id)]));
  const conditionNames = new Map(conditions.map((c) => [c.id, withoutSemanticTag(c.display)]));
  const active = plans.filter((p) => p.status === "active");
  const other = plans.filter((p) => p.status !== "active");

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <h2 className="text-[15px] font-semibold">
          Behandlungspläne <span className="text-ink-3 font-normal">({active.length} aktiv)</span>
        </h2>
        <Can area="careplans">
          <Link href={`/patients/${id}/document/careplan`} className="bg-accent rounded-md px-3 py-1.5 font-medium text-white">
            + Neuer Behandlungsplan
          </Link>
        </Can>
      </div>
      {plans.length === 0 ? (
        <Panel title="Behandlungspläne">
          <Empty>Keine Behandlungspläne dokumentiert.</Empty>
        </Panel>
      ) : (
        <div className="grid gap-3 lg:grid-cols-2">
          {[...active, ...other].map((plan) => (
            <PlanCard key={plan.id} plan={plan} patientId={id} conditionNames={conditionNames} />
          ))}
        </div>
      )}
    </div>
  );
}

function PlanCard({
  plan,
  patientId,
  conditionNames,
}: {
  plan: CarePlan;
  patientId: string;
  conditionNames: Map<string, string>;
}) {
  const isActive = plan.status === "active";
  return (
    <Panel
      title={withoutSemanticTag(plan.title)}
      meta={
        <Badge tone={isActive ? "ok" : "neutral"}>{STATUS_LABEL[plan.status ?? ""] ?? plan.status ?? "—"}</Badge>
      }
      action={
        <StatusActions
          patientId={patientId}
          kind="careplans"
          ids={[plan.id]}
          actions={isActive ? [{ status: "completed", label: "Abschließen" }, IN_ERROR] : [IN_ERROR]}
        />
      }
      className={isActive ? "" : "opacity-80"}
    >
      <dl className="text-ink-2 mb-2 grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 text-[12px]">
        <dt className="text-ink-3">Zeitraum</dt>
        <dd className="tabular">
          {formatDate(plan.start)} – {plan.end ? formatDate(plan.end) : "offen"}
        </dd>
        {plan.author && (
          <>
            <dt className="text-ink-3">Erstellt von</dt>
            <dd>{plan.author}</dd>
          </>
        )}
        {plan.addresses.length > 0 && (
          <>
            <dt className="text-ink-3">Behandelt</dt>
            <dd>{plan.addresses.map((cid) => conditionNames.get(cid) ?? "Diagnose").join(", ")}</dd>
          </>
        )}
      </dl>
      {plan.description && <p className="mb-2 whitespace-pre-wrap">{plan.description}</p>}
      {plan.activities.length > 0 && (
        <>
          <h3 className="text-ink-3 mb-1 text-[11px] font-semibold uppercase tracking-wide">Maßnahmen</h3>
          <ul className="list-disc space-y-0.5 pl-5">
            {plan.activities.map((activity, index) => (
              <li key={index}>{withoutSemanticTag(activity.display)}</li>
            ))}
          </ul>
        </>
      )}
    </Panel>
  );
}
