import { getSession } from "@/lib/session";
import { DashboardApiError, listWebhookDeliveries } from "@/lib/dashboard-api";

const NO_STORE = { "Cache-Control": "no-store" };

export async function GET() {
  const session = await getSession();
  if (!session) {
    return Response.json(
      { code: "AUTHENTICATION_REQUIRED", error: "Sign in to load webhook deliveries." },
      { status: 401, headers: NO_STORE },
    );
  }
  try {
    return Response.json(await listWebhookDeliveries(session.subject), { headers: NO_STORE });
  } catch (error) {
    if (!(error instanceof DashboardApiError)) throw error;
    return Response.json(
      { code: error.code, error: error.message },
      { status: error.status, headers: NO_STORE },
    );
  }
}
