import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { searchPatients } from "@/lib/api";
import { capitalize, formatDate } from "@/lib/format";

export const metadata: Metadata = { title: "Patients" };

const PAGE_SIZE = 20;

// The page itself is static; everything that depends on the URL query streams in
// behind <Suspense> (required with Cache Components, and gives instant navigation).
export default function PatientsPage({ searchParams }: PageProps<"/patients">) {
  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">Patients</h1>
      <Suspense fallback={<SearchForm query="" pending />}>
        <PatientSearch searchParams={searchParams} />
      </Suspense>
    </div>
  );
}

async function PatientSearch({ searchParams }: Pick<PageProps<"/patients">, "searchParams">) {
  const params = await searchParams;
  const query = (typeof params.q === "string" ? params.q : "").trim().slice(0, 100);
  const page = Math.max(1, Number(params.page) || 1);
  const result = await searchPatients({ name: query || undefined, page, pageSize: PAGE_SIZE });
  const pageCount = Math.max(1, Math.ceil(result.total / PAGE_SIZE));

  return (
    <>
      <SearchForm query={query} />
      <p className="text-ink-muted text-sm">
        {result.total} {result.total === 1 ? "patient" : "patients"}
        {query && <> matching “{query}”</>}
      </p>

      {result.items.length === 0 ? (
        <p className="border-line bg-surface rounded-lg border p-6 text-sm">No patients found.</p>
      ) : (
        <div className="border-line bg-surface overflow-x-auto rounded-lg border">
          <table className="w-full text-sm">
            <thead className="text-ink-muted border-line border-b text-left text-xs">
              <tr>
                <th className="px-4 py-2 font-medium">Name</th>
                <th className="px-4 py-2 font-medium">Gender</th>
                <th className="px-4 py-2 font-medium">Date of birth</th>
                <th className="px-4 py-2 font-medium">MRN</th>
              </tr>
            </thead>
            <tbody>
              {result.items.map((p) => (
                <tr key={p.id} className="border-line hover:bg-page border-b last:border-0">
                  <td className="px-4 py-2">
                    <Link href={`/patients/${p.id}`} className="text-accent font-medium hover:underline">
                      {p.name}
                    </Link>
                  </td>
                  <td className="px-4 py-2">{capitalize(p.gender)}</td>
                  <td className="tabular px-4 py-2">{formatDate(p.birth_date)}</td>
                  <td className="text-ink-muted tabular px-4 py-2 font-mono text-xs">
                    {p.mrn ? p.mrn.slice(0, 8) : "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {pageCount > 1 && <Pagination query={query} page={page} pageCount={pageCount} />}
    </>
  );
}

function SearchForm({ query, pending = false }: { query: string; pending?: boolean }) {
  // A plain GET form: works without JavaScript and keeps the search in the URL.
  return (
    <form action="/patients" className="flex gap-2" role="search">
      <label htmlFor="q" className="sr-only">
        Search by name
      </label>
      <input
        id="q"
        name="q"
        defaultValue={query}
        placeholder="Search by name, e.g. “Smith”"
        className="border-line bg-surface focus:outline-accent w-full max-w-md rounded-md border px-3 py-2 text-sm"
        disabled={pending}
      />
      <button
        type="submit"
        className="bg-accent rounded-md px-4 py-2 text-sm font-medium text-white disabled:opacity-60"
        disabled={pending}
      >
        Search
      </button>
    </form>
  );
}

function Pagination({ query, page, pageCount }: { query: string; page: number; pageCount: number }) {
  const href = (target: number) => {
    const params = new URLSearchParams();
    if (query) params.set("q", query);
    params.set("page", String(target));
    return `/patients?${params}`;
  };
  const linkClass = "border-line bg-surface rounded-md border px-3 py-1.5";
  return (
    <nav className="flex items-center gap-3 text-sm" aria-label="Pagination">
      {page > 1 ? (
        <Link href={href(page - 1)} className={linkClass}>
          ← Previous
        </Link>
      ) : (
        <span className={`${linkClass} opacity-40`}>← Previous</span>
      )}
      <span className="text-ink-muted tabular">
        Page {page} of {pageCount}
      </span>
      {page < pageCount ? (
        <Link href={href(page + 1)} className={linkClass}>
          Next →
        </Link>
      ) : (
        <span className={`${linkClass} opacity-40`}>Next →</span>
      )}
    </nav>
  );
}
