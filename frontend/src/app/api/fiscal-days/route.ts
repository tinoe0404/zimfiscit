import { getSession } from "@/lib/session";
import { DashboardApiError, getFiscalDayPage } from "@/lib/dashboard-api";

const NO_STORE = { "Cache-Control": "no-store" };

export async function GET(request: Request) {
  const session = await getSession();
  if (!session) {
    return Response.json(
      {
        code: "AUTHENTICATION_REQUIRED",
        error: "Sign in to load fiscal days.",
      },
      { status: 401, headers: NO_STORE },
    );
  }

  const url = new URL(request.url);
  const cursor = url.searchParams.get("cursor") || undefined;
  const limitValue = url.searchParams.get("limit");
  let limit = 100;
  if (limitValue !== null) {
    limit = Number(limitValue);
    if (!Number.isInteger(limit) || limit < 1 || limit > 100) {
      return Response.json(
        {
          code: "INVALID_LIMIT",
          error: "The fiscal-day page limit must be between 1 and 100.",
        },
        { status: 400, headers: NO_STORE },
      );
    }
  }

  try {
    const page = await getFiscalDayPage(session.subject, { cursor, limit });
    return Response.json(page, { headers: NO_STORE });
  } catch (error) {
    if (!(error instanceof DashboardApiError)) throw error;
    return Response.json(
      { code: error.code, error: error.message },
      { status: error.status, headers: NO_STORE },
    );
  }
}
