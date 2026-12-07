import { describe, expect, it } from "vitest";

import { addRecent, readRecent, type RecentPatient } from "@/lib/recentPatients";

const p = (id: string): RecentPatient => ({ id, name: id, birthDate: null, gender: null, openedAt: "2026-12-07T10:00:00Z" });

describe("recent patients", () => {
  it("puts the latest first, without duplicates, at most eight", () => {
    let list: RecentPatient[] = [];
    for (const id of ["a", "b", "c", "a"]) list = addRecent(list, p(id));
    expect(list.map((x) => x.id)).toEqual(["a", "c", "b"]);
    for (const id of "defghijk") list = addRecent(list, p(id));
    expect(list).toHaveLength(8);
  });

  it("survives a corrupt or missing storage entry", () => {
    expect(readRecent({ getItem: () => "not json" })).toEqual([]);
    expect(readRecent({ getItem: () => null })).toEqual([]);
    expect(readRecent({ getItem: () => JSON.stringify([{ id: "a" }, { foo: 1 }]) })).toEqual([{ id: "a" }]);
  });
});
