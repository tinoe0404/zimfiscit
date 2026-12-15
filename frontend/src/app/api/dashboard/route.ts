import { getSession } from "@/lib/session";
import {
  DashboardApiError,
  getDashboardData,
} from "@/lib/dashboard-api";

export async function GET() {
  const session = await getSession();
  if (!session) {
    return Response.json(
      { code: "AUTHENTICATION_REQUIRED", error: "Sign in to load this dashboard." },
      { status: 401, headers: { "Cache-Control": "no-store" } },
    );
  }

  try {
    const data = await getDashboardData(session.subject);
    return Response.json(data, {
      headers: { "Cache-Control": "no-store" },
    });
  } catch (error) {
    if (!(error instanceof DashboardApiError)) throw error;
    return Response.json(
      { code: error.code, error: error.message },
      { status: error.status, headers: { "Cache-Control": "no-store" } },
    );
  }
}
