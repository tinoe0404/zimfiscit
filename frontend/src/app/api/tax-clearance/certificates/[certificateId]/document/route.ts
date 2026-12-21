import { getSession } from "@/lib/session";
import {
  DashboardApiError,
  downloadTaxClearanceDocument,
  uploadTaxClearanceDocument,
} from "@/lib/dashboard-api";

const NO_STORE = { "Cache-Control": "no-store" };

interface RouteContext {
  params: Promise<{ certificateId: string }>;
}

export async function GET(_request: Request, context: RouteContext) {
  const session = await getSession();
  if (!session) {
    return Response.json(
      {
        code: "AUTHENTICATION_REQUIRED",
        error: "Sign in to download certificate documents.",
      },
      { status: 401, headers: NO_STORE },
    );
  }

  const { certificateId } = await context.params;
  try {
    const doc = await downloadTaxClearanceDocument(session.subject, certificateId);
    return new Response(doc.data, {
      status: 200,
      headers: {
        "Content-Type": doc.contentType,
        "Content-Disposition": `attachment; filename="${doc.filename}"`,
        "X-Content-Type-Options": "nosniff",
        ...NO_STORE,
      },
    });
  } catch (error) {
    if (!(error instanceof DashboardApiError)) throw error;
    return Response.json(
      { code: error.code, error: error.message },
      { status: error.status, headers: NO_STORE },
    );
  }
}

export async function POST(request: Request, context: RouteContext) {
  const session = await getSession();
  if (!session) {
    return Response.json(
      {
        code: "AUTHENTICATION_REQUIRED",
        error: "Sign in to upload certificate documents.",
      },
      { status: 401, headers: NO_STORE },
    );
  }

  let formData: FormData;
  try {
    formData = await request.formData();
  } catch {
    return Response.json(
      { code: "INVALID_FORM_DATA", error: "Upload a valid PDF form payload." },
      { status: 400, headers: NO_STORE },
    );
  }

  const { certificateId } = await context.params;
  try {
    const updated = await uploadTaxClearanceDocument(
      session.subject,
      certificateId,
      formData,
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
