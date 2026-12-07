import Link from "next/link";

export default function PatientNotFound() {
  return (
    <div className="border-line bg-surface mx-auto mt-16 max-w-md rounded-md border p-6 text-center">
      <h2 className="text-[15px] font-semibold">Patient nicht gefunden</h2>
      <p className="text-ink-3 mt-1.5">Zu dieser ID gibt es keinen Patienten im FHIR-Server.</p>
      <Link href="/patients" className="text-accent mt-4 inline-block hover:underline">
        Zur Patientenliste
      </Link>
    </div>
  );
}
