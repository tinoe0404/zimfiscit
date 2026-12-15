import { SignJWT, jwtVerify } from "jose";

export const SESSION_COOKIE_NAME = "zimfiscit_session";
export const SESSION_DURATION_SECONDS = 60 * 60 * 12;

const SESSION_ISSUER = "zimfiscit-dashboard";
const SESSION_AUDIENCE = "zimfiscit-dashboard-session";

export interface DashboardSessionUser {
  subject: string;
  email: string;
  name: string | null;
}

function sessionSecret(): Uint8Array | null {
  const secret = process.env.DASHBOARD_SESSION_SECRET;
  if (!secret || new TextEncoder().encode(secret).length < 32) {
    return null;
  }
  return new TextEncoder().encode(secret);
}

export function isDashboardAuthConfigured(): boolean {
  return Boolean(
    sessionSecret() &&
      process.env.BACKEND_API_URL &&
      process.env.DASHBOARD_BFF_SECRET,
  );
}

export function isLocalDemoMode(): boolean {
  return process.env.NODE_ENV === "development" && !isDashboardAuthConfigured();
}

export async function createSessionToken(
  user: DashboardSessionUser,
): Promise<string> {
  const secret = sessionSecret();
  if (!secret) {
    throw new Error("Dashboard session authentication is not configured.");
  }
  const now = Math.floor(Date.now() / 1000);
  return new SignJWT({ email: user.email, name: user.name })
    .setProtectedHeader({ alg: "HS256" })
    .setSubject(user.subject)
    .setIssuer(SESSION_ISSUER)
    .setAudience(SESSION_AUDIENCE)
    .setIssuedAt(now)
    .setExpirationTime(now + SESSION_DURATION_SECONDS)
    .sign(secret);
}

export async function verifySessionToken(
  token: string | undefined | null,
): Promise<DashboardSessionUser | null> {
  if (!token) {
    return null;
  }
  const secret = sessionSecret();
  if (!secret) {
    return null;
  }
  try {
    const { payload } = await jwtVerify(token, secret, {
      issuer: SESSION_ISSUER,
      audience: SESSION_AUDIENCE,
    });
    if (
      typeof payload.sub !== "string" ||
      typeof payload.email !== "string" ||
      payload.sub.length === 0
    ) {
      return null;
    }
    return {
      subject: payload.sub,
      email: payload.email,
      name: typeof payload.name === "string" ? payload.name : null,
    };
  } catch {
    return null;
  }
}
