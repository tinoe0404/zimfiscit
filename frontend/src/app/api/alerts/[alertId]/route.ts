import { getSession } from "@/lib/session";
import {
  changeAlertStatus,
  DashboardApiError,
} from "@/lib/dashboard-api";

interface RouteContext {
  params: Promise<{ alertId: string }>;
}

export async function POST(request: Request, context: RouteContext) {
  const session = await getSession();
  if (!session) {
    return Response.json(
      { code: "AUTHENTICATION_REQUIRED", error: "Sign in to update alerts." },
      { status: 401, headers: { "Cache-Control": "no-store" } },
    );
  }

  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return Response.json(
      { code: "INVALID_REQUEST", error: "The alert update request is invalid." },
      { status: 400, headers: { "Cache-Control": "no-store" } },
    );
  }
  if (
    typeof body !== "object" ||
    body === null ||
    Array.isArray(body) ||
    !("status" in body) ||
    (body.status !== "Acknowledged" && body.status !== "Resolved")
  ) {
    return Response.json(
      { code: "INVALID_REQUEST", error: "Choose a supported alert status." },
      { status: 400, headers: { "Cache-Control": "no-store" } },
    );
  }

  const { alertId } = await context.params;
  try {
    await changeAlertStatus(session.subject, alertId, body.status);
    return Response.json(
      { status: body.status },
      { headers: { "Cache-Control": "no-store" } },
    );
  } catch (error) {
    if (!(error instanceof DashboardApiError)) throw error;
    return Response.json(
      { code: error.code, error: error.message },
      { status: error.status, headers: { "Cache-Control": "no-store" } },
    );
  }
}
