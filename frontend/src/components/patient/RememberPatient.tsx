"use client";

import { useEffect } from "react";

import { type RecentPatient, rememberPatient } from "@/lib/recentPatients";

/** Adds the open record to "Zuletzt geöffnet" on the start page (this browser only). */
export function RememberPatient({ patient }: { patient: Omit<RecentPatient, "openedAt"> }) {
  const { id, name, birthDate, gender } = patient;
  useEffect(() => {
    rememberPatient(window.localStorage, { id, name, birthDate, gender, openedAt: new Date().toISOString() });
  }, [id, name, birthDate, gender]);
  return null;
}
