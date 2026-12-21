import { getSession } from "@/lib/session";
import {
  createComplianceObligation,
  DashboardApiError,
} from "@/lib/dashboard-api";

const NO_STORE = { "Cache-Control": "no-store" };

export async function POST(request: Request) {
  const session = await getSession();
  if (!session) {
    return Response.json(
      {
        code: "AUTHENTICATION_REQUIRED",
        error: "Sign in to add a compliance obligation.",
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
  const obligationType =
    typeof record.obligationType === "string" ? record.obligationType.trim() : "";
  const title = typeof record.title === "string" ? record.title.trim() : "";
  const periodLabel =
    typeof record.periodLabel === "string" ? record.periodLabel.trim() : "";
  const dueDate = typeof record.dueDate === "string" ? record.dueDate : "";
  const notes = typeof record.notes === "string" ? record.notes.trim() : null;

  if (!obligationType || !title || !periodLabel || !dueDate) {
    return Response.json(
      {
        code: "INVALID_REQUEST",
        error: "Obligation type, title, period, and due date are required.",
      },
      { status: 400, headers: NO_STORE },
    );
  }

  try {
    const created = await createComplianceObligation(session.subject, {
      obligationType,
      title,
      periodLabel,
      dueDate,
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
