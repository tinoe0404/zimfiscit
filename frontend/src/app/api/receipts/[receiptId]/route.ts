import { getSession } from "@/lib/session";
import { DashboardApiError, getReceiptDetail } from "@/lib/dashboard-api";

const NO_STORE = { "Cache-Control": "no-store" };

interface RouteContext {
  params: Promise<{ receiptId: string }>;
}

export async function GET(_request: Request, context: RouteContext) {
  const session = await getSession();
  if (!session) {
    return Response.json(
      {
        code: "AUTHENTICATION_REQUIRED",
        error: "Sign in to load this receipt.",
      },
      { status: 401, headers: NO_STORE },
    );
  }

  const { receiptId } = await context.params;
  try {
    const detail = await getReceiptDetail(session.subject, receiptId);
    return Response.json(detail, { headers: NO_STORE });
  } catch (error) {
    if (!(error instanceof DashboardApiError)) throw error;
    return Response.json(
      { code: error.code, error: error.message },
      { status: error.status, headers: NO_STORE },
    );
  }
}
