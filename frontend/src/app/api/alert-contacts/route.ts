import { getSession } from "@/lib/session";
import {
  createAlertContact,
  DashboardApiError,
  listAlertContacts,
} from "@/lib/dashboard-api";

const NO_STORE = { "Cache-Control": "no-store" };

export async function GET() {
  const session = await getSession();
  if (!session) {
    return Response.json(
      { code: "AUTHENTICATION_REQUIRED", error: "Sign in to load alert contacts." },
      { status: 401, headers: NO_STORE },
    );
  }
  try {
    return Response.json(await listAlertContacts(session.subject), { headers: NO_STORE });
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
      { code: "AUTHENTICATION_REQUIRED", error: "Sign in to add alert contacts." },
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
  const address = typeof record.address === "string" ? record.address.trim() : "";
  if (!address) {
    return Response.json(
      { code: "INVALID_ALERT_CONTACT", error: "An email address is required." },
      { status: 400, headers: NO_STORE },
    );
  }
  try {
    const created = await createAlertContact(session.subject, {
      channel: "email",
      address,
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
