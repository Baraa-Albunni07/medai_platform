import { SearchIcon } from "@/components/icons";
import { SidebarToggle } from "@/components/shell/SidebarDrawer";
import { UserMenu } from "@/components/shell/UserMenu";

/** Global header: quick patient search (plain GET form, works without JS) and the logged-in user. */
export function Topbar() {
  return (
    <header id="app-topbar" className="border-line bg-surface flex h-12 shrink-0 items-center gap-3 border-b px-4">
      <SidebarToggle />
      <form action="/patients" role="search" className="relative w-full max-w-sm">
        <label htmlFor="global-search" className="sr-only">
          Patient suchen
        </label>
        <SearchIcon className="text-ink-3 pointer-events-none absolute left-2.5 top-1/2 size-4 -translate-y-1/2" />
        <input
          id="global-search"
          name="q"
          placeholder="Patient suchen: Name, Geburtsdatum oder PID …"
          className="border-line bg-surface-2 focus:border-accent focus:bg-surface w-full rounded-md border py-1.5 pl-8 pr-3 text-[13px] outline-none"
        />
      </form>
      <div className="ml-auto flex items-center gap-3 text-[12px]">
        <span className="border-warning/30 bg-warning-soft text-warning whitespace-nowrap rounded-full border px-2.5 py-0.5 font-medium">
          Demo · synthetische Daten
        </span>
        <UserMenu />
      </div>
    </header>
  );
}
