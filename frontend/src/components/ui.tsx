// Small presentational building blocks shared across the record views.

import Link from "next/link";

import { AlertIcon, ChevronRightIcon } from "@/components/icons";

export function Panel({
  title,
  meta,
  action,
  children,
  flush = false,
  className = "",
}: {
  title: string;
  meta?: React.ReactNode;
  action?: React.ReactNode;
  children: React.ReactNode;
  /** No inner padding, e.g. for tables that run edge to edge. Below xl the
      body scrolls sideways so wide tables stay reachable on tablets (sticky
      table headers then stick to the panel instead of the page). */
  flush?: boolean;
  className?: string;
}) {
  return (
    <section className={`border-line bg-surface flex flex-col rounded-md border ${className}`}>
      <header className="border-line flex min-h-9 items-center gap-2 border-b px-3 py-1.5">
        <h2 className="text-[12px] font-semibold uppercase tracking-wide">{title}</h2>
        {meta && <span className="text-ink-3 text-[12px]">{meta}</span>}
        {action && <div className="ml-auto">{action}</div>}
      </header>
      <div className={flush ? "min-h-0 flex-1 max-xl:overflow-x-auto" : "flex-1 p-3"}>{children}</div>
    </section>
  );
}

export function PanelLink({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <Link href={href} className="text-accent inline-flex items-center gap-0.5 text-[12px] hover:underline">
      {children}
      <ChevronRightIcon className="size-3.5" />
    </Link>
  );
}

type Tone = "neutral" | "accent" | "ok" | "warning" | "critical";

const TONES: Record<Tone, string> = {
  neutral: "border-line-strong text-ink-2 bg-surface-2",
  accent: "border-accent/30 text-accent bg-accent-soft",
  ok: "border-ok/30 text-ok bg-ok-soft",
  warning: "border-warning/30 text-warning bg-warning-soft",
  critical: "border-critical/30 text-critical bg-critical-soft",
};

export function Badge({ tone = "neutral", children }: { tone?: Tone; children: React.ReactNode }) {
  return (
    <span
      className={`inline-flex items-center gap-1 whitespace-nowrap rounded border px-1.5 py-px text-[11px] font-medium ${TONES[tone]}`}
    >
      {tone === "critical" && <AlertIcon className="size-3" />}
      {children}
    </span>
  );
}

export function Empty({ children }: { children: React.ReactNode }) {
  return <p className="text-ink-3 px-3 py-4 text-[13px]">{children}</p>;
}

export function PageHeader({ title, meta, children }: { title: string; meta?: React.ReactNode; children?: React.ReactNode }) {
  return (
    <div className="mb-3 flex flex-wrap items-end gap-3">
      <div>
        <h1 className="text-[18px] font-semibold tracking-tight">{title}</h1>
        {meta && <p className="text-ink-3 text-[12px]">{meta}</p>}
      </div>
      {children && <div className="ml-auto flex items-center gap-2">{children}</div>}
    </div>
  );
}

/** Segmented filter control (client components pass value + onChange). */
export function Segmented<T extends string>({
  options,
  value,
  onChange,
  label,
}: {
  options: { value: T; label: string }[];
  value: T;
  onChange: (value: T) => void;
  label: string;
}) {
  return (
    <div role="radiogroup" aria-label={label} className="border-line bg-surface-2 inline-flex rounded-md border p-0.5">
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          role="radio"
          aria-checked={value === o.value}
          onClick={() => onChange(o.value)}
          className={`rounded px-2.5 py-1 text-[12px] ${
            value === o.value ? "bg-surface text-ink font-medium shadow-sm" : "text-ink-3 hover:text-ink"
          }`}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}
