"use client"; // Error boundaries must be Client Components

import { useEffect } from "react";

export default function Error({ error, retry }: { error: unknown; retry: () => void }) {
  useEffect(() => {
    console.error(error);
  }, [error]);

  return (
    <div className="border-line bg-surface mx-auto mt-16 max-w-md rounded-md border p-6 text-center">
      <h2 className="text-[15px] font-semibold">Daten konnten nicht geladen werden</h2>
      <p className="text-ink-3 mt-1.5">
        Backend oder FHIR-Server sind eventuell nicht erreichbar. Prüfen Sie{" "}
        <code className="text-[12px]">docker compose ps</code> und versuchen Sie es erneut.
      </p>
      <button
        onClick={() => retry()}
        className="bg-accent mt-4 rounded-md px-4 py-1.5 font-medium text-white"
      >
        Erneut versuchen
      </button>
    </div>
  );
}
