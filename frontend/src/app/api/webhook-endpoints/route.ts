import { getSession } from "@/lib/session";
import {
  createWebhookEndpoint,
  DashboardApiError,
  listWebhookEndpoints,
} from "@/lib/dashboard-api";

const NO_STORE = { "Cache-Control": "no-store" };

export async function GET() {
  const session = await getSession();
  if (!session) {
    return Response.json(
      { code: "AUTHENTICATION_REQUIRED", error: "Sign in to load webhooks." },
      { status: 401, headers: NO_STORE },
    );
  }
  try {
    return Response.json(await listWebhookEndpoints(session.subject), { headers: NO_STORE });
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
      { code: "AUTHENTICATION_REQUIRED", error: "Sign in to add webhooks." },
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
  const url = typeof record.url === "string" ? record.url.trim() : "";
  const events = Array.isArray(record.events)
    ? record.events.filter((e): e is string => typeof e === "string")
    : [];
  if (!url || events.length === 0) {
    return Response.json(
      { code: "INVALID_WEBHOOK_REQUEST", error: "A webhook URL and at least one event are required." },
      { status: 400, headers: NO_STORE },
    );
  }
  try {
    const created = await createWebhookEndpoint(session.subject, { url, events });
    return Response.json(created, { status: 201, headers: NO_STORE });
  } catch (error) {
    if (!(error instanceof DashboardApiError)) throw error;
    return Response.json(
      { code: error.code, error: error.message },
      { status: error.status, headers: NO_STORE },
    );
  }
}
