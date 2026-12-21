import "server-only";

import { SignJWT } from "jose";
import {
  mapAlertSummary,
  mapDashboardRecords,
  mapDeviceDetail,
  mapFiscalDaySummary,
  mapReceiptDetail,
  mapReceiptSummary,
  parseAlertPage,
  parseApiKeyCreated,
  parseApiKeySummaryList,
  parseBusinessApiRecord,
  parseDeviceApiRecords,
  parseDeviceDetailApiRecord,
  parseFiscalDayApiRecord,
  parseFiscalDayPage,
  parseReceiptDetailApiRecord,
  parseReceiptPage,
  type AlertApiRecord,
  type BusinessApiRecord,
  type DeviceApiRecord,
  type FiscalDayApiRecord,
} from "@/lib/dashboard-mapping";
import type {
  AlertContact,
  ApiKeyCreated,
  ApiKeySummary,
  AuditLogEntry,
  Business,
  DashboardData,
  DeviceDetailData,
  Receipt,
  ReceiptDetail,
  TaxClearanceCertificate,
  TaxClearanceOverview,
  TaxClearancePeriodSummary,
  ComplianceObligation,
  WebhookDelivery,
  WebhookEndpoint,
  WebhookEndpointCreated,
} from "@/lib/types";

const TOKEN_ISSUER = "zimfiscit-dashboard";
const TOKEN_AUDIENCE = "zimfiscit-api";
const CURRENT_DAY_CONCURRENCY = 8;

export class DashboardApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly code: string,
  ) {
    super(message);
    this.name = "DashboardApiError";
  }
}

function configuration() {
  const backendUrl = process.env.BACKEND_API_URL;
  const secret = process.env.DASHBOARD_BFF_SECRET;
  if (!backendUrl || !secret || new TextEncoder().encode(secret).length < 32) {
    throw new DashboardApiError(
      "The dashboard API connection is not configured.",
      503,
      "DASHBOARD_API_NOT_CONFIGURED",
    );
  }

  let baseUrl: URL;
  try {
    baseUrl = new URL(backendUrl);
  } catch {
    throw new DashboardApiError(
      "The dashboard API URL is invalid.",
      503,
      "DASHBOARD_API_NOT_CONFIGURED",
    );
  }
  if (
    !["https:", "http:"].includes(baseUrl.protocol) ||
    baseUrl.username ||
    baseUrl.password ||
    baseUrl.pathname !== "/" ||
    baseUrl.search ||
    baseUrl.hash ||
    (process.env.NODE_ENV === "production" && baseUrl.protocol !== "https:")
  ) {
    throw new DashboardApiError(
      "The dashboard API URL is invalid.",
      503,
      "DASHBOARD_API_NOT_CONFIGURED",
    );
  }
  return { baseUrl, secret };
}

function parseLoginResponse(value: unknown): {
  subject: string;
  email: string;
  name: string | null;
} {
  if (
    typeof value !== "object" ||
    value === null ||
    Array.isArray(value) ||
    !("subject" in value) ||
    typeof value.subject !== "string" ||
    !value.subject ||
    !("email" in value) ||
    typeof value.email !== "string" ||
    !value.email
  ) {
    throw new DashboardApiError(
      "The backend returned an invalid response.",
      502,
      "INVALID_BACKEND_RESPONSE",
    );
  }
  const name =
    "name" in value && typeof value.name === "string" ? value.name : null;
  return { subject: value.subject, email: value.email, name };
}

async function dashboardAuthPost(
  path: string,
  body: Record<string, unknown>,
  fallbackMessage: string,
  fallbackCode: string,
): Promise<{ subject: string; email: string; name: string | null }> {
  const { baseUrl, secret } = configuration();
  const response = await fetch(new URL(path, baseUrl.origin), {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-Dashboard-BFF-Secret": secret,
    },
    body: JSON.stringify(body),
    cache: "no-store",
    redirect: "error",
  });
  const payload = response.status === 204 ? null : await readJson(response);
  if (!response.ok) {
    const problem =
      typeof payload === "object" && payload !== null && !Array.isArray(payload)
        ? payload
        : {};
    const detail =
      "detail" in problem && typeof problem.detail === "string"
        ? problem.detail
        : fallbackMessage;
    const code =
      "code" in problem && typeof problem.code === "string"
        ? problem.code
        : fallbackCode;
    if (response.status === 401 && code === "INVALID_CREDENTIALS") {
      throw new DashboardApiError(
        "The email address or password is incorrect.",
        response.status,
        code,
      );
    }
    throw new DashboardApiError(detail, response.status, code);
  }
  return parseLoginResponse(payload);
}

export async function loginDashboardUser(
  email: string,
  password: string,
): Promise<{ subject: string; email: string; name: string | null }> {
  return dashboardAuthPost(
    "/api/v1/dashboard-auth/login",
    { email, password },
    "Sign-in could not be completed.",
    "SIGN_IN_FAILED",
  );
}

export async function signupDashboardUser(input: {
  email: string;
  password: string;
  name?: string | null;
  businessName: string;
  tin: string;
  vatNumber?: string | null;
}): Promise<{ subject: string; email: string; name: string | null }> {
  return dashboardAuthPost(
    "/api/v1/dashboard-auth/signup",
    {
      email: input.email,
      password: input.password,
      ...(input.name ? { name: input.name } : {}),
      business_name: input.businessName,
      tin: input.tin,
      ...(input.vatNumber ? { vat_number: input.vatNumber } : {}),
    },
    "Account registration could not be completed.",
    "SIGN_UP_FAILED",
  );
}

async function dashboardToken(subject: string, secret: string): Promise<string> {
  const now = Math.floor(Date.now() / 1000);
  return new SignJWT({ token_use: "dashboard_bff" })
    .setProtectedHeader({ alg: "HS256" })
    .setSubject(subject)
    .setIssuer(TOKEN_ISSUER)
    .setAudience(TOKEN_AUDIENCE)
    .setIssuedAt(now)
    .setExpirationTime(now + 60)
    .sign(new TextEncoder().encode(secret));
}

async function readJson(response: Response): Promise<unknown> {
  const text = await response.text();
  try {
    return JSON.parse(text);
  } catch {
    throw new DashboardApiError(
      "The backend returned an invalid response.",
      502,
      "INVALID_BACKEND_RESPONSE",
    );
  }
}

async function backendRequest<T>(
  subject: string,
  path: string,
  parse: (value: unknown) => T,
  method: "GET" | "POST" | "PATCH" | "DELETE" = "GET",
  body?: unknown,
): Promise<T> {
  const { baseUrl, secret } = configuration();
  const token = await dashboardToken(subject, secret);
  const headers: Record<string, string> = {
    Authorization: `Bearer ${token}`,
  };
  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
  }
  const response = await fetch(new URL(path, baseUrl.origin), {
    method,
    headers,
    ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
    cache: "no-store",
    redirect: "error",
  });
  const payload = response.status === 204 ? null : await readJson(response);
  if (!response.ok) {
    const problem =
      typeof payload === "object" && payload !== null && !Array.isArray(payload)
        ? payload
        : {};
    const detail =
      "detail" in problem && typeof problem.detail === "string"
        ? problem.detail
        : "The backend could not complete the request.";
    const code =
      "code" in problem && typeof problem.code === "string"
        ? problem.code
        : "BACKEND_REQUEST_FAILED";
    if (response.status === 401) {
      throw new DashboardApiError(
        "This account is not linked to a business, or BFF authentication is misconfigured.",
        403,
        "BUSINESS_ACCESS_NOT_CONFIGURED",
      );
    }
    throw new DashboardApiError(detail, response.status, code);
  }
  return parse(payload);
}

function parseDevicePage(value: unknown): DeviceApiRecord[] {
  return parseDeviceApiRecords(value);
}

async function currentDaysForDevices(
  subject: string,
  devices: DeviceApiRecord[],
): Promise<FiscalDayApiRecord[]> {
  const days: FiscalDayApiRecord[] = [];
  let nextIndex = 0;
  const workerCount = Math.min(CURRENT_DAY_CONCURRENCY, devices.length);

  await Promise.all(
    Array.from({ length: workerCount }, async () => {
      while (nextIndex < devices.length) {
        const device = devices[nextIndex];
        nextIndex += 1;
        if (!device) continue;

        try {
          const day = await backendRequest(
            subject,
            `/api/v1/devices/${encodeURIComponent(device.id)}/fiscal-day`,
            parseFiscalDayApiRecord,
          );
          days.push(day);
        } catch (error) {
          if (
            error instanceof DashboardApiError &&
            error.status === 404 &&
            error.code === "FISCAL_DAY_NOT_FOUND"
          ) {
            continue;
          }
          throw error;
        }
      }
    }),
  );
  return days;
}

async function currentDayForDevice(
  subject: string,
  deviceId: string,
): Promise<FiscalDayApiRecord | null> {
  try {
    return await backendRequest(
      subject,
      `/api/v1/devices/${encodeURIComponent(deviceId)}/fiscal-day`,
      parseFiscalDayApiRecord,
    );
  } catch (error) {
    if (
      error instanceof DashboardApiError &&
      error.status === 404 &&
      error.code === "FISCAL_DAY_NOT_FOUND"
    ) {
      return null;
    }
    throw error;
  }
}

export async function getDashboardData(subject: string): Promise<DashboardData> {
  if (!subject.trim()) {
    throw new DashboardApiError(
      "A valid account session is required.",
      401,
      "AUTHENTICATION_REQUIRED",
    );
  }

  const [business, devices, receiptPage, fiscalDayPage, alertPage] =
    await Promise.all([
      backendRequest<BusinessApiRecord>(
        subject,
        "/api/v1/business",
        parseBusinessApiRecord,
      ),
      backendRequest<DeviceApiRecord[]>(
        subject,
        "/api/v1/devices",
        parseDevicePage,
      ),
      backendRequest(
        subject,
        "/api/v1/receipts?limit=100",
        parseReceiptPage,
      ),
      backendRequest(
        subject,
        "/api/v1/fiscal-days?limit=100",
        parseFiscalDayPage,
      ),
      backendRequest(subject, "/api/v1/alerts?limit=100", parseAlertPage),
    ]);
  const currentFiscalDays = await currentDaysForDevices(subject, devices);

  return mapDashboardRecords({
    business,
    devices,
    receipts: receiptPage.items,
    fiscalDays: fiscalDayPage.items,
    currentFiscalDays,
    alerts: alertPage.items,
    nextCursors: {
      receipts: receiptPage.nextCursor,
      fiscalDays: fiscalDayPage.nextCursor,
      alerts: alertPage.nextCursor,
    },
  });
}

const UUID_PATTERN =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

function assertUuid(value: string, label: string) {
  if (!UUID_PATTERN.test(value)) {
    throw new DashboardApiError(
      `The ${label} ID is invalid.`,
      400,
      `INVALID_${label.toUpperCase()}_ID`,
    );
  }
}

async function getBusiness(subject: string): Promise<BusinessApiRecord> {
  return backendRequest<BusinessApiRecord>(
    subject,
    "/api/v1/business",
    parseBusinessApiRecord,
  );
}

async function getDevices(subject: string): Promise<DeviceApiRecord[]> {
  return backendRequest<DeviceApiRecord[]>(
    subject,
    "/api/v1/devices",
    parseDevicePage,
  );
}

function deviceLabel(device: DeviceApiRecord): string {
  return device.branch_name ?? device.serial_no;
}

export async function getReceiptDetail(
  subject: string,
  receiptId: string,
): Promise<ReceiptDetail> {
  assertUuid(receiptId, "receipt");
  const [detail, business, devices] = await Promise.all([
    backendRequest(
      subject,
      `/api/v1/receipts/${encodeURIComponent(receiptId)}`,
      parseReceiptDetailApiRecord,
    ),
    getBusiness(subject),
    getDevices(subject),
  ]);
  const device = devices.find((candidate) => candidate.id === detail.device_id);

  return mapReceiptDetail(
    detail,
    business.name,
    device ? deviceLabel(device) : "Unknown device",
  );
}

export async function getDeviceDetail(
  subject: string,
  deviceId: string,
): Promise<DeviceDetailData> {
  assertUuid(deviceId, "device");
  const [device, business, receiptPage] = await Promise.all([
    backendRequest(
      subject,
      `/api/v1/devices/${encodeURIComponent(deviceId)}`,
      parseDeviceDetailApiRecord,
    ),
    getBusiness(subject),
    backendRequest(
      subject,
      `/api/v1/receipts?limit=5&device_id=${encodeURIComponent(deviceId)}`,
      parseReceiptPage,
    ),
  ]);
  const currentDay = await currentDayForDevice(subject, deviceId);
  const businessUi: Business = {
    id: business.id,
    name: business.name,
    tin: business.tin,
    vatNumber: business.vat_number,
    branchCount: 0,
    status: "Linked",
  };
  const label = deviceLabel(device);

  return {
    device: mapDeviceDetail(device, businessUi, currentDay),
    recentReceipts: receiptPage.items.map((receipt) =>
      mapReceiptSummary(receipt, business.name, label),
    ),
  };
}

export async function getReceiptPage(
  subject: string,
  options: { cursor?: string; limit?: number; deviceId?: string } = {},
): Promise<{ items: Receipt[]; nextCursor: string | null }> {
  if (options.deviceId) assertUuid(options.deviceId, "device");
  const params = new URLSearchParams({
    limit: String(options.limit ?? 100),
  });
  if (options.cursor) params.set("cursor", options.cursor);
  if (options.deviceId) params.set("device_id", options.deviceId);

  const [business, devices, page] = await Promise.all([
    getBusiness(subject),
    getDevices(subject),
    backendRequest(
      subject,
      `/api/v1/receipts?${params.toString()}`,
      parseReceiptPage,
    ),
  ]);
  const names = new Map(
    devices.map((device) => [device.id, deviceLabel(device)]),
  );

  return {
    items: page.items.map((receipt) =>
      mapReceiptSummary(
        receipt,
        business.name,
        names.get(receipt.device_id) ?? "Unknown device",
      ),
    ),
    nextCursor: page.nextCursor,
  };
}

export async function getAlertPage(
  subject: string,
  options: { cursor?: string; limit?: number } = {},
): Promise<{ items: ReturnType<typeof mapAlertSummary>[]; nextCursor: string | null }> {
  const params = new URLSearchParams({
    limit: String(options.limit ?? 100),
  });
  if (options.cursor) params.set("cursor", options.cursor);

  const [business, devices, page] = await Promise.all([
    getBusiness(subject),
    getDevices(subject),
    backendRequest(
      subject,
      `/api/v1/alerts?${params.toString()}`,
      parseAlertPage,
    ),
  ]);
  const names = new Map(
    devices.map((device) => [device.id, deviceLabel(device)]),
  );

  return {
    items: page.items.map((alert: AlertApiRecord) =>
      mapAlertSummary(
        alert,
        business.name,
        names.get(alert.device_id) ?? "Unknown device",
      ),
    ),
    nextCursor: page.nextCursor,
  };
}

export async function getFiscalDayPage(
  subject: string,
  options: { cursor?: string; limit?: number } = {},
): Promise<{
  items: ReturnType<typeof mapFiscalDaySummary>[];
  nextCursor: string | null;
}> {
  const params = new URLSearchParams({
    limit: String(options.limit ?? 100),
  });
  if (options.cursor) params.set("cursor", options.cursor);

  const [business, devices, page] = await Promise.all([
    getBusiness(subject),
    getDevices(subject),
    backendRequest(
      subject,
      `/api/v1/fiscal-days?${params.toString()}`,
      parseFiscalDayPage,
    ),
  ]);
  const names = new Map(
    devices.map((device) => [device.id, deviceLabel(device)]),
  );

  return {
    items: page.items.map((day) =>
      mapFiscalDaySummary(
        day,
        business.name,
        names.get(day.device_id) ?? "Unknown device",
      ),
    ),
    nextCursor: page.nextCursor,
  };
}

export async function performFiscalDayAction(
  subject: string,
  deviceId: string,
  action: "open" | "close",
): Promise<ReturnType<typeof mapFiscalDaySummary>> {
  assertUuid(deviceId, "device");
  const [day, business, devices] = await Promise.all([
    backendRequest(
      subject,
      `/api/v1/devices/${encodeURIComponent(deviceId)}/fiscal-day/${action}`,
      parseFiscalDayApiRecord,
      "POST",
    ),
    getBusiness(subject),
    getDevices(subject),
  ]);
  const device = devices.find((candidate) => candidate.id === day.device_id);
  return mapFiscalDaySummary(
    day,
    business.name,
    device ? deviceLabel(device) : "Unknown device",
  );
}

export async function changeAlertStatus(
  subject: string,
  alertId: string,
  status: "Acknowledged" | "Resolved",
): Promise<void> {
  assertUuid(alertId, "alert");
  const action = status === "Acknowledged" ? "acknowledge" : "resolve";
  await backendRequest(
    subject,
    `/api/v1/alerts/${encodeURIComponent(alertId)}/${action}`,
    () => undefined,
    "POST",
  );
}

export async function listApiKeys(subject: string): Promise<ApiKeySummary[]> {
  return backendRequest(subject, "/api/v1/api-keys", parseApiKeySummaryList);
}

export async function createApiKey(
  subject: string,
  input: { name: string; scope: "business" | "device"; deviceId?: string },
): Promise<ApiKeyCreated> {
  if (input.scope === "device") {
    if (!input.deviceId) {
      throw new DashboardApiError(
        "A device is required for a device-scoped key.",
        400,
        "INVALID_API_KEY_REQUEST",
      );
    }
    assertUuid(input.deviceId, "device");
  }
  return backendRequest(
    subject,
    "/api/v1/api-keys",
    parseApiKeyCreated,
    "POST",
    {
      name: input.name,
      scope: input.scope,
      ...(input.scope === "device" ? { device_id: input.deviceId } : {}),
    },
  );
}

export async function revokeApiKey(
  subject: string,
  apiKeyId: string,
): Promise<void> {
  assertUuid(apiKeyId, "api_key");
  await backendRequest(
    subject,
    `/api/v1/api-keys/${encodeURIComponent(apiKeyId)}`,
    () => undefined,
    "DELETE",
  );
}

export async function createQueuedReceipt(
  subject: string,
  input: {
    deviceId: string;
    invoiceNumber: string;
    currency: "USD" | "ZWG";
    amount: string;
    itemName: string;
    taxId: number;
  },
): Promise<ReceiptDetail> {
  assertUuid(input.deviceId, "device");
  const [detail, business, devices] = await Promise.all([
    backendRequest(
      subject,
      `/api/v1/devices/${encodeURIComponent(input.deviceId)}/receipts`,
      parseReceiptDetailApiRecord,
      "POST",
      {
        type: "FiscalInvoice",
        invoice_no: input.invoiceNumber,
        currency: input.currency,
        prices_include_tax: true,
        lines: [
          {
            type: "Sale",
            name: input.itemName,
            quantity: "1.00",
            unit_price: input.amount,
            total: input.amount,
            tax_id: input.taxId,
          },
        ],
        taxes: [],
        payments: [{ method: "Cash", amount: input.amount }],
        print_form: "Receipt48",
      },
    ),
    getBusiness(subject),
    getDevices(subject),
  ]);
  const device = devices.find((candidate) => candidate.id === detail.device_id);
  return mapReceiptDetail(
    detail,
    business.name,
    device ? deviceLabel(device) : "Unknown device",
  );
}

export async function createDevice(
  subject: string,
  input: {
    environment: "test" | "production";
    zimraDeviceId: number;
    serialNo: string;
    modelName: string;
    modelVersion: string;
    branchName?: string | null;
    operatingMode?: string | null;
    dayMaxHours?: number | null;
    dayEndNotifyHours?: number | null;
  },
): Promise<DeviceDetailData> {
  const [device, business] = await Promise.all([
    backendRequest(
      subject,
      "/api/v1/devices",
      parseDeviceDetailApiRecord,
      "POST",
      {
        environment: input.environment,
        zimra_device_id: input.zimraDeviceId,
        serial_no: input.serialNo,
        model_name: input.modelName,
        model_version: input.modelVersion,
        ...(input.branchName !== undefined ? { branch_name: input.branchName } : {}),
        ...(input.operatingMode !== undefined
          ? { operating_mode: input.operatingMode }
          : {}),
        ...(input.dayMaxHours !== undefined
          ? { day_max_hrs: input.dayMaxHours }
          : {}),
        ...(input.dayEndNotifyHours !== undefined
          ? { day_end_notify_hrs: input.dayEndNotifyHours }
          : {}),
      },
    ),
    getBusiness(subject),
  ]);
  const businessUi: Business = {
    id: business.id,
    name: business.name,
    tin: business.tin,
    vatNumber: business.vat_number,
    branchCount: 0,
    status: "Linked",
  };
  return {
    device: mapDeviceDetail(device, businessUi, null),
    recentReceipts: [],
  };
}

export async function updateDevice(
  subject: string,
  deviceId: string,
  input: {
    serialNo?: string;
    modelName?: string;
    modelVersion?: string;
    branchName?: string | null;
    operatingMode?: string | null;
    dayMaxHours?: number | null;
    dayEndNotifyHours?: number | null;
  },
): Promise<DeviceDetailData> {
  assertUuid(deviceId, "device");
  const body: Record<string, unknown> = {};
  if (input.serialNo !== undefined) body.serial_no = input.serialNo;
  if (input.modelName !== undefined) body.model_name = input.modelName;
  if (input.modelVersion !== undefined) body.model_version = input.modelVersion;
  if (input.branchName !== undefined) body.branch_name = input.branchName;
  if (input.operatingMode !== undefined) body.operating_mode = input.operatingMode;
  if (input.dayMaxHours !== undefined) body.day_max_hrs = input.dayMaxHours;
  if (input.dayEndNotifyHours !== undefined)
    body.day_end_notify_hrs = input.dayEndNotifyHours;

  const [device, business] = await Promise.all([
    backendRequest(
      subject,
      `/api/v1/devices/${encodeURIComponent(deviceId)}`,
      parseDeviceDetailApiRecord,
      "PATCH",
      body,
    ),
    getBusiness(subject),
  ]);
  const businessUi: Business = {
    id: business.id,
    name: business.name,
    tin: business.tin,
    vatNumber: business.vat_number,
    branchCount: 0,
    status: "Linked",
  };
  return {
    device: mapDeviceDetail(device, businessUi, null),
    recentReceipts: [],
  };
}

export async function getTaxClearanceOverview(
  subject: string,
): Promise<TaxClearanceOverview> {
  return backendRequest(
    subject,
    "/api/v1/tax-clearance",
    (value) => value as TaxClearanceOverview,
  );
}

export async function createTaxClearanceCertificate(
  subject: string,
  input: {
    certificateNumber: string;
    taxYear: number;
    issuedDate: string;
    expiryDate: string;
    verificationCode?: string | null;
    notes?: string | null;
  },
): Promise<TaxClearanceCertificate> {
  return backendRequest(
    subject,
    "/api/v1/tax-clearance/certificates",
    (value) => value as TaxClearanceCertificate,
    "POST",
    {
      certificate_number: input.certificateNumber,
      tax_year: input.taxYear,
      issued_date: input.issuedDate,
      expiry_date: input.expiryDate,
      ...(input.verificationCode ? { verification_code: input.verificationCode } : {}),
      ...(input.notes ? { notes: input.notes } : {}),
    },
  );
}

export async function revokeTaxClearanceCertificate(
  subject: string,
  certificateId: string,
): Promise<TaxClearanceCertificate> {
  assertUuid(certificateId, "certificate");
  return backendRequest(
    subject,
    `/api/v1/tax-clearance/certificates/${encodeURIComponent(certificateId)}/revoke`,
    (value) => value as TaxClearanceCertificate,
    "POST",
  );
}

export async function deleteTaxClearanceCertificate(
  subject: string,
  certificateId: string,
): Promise<void> {
  assertUuid(certificateId, "certificate");
  await backendRequest(
    subject,
    `/api/v1/tax-clearance/certificates/${encodeURIComponent(certificateId)}`,
    () => undefined,
    "DELETE",
  );
}

export async function createComplianceObligation(
  subject: string,
  input: {
    obligationType: string;
    title: string;
    periodLabel: string;
    dueDate: string;
    notes?: string | null;
  },
): Promise<ComplianceObligation> {
  return backendRequest(
    subject,
    "/api/v1/tax-clearance/obligations",
    (value) => value as ComplianceObligation,
    "POST",
    {
      obligation_type: input.obligationType,
      title: input.title,
      period_label: input.periodLabel,
      due_date: input.dueDate,
      ...(input.notes ? { notes: input.notes } : {}),
    },
  );
}

export async function completeComplianceObligation(
  subject: string,
  obligationId: string,
): Promise<ComplianceObligation> {
  assertUuid(obligationId, "obligation");
  return backendRequest(
    subject,
    `/api/v1/tax-clearance/obligations/${encodeURIComponent(obligationId)}/complete`,
    (value) => value as ComplianceObligation,
    "POST",
  );
}

export async function deleteComplianceObligation(
  subject: string,
  obligationId: string,
): Promise<void> {
  assertUuid(obligationId, "obligation");
  await backendRequest(
    subject,
    `/api/v1/tax-clearance/obligations/${encodeURIComponent(obligationId)}`,
    () => undefined,
    "DELETE",
  );
}

export async function uploadTaxClearanceDocument(
  subject: string,
  certificateId: string,
  formData: FormData,
): Promise<TaxClearanceCertificate> {
  assertUuid(certificateId, "certificate");
  const { baseUrl, secret } = configuration();
  const token = await dashboardToken(subject, secret);
  const response = await fetch(
    new URL(
      `/api/v1/tax-clearance/certificates/${encodeURIComponent(certificateId)}/document`,
      baseUrl.origin,
    ),
    {
      method: "POST",
      headers: { Authorization: `Bearer ${token}` },
      body: formData,
      cache: "no-store",
      redirect: "error",
    },
  );
  const payload = await readJson(response);
  if (!response.ok) {
    const problem =
      typeof payload === "object" && payload !== null && !Array.isArray(payload)
        ? payload
        : {};
    const detail =
      "detail" in problem && typeof problem.detail === "string"
        ? problem.detail
        : "Document upload failed.";
    const code =
      "code" in problem && typeof problem.code === "string"
        ? problem.code
        : "UPLOAD_FAILED";
    throw new DashboardApiError(detail, response.status, code);
  }
  return payload as TaxClearanceCertificate;
}

export async function downloadTaxClearanceDocument(
  subject: string,
  certificateId: string,
): Promise<{ data: ArrayBuffer; contentType: string; filename: string }> {
  assertUuid(certificateId, "certificate");
  const { baseUrl, secret } = configuration();
  const token = await dashboardToken(subject, secret);
  const response = await fetch(
    new URL(
      `/api/v1/tax-clearance/certificates/${encodeURIComponent(certificateId)}/document`,
      baseUrl.origin,
    ),
    {
      method: "GET",
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
      redirect: "error",
    },
  );
  if (!response.ok) {
    const payload = await readJson(response).catch(() => ({}));
    const problem =
      typeof payload === "object" && payload !== null && !Array.isArray(payload)
        ? payload
        : {};
    const detail =
      "detail" in problem && typeof problem.detail === "string"
        ? problem.detail
        : "Certificate document not found.";
    const code =
      "code" in problem && typeof problem.code === "string"
        ? problem.code
        : "DOCUMENT_NOT_FOUND";
    throw new DashboardApiError(detail, response.status, code);
  }
  const disposition = response.headers.get("content-disposition") || "";
  const match = /filename="([^"]+)"/.exec(disposition);
  return {
    data: await response.arrayBuffer(),
    contentType: response.headers.get("content-type") || "application/pdf",
    filename: match?.[1] || "itf263.pdf",
  };
}

export async function getTaxClearancePeriodSummary(
  subject: string,
  options: { fromDate?: string; toDate?: string } = {},
): Promise<TaxClearancePeriodSummary> {
  const params = new URLSearchParams();
  if (options.fromDate) params.set("from_date", options.fromDate);
  if (options.toDate) params.set("to_date", options.toDate);
  const query = params.toString();
  return backendRequest(
    subject,
    `/api/v1/tax-clearance/period-summary${query ? `?${query}` : ""}`,
    (value) => value as TaxClearancePeriodSummary,
  );
}

export async function listAlertContacts(subject: string): Promise<AlertContact[]> {
  return backendRequest(
    subject,
    "/api/v1/alert-contacts",
    (value) => value as AlertContact[],
  );
}

export async function createAlertContact(
  subject: string,
  input: { channel: string; address: string },
): Promise<AlertContact> {
  return backendRequest(
    subject,
    "/api/v1/alert-contacts",
    (value) => value as AlertContact,
    "POST",
    input,
  );
}

export async function deleteAlertContact(
  subject: string,
  contactId: string,
): Promise<void> {
  assertUuid(contactId, "contact");
  await backendRequest(
    subject,
    `/api/v1/alert-contacts/${encodeURIComponent(contactId)}`,
    () => undefined,
    "DELETE",
  );
}

export async function listWebhookEndpoints(
  subject: string,
): Promise<WebhookEndpoint[]> {
  return backendRequest(
    subject,
    "/api/v1/webhook-endpoints",
    (value) => value as WebhookEndpoint[],
  );
}

export async function createWebhookEndpoint(
  subject: string,
  input: { url: string; events: string[] },
): Promise<WebhookEndpointCreated> {
  return backendRequest(
    subject,
    "/api/v1/webhook-endpoints",
    (value) => value as WebhookEndpointCreated,
    "POST",
    input,
  );
}

export async function deleteWebhookEndpoint(
  subject: string,
  endpointId: string,
): Promise<void> {
  assertUuid(endpointId, "endpoint");
  await backendRequest(
    subject,
    `/api/v1/webhook-endpoints/${encodeURIComponent(endpointId)}`,
    () => undefined,
    "DELETE",
  );
}

export async function listWebhookDeliveries(
  subject: string,
): Promise<WebhookDelivery[]> {
  return backendRequest(
    subject,
    "/api/v1/webhook-deliveries?limit=25",
    (value) => value as WebhookDelivery[],
  );
}

export async function listAuditLogs(subject: string): Promise<AuditLogEntry[]> {
  return backendRequest(
    subject,
    "/api/v1/audit-logs?limit=50",
    (value) => value as AuditLogEntry[],
  );
}
