"use client";

import { Suspense } from "react";

import { useMe } from "@/components/auth/MeProvider";

/** Logged-in user in the header: name, role and logout. */
export function UserMenu() {
  return (
    <Suspense fallback={<span className="bg-surface-2 h-6 w-32 animate-pulse rounded" />}>
      <UserMenuInner />
    </Suspense>
  );
}

function UserMenuInner() {
  const me = useMe();
  const initials = me.name
    .split(/\s+/)
    .map((part) => part[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();
  return (
    <div className="flex items-center gap-2.5">
      <div className="bg-accent-soft text-accent grid size-7 place-items-center rounded-full text-[11px] font-semibold" aria-hidden="true">
        {initials}
      </div>
      <div className="hidden leading-tight sm:block">
        <div className="text-[12.5px] font-medium">{me.name}</div>
        <div className="text-ink-3 text-[11px]">{me.role_label}</div>
      </div>
      {/* POST, not a link: a page elsewhere cannot log the user out by embedding a URL. */}
      <form action="/auth/logout" method="post">
        <button type="submit" className="border-line text-ink-2 hover:border-accent hover:text-accent rounded-md border px-2 py-1 text-[12px]">
          Abmelden
        </button>
      </form>
    </div>
  );
}
