import { getSession } from "@/lib/session";
import { DashboardApiError, deleteAlertContact } from "@/lib/dashboard-api";

const NO_STORE = { "Cache-Control": "no-store" };

interface RouteContext {
  params: Promise<{ contactId: string }>;
}

export async function DELETE(_request: Request, context: RouteContext) {
  const session = await getSession();
  if (!session) {
    return Response.json(
      { code: "AUTHENTICATION_REQUIRED", error: "Sign in to manage alert contacts." },
      { status: 401, headers: NO_STORE },
    );
  }
  const { contactId } = await context.params;
  try {
    await deleteAlertContact(session.subject, contactId);
    return new Response(null, { status: 204, headers: NO_STORE });
  } catch (error) {
    if (!(error instanceof DashboardApiError)) throw error;
    return Response.json(
      { code: error.code, error: error.message },
      { status: error.status, headers: NO_STORE },
    );
  }
}
