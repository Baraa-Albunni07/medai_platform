import { describe, expect, it } from "vitest";

import type { ImagingStudy } from "@/lib/api";
import { groupByDay, modalityName, viewerUrl } from "@/lib/imaging";

const study = (id: string, started: string, description: string, uid: string): ImagingStudy => ({
  id,
  study_uid: uid,
  status: "available",
  started,
  description,
  modalities: ["MR"],
  number_of_series: 1,
  number_of_instances: 30,
  location: null,
  note: id === "a" ? "Demo-Zuordnung" : null,
  viewable: true,
  series: [],
});

describe("groupByDay", () => {
  it("joins the sequences of a day into one examination in reading order", () => {
    const visits = groupByDay([
      study("a", "2013-06-28T00:00:00Z", "MRT Kopf, FLAIR", "1.4"),
      study("b", "2013-06-28T00:00:00Z", "MRT Kopf, T1", "1.1"),
      study("c", "2013-06-28T00:00:00Z", "MRT Kopf, T1-KM", "1.2"),
      study("d", "2011-09-25T00:00:00Z", "MRT Kopf, T2", "2.3"),
    ]);
    expect(visits.map((v) => v.day)).toEqual(["2013-06-28", "2011-09-25"]); // newest first
    expect(visits[0].studies.map((s) => s.id)).toEqual(["b", "c", "a"]); // T1, T1-KM, FLAIR
    expect(visits[0].instances).toBe(90);
    expect(visits[0].note).toBe("Demo-Zuordnung");
    expect(visits[0].modalities).toEqual(["MR"]);
  });
});

describe("viewerUrl", () => {
  it("opens all studies of an examination and drops invalid uids", () => {
    expect(viewerUrl("http://localhost:3001/", ["1.2.3", "4.5.6", null, "x<script>"])).toBe(
      "http://localhost:3001/viewer?StudyInstanceUIDs=1.2.3,4.5.6",
    );
  });
});

describe("modalityName", () => {
  it("names DICOM modalities in German", () => {
    expect(modalityName("MR")).toBe("MRT");
    expect(modalityName("DX")).toBe("Röntgen");
    expect(modalityName("XX")).toBe("XX");
  });
});
