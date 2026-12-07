"use client";

import Link from "next/link";
import { useEffect, useRef } from "react";

import { DOC_META, DOC_KINDS } from "@/lib/documentation";

/**
 * "Dokumentieren" menu in the patient banner. A native <details> element, so
 * it opens without JavaScript; with JavaScript it also closes on outside click.
 */
export function DocumentMenu({ patientId }: { patientId: string }) {
  const ref = useRef<HTMLDetailsElement>(null);

  useEffect(() => {
    const close = (event: MouseEvent) => {
      if (ref.current?.open && !ref.current.contains(event.target as Node)) ref.current.open = false;
    };
    document.addEventListener("click", close);
    return () => document.removeEventListener("click", close);
  }, []);

  return (
    <details ref={ref} className="relative">
      <summary className="bg-accent flex cursor-pointer list-none items-center gap-1.5 rounded-md px-3 py-1.5 text-[13px] font-medium text-white [&::-webkit-details-marker]:hidden">
        + Dokumentieren
      </summary>
      <ul className="border-line bg-surface absolute right-0 z-30 mt-1 w-60 overflow-hidden rounded-md border py-1 shadow-lg">
        {DOC_KINDS.map((kind) => (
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
