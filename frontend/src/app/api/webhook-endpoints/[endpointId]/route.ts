import { getSession } from "@/lib/session";
import { DashboardApiError, deleteWebhookEndpoint } from "@/lib/dashboard-api";

const NO_STORE = { "Cache-Control": "no-store" };

interface RouteContext {
  params: Promise<{ endpointId: string }>;
}

export async function DELETE(_request: Request, context: RouteContext) {
  const session = await getSession();
  if (!session) {
    return Response.json(
      { code: "AUTHENTICATION_REQUIRED", error: "Sign in to manage webhooks." },
      { status: 401, headers: NO_STORE },
    );
  }
  const { endpointId } = await context.params;
  try {
    await deleteWebhookEndpoint(session.subject, endpointId);
    return new Response(null, { status: 204, headers: NO_STORE });
  } catch (error) {
    if (!(error instanceof DashboardApiError)) throw error;
    return Response.json(
      { code: error.code, error: error.message },
      { status: error.status, headers: NO_STORE },
    );
  }
}
