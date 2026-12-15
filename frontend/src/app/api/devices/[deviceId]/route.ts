import { getSession } from "@/lib/session";
import {
  DashboardApiError,
  getDeviceDetail,
  updateDevice,
} from "@/lib/dashboard-api";

const NO_STORE = { "Cache-Control": "no-store" };

interface RouteContext {
  params: Promise<{ deviceId: string }>;
}

export async function GET(_request: Request, context: RouteContext) {
  const session = await getSession();
  if (!session) {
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
    const detail = await getDeviceDetail(session.subject, deviceId);
    return Response.json(detail, { headers: NO_STORE });
  } catch (error) {
    if (!(error instanceof DashboardApiError)) throw error;
    return Response.json(
      { code: error.code, error: error.message },
      { status: error.status, headers: NO_STORE },
    );
  }
}

export async function PATCH(request: Request, context: RouteContext) {
  const session = await getSession();
  if (!session) {
    return Response.json(
      {
        code: "AUTHENTICATION_REQUIRED",
        error: "Sign in to update this device.",
      },
      { status: 401, headers: NO_STORE },
    );
  }

  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return Response.json(
      { code: "INVALID_JSON", error: "The request body must be valid JSON." },
      { status: 400, headers: NO_STORE },
    );
  }
  if (typeof body !== "object" || body === null || Array.isArray(body)) {
    return Response.json(
      { code: "INVALID_REQUEST", error: "The request body must be an object." },
      { status: 400, headers: NO_STORE },
    );
  }

  const record = body as Record<string, unknown>;
  const input: Parameters<typeof updateDevice>[2] = {};
  if (typeof record.serialNumber === "string") input.serialNo = record.serialNumber.trim();
  if (typeof record.modelName === "string") input.modelName = record.modelName.trim();
  if (typeof record.modelVersion === "string") input.modelVersion = record.modelVersion.trim();
  if (record.branch === null || typeof record.branch === "string") {
    input.branchName =
      typeof record.branch === "string" && record.branch.trim()
        ? record.branch.trim()
        : null;
  }
  if (record.operatingMode === null || typeof record.operatingMode === "string") {
    input.operatingMode =
      typeof record.operatingMode === "string" && record.operatingMode.trim()
        ? record.operatingMode.trim()
        : null;
  }
  if (
    record.dayMaxHours === null ||
    (typeof record.dayMaxHours === "number" && Number.isInteger(record.dayMaxHours))
  ) {
    input.dayMaxHours = record.dayMaxHours;
  }
  if (
    record.dayEndNotifyHours === null ||
    (typeof record.dayEndNotifyHours === "number" &&
      Number.isInteger(record.dayEndNotifyHours))
  ) {
    input.dayEndNotifyHours = record.dayEndNotifyHours;
  }

  const { deviceId } = await context.params;
  try {
    const detail = await updateDevice(session.subject, deviceId, input);
    return Response.json(detail, { headers: NO_STORE });
  } catch (error) {
    if (!(error instanceof DashboardApiError)) throw error;
    return Response.json(
      { code: error.code, error: error.message },
      { status: error.status, headers: NO_STORE },
    );
  }
}
