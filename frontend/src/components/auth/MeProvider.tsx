"use client";

import { createContext, Suspense, use } from "react";

import { AREA_LABELS, type Area, type Me, mayWrite } from "@/lib/permissions";

// The logged-in user for client components. The clinic layout starts loading
// GET /me once and hands the promise down; components unwrap it with use().

const MeContext = createContext<Promise<Me> | null>(null);

export function MeProvider({ me, children }: { me: Promise<Me>; children: React.ReactNode }) {
  return <MeContext value={me}>{children}</MeContext>;
}

export function useMe(): Me {
  const me = use(MeContext);
  if (!me) throw new Error("useMe() outside <MeProvider>");
  return use(me);
}

/**
 * Renders its children only if the user's role may document in `area`.
 * Hiding is for clarity; the backend refuses such writes anyway.
 */
export function Can({ area, children }: { area: Area; children: React.ReactNode }) {
  return (
    <Suspense fallback={null}>
      <CanInner area={area}>{children}</CanInner>
    </Suspense>
  );
}

function CanInner({ area, children }: { area: Area; children: React.ReactNode }) {
  return mayWrite(useMe(), area) ? children : null;
}

/** Page-level guard for forms: the form, or a notice that the role may not use it. */
export function RequireWrite({ area, children }: { area: Area; children: React.ReactNode }) {
  return (
    <Suspense fallback={null}>
      <RequireWriteInner area={area}>{children}</RequireWriteInner>
    </Suspense>
  );
}

function RequireWriteInner({ area, children }: { area: Area; children: React.ReactNode }) {
  const me = useMe();
  if (mayWrite(me, area)) return children;
  return (
    <p role="alert" className="border-warning/30 bg-warning-soft text-warning rounded-md border px-3 py-2 text-[13px]">
      {`Ihre Rolle (${me.role_label}) darf keine ${AREA_LABELS[area]} dokumentieren.`}
    </p>
  );
}

/** Name (and optionally role) of the logged-in user, e.g. as author of a printout. */
export function MyName({ withRole = false }: { withRole?: boolean }) {
  return (
    <Suspense fallback="…">
      <MyNameInner withRole={withRole} />
    </Suspense>
  );
}

function MyNameInner({ withRole }: { withRole: boolean }) {
  const me = useMe();
  return withRole ? `${me.name} (${me.role_label})` : me.name;
}
