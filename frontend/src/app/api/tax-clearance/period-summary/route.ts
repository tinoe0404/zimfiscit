import { getSession } from "@/lib/session";
import {
  DashboardApiError,
  getTaxClearancePeriodSummary,
} from "@/lib/dashboard-api";

const NO_STORE = { "Cache-Control": "no-store" };

export async function GET(request: Request) {
  const session = await getSession();
  if (!session) {
    return Response.json(
      {
        code: "AUTHENTICATION_REQUIRED",
        error: "Sign in to load tax period summaries.",
      },
      { status: 401, headers: NO_STORE },
    );
  }

  const url = new URL(request.url);
  const fromDate = url.searchParams.get("from_date") || undefined;
  const toDate = url.searchParams.get("to_date") || undefined;

  try {
    const summary = await getTaxClearancePeriodSummary(session.subject, {
      fromDate,
      toDate,
    });
    return Response.json(summary, { headers: NO_STORE });
  } catch (error) {
    if (!(error instanceof DashboardApiError)) throw error;
    return Response.json(
      { code: error.code, error: error.message },
      { status: error.status, headers: NO_STORE },
    );
  }
}
