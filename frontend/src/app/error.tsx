"use client"; // Error boundaries must be Client Components

import { useEffect } from "react";

export default function Error({ error, retry }: { error: unknown; retry: () => void }) {
  useEffect(() => {
    console.error(error);
  }, [error]);

  return (
    <div className="border-line bg-surface mx-auto mt-12 max-w-md rounded-lg border p-6 text-center">
      <h2 className="font-semibold">The patient data could not be loaded</h2>
      <p className="text-ink-muted mt-2 text-sm">
        The backend or the FHIR server may not be running. Check{" "}
        <code className="text-xs">docker compose ps</code> and try again.
      </p>
      <button
        onClick={() => retry()}
        className="bg-accent mt-4 rounded-md px-4 py-2 text-sm font-medium text-white"
      >
        Try again
      </button>
    </div>
  );
}
