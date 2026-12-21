import { getSession } from "@/lib/session";
import {
  DashboardApiError,
  getTaxClearanceOverview,
} from "@/lib/dashboard-api";

const NO_STORE = { "Cache-Control": "no-store" };

export async function GET() {
  const session = await getSession();
  if (!session) {
    return Response.json(
      {
        code: "AUTHENTICATION_REQUIRED",
        error: "Sign in to load tax clearance records.",
      },
      { status: 401, headers: NO_STORE },
    );
  }

  try {
    const overview = await getTaxClearanceOverview(session.subject);
    return Response.json(overview, { headers: NO_STORE });
  } catch (error) {
    if (!(error instanceof DashboardApiError)) throw error;
    return Response.json(
      { code: error.code, error: error.message },
      { status: error.status, headers: NO_STORE },
    );
  }
}
