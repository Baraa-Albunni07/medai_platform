import Link from "next/link";

export default function PatientNotFound() {
  return (
    <div className="border-line bg-surface mx-auto mt-12 max-w-md rounded-lg border p-6 text-center">
      <h2 className="font-semibold">Patient not found</h2>
      <p className="text-ink-muted mt-2 text-sm">There is no patient with this ID on the FHIR server.</p>
      <Link href="/patients" className="text-accent mt-4 inline-block text-sm hover:underline">
        Back to patient search
      </Link>
    </div>
  );
}
