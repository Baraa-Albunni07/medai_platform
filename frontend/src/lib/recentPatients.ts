// "Zuletzt geöffnet": remembered in this browser only (localStorage), never on
// the server. Holds identity basics so the start page can list them without
// extra requests.

export type RecentPatient = {
  id: string;
  name: string;
  birthDate: string | null;
  gender: string | null;
  openedAt: string; // ISO timestamp
};

export const RECENT_KEY = "medai.recentPatients";
const MAX = 8;

export function addRecent(list: RecentPatient[], entry: RecentPatient): RecentPatient[] {
  return [entry, ...list.filter((p) => p.id !== entry.id)].slice(0, MAX);
}

export function readRecent(storage: Pick<Storage, "getItem">): RecentPatient[] {
  try {
    const parsed = JSON.parse(storage.getItem(RECENT_KEY) ?? "[]");
    return Array.isArray(parsed) ? parsed.filter((p) => typeof p?.id === "string").slice(0, MAX) : [];
  } catch {
    return []; // corrupt entry: start fresh
  }
}

export function rememberPatient(storage: Storage, entry: RecentPatient): void {
  storage.setItem(RECENT_KEY, JSON.stringify(addRecent(readRecent(storage), entry)));
}
