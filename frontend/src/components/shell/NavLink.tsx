"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { navLinkClass } from "@/components/shell/styles";
const inactive = "hover:bg-white/5";
const active = "bg-sidebar-2 font-medium text-white";

/** Sidebar link that highlights itself for its section (needs the URL, so client-side). */
export function NavLink({ href, children }: { href: string; children: React.ReactNode }) {
  const pathname = usePathname();
  // "/" would prefix-match every page: the start page is active only on itself.
  const isActive = href === "/" ? pathname === "/" : pathname.startsWith(href);
  return (
    <Link
      href={href}
      className={`${navLinkClass} ${isActive ? active : inactive}`}
      aria-current={isActive ? "page" : undefined}
    >
      {children}
    </Link>
  );
}

/** Same link without active state: shown in the static shell until the URL is known. */
export function StaticNavLink({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <Link href={href} className={`${navLinkClass} ${inactive}`}>
      {children}
    </Link>
  );
}
