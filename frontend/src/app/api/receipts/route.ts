import { getSession } from "@/lib/session";
import {
  DashboardApiError,
  createQueuedReceipt,
  getReceiptPage,
} from "@/lib/dashboard-api";

const NO_STORE = { "Cache-Control": "no-store" };

export async function GET(request: Request) {
  const session = await getSession();
  if (!session) {
    return Response.json(
      {
        code: "AUTHENTICATION_REQUIRED",
        error: "Sign in to load receipts.",
      },
      { status: 401, headers: NO_STORE },
    );
  }

  const url = new URL(request.url);
  const cursor = url.searchParams.get("cursor") || undefined;
  const deviceId = url.searchParams.get("device_id") || undefined;
  const limitValue = url.searchParams.get("limit");
  let limit = 100;
  if (limitValue !== null) {
    limit = Number(limitValue);
    if (!Number.isInteger(limit) || limit < 1 || limit > 100) {
      return Response.json(
        {
          code: "INVALID_LIMIT",
          error: "The receipt page limit must be between 1 and 100.",
        },
        { status: 400, headers: NO_STORE },
      );
    }
  }

  try {
    const page = await getReceiptPage(session.subject, {
      cursor,
      limit,
      deviceId,
    });
    return Response.json(page, { headers: NO_STORE });
  } catch (error) {
    if (!(error instanceof DashboardApiError)) throw error;
    return Response.json(
      { code: error.code, error: error.message },
      { status: error.status, headers: NO_STORE },
    );
  }
}

export async function POST(request: Request) {
  const session = await getSession();
  if (!session) {
    return Response.json(
      {
        code: "AUTHENTICATION_REQUIRED",
        error: "Sign in to create a receipt.",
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
  const deviceId = record.deviceId;
  const invoiceNumber = record.invoiceNumber;
  const currency = record.currency;
  const amount = record.amount;
  const itemName = record.itemName;
  const taxId = record.taxId;

  if (typeof deviceId !== "string") {
    return Response.json(
      { code: "INVALID_REQUEST", error: "A device is required." },
      { status: 400, headers: NO_STORE },
    );
  }
  if (typeof invoiceNumber !== "string" || !invoiceNumber.trim()) {
    return Response.json(
      { code: "INVALID_REQUEST", error: "An invoice number is required." },
      { status: 400, headers: NO_STORE },
    );
  }
  if (currency !== "USD" && currency !== "ZWG") {
    return Response.json(
      { code: "INVALID_REQUEST", error: "Choose a supported currency." },
      { status: 400, headers: NO_STORE },
    );
  }
  if (typeof amount !== "string" || !/^\d+(\.\d{1,2})?$/.test(amount) || amount === "0" || amount === "0.00" || amount === "0.0") {
    return Response.json(
      { code: "INVALID_REQUEST", error: "Enter a valid amount with up to two decimal places." },
      { status: 400, headers: NO_STORE },
    );
  }
  if (typeof itemName !== "string" || !itemName.trim()) {
    return Response.json(
      { code: "INVALID_REQUEST", error: "An item name is required." },
      { status: 400, headers: NO_STORE },
    );
  }
  const parsedTaxId = typeof taxId === "number" && Number.isInteger(taxId) && taxId >= 0 ? taxId : 1;

  try {
    const receipt = await createQueuedReceipt(session.subject, {
      deviceId,
      invoiceNumber: invoiceNumber.trim(),
      currency,
      amount,
      itemName: itemName.trim(),
      taxId: parsedTaxId,
    });
    return Response.json(receipt, { status: 202, headers: NO_STORE });
  } catch (error) {
    if (!(error instanceof DashboardApiError)) throw error;
    return Response.json(
      { code: error.code, error: error.message },
      { status: error.status, headers: NO_STORE },
    );
  }
}
