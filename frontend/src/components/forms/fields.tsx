"use client";

// Form building blocks for clinical data entry: dense, labelled, with
// German error messages directly at the field.

import { useState } from "react";
import { useFormStatus } from "react-dom";

import { AlertIcon } from "@/components/icons";
import type { FormState } from "@/lib/forms";

export const inputClass =
  "border-line-strong bg-surface focus:border-accent focus:ring-accent/20 w-full rounded-md border px-2.5 py-1.5 text-[13px] outline-none focus:ring-2 aria-[invalid=true]:border-critical";

export function Field({
  label,
  name,
  state,
  hint,
  required = false,
  showError = true,
  children,
  className = "",
}: {
  label: string;
  name: string;
  state: FormState;
  hint?: string;
  required?: boolean;
  /** false for inputs that render their own message (CodeSearch). */
  showError?: boolean;
  children: React.ReactNode;
  className?: string;
}) {
  const error = showError ? state.fieldErrors?.[name] : undefined;
  return (
    <div className={className}>
      <label htmlFor={name} className="text-ink-2 mb-1 block text-[12px] font-medium">
        {label}
        {required && <span className="text-critical"> *</span>}
      </label>
      {children}
      {error ? (
        <p id={`${name}-error`} className="text-critical mt-1 text-[12px]">
          {error}
        </p>
      ) : (
        hint && <p className="text-ink-3 mt-1 text-[11.5px]">{hint}</p>
      )}
    </div>
  );
}

const fieldProps = (name: string, state: FormState) => ({
  id: name,
  name,
  "aria-invalid": state.fieldErrors?.[name] ? true : undefined,
  "aria-describedby": state.fieldErrors?.[name] ? `${name}-error` : undefined,
});

export function TextInput({
  name,
  state,
  defaultValue,
  ...rest
}: { name: string; state: FormState; defaultValue?: string } & Omit<
  React.InputHTMLAttributes<HTMLInputElement>,
  "name" | "defaultValue"
>) {
  return (
    <input
      {...fieldProps(name, state)}
      defaultValue={state.values?.[name] ?? defaultValue}
      className={inputClass}
      {...rest}
    />
  );
}

/** Decimal input that accepts a German comma ("37,2"), with a unit suffix. */
export function NumberInput({
  name,
  state,
  unit,
  placeholder,
}: {
  name: string;
  state: FormState;
  unit?: string;
  placeholder?: string;
}) {
  return (
    <div className="relative">
      <input
        {...fieldProps(name, state)}
        defaultValue={state.values?.[name]}
        inputMode="decimal"
        autoComplete="off"
        placeholder={placeholder}
        className={`${inputClass} tabular ${unit ? "pr-14" : ""}`}
      />
      {unit && (
        <span className="text-ink-3 pointer-events-none absolute right-2.5 top-1/2 -translate-y-1/2 text-[12px]">
          {unit}
        </span>
      )}
    </div>
  );
}

export function SelectInput({
  name,
  state,
  defaultValue,
  options,
  placeholder,
}: {
  name: string;
  state: FormState;
  defaultValue?: string;
  options: { value: string; label: string }[];
  placeholder?: string;
}) {
  return (
    <select {...fieldProps(name, state)} defaultValue={state.values?.[name] ?? defaultValue ?? ""} className={inputClass}>
      {placeholder !== undefined && <option value="">{placeholder}</option>}
      {options.map((o) => (
        <option key={o.value} value={o.value}>
          {o.label}
        </option>
      ))}
    </select>
  );
}

export function TextArea({
  name,
  state,
  rows = 4,
  placeholder,
  defaultValue,
}: {
  name: string;
  state: FormState;
  rows?: number;
  placeholder?: string;
  defaultValue?: string;
}) {
  return (
    <textarea
      {...fieldProps(name, state)}
      rows={rows}
      placeholder={placeholder}
      defaultValue={state.values?.[name] ?? defaultValue}
      className={`${inputClass} resize-y leading-relaxed`}
    />
  );
}

/**
 * Date and time in the user's local time. The visible input has no name; a
 * hidden input carries the same moment as an ISO timestamp with time zone, so
 * the server stores the correct instant. Empty means "now" (set by the server).
 */
export function DateTimeInput({ name, state }: { name: string; state: FormState }) {
  const [iso, setIso] = useState(state.values?.[name] ?? "");
  return (
    <>
      <input
        id={name}
        type="datetime-local"
        className={inputClass}
        aria-invalid={state.fieldErrors?.[name] ? true : undefined}
        onChange={(e) => setIso(e.target.value ? new Date(e.target.value).toISOString() : "")}
      />
      <input type="hidden" name={name} value={iso} />
    </>
  );
}

export function FormAlert({ state }: { state: FormState }) {
  if (!state.formError) return null;
  return (
    <div role="alert" className="border-critical/30 bg-critical-soft text-critical flex items-start gap-2 rounded-md border px-3 py-2">
      <AlertIcon className="mt-0.5 size-4 shrink-0" />
      <span>{state.formError}</span>
    </div>
  );
}

export function FictionalDataNotice() {
  return (
    <p className="border-warning/30 bg-warning-soft text-warning rounded-md border px-3 py-2 text-[12px]">
      Nur fiktive Daten eingeben. Dies ist ein Forschungsprototyp ohne Anmeldung und Datenschutzkonzept,
      keine echten Patientendaten.
    </p>
  );
}

export function SubmitBar({ cancelHref, label = "Speichern" }: { cancelHref: string; label?: string }) {
  const { pending } = useFormStatus();
  return (
    <div className="border-line flex items-center justify-end gap-2 border-t pt-3">
      <a href={cancelHref} className="text-ink-2 hover:bg-surface-2 rounded-md px-3 py-1.5">
        Abbrechen
      </a>
      <button
        type="submit"
        disabled={pending}
        className="bg-accent rounded-md px-4 py-1.5 font-medium text-white disabled:opacity-60"
      >
        {pending ? "Speichert …" : label}
      </button>
    </div>
  );
}

export function FormSection({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <fieldset className="space-y-3">
      <legend className="text-ink-3 mb-1 text-[11px] font-semibold uppercase tracking-wide">{title}</legend>
      {children}
    </fieldset>
  );
}
