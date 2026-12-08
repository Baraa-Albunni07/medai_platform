import { randomBytes } from "node:crypto";

import { describe, expect, it } from "vitest";

import { areaOfStatusKind } from "@/lib/permissions";

import { cookieOptions, safeReturnTo, seal, sessionFromTokens, sessionKey, sessionMaxAge, unseal } from "./session";

const key = new Uint8Array(randomBytes(32));
const session = { accessToken: "a.b.c", refreshToken: "r.s.t", expiresAt: 1_900_000_000 };

describe("seal / unseal", () => {
  it("round-trips the session", async () => {
    expect(await unseal(await seal(session, 60, key), key)).toEqual(session);
  });

  it("does not contain the token in readable form", async () => {
    const sealed = await seal(session, 60, key);
    expect(sealed).not.toContain("a.b.c");
    expect(Buffer.from(sealed.split(".")[3] ?? "", "base64url").toString()).not.toContain("a.b.c");
  });

  it("rejects a tampered, foreign or missing cookie", async () => {
    const sealed = await seal(session, 60, key);
    const parts = sealed.split(".");
    parts[3] = (parts[3][0] === "A" ? "B" : "A") + parts[3].slice(1); // flip ciphertext
    expect(await unseal(parts.join("."), key)).toBeNull();
    expect(await unseal(sealed, new Uint8Array(randomBytes(32)))).toBeNull();
    expect(await unseal(undefined, key)).toBeNull();
    expect(await unseal("not-a-jwe", key)).toBeNull();
  });

  it("rejects an expired cookie", async () => {
    const sealed = await seal(session, 1, key);
    await new Promise((resolve) => setTimeout(resolve, 2100));
    expect(await unseal(sealed, key)).toBeNull();
  });
});

describe("sessionKey", () => {
  it("needs exactly 32 bytes", () => {
    expect(sessionKey(randomBytes(32).toString("base64url"))).toHaveLength(32);
    expect(() => sessionKey("too-short")).toThrow(/SESSION_SECRET/);
    expect(() => sessionKey("")).toThrow(/SESSION_SECRET/);
  });
});

describe("safeReturnTo", () => {
  it.each([
    ["/patients/123/labs?x=1", "/patients/123/labs?x=1"],
    ["/", "/"],
    [null, "/"],
    ["https://evil.example/", "/"],
    ["//evil.example/path", "/"],
    ["/\\evil.example", "/"],
    ["javascript:alert(1)", "/"],
    ["/login?returnTo=/x", "/"],
    ["/auth/callback", "/"],
  ])("%s -> %s", (input, expected) => {
    expect(safeReturnTo(input)).toBe(expected);
  });
});

describe("token responses", () => {
  it("computes the access token expiry and keeps the refresh token on refresh", () => {
    expect(sessionFromTokens({ access_token: "new", expires_in: 300 }, "old-refresh", 1000)).toEqual({
      accessToken: "new",
      refreshToken: "old-refresh",
      expiresAt: 1300,
    });
    expect(() => sessionFromTokens({ access_token: "x" })).toThrow();
  });

  it("lets the cookie live as long as the refresh token", () => {
    expect(sessionMaxAge({ refresh_expires_in: 1800 })).toBe(1800);
    expect(sessionMaxAge({})).toBe(1800);
  });
});

describe("cookieOptions", () => {
  it("keeps cookies away from page scripts and cross-site requests", () => {
    expect(cookieOptions(60)).toMatchObject({ httpOnly: true, sameSite: "lax", path: "/", maxAge: 60 });
  });
});

describe("areaOfStatusKind", () => {
  it("maps status kinds to permission areas", () => {
    expect(areaOfStatusKind("medications")).toBe("medications");
    expect(areaOfStatusKind("observations")).toBe("vitals");
    expect(areaOfStatusKind("observations", "labs")).toBe("labs");
  });
});
