"use client";

import { useActionState } from "react";

import { saveDocumentation } from "@/app/actions";
import { CodeSearch } from "@/components/forms/CodeSearch";
import {
  DateTimeInput,
  Field,
  FictionalDataNotice,
  FormAlert,
  FormSection,
  NumberInput,
  SelectInput,
  SubmitBar,
  TextArea,
  TextInput,
} from "@/components/forms/fields";
import type { Condition, Encounter } from "@/lib/api";
import type { DocKind } from "@/lib/documentation";
import { EMPTY_FORM, type FormState } from "@/lib/forms";
import { formatDateTime, withoutSemanticTag } from "@/lib/format";
import { encounterClassLabel } from "@/lib/labels";

type Context = {
  /** Recent visits of the patient, newest first (open ones are preselected). */
  encounters: Encounter[];
  /** Active diagnoses, for indications and treatment plans. */
  conditions: Condition[];
};

export function DocumentationForm({ kind, patientId, context }: { kind: DocKind; patientId: string; context: Context }) {
  const [state, action] = useActionState(saveDocumentation.bind(null, kind, patientId), EMPTY_FORM);
  const cancelHref = `/patients/${patientId}`;
  const Fields = FIELDS[kind];
  return (
    <form action={action} className="space-y-5" noValidate>
      <FictionalDataNotice />
      <FormAlert state={state} />
      <Fields state={state} context={context} />
      <SubmitBar cancelHref={cancelHref} />
    </form>
  );
}

type FieldsProps = { state: FormState; context: Context };

function EncounterSelect({ state, context }: FieldsProps) {
  const open = context.encounters.find((e) => e.status === "in-progress");
  const options = context.encounters.slice(0, 15).map((e) => ({
    value: e.id,
    label: `${formatDateTime(e.start)} · ${encounterClassLabel(e.class_code)}${e.status === "in-progress" ? " · offen" : ""}${e.type ? ` · ${withoutSemanticTag(e.type)}` : ""}`,
  }));
  return (
    <Field label="Zugehöriger Besuch" name="encounter_id" state={state} hint="Optional: ordnet den Eintrag einem Besuch zu">
      <SelectInput name="encounter_id" state={state} defaultValue={open?.id ?? ""} options={options} placeholder="ohne Besuch" />
    </Field>
  );
}

function WhenField({ state, name = "effective", label = "Zeitpunkt" }: { state: FormState; name?: string; label?: string }) {
  return (
    <Field label={label} name={name} state={state} hint="Leer lassen für jetzt">
      <DateTimeInput name={name} state={state} />
    </Field>
  );
}

const conditionOptions = (conditions: Condition[]) =>
  [...new Map(conditions.map((c) => [c.code.code ?? c.display, c])).values()].map((c) => ({
    value: c.id,
    label: withoutSemanticTag(c.display),
  }));

const FIELDS: Record<DocKind, (props: FieldsProps) => React.ReactNode> = {
  encounter: ({ state }) => (
    <FormSection title="Besuch">
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Art" name="class_code" state={state} required>
          <SelectInput
            name="class_code"
            state={state}
            defaultValue="AMB"
            options={[
              { value: "AMB", label: "Ambulant" },
              { value: "IMP", label: "Stationär" },
              { value: "EMER", label: "Notfall" },
            ]}
          />
        </Field>
        <WhenField state={state} name="start" label="Beginn" />
        <Field label="Anlass" name="type" state={state} showError={false} className="sm:col-span-2">
          <CodeSearch name="type" catalog="encounter_types" state={state} placeholder="z. B. General examination" />
        </Field>
        <Field label="Grund / Beschwerden" name="reason" state={state} showError={false} className="sm:col-span-2">
          <CodeSearch name="reason" catalog="conditions" state={state} placeholder="z. B. Brustschmerz" />
        </Field>
      </div>
    </FormSection>
  ),

  vitals: ({ state, context }) => (
    <>
      <FormSection title="Zuordnung">
        <div className="grid gap-3 sm:grid-cols-2">
          <WhenField state={state} />
          <EncounterSelect state={state} context={context} />
        </div>
      </FormSection>
      <FormSection title="Messwerte (nur gemessene Werte eintragen)">
        <div className="grid gap-3 sm:grid-cols-3">
          <Field label="RR systolisch" name="systolic" state={state}>
            <NumberInput name="systolic" state={state} unit="mmHg" />
          </Field>
          <Field label="RR diastolisch" name="diastolic" state={state}>
            <NumberInput name="diastolic" state={state} unit="mmHg" />
          </Field>
          <Field label="Herzfrequenz" name="heart_rate" state={state}>
            <NumberInput name="heart_rate" state={state} unit="/min" />
          </Field>
          <Field label="Atemfrequenz" name="respiratory_rate" state={state}>
            <NumberInput name="respiratory_rate" state={state} unit="/min" />
          </Field>
          <Field label="Temperatur" name="temperature" state={state}>
            <NumberInput name="temperature" state={state} unit="°C" placeholder="z. B. 37,2" />
          </Field>
          <Field label="SpO₂" name="oxygen_saturation" state={state}>
            <NumberInput name="oxygen_saturation" state={state} unit="%" />
          </Field>
          <Field label="Gewicht" name="weight" state={state} hint="BMI wird automatisch berechnet">
            <NumberInput name="weight" state={state} unit="kg" />
          </Field>
          <Field label="Größe" name="height" state={state} hint="Leer: letzte gemessene Größe">
            <NumberInput name="height" state={state} unit="cm" />
          </Field>
          <Field label="Schmerz (NRS 0–10)" name="pain" state={state}>
            <NumberInput name="pain" state={state} unit="/10" />
          </Field>
        </div>
      </FormSection>
    </>
  ),

  lab: ({ state, context }) => (
    <FormSection title="Laborwert">
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Parameter (LOINC)" name="code" state={state} required showError={false} className="sm:col-span-2">
          <CodeSearch name="code" catalog="labs" state={state} placeholder="z. B. Hemoglobin A1c" allowFreeText={false} required />
        </Field>
        <Field label="Wert" name="value" state={state} required hint="Einheit wie im Katalog hinterlegt">
          <NumberInput name="value" state={state} />
        </Field>
        <WhenField state={state} label="Abnahmezeitpunkt" />
        <EncounterSelect state={state} context={context} />
      </div>
    </FormSection>
  ),

  condition: ({ state, context }) => (
    <FormSection title="Diagnose">
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Diagnose (SNOMED CT)" name="condition" state={state} required showError={false} className="sm:col-span-2">
          <CodeSearch name="condition" catalog="conditions" state={state} placeholder="z. B. Hypertension" required />
        </Field>
        <Field label="Status" name="clinical_status" state={state}>
          <SelectInput
            name="clinical_status"
            state={state}
            defaultValue="active"
            options={[
              { value: "active", label: "aktiv" },
              { value: "resolved", label: "abgeklungen" },
            ]}
          />
        </Field>
        <EncounterSelect state={state} context={context} />
        <Field label="Beginn" name="onset" state={state} hint="Leer lassen für heute">
          <TextInput name="onset" state={state} type="date" />
        </Field>
        <Field label="Ende" name="abatement" state={state} hint="Nur bei abgeklungenen Diagnosen">
          <TextInput name="abatement" state={state} type="date" />
        </Field>
        <Field label="Anmerkung" name="note" state={state} className="sm:col-span-2">
          <TextArea name="note" state={state} rows={3} />
        </Field>
      </div>
    </FormSection>
  ),

  allergy: ({ state }) => (
    <FormSection title="Allergie / Unverträglichkeit">
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Substanz" name="substance" state={state} required showError={false} className="sm:col-span-2">
          <CodeSearch name="substance" catalog="allergies" state={state} placeholder="z. B. Penicillin, Erdnuss" required />
        </Field>
        <Field label="Kategorie" name="category" state={state} required>
          <SelectInput
            name="category"
            state={state}
            options={[
              { value: "medication", label: "Medikament" },
              { value: "food", label: "Nahrungsmittel" },
              { value: "environment", label: "Umwelt" },
              { value: "biologic", label: "Biologisch" },
            ]}
            placeholder="Bitte wählen"
          />
        </Field>
        <Field label="Kritikalität" name="criticality" state={state} hint="Hoch: Risiko einer lebensbedrohlichen Reaktion">
          <SelectInput
            name="criticality"
            state={state}
            defaultValue="low"
            options={[
              { value: "low", label: "niedrig" },
              { value: "high", label: "hoch" },
              { value: "unable-to-assess", label: "nicht beurteilbar" },
            ]}
          />
        </Field>
        <Field label="Reaktion" name="reaction" state={state}>
          <TextInput name="reaction" state={state} placeholder="z. B. Urtikaria, Atemnot" />
        </Field>
        <Field label="Schweregrad der Reaktion" name="severity" state={state}>
          <SelectInput
            name="severity"
            state={state}
            options={[
              { value: "mild", label: "leicht" },
              { value: "moderate", label: "mittel" },
              { value: "severe", label: "schwer" },
            ]}
            placeholder="—"
          />
        </Field>
      </div>
    </FormSection>
  ),

  medication: ({ state, context }) => (
    <FormSection title="Verordnung">
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Präparat (RxNorm)" name="medication" state={state} required showError={false} className="sm:col-span-2">
          <CodeSearch name="medication" catalog="medications" state={state} placeholder="z. B. lisinopril, Ibuprofen" required />
        </Field>
        <Field label="Dosierung" name="dosage" state={state} required className="sm:col-span-2" hint='z. B. "1-0-1 nach dem Essen" oder "bei Bedarf, max. 3x täglich"'>
          <TextInput name="dosage" state={state} />
        </Field>
        <Field label="Indikation (aktive Diagnose)" name="reason_condition_id" state={state}>
          <SelectInput name="reason_condition_id" state={state} options={conditionOptions(context.conditions)} placeholder="—" />
        </Field>
        <Field label="oder Indikation als Freitext" name="reason_text" state={state}>
          <TextInput name="reason_text" state={state} />
        </Field>
        <Field label="Beginn" name="start" state={state} hint="Leer lassen für heute">
          <TextInput name="start" state={state} type="date" />
        </Field>
        <EncounterSelect state={state} context={context} />
      </div>
    </FormSection>
  ),

  careplan: ({ state, context }) => (
    <FormSection title="Behandlungsplan">
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Titel" name="title" state={state} required className="sm:col-span-2">
          <TextInput name="title" state={state} placeholder="z. B. Blutdruckeinstellung" />
        </Field>
        <Field label="Ziel / Beschreibung" name="description" state={state} className="sm:col-span-2">
          <TextArea name="description" state={state} rows={3} placeholder="z. B. Zielwert < 140/90 mmHg in 3 Monaten" />
        </Field>
        <Field label="Maßnahmen" name="activities" state={state} className="sm:col-span-2" hint="Eine Maßnahme pro Zeile">
          <TextArea name="activities" state={state} rows={4} placeholder={"Heim-Blutdruckmessung täglich\nErnährungsberatung\nKontrolle in 4 Wochen"} />
        </Field>
        <Field label="Beginn" name="start" state={state} hint="Leer lassen für heute">
          <TextInput name="start" state={state} type="date" />
        </Field>
        <Field label="Geplantes Ende" name="end" state={state}>
          <TextInput name="end" state={state} type="date" />
        </Field>
        {context.conditions.length > 0 && (
          <fieldset className="sm:col-span-2">
            <legend className="text-ink-2 mb-1 text-[12px] font-medium">Behandelte Diagnosen</legend>
            <div className="grid gap-1 sm:grid-cols-2">
              {conditionOptions(context.conditions).map((c) => (
                <label key={c.value} className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    name="condition_ids"
                    value={c.value}
                    defaultChecked={state.values?.condition_ids === c.value}
                    className="accent-[var(--accent)]"
                  />
                  {c.label}
                </label>
              ))}
            </div>
          </fieldset>
        )}
      </div>
    </FormSection>
  ),

  note: ({ state, context }) => (
    <FormSection title="Notiz">
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Titel" name="title" state={state} required>
          <TextInput name="title" state={state} placeholder="z. B. Visite, Aufnahmebefund" />
        </Field>
        <Field label="Art" name="kind" state={state}>
          <SelectInput
            name="kind"
            state={state}
            defaultValue="progress"
            options={[
              { value: "progress", label: "Verlaufsnotiz" },
              { value: "consult", label: "Konsil" },
              { value: "procedure", label: "Eingriffsbericht" },
              { value: "discharge", label: "Entlassbrief" },
            ]}
          />
        </Field>
        <Field label="Text" name="text" state={state} required className="sm:col-span-2">
          <TextArea name="text" state={state} rows={12} />
        </Field>
        <EncounterSelect state={state} context={context} />
      </div>
    </FormSection>
  ),
};
