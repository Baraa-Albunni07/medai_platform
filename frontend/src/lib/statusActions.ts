// Row actions for status changes. A plain module (not "use client"), so server
// and client components both receive the actual values.

export type StatusAction = { status: string; label: string };

export const IN_ERROR: StatusAction = { status: "entered-in-error", label: "Fehlerhaft" };
