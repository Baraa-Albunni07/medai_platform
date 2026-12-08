import { Suspense } from "react";

import { PatientBanner, PatientBannerSkeleton } from "@/components/patient/PatientBanner";

// Shared frame of every record view: sticky patient banner with tabs on top,
// the selected view below. The banner streams in; the frame renders instantly.
export default function PatientLayout({ children, params }: LayoutProps<"/patients/[id]">) {
  return (
    <>
      <Suspense fallback={<PatientBannerSkeleton />}>
        <Banner params={params} />
      </Suspense>
      <div className="p-4 print:p-0">{children}</div>
    </>
  );
}

async function Banner({ params }: Pick<LayoutProps<"/patients/[id]">, "params">) {
  const { id } = await params;
  return <PatientBanner patientId={id} />;
}
