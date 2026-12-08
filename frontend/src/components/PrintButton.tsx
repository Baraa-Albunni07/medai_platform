"use client";

import { PrinterIcon } from "@/components/icons";

export function PrintButton() {
  return (
    <button
      type="button"
      onClick={() => window.print()}
      className="bg-accent flex items-center gap-1.5 rounded-md px-3 py-1.5 font-medium text-white print:hidden"
    >
      <PrinterIcon className="size-4" />
      Drucken / als PDF speichern
    </button>
  );
}
