import { getSession } from "@/lib/session";
import {
  createTaxClearanceCertificate,
  DashboardApiError,
} from "@/lib/dashboard-api";

const NO_STORE = { "Cache-Control": "no-store" };

export async function POST(request: Request) {
  const session = await getSession();
  if (!session) {
    return Response.json(
      {
        code: "AUTHENTICATION_REQUIRED",
        error: "Sign in to add a tax clearance certificate.",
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
  const certificateNumber =
    typeof record.certificateNumber === "string"
      ? record.certificateNumber.trim()
      : "";
  const taxYear = Number(record.taxYear);
  const issuedDate =
    typeof record.issuedDate === "string" ? record.issuedDate : "";
  const expiryDate =
    typeof record.expiryDate === "string" ? record.expiryDate : "";
  const verificationCode =
    typeof record.verificationCode === "string"
      ? record.verificationCode.trim()
      : null;
  const notes = typeof record.notes === "string" ? record.notes.trim() : null;

  if (!certificateNumber || !Number.isInteger(taxYear) || !issuedDate || !expiryDate) {
    return Response.json(
      {
        code: "INVALID_REQUEST",
        error: "Certificate number, tax year, issued date, and expiry date are required.",
      },
      { status: 400, headers: NO_STORE },
    );
  }

  try {
    const created = await createTaxClearanceCertificate(session.subject, {
      certificateNumber,
      taxYear,
      issuedDate,
      expiryDate,
      verificationCode,
      notes,
    });
    return Response.json(created, { status: 201, headers: NO_STORE });
  } catch (error) {
    if (!(error instanceof DashboardApiError)) throw error;
    return Response.json(
      { code: error.code, error: error.message },
      { status: error.status, headers: NO_STORE },
    );
  }
}
