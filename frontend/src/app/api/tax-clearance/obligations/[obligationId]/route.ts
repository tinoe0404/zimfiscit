import { getSession } from "@/lib/session";
import {
  completeComplianceObligation,
  DashboardApiError,
  deleteComplianceObligation,
} from "@/lib/dashboard-api";

const NO_STORE = { "Cache-Control": "no-store" };

interface RouteContext {
  params: Promise<{ obligationId: string }>;
}

export async function POST(_request: Request, context: RouteContext) {
  const session = await getSession();
  if (!session) {
    return Response.json(
      {
        code: "AUTHENTICATION_REQUIRED",
        error: "Sign in to update compliance obligations.",
      },
      { status: 401, headers: NO_STORE },
    );
  }

  const { obligationId } = await context.params;
  try {
    const updated = await completeComplianceObligation(
      session.subject,
      obligationId,
    );
    return Response.json(updated, { headers: NO_STORE });
  } catch (error) {
    if (!(error instanceof DashboardApiError)) throw error;
    return Response.json(
      { code: error.code, error: error.message },
      { status: error.status, headers: NO_STORE },
    );
  }
}

export async function DELETE(_request: Request, context: RouteContext) {
  const session = await getSession();
  if (!session) {
    return Response.json(
      {
        code: "AUTHENTICATION_REQUIRED",
        error: "Sign in to delete compliance obligations.",
      },
      { status: 401, headers: NO_STORE },
    );
  }

  const { obligationId } = await context.params;
  try {
    await deleteComplianceObligation(session.subject, obligationId);
    return new Response(null, { status: 204, headers: NO_STORE });
  } catch (error) {
    if (!(error instanceof DashboardApiError)) throw error;
    return Response.json(
      { code: error.code, error: error.message },
      { status: error.status, headers: NO_STORE },
    );
  }
}
