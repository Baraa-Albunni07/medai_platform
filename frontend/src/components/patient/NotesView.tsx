"use client";

import Link from "next/link";
import { useState } from "react";

import { StatusActions } from "@/components/patient/StatusActions";
import { Empty, Panel } from "@/components/ui";
import type { Note } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { IN_ERROR } from "@/lib/statusActions";
import { Can } from "@/components/auth/MeProvider";

const TYPE_LABEL: Record<string, string> = {
  "Progress note": "Verlaufsnotiz",
  "Consult note": "Konsil",
  "Discharge summary": "Entlassbrief",
  "Procedure note": "Eingriffsbericht",
  "History and physical note": "Anamnese und Befund",
};

/** Note list on the left, the selected note's full text on the right. */
export function NotesView({ notes, patientId }: { notes: Note[]; patientId: string }) {
  const [selectedId, setSelectedId] = useState(notes[0]?.id ?? null);
  const selected = notes.find((n) => n.id === selectedId) ?? notes[0];

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <h2 className="text-[15px] font-semibold">
          Notizen und Befundtexte <span className="text-ink-3 font-normal">({notes.length})</span>
        </h2>
        <Can area="notes">
          <Link href={`/patients/${patientId}/document/note`} className="bg-accent rounded-md px-3 py-1.5 font-medium text-white">
            + Neue Notiz
          </Link>
        </Can>
      </div>
      {!selected ? (
        <Panel title="Notizen">
          <Empty>Keine Notizen vorhanden.</Empty>
        </Panel>
      ) : (
        <div className="grid gap-3 lg:grid-cols-[320px_1fr]">
          <Panel title="Dokumente" flush>
            <ul className="divide-line max-h-[640px] divide-y overflow-y-auto">
              {notes.map((note) => (
                <li key={note.id}>
                  <button
                    type="button"
                    onClick={() => setSelectedId(note.id)}
                    aria-pressed={note.id === selected.id}
                    className={`w-full px-3 py-2 text-left ${note.id === selected.id ? "bg-accent-soft shadow-[inset_3px_0_0_var(--accent)]" : "hover:bg-surface-2"}`}
                  >
                    <div className="truncate font-medium">{note.title}</div>
                    <div className="text-ink-3 tabular text-[12px]">
                      {formatDateTime(note.date)} · {note.author ?? "—"}
                    </div>
                  </button>
                </li>
              ))}
            </ul>
          </Panel>
          <Panel
            title={selected.title}
            meta={`${TYPE_LABEL[selected.type ?? ""] ?? selected.type ?? ""} · ${formatDateTime(selected.date)} · ${selected.author ?? "—"}`}
            action={<StatusActions patientId={patientId} kind="notes" ids={[selected.id]} actions={[IN_ERROR]} />}
          >
            {selected.text ? (
              <pre className="whitespace-pre-wrap font-sans text-[13px] leading-relaxed">{selected.text.trim()}</pre>
            ) : (
              <p className="text-ink-3">Kein Text hinterlegt.</p>
            )}
          </Panel>
        </div>
      )}
    </div>
  );
}
