import { getSession } from "@/lib/session";
import {
  DashboardApiError,
  performFiscalDayAction,
} from "@/lib/dashboard-api";

const NO_STORE = { "Cache-Control": "no-store" };

interface RouteContext {
  params: Promise<{ deviceId: string }>;
}

export async function POST(request: Request, context: RouteContext) {
  const session = await getSession();
  if (!session) {
    return Response.json(
      {
        code: "AUTHENTICATION_REQUIRED",
        error: "Sign in to update fiscal days.",
      },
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

  if (
    typeof body !== "object" ||
    body === null ||
    Array.isArray(body) ||
    !("action" in body) ||
    (body.action !== "open" && body.action !== "close")
  ) {
    return Response.json(
      {
        code: "INVALID_REQUEST",
        error: "Choose a supported fiscal-day action ('open' or 'close').",
      },
      { status: 400, headers: NO_STORE },
    );
  }

  const { deviceId } = await context.params;
  try {
    const fiscalDay = await performFiscalDayAction(
      session.subject,
      deviceId,
      body.action,
    );
    return Response.json(fiscalDay, {
      status: body.action === "open" ? 201 : 200,
      headers: NO_STORE,
    });
  } catch (error) {
    if (!(error instanceof DashboardApiError)) throw error;
    return Response.json(
      { code: error.code, error: error.message },
      { status: error.status, headers: NO_STORE },
    );
  }
}
