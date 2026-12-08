import { describe, expect, it } from "vitest";

import { cssString, printPageMargins } from "@/lib/print";

describe("cssString", () => {
  it("escapes quotes and backslashes and removes line breaks", () => {
    expect(cssString('O"Brien \\ Test')).toBe('O\\"Brien \\\\ Test');
    expect(cssString("Zeile 1\nZeile 2")).toBe("Zeile 1 Zeile 2");
  });
});

describe("printPageMargins", () => {
  it("puts the identity top left and the page counter bottom right", () => {
    const css = printPageMargins('Muster, "Erika" · geb. 01.05.1980 · PID MEDAI-1');
    expect(css).toContain('@top-left { content: "Muster, \\"Erika\\" · geb. 01.05.1980 · PID MEDAI-1";');
    expect(css).toContain('content: "Seite " counter(page) " von " counter(pages)');
  });
});
