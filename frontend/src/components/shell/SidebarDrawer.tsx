"use client";

import { usePathname } from "next/navigation";
import { useEffect, useSyncExternalStore } from "react";

import { MenuIcon, XIcon } from "@/components/icons";

// On screens narrower than the `xl` breakpoint (tablets) the sidebar becomes a
// drawer. Its state lives on <body data-sidebar="open|closed"> so plain CSS
// (Tailwind group variants on the server-rendered sidebar) can react to it;
// the components below only flip that flag.

const listeners = new Set<() => void>();

function isOpen(): boolean {
  return document.body.dataset.sidebar === "open";
}

function setOpen(open: boolean) {
  if (open === isOpen()) return;
  document.body.dataset.sidebar = open ? "open" : "closed";
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

function useSidebarOpen(): boolean {
  return useSyncExternalStore(subscribe, isOpen, () => false);
}

const TOGGLE_ID = "sidebar-toggle";
const buttonClass =
  "grid size-8 shrink-0 place-items-center rounded-md xl:hidden print:hidden";

/** Menu button in the header; only shown while the sidebar is a drawer. */
export function SidebarToggle() {
  const open = useSidebarOpen();
  return (
    <button
      id={TOGGLE_ID}
      type="button"
      aria-controls="app-sidebar"
      aria-expanded={open}
      aria-label="Navigation öffnen"
      onClick={() => {
        setOpen(true);
        // Move focus into the drawer so keyboard users land in the menu.
        requestAnimationFrame(() => document.querySelector<HTMLElement>("#app-sidebar nav a")?.focus());
      }}
      className={`${buttonClass} text-ink-2 hover:bg-surface-2`}
    >
      <MenuIcon className="size-5" />
    </button>
  );
}

/** Close button inside the drawer. */
export function SidebarClose() {
  return (
    <button
      type="button"
      aria-label="Navigation schließen"
      onClick={() => closeAndRefocus()}
      className={`${buttonClass} text-sidebar-ink-2 ml-auto hover:bg-white/10 hover:text-white`}
    >
      <XIcon className="size-5" />
    </button>
  );
}

function closeAndRefocus() {
  setOpen(false);
  document.getElementById(TOGGLE_ID)?.focus();
}

/**
 * Dimmed backdrop behind the open drawer. Also closes the drawer when a link
 * in it is used, on navigation, and on Escape.
 */
export function SidebarBackdrop() {
  const open = useSidebarOpen();
  const pathname = usePathname();

  useEffect(() => setOpen(false), [pathname]);

  useEffect(() => {
    if (!open) return;
    const sidebar = document.getElementById("app-sidebar");
    const onClick = (e: MouseEvent) => {
      if ((e.target as Element).closest("a")) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") closeAndRefocus();
    };
    sidebar?.addEventListener("click", onClick);
    window.addEventListener("keydown", onKey);
    return () => {
      sidebar?.removeEventListener("click", onClick);
      window.removeEventListener("keydown", onKey);
    };
  }, [open]);

  if (!open) return null;
  return (
    <div
      aria-hidden="true"
      onClick={() => setOpen(false)}
      className="fixed inset-0 z-30 bg-black/40 xl:hidden print:hidden"
    />
  );
}
