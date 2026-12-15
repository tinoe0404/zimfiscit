import { afterEach, describe, expect, it } from "vitest";
import {
  createSessionToken,
  verifySessionToken,
} from "../src/lib/session-token";

const originalSecret = process.env.DASHBOARD_SESSION_SECRET;

afterEach(() => {
  if (originalSecret === undefined) {
    delete process.env.DASHBOARD_SESSION_SECRET;
  } else {
    process.env.DASHBOARD_SESSION_SECRET = originalSecret;
  }
});

const user = {
  subject: "9c1d2e3f-4a5b-4c6d-8e7f-0123456789ab",
  email: "owner@example.com",
  name: "Owner",
};

describe("dashboard session tokens", () => {
  it("round-trips a signed session", async () => {
    process.env.DASHBOARD_SESSION_SECRET = "s".repeat(40);

    const token = await createSessionToken(user);

    await expect(verifySessionToken(token)).resolves.toEqual(user);
  });

  it("rejects a token signed with another secret", async () => {
    process.env.DASHBOARD_SESSION_SECRET = "s".repeat(40);
    const token = await createSessionToken(user);
    process.env.DASHBOARD_SESSION_SECRET = "t".repeat(40);

    await expect(verifySessionToken(token)).resolves.toBeNull();
  });

  it("rejects malformed tokens", async () => {
    process.env.DASHBOARD_SESSION_SECRET = "s".repeat(40);

    await expect(verifySessionToken("not-a-token")).resolves.toBeNull();
    await expect(verifySessionToken(undefined)).resolves.toBeNull();
  });
});
