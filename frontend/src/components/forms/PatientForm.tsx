"use client";

import { useActionState } from "react";

import { savePatient } from "@/app/actions";
import {
  Field,
  FictionalDataNotice,
  FormAlert,
  FormSection,
  SelectInput,
  SubmitBar,
  TextInput,
} from "@/components/forms/fields";
import type { PatientDetail } from "@/lib/api";
import { EMPTY_FORM } from "@/lib/forms";

const GENDERS = [
  { value: "female", label: "weiblich" },
  { value: "male", label: "männlich" },
  { value: "other", label: "divers" },
  { value: "unknown", label: "unbekannt" },
];

const MARITAL = [
  { value: "S", label: "ledig" },
  { value: "M", label: "verheiratet" },
  { value: "D", label: "geschieden" },
  { value: "W", label: "verwitwet" },
  { value: "T", label: "eingetragene Partnerschaft" },
  { value: "UNK", label: "unbekannt" },
];

const LANGUAGES = [
  { value: "de", label: "Deutsch" },
  { value: "en", label: "Englisch" },
  { value: "tr", label: "Türkisch" },
  { value: "ar", label: "Arabisch" },
  { value: "ru", label: "Russisch" },
  { value: "pl", label: "Polnisch" },
  { value: "uk", label: "Ukrainisch" },
  { value: "fr", label: "Französisch" },
  { value: "es", label: "Spanisch" },
  { value: "it", label: "Italienisch" },
];

// Synthea stores marital status as code + English display; map back to the code.
const MARITAL_FROM_TEXT: Record<string, string> = {
  "Never Married": "S",
  Married: "M",
  Divorced: "D",
  Widowed: "W",
  "Domestic partner": "T",
};

/** Register a new patient (patient undefined) or edit demographics. */
export function PatientForm({ patient }: { patient?: PatientDetail }) {
  const [state, action] = useActionState(savePatient.bind(null, patient?.id ?? null), EMPTY_FORM);
  const cancelHref = patient ? `/patients/${patient.id}` : "/patients";
  const address = patient?.address;
  // Keep a language the list does not offer (e.g. Synthea's "en-US") selectable,
  // so saving the form never drops it.
  const languageCode = patient ? (patient.language_code ?? "") : "de";
  const languages =
    languageCode && !LANGUAGES.some((l) => l.value === languageCode)
      ? [...LANGUAGES, { value: languageCode, label: patient?.language ?? languageCode }]
      : LANGUAGES;

  return (
    <form action={action} className="space-y-5" noValidate>
      <FictionalDataNotice />
      <FormAlert state={state} />

      <FormSection title="Person">
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Nachname" name="family" state={state} required>
            <TextInput name="family" state={state} defaultValue={patient?.family ?? ""} autoComplete="off" />
          </Field>
          <Field label="Vorname(n)" name="given" state={state} required hint="Mehrere Vornamen mit Leerzeichen trennen">
            <TextInput name="given" state={state} defaultValue={patient?.given.join(" ")} autoComplete="off" />
          </Field>
          <Field label="Geschlecht" name="gender" state={state} required>
            <SelectInput name="gender" state={state} defaultValue={patient?.gender ?? ""} options={GENDERS} placeholder="Bitte wählen" />
          </Field>
          <Field label="Geburtsdatum" name="birth_date" state={state} required>
            <TextInput name="birth_date" state={state} type="date" defaultValue={patient?.birth_date ?? ""} />
          </Field>
          <Field label="Familienstand" name="marital_status" state={state}>
            <SelectInput
              name="marital_status"
              state={state}
              defaultValue={MARITAL_FROM_TEXT[patient?.marital_status ?? ""] ?? ""}
              options={MARITAL}
              placeholder="—"
            />
          </Field>
          <Field label="Sprache" name="language" state={state}>
            <SelectInput name="language" state={state} defaultValue={languageCode} options={languages} placeholder="—" />
          </Field>
        </div>
      </FormSection>

      <FormSection title="Kontakt">
        <div className="grid gap-3 sm:grid-cols-6">
          <Field label="Straße, Hausnummer" name="address_line" state={state} className="sm:col-span-6">
            <TextInput name="address_line" state={state} defaultValue={address?.line.join(", ")} autoComplete="off" />
          </Field>
          <Field label="PLZ" name="postal_code" state={state} className="sm:col-span-2">
            <TextInput name="postal_code" state={state} defaultValue={address?.postal_code ?? ""} autoComplete="off" />
          </Field>
          <Field label="Ort" name="city" state={state} className="sm:col-span-4">
            <TextInput name="city" state={state} defaultValue={address?.city ?? ""} autoComplete="off" />
          </Field>
          <Field label="Land" name="country" state={state} className="sm:col-span-3">
            <TextInput name="country" state={state} defaultValue={address?.country ?? "DE"} autoComplete="off" />
          </Field>
          <Field label="Telefon" name="phone" state={state} className="sm:col-span-3">
            <TextInput name="phone" state={state} type="tel" defaultValue={patient?.phone ?? ""} autoComplete="off" />
          </Field>
        </div>
      </FormSection>

      <SubmitBar cancelHref={cancelHref} label={patient ? "Änderungen speichern" : "Patient anlegen"} />
    </form>
  );
}
