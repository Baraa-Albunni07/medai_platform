import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { SearchIcon } from "@/components/icons";
import { Empty, PageHeader } from "@/components/ui";
import { searchPatients } from "@/lib/api";
import { formatDate, formatPatientName, shortId } from "@/lib/format";
import { genderLabel } from "@/lib/labels";
import { describeQuery, parsePatientQuery } from "@/lib/search";
import { Can } from "@/components/auth/MeProvider";

export const metadata: Metadata = { title: "Patienten" };

const PAGE_SIZE = 25;

// Static shell; the query-dependent part streams in behind <Suspense>
// (required with Cache Components, and makes navigation instant).
export default function PatientsPage({ searchParams }: PageProps<"/patients">) {
  return (
    <div className="p-4">
      <Suspense fallback={<ListSkeleton />}>
        <PatientList searchParams={searchParams} />
      </Suspense>
    </div>
  );
}

async function PatientList({ searchParams }: Pick<PageProps<"/patients">, "searchParams">) {
  const params = await searchParams;
  const query = (typeof params.q === "string" ? params.q : "").trim().slice(0, 100);
  const page = Math.max(1, Number(params.page) || 1);
  const criteria = parsePatientQuery(query);
  const result = await searchPatients({ ...criteria, page, pageSize: PAGE_SIZE });
  const pageCount = Math.max(1, Math.ceil(result.total / PAGE_SIZE));
  const from = result.total === 0 ? 0 : (page - 1) * PAGE_SIZE + 1;
  const to = Math.min(page * PAGE_SIZE, result.total);

  return (
    <>
      <PageHeader
        title="Patienten"
        meta={
          query
            ? `${result.total} Treffer für ${describeQuery(criteria, formatDate)}`
            : `${result.total} Patienten im FHIR-Server`
        }
      >
        <form action="/patients" role="search" className="relative">
          <label htmlFor="q" className="sr-only">
            Name, Geburtsdatum oder PID
          </label>
          <SearchIcon className="text-ink-3 pointer-events-none absolute left-2.5 top-1/2 size-4 -translate-y-1/2" />
          <input
            id="q"
            name="q"
            defaultValue={query}
            placeholder="Name, Geburtsdatum oder PID"
            className="border-line bg-surface focus:border-accent w-72 rounded-md border py-1.5 pl-8 pr-3 outline-none"
          />
        </form>
        {query && (
          <Link href="/patients" className="text-accent text-[12px] hover:underline">
            Filter zurücksetzen
          </Link>
        )}
        <Can area="patients">
          <Link href="/patients/new" className="bg-accent rounded-md px-3 py-1.5 font-medium text-white">
            + Neuer Patient
          </Link>
        </Can>
      </PageHeader>

      <div className="border-line bg-surface overflow-hidden rounded-md border">
        {result.items.length === 0 ? (
          <Empty>Keine Patienten gefunden.</Empty>
        ) : (
          <table className="kis-table">
            <thead>
              <tr>
                <th>Name</th>
                <th>Geschlecht</th>
                <th>Geburtsdatum</th>
                <th className="text-right">Alter</th>
                <th>PID</th>
                <th aria-label="Status" />
              </tr>
            </thead>
            <tbody>
              {result.items.map((p) => (
                <tr key={p.id}>
                  <td>
                    <Link href={`/patients/${p.id}`} className="text-accent font-medium hover:underline">
                      {formatPatientName(p.family, p.given, p.name)}
                    </Link>
                  </td>
                  <td>{genderLabel(p.gender)}</td>
                  <td className="tabular">{formatDate(p.birth_date)}</td>
                  <td className="tabular text-right">{p.age ?? "—"}</td>
                  <td className="text-ink-3 tabular font-mono text-[12px]" title={p.mrn ?? p.id}>
                    {shortId(p.mrn ?? p.id)}
                  </td>
                  <td className="text-ink-3 text-[12px]">{p.deceased ? "verstorben" : ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        <footer className="border-line text-ink-3 flex items-center gap-3 border-t px-3 py-2 text-[12px]">
          <span className="tabular">
            {from}–{to} von {result.total}
          </span>
          {pageCount > 1 && <Pagination query={query} page={page} pageCount={pageCount} />}
        </footer>
      </div>
    </>
  );
}

function Pagination({ query, page, pageCount }: { query: string; page: number; pageCount: number }) {
  const href = (target: number) => {
    const params = new URLSearchParams();
    if (query) params.set("q", query);
    params.set("page", String(target));
    return `/patients?${params}`;
  };
  const button = "border-line bg-surface rounded border px-2 py-0.5";
  return (
    <nav className="ml-auto flex items-center gap-2" aria-label="Seitennavigation">
      {page > 1 ? (
        <Link href={href(page - 1)} className={`${button} text-ink hover:bg-surface-2`}>
          ‹ Zurück
        </Link>
      ) : (
        <span className={`${button} opacity-40`}>‹ Zurück</span>
      )}
      <span className="tabular">
        Seite {page} von {pageCount}
      </span>
      {page < pageCount ? (
        <Link href={href(page + 1)} className={`${button} text-ink hover:bg-surface-2`}>
          Weiter ›
        </Link>
      ) : (
        <span className={`${button} opacity-40`}>Weiter ›</span>
      )}
    </nav>
  );
}

function ListSkeleton() {
  return (
    <div aria-busy="true" aria-label="Patientenliste wird geladen">
      <div className="bg-line mb-3 h-6 w-40 animate-pulse rounded" />
      <div className="border-line bg-surface h-[480px] animate-pulse rounded-md border" />
    </div>
  );
}
