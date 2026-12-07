"use client";

import { useEffect, useId, useRef, useState } from "react";

import { inputClass } from "@/components/forms/fields";
import type { CatalogItem } from "@/lib/api";
import type { FormState } from "@/lib/forms";

/**
 * Search field with code suggestions from a catalog (SNOMED CT, RxNorm, LOINC).
 * Picking a suggestion stores its code; typing without picking stores free
 * text (if allowed). Submits "<name>.code" and "<name>.text".
 */
export function CodeSearch({
  name,
  catalog,
  state,
  placeholder,
  allowFreeText = true,
  required = false,
}: {
  name: string;
  catalog: string;
  state: FormState;
  placeholder?: string;
  allowFreeText?: boolean;
  required?: boolean;
}) {
  const [query, setQuery] = useState(state.values?.[`${name}.text`] ?? "");
  const [code, setCode] = useState(state.values?.[`${name}.code`] ?? "");
  const [items, setItems] = useState<CatalogItem[]>([]);
  // The query the current suggestions belong to. Suggestions are only shown
  // while it equals the input, so a fast Enter or click can never pick a
  // stale suggestion from a previous search (e.g. the wrong diagnosis).
  const [itemsQuery, setItemsQuery] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const listId = useId();
  const skipNextFetch = useRef(false);
  const error = state.fieldErrors?.[`${name}.text`] ?? state.fieldErrors?.[name] ?? state.fieldErrors?.[`${name}.code`];

  useEffect(() => {
    if (skipNextFetch.current) {
      skipNextFetch.current = false;
      return;
    }
    const controller = new AbortController();
    const timer = setTimeout(async () => {
      try {
        const response = await fetch(`/api/catalog/${catalog}?q=${encodeURIComponent(query)}`, {
          signal: controller.signal,
        });
        if (response.ok) {
          setItems(await response.json());
          setItemsQuery(query);
        }
      } catch {
        /* aborted or offline: keep previous suggestions */
      }
    }, 150);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [query, catalog]);

  const suggestions = itemsQuery === query ? items : [];

  function pick(item: CatalogItem) {
    skipNextFetch.current = true;
    setQuery(item.display);
    setCode(item.code);
    setOpen(false);
    setActive(-1);
  }

  function onKeyDown(event: React.KeyboardEvent<HTMLInputElement>) {
    if (!open && event.key === "ArrowDown") setOpen(true);
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setActive((i) => Math.min(i + 1, suggestions.length - 1));
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActive((i) => Math.max(i - 1, 0));
    } else if (event.key === "Enter" && open && active >= 0 && suggestions[active]) {
      event.preventDefault(); // pick instead of submitting the form
      pick(suggestions[active]);
    } else if (event.key === "Escape") {
      setOpen(false);
    }
  }

  const needsPick = !allowFreeText && query !== "" && code === "";

  return (
    <div className="relative">
      <input
        id={name}
        role="combobox"
        aria-expanded={open}
        aria-controls={listId}
        aria-autocomplete="list"
        aria-invalid={error || needsPick ? true : undefined}
        aria-required={required || undefined}
        autoComplete="off"
        value={query}
        placeholder={placeholder}
        className={inputClass}
        onChange={(e) => {
          setQuery(e.target.value);
          setCode("");
          setOpen(true);
          setActive(-1);
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setTimeout(() => setOpen(false), 120)}
        onKeyDown={onKeyDown}
      />
      <input type="hidden" name={`${name}.text`} value={query} />
      <input type="hidden" name={`${name}.code`} value={code} />

      {open && suggestions.length > 0 && (
        <ul
          id={listId}
          role="listbox"
          className="border-line bg-surface absolute z-20 mt-1 max-h-64 w-full overflow-auto rounded-md border shadow-lg"
        >
          {suggestions.map((item, index) => (
            <li
              key={item.code}
              role="option"
              aria-selected={index === active}
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => pick(item)}
              className={`flex cursor-pointer items-baseline gap-2 px-2.5 py-1.5 ${index === active ? "bg-accent-soft" : "hover:bg-surface-2"}`}
            >
              <span className="flex-1">{item.display}</span>
              <span className="text-ink-3 font-mono text-[11px]">{item.code}</span>
            </li>
          ))}
        </ul>
      )}

      <p className={`mt-1 text-[11.5px] ${error || needsPick ? "text-critical" : "text-ink-3"}`}>
        {error ??
          (needsPick
            ? "Bitte einen Eintrag aus der Liste wählen."
            : code
              ? `Code ${code} aus dem Katalog`
              : allowFreeText
                ? "Aus der Liste wählen oder Freitext eingeben"
                : "Aus der Liste wählen")}
      </p>
    </div>
  );
}
