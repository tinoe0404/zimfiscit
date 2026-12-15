import { getSession } from "@/lib/session";
import {
  DashboardApiError,
  createApiKey,
  listApiKeys,
} from "@/lib/dashboard-api";

const NO_STORE = { "Cache-Control": "no-store" };

export async function GET() {
  const session = await getSession();
  if (!session) {
    return Response.json(
      { code: "AUTHENTICATION_REQUIRED", error: "Sign in to load API keys." },
      { status: 401, headers: NO_STORE },
    );
  }

  try {
    const keys = await listApiKeys(session.subject);
    return Response.json(keys, { headers: NO_STORE });
  } catch (error) {
    if (!(error instanceof DashboardApiError)) throw error;
    return Response.json(
      { code: error.code, error: error.message },
      { status: error.status, headers: NO_STORE },
    );
  }
}

export async function POST(request: Request) {
  const session = await getSession();
  if (!session) {
    return Response.json(
      { code: "AUTHENTICATION_REQUIRED", error: "Sign in to create an API key." },
      { status: 401, headers: NO_STORE },
    );
  }

  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return Response.json(
      { code: "INVALID_JSON", error: "The request body must be valid JSON." },
      { status: 400, headers: NO_STORE },
    );
  }

  if (typeof body !== "object" || body === null || Array.isArray(body)) {
    return Response.json(
      { code: "INVALID_REQUEST", error: "The request body must be an object." },
      { status: 400, headers: NO_STORE },
    );
  }

  const record = body as Record<string, unknown>;
  const name = record.name;
  const scope = record.scope;
  const deviceId = record.deviceId;
  if (typeof name !== "string" || name.trim().length === 0 || name.length > 100) {
    return Response.json(
      { code: "INVALID_API_KEY_REQUEST", error: "A key name is required." },
      { status: 400, headers: NO_STORE },
    );
  }
  if (scope !== "business" && scope !== "device") {
    return Response.json(
      { code: "INVALID_API_KEY_REQUEST", error: "Choose a valid key scope." },
      { status: 400, headers: NO_STORE },
    );
  }
  if (deviceId !== undefined && typeof deviceId !== "string") {
    return Response.json(
      {
        code: "INVALID_API_KEY_REQUEST",
        error: "The device selection is invalid.",
      },
      { status: 400, headers: NO_STORE },
    );
  }

  try {
    const created = await createApiKey(session.subject, {
      name: name.trim(),
      scope,
      ...(typeof deviceId === "string" ? { deviceId } : {}),
    });
    return Response.json(created, { status: 201, headers: NO_STORE });
  } catch (error) {
    if (!(error instanceof DashboardApiError)) throw error;
    return Response.json(
      { code: error.code, error: error.message },
      { status: error.status, headers: NO_STORE },
    );
  }
}
