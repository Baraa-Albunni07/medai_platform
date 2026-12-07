// Imaging studies: grouping for display and links into the OHIF viewer.

import type { ImagingStudy } from "@/lib/api";

/** One imaging examination as shown in the record: all archived studies of a day. */
export type ImagingVisit = {
  day: string; // YYYY-MM-DD
  studies: ImagingStudy[];
  modalities: string[];
  instances: number;
  note: string | null;
};

// Usual reading order of MRI sequences.
const SEQUENCE_ORDER = ["T1", "T1-KM", "T2", "FLAIR"];

function sequenceRank(study: ImagingStudy): number {
  const label = (study.description ?? "").split(",").pop()?.trim() ?? "";
  const rank = SEQUENCE_ORDER.indexOf(label);
  return rank === -1 ? SEQUENCE_ORDER.length : rank;
}

/**
 * Group viewable studies by day (newest first). The public MRI data stores each
 * sequence as its own DICOM study; together they form one examination.
 */
export function groupByDay(studies: ImagingStudy[]): ImagingVisit[] {
  const days = new Map<string, ImagingStudy[]>();
  for (const study of studies) {
    const day = (study.started ?? "").slice(0, 10) || "unbekannt";
    days.set(day, [...(days.get(day) ?? []), study]);
  }
  return [...days.entries()]
    .sort(([a], [b]) => b.localeCompare(a))
    .map(([day, group]) => {
      const sorted = [...group].sort((a, b) => sequenceRank(a) - sequenceRank(b));
      return {
        day,
        studies: sorted,
        modalities: [...new Set(sorted.flatMap((s) => s.modalities))],
        instances: sorted.reduce((sum, s) => sum + (s.number_of_instances ?? 0), 0),
        note: sorted.find((s) => s.note)?.note ?? null,
      };
    });
}

/** OHIF viewer URL that opens all given studies together. */
export function viewerUrl(viewerBase: string, studyUids: (string | null)[]): string {
  const uids = studyUids.filter((uid): uid is string => !!uid && /^[0-9.]+$/.test(uid));
  return `${viewerBase.replace(/\/$/, "")}/viewer?StudyInstanceUIDs=${uids.join(",")}`;
}

const MODALITY_NAMES: Record<string, string> = {
  MR: "MRT",
  CT: "CT",
  DX: "Röntgen",
  CR: "Röntgen",
  US: "Ultraschall",
  MG: "Mammographie",
  PT: "PET",
  NM: "Nuklearmedizin",
  XA: "Angiographie",
};

export const modalityName = (code: string) => MODALITY_NAMES[code] ?? code;
