import { auth } from "@/auth";
import { DashboardApiError, getDeviceDetail } from "@/lib/dashboard-api";

const NO_STORE = { "Cache-Control": "no-store" };

interface RouteContext {
  params: Promise<{ deviceId: string }>;
}

export async function GET(_request: Request, context: RouteContext) {
  const session = await auth();
  if (!session?.user?.id) {
    return Response.json(
      {
        code: "AUTHENTICATION_REQUIRED",
        error: "Sign in to load this device.",
      },
      { status: 401, headers: NO_STORE },
    );
  }

  const { deviceId } = await context.params;
  try {
    const detail = await getDeviceDetail(session.user.id, deviceId);
    return Response.json(detail, { headers: NO_STORE });
  } catch (error) {
    if (!(error instanceof DashboardApiError)) throw error;
    return Response.json(
      { code: error.code, error: error.message },
      { status: error.status, headers: NO_STORE },
    );
  }
}
