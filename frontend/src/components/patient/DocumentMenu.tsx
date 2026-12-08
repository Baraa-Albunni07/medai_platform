"use client";

import Link from "next/link";
import { Suspense, useEffect, useRef } from "react";

import { useMe } from "@/components/auth/MeProvider";
import { DOC_META, DOC_KINDS } from "@/lib/documentation";
import { mayWrite } from "@/lib/permissions";

/**
 * "Dokumentieren" menu in the patient banner. A native <details> element, so
 * it opens without JavaScript; with JavaScript it also closes on outside click.
 * Lists only what the user's role may document.
 */
export function DocumentMenu({ patientId }: { patientId: string }) {
  return (
    <Suspense fallback={null}>
      <Menu patientId={patientId} />
    </Suspense>
  );
}

function Menu({ patientId }: { patientId: string }) {
  const ref = useRef<HTMLDetailsElement>(null);
  const me = useMe();
  const kinds = DOC_KINDS.filter((kind) => mayWrite(me, DOC_META[kind].endpoint));

  useEffect(() => {
    const close = (event: MouseEvent) => {
      if (ref.current?.open && !ref.current.contains(event.target as Node)) ref.current.open = false;
    };
    document.addEventListener("click", close);
    return () => document.removeEventListener("click", close);
  }, []);

  if (kinds.length === 0) return null;
  return (
    <details ref={ref} className="relative">
      <summary className="bg-accent flex cursor-pointer list-none items-center gap-1.5 rounded-md px-3 py-1.5 text-[13px] font-medium text-white [&::-webkit-details-marker]:hidden">
        + Dokumentieren
      </summary>
      <ul className="border-line bg-surface absolute right-0 z-30 mt-1 w-60 overflow-hidden rounded-md border py-1 shadow-lg">
        {kinds.map((kind) => (
          <li key={kind}>
            <Link
              href={`/patients/${patientId}/document/${kind}`}
              onClick={() => ref.current?.removeAttribute("open")}
              className="hover:bg-surface-2 block px-3 py-1.5"
            >
              {DOC_META[kind].title}
            </Link>
          </li>
        ))}
      </ul>
    </details>
  );
}
