import type { Metadata } from "next";
import { Suspense } from "react";

import { safeReturnTo } from "@/lib/auth/session";

export const metadata: Metadata = { title: "Anmelden" };

const MESSAGES: Record<string, { tone: "info" | "error"; text: string }> = {
  abgemeldet: { tone: "info", text: "Sie wurden abgemeldet." },
  expired: { tone: "info", text: "Ihre Sitzung ist abgelaufen. Bitte melden Sie sich erneut an." },
  failed: { tone: "error", text: "Die Anmeldung ist fehlgeschlagen. Bitte versuchen Sie es erneut." },
  unavailable: { tone: "error", text: "Der Anmeldedienst (Keycloak) ist nicht erreichbar." },
};

// Login page outside the clinic shell. The password is never entered here:
// the button starts the login at Keycloak (/auth/login), which sends the
// browser back to /auth/callback.
export default function LoginPage({ searchParams }: PageProps<"/login">) {
  return (
    <div className="bg-app grid min-h-full w-full place-items-center overflow-y-auto p-6">
      <div className="w-full max-w-sm">
        <div className="mb-5 flex items-center gap-2.5">
          <div className="bg-accent grid size-9 place-items-center rounded-md text-[15px] font-bold text-white">M</div>
          <div className="leading-tight">
            <div className="text-[17px] font-semibold">MedAI</div>
            <div className="text-ink-3 text-[12px]">Klinische Plattform</div>
          </div>
        </div>

        <div className="border-line bg-surface rounded-md border p-5">
          <h1 className="text-[15px] font-semibold">Anmelden</h1>
          <p className="text-ink-3 mt-1 text-[12.5px]">Mit Ihrem Klinik-Konto (Keycloak).</p>
          <Suspense fallback={<LoginButton returnTo="/" />}>
            <LoginForm searchParams={searchParams} />
          </Suspense>
        </div>

        <div className="text-ink-3 mt-4 space-y-2 text-[11.5px] leading-snug">
          <p>
            <span className="text-ink-2 font-medium">Demo-Zugänge:</span> <code>dr.demo</code> (Arzt) und{" "}
            <code>pflege.demo</code> (Pflege). Die Passwörter stehen in der lokalen <code>.env</code>.
          </p>
          <p>Forschungsprototyp mit synthetischen Daten. Kein Medizinprodukt, nicht für Diagnose oder Therapie.</p>
        </div>
      </div>
    </div>
  );
}

async function LoginForm({ searchParams }: Pick<PageProps<"/login">, "searchParams">) {
  const params = await searchParams;
  const first = (value: string | string[] | undefined) => (Array.isArray(value) ? value[0] : value);
  const key = params.abgemeldet !== undefined ? "abgemeldet" : first(params.error);
  const message = key ? MESSAGES[key] : undefined;
  return (
    <>
      {message && (
        <p
          role={message.tone === "error" ? "alert" : "status"}
          className={`mt-3 rounded-md border px-3 py-2 text-[12.5px] ${
            message.tone === "error"
              ? "border-critical/30 bg-critical-soft text-critical"
              : "border-accent/20 bg-accent-soft text-accent"
          }`}
        >
          {message.text}
        </p>
      )}
      <LoginButton returnTo={safeReturnTo(first(params.returnTo))} />
    </>
  );
}

function LoginButton({ returnTo }: { returnTo: string }) {
  const href = returnTo === "/" ? "/auth/login" : `/auth/login?returnTo=${encodeURIComponent(returnTo)}`;
  return (
    // A plain link: the login is a sequence of full-page redirects, not a client navigation.
    <a href={href} className="bg-accent mt-4 block rounded-md px-3 py-2 text-center text-[13px] font-medium text-white">
      Anmelden
    </a>
  );
}
