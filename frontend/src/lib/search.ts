// One search field for the patient list: works out whether the user typed a
// name, a date of birth or a patient number (or a combination, e.g.
// "Müller 12.03.1960").

export type PatientQuery = {
  name?: string;
  /** ISO date YYYY-MM-DD */
  birthdate?: string;
  identifier?: string;
};

const GERMAN_DATE = /^(\d{1,2})\.(\d{1,2})\.(\d{4})$/;
const ISO_DATE = /^(\d{4})-(\d{2})-(\d{2})$/;
const MRN = /^medai-[0-9a-f]{4,}$/i;
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

function toIsoDate(token: string): string | undefined {
  const german = GERMAN_DATE.exec(token);
  const iso = ISO_DATE.exec(token);
  let year: number, month: number, day: number;
  if (german) [year, month, day] = [Number(german[3]), Number(german[2]), Number(german[1])];
  else if (iso) [year, month, day] = [Number(iso[1]), Number(iso[2]), Number(iso[3])];
  else return undefined;
  const date = new Date(Date.UTC(year, month - 1, day));
  // Reject impossible dates like 31.02.2000 (Date would roll them over).
  if (date.getUTCFullYear() !== year || date.getUTCMonth() !== month - 1 || date.getUTCDate() !== day) {
    return undefined;
  }
  return `${year}-${String(month).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
}

export function parsePatientQuery(raw: string): PatientQuery {
  const query: PatientQuery = {};
  const nameParts: string[] = [];
  for (const token of raw.trim().split(/\s+/).filter(Boolean)) {
    const date = toIsoDate(token);
    if (date) query.birthdate = date;
    else if (MRN.test(token)) query.identifier = token.toUpperCase();
    else if (UUID.test(token)) query.identifier = token.toLowerCase();
    else nameParts.push(token);
  }
  if (nameParts.length) query.name = nameParts.join(" ");
  return query;
}

/** Human-readable description of what is being searched, for the result line. */
export function describeQuery(query: PatientQuery, formatDate: (iso: string) => string): string {
  const parts: string[] = [];
  if (query.name) parts.push(`„${query.name}“`);
  if (query.birthdate) parts.push(`geboren am ${formatDate(query.birthdate)}`);
  if (query.identifier) parts.push(`PID ${query.identifier}`);
  return parts.join(", ");
}
