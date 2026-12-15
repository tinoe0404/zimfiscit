import { getSession } from "@/lib/session";
import { createDevice, DashboardApiError } from "@/lib/dashboard-api";

const NO_STORE = { "Cache-Control": "no-store" };

export async function POST(request: Request) {
  const session = await getSession();
  if (!session) {
    return Response.json(
      {
        code: "AUTHENTICATION_REQUIRED",
        error: "Sign in to add a device.",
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
  const environment = record.environment === "production" ? "production" : "test";
  const zimraDeviceId = record.zimraDeviceId;
  const serialNo = record.serialNumber;
  const modelName = record.modelName;
  const modelVersion = record.modelVersion;
  const branchName = record.branch;
  const operatingMode = record.operatingMode;

  if (
    typeof zimraDeviceId !== "number" ||
    !Number.isInteger(zimraDeviceId) ||
    zimraDeviceId <= 0
  ) {
    return Response.json(
      {
        code: "INVALID_DEVICE_REQUEST",
        error: "Enter a positive integer FDMS device ID.",
      },
      { status: 400, headers: NO_STORE },
    );
  }
  if (typeof serialNo !== "string" || !serialNo.trim() || serialNo.trim().length > 20) {
    return Response.json(
      {
        code: "INVALID_DEVICE_REQUEST",
        error: "Enter a serial number (1-20 characters).",
      },
      { status: 400, headers: NO_STORE },
    );
  }
  if (typeof modelName !== "string" || !modelName.trim()) {
    return Response.json(
      {
        code: "INVALID_DEVICE_REQUEST",
        error: "Enter a device model name.",
      },
      { status: 400, headers: NO_STORE },
    );
  }
  if (typeof modelVersion !== "string" || !modelVersion.trim()) {
    return Response.json(
      {
        code: "INVALID_DEVICE_REQUEST",
        error: "Enter a device model version.",
      },
      { status: 400, headers: NO_STORE },
    );
  }

  try {
    const detail = await createDevice(session.subject, {
      environment,
      zimraDeviceId,
      serialNo: serialNo.trim(),
      modelName: modelName.trim(),
      modelVersion: modelVersion.trim(),
      branchName:
        typeof branchName === "string" && branchName.trim()
          ? branchName.trim()
          : null,
      operatingMode:
        typeof operatingMode === "string" && operatingMode.trim()
          ? operatingMode.trim()
          : null,
    });
    return Response.json(detail, { status: 201, headers: NO_STORE });
  } catch (error) {
    if (!(error instanceof DashboardApiError)) throw error;
    return Response.json(
      { code: error.code, error: error.message },
      { status: error.status, headers: NO_STORE },
    );
  }
}
