import type {
  Alert,
  AlertSeverity,
  AlertStatus,
  ApiKeyCreated,
  ApiKeySummary,
  Business,
  DashboardData,
  DeviceDetail,
  DeviceDetailData,
  DeviceStatus,
  FiscalDay,
  FiscalDayStatus,
  FiscalDevice,
  Receipt,
  ReceiptDetail,
  ReceiptFdms,
  ReceiptLine,
  ReceiptPayment,
  ReceiptStatus,
  ReceiptTax,
} from "@/lib/types";

type JsonRecord = Record<string, unknown>;

export interface BusinessApiRecord {
  id: string;
  name: string;
  tin: string;
  vat_number: string | null;
}

export interface DeviceApiRecord {
  id: string;
  environment: string;
  status: string;
  zimra_device_id: number;
  serial_no: string;
  model_name: string;
  model_version: string;
  branch_name: string | null;
  certificate_valid_till: string | null;
  last_ping_at: string | null;
}

export interface FiscalDayApiRecord {
  id: string;
  device_id: string;
  fiscal_day_no: number;
  status: string;
  opened_at_local: string | null;
  receipt_count: number;
  red_receipt_count: number;
  grey_receipt_count: number;
}

export interface ReceiptApiRecord {
  id: string;
  status: string;
  invoice_no: string;
  device_id: string;
  receipt_date_local: string;
  currency: string;
  total: string;
  validation_color: string | null;
}

export interface AlertApiRecord {
  id: string;
  device_id: string;
  type: string;
  severity: string;
  status: string;
  opened_at: string;
  details: JsonRecord | null;
}

export interface ReceiptLineApiRecord {
  line_no: number;
  type: string;
  hs_code: string | null;
  name: string;
  price: string | null;
  quantity: string;
  total: string;
  tax_code: string | null;
  tax_percent: string | null;
  tax_id: number;
}

export interface ReceiptTaxApiRecord {
  tax_id: number;
  tax_code: string | null;
  tax_percent: string | null;
  tax_amount: string;
  sales_amount_with_tax: string;
}

export interface ReceiptPaymentApiRecord {
  method: string;
  amount: string;
}

export interface ReceiptFdmsApiRecord {
  receipt_id: number | null;
  server_date: string | null;
  validation_color: string | null;
  validation_errors: JsonRecord[] | null;
}

export interface ReceiptDetailApiRecord extends ReceiptApiRecord {
  type: string;
  fiscal_day_no: number;
  receipt_counter: number;
  receipt_global_no: number;
  created_at: string;
  lines: ReceiptLineApiRecord[];
  taxes: ReceiptTaxApiRecord[];
  payments: ReceiptPaymentApiRecord[];
  notes: string | null;
  buyer: JsonRecord | null;
  credit_debit_ref: JsonRecord | null;
  verification_code: string | null;
  qr_data: string | null;
  fdms: ReceiptFdmsApiRecord | null;
}

export interface DeviceDetailApiRecord extends DeviceApiRecord {
  branch_address: JsonRecord | null;
  branch_contacts: JsonRecord | null;
  operating_mode: string | null;
  day_max_hrs: number | null;
  day_end_notify_hrs: number | null;
  config_synced_at: string | null;
}

export interface ApiPage<T> {
  items: T[];
  nextCursor: string | null;
}

export interface DashboardApiRecords {
  business: BusinessApiRecord;
  devices: DeviceApiRecord[];
  receipts: ReceiptApiRecord[];
  fiscalDays: FiscalDayApiRecord[];
  currentFiscalDays: FiscalDayApiRecord[];
  alerts: AlertApiRecord[];
  nextCursors?: {
    receipts: string | null;
    fiscalDays: string | null;
    alerts: string | null;
  };
}

function record(value: unknown, label: string): JsonRecord {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    throw new Error(`The backend returned an invalid ${label} response.`);
  }
  return value as JsonRecord;
}

function stringField(source: JsonRecord, key: string): string {
  const value = source[key];
  if (typeof value !== "string") {
    throw new Error(`The backend returned an invalid ${key} value.`);
  }
  return value;
}

function nullableStringField(source: JsonRecord, key: string): string | null {
  const value = source[key];
  if (value !== null && typeof value !== "string") {
    throw new Error(`The backend returned an invalid ${key} value.`);
  }
  return value;
}

function numberField(source: JsonRecord, key: string): number {
  const value = source[key];
  if (typeof value !== "number" || !Number.isFinite(value)) {
    throw new Error(`The backend returned an invalid ${key} value.`);
  }
  return value;
}

function nullableNumberField(source: JsonRecord, key: string): number | null {
  const value = source[key];
  if (value === null) return null;
  if (typeof value !== "number" || !Number.isFinite(value)) {
    throw new Error(`The backend returned an invalid ${key} value.`);
  }
  return value;
}

function nullableRecordField(source: JsonRecord, key: string): JsonRecord | null {
  const value = source[key];
  if (value === null) return null;
  return record(value, key);
}

function arrayField(source: JsonRecord, key: string): unknown[] {
  const value = source[key];
  if (!Array.isArray(value)) {
    throw new Error(`The backend returned an invalid ${key} list.`);
  }
  return value;
}

function pageItems<T>(
  value: unknown,
  label: string,
  parse: (item: unknown) => T,
): ApiPage<T> {
  const response = record(value, label);
  if (!Array.isArray(response.items)) {
    throw new Error(`The backend returned an invalid ${label} page.`);
  }
  const nextCursor = response.next_cursor;
  if (nextCursor !== null && typeof nextCursor !== "string") {
    throw new Error(`The backend returned an invalid ${label} cursor.`);
  }
  return {
    items: response.items.map(parse),
    nextCursor,
  };
}

export function parseBusinessApiRecord(value: unknown): BusinessApiRecord {
  const source = record(value, "business");
  return {
    id: stringField(source, "id"),
    name: stringField(source, "name"),
    tin: stringField(source, "tin"),
    vat_number: nullableStringField(source, "vat_number"),
  };
}

export function parseDeviceApiRecord(value: unknown): DeviceApiRecord {
  const source = record(value, "device");
  return {
    id: stringField(source, "id"),
    environment: stringField(source, "environment"),
    status: stringField(source, "status"),
    zimra_device_id: numberField(source, "zimra_device_id"),
    serial_no: stringField(source, "serial_no"),
    model_name: stringField(source, "model_name"),
    model_version: stringField(source, "model_version"),
    branch_name: nullableStringField(source, "branch_name"),
    certificate_valid_till: nullableStringField(source, "certificate_valid_till"),
    last_ping_at: nullableStringField(source, "last_ping_at"),
  };
}

export function parseDeviceApiRecords(value: unknown): DeviceApiRecord[] {
  if (!Array.isArray(value)) {
    throw new Error("The backend returned an invalid devices response.");
  }
  return value.map(parseDeviceApiRecord);
}

export function parseDeviceDetailApiRecord(value: unknown): DeviceDetailApiRecord {
  const source = record(value, "device");
  return {
    ...parseDeviceApiRecord(source),
    branch_address: nullableRecordField(source, "branch_address"),
    branch_contacts: nullableRecordField(source, "branch_contacts"),
    operating_mode: nullableStringField(source, "operating_mode"),
    day_max_hrs: nullableNumberField(source, "day_max_hrs"),
    day_end_notify_hrs: nullableNumberField(source, "day_end_notify_hrs"),
    config_synced_at: nullableStringField(source, "config_synced_at"),
  };
}

export function parseFiscalDayApiRecord(value: unknown): FiscalDayApiRecord {
  const source = record(value, "fiscal day");
  return {
    id: stringField(source, "id"),
    device_id: stringField(source, "device_id"),
    fiscal_day_no: numberField(source, "fiscal_day_no"),
    status: stringField(source, "status"),
    opened_at_local: nullableStringField(source, "opened_at_local"),
    receipt_count: numberField(source, "receipt_count"),
    red_receipt_count: numberField(source, "red_receipt_count"),
    grey_receipt_count: numberField(source, "grey_receipt_count"),
  };
}

export function parseFiscalDayPage(value: unknown): ApiPage<FiscalDayApiRecord> {
  return pageItems(value, "fiscal days", parseFiscalDayApiRecord);
}

export function parseReceiptApiRecord(value: unknown): ReceiptApiRecord {
  const source = record(value, "receipt");
  return {
    id: stringField(source, "id"),
    status: stringField(source, "status"),
    invoice_no: stringField(source, "invoice_no"),
    device_id: stringField(source, "device_id"),
    receipt_date_local: stringField(source, "receipt_date_local"),
    currency: stringField(source, "currency"),
    total: stringField(source, "total"),
    validation_color: nullableStringField(source, "validation_color"),
  };
}

export function parseReceiptPage(value: unknown): ApiPage<ReceiptApiRecord> {
  return pageItems(value, "receipts", parseReceiptApiRecord);
}

function parseReceiptLineApiRecord(value: unknown): ReceiptLineApiRecord {
  const source = record(value, "receipt line");
  return {
    line_no: numberField(source, "line_no"),
    type: stringField(source, "type"),
    hs_code: nullableStringField(source, "hs_code"),
    name: stringField(source, "name"),
    price: nullableStringField(source, "price"),
    quantity: stringField(source, "quantity"),
    total: stringField(source, "total"),
    tax_code: nullableStringField(source, "tax_code"),
    tax_percent: nullableStringField(source, "tax_percent"),
    tax_id: numberField(source, "tax_id"),
  };
}

function parseReceiptTaxApiRecord(value: unknown): ReceiptTaxApiRecord {
  const source = record(value, "receipt tax");
  return {
    tax_id: numberField(source, "tax_id"),
    tax_code: nullableStringField(source, "tax_code"),
    tax_percent: nullableStringField(source, "tax_percent"),
    tax_amount: stringField(source, "tax_amount"),
    sales_amount_with_tax: stringField(source, "sales_amount_with_tax"),
  };
}

function parseReceiptPaymentApiRecord(value: unknown): ReceiptPaymentApiRecord {
  const source = record(value, "receipt payment");
  return {
    method: stringField(source, "method"),
    amount: stringField(source, "amount"),
  };
}

function parseReceiptFdmsApiRecord(value: unknown): ReceiptFdmsApiRecord {
  const source = record(value, "receipt FDMS response");
  const validationErrors = source.validation_errors;
  return {
    receipt_id: nullableNumberField(source, "receipt_id"),
    server_date: nullableStringField(source, "server_date"),
    validation_color: nullableStringField(source, "validation_color"),
    validation_errors:
      validationErrors === null
        ? null
        : arrayField(source, "validation_errors").map((item) =>
            record(item, "validation error"),
          ),
  };
}

export function parseReceiptDetailApiRecord(
  value: unknown,
): ReceiptDetailApiRecord {
  const source = record(value, "receipt detail");
  const fdms = source.fdms;
  return {
    ...parseReceiptApiRecord(source),
    type: stringField(source, "type"),
    fiscal_day_no: numberField(source, "fiscal_day_no"),
    receipt_counter: numberField(source, "receipt_counter"),
    receipt_global_no: numberField(source, "receipt_global_no"),
    created_at: stringField(source, "created_at"),
    lines: arrayField(source, "lines").map(parseReceiptLineApiRecord),
    taxes: arrayField(source, "taxes").map(parseReceiptTaxApiRecord),
    payments: arrayField(source, "payments").map(parseReceiptPaymentApiRecord),
    notes: nullableStringField(source, "notes"),
    buyer: nullableRecordField(source, "buyer"),
    credit_debit_ref: nullableRecordField(source, "credit_debit_ref"),
    verification_code: nullableStringField(source, "verification_code"),
    qr_data: nullableStringField(source, "qr_data"),
    fdms: fdms === null ? null : parseReceiptFdmsApiRecord(fdms),
  };
}

export function parseAlertApiRecord(value: unknown): AlertApiRecord {
  const source = record(value, "alert");
  const details = source.details;
  return {
    id: stringField(source, "id"),
    device_id: stringField(source, "device_id"),
    type: stringField(source, "type"),
    severity: stringField(source, "severity"),
    status: stringField(source, "status"),
    opened_at: stringField(source, "opened_at"),
    details: details === null ? null : record(details, "alert details"),
  };
}

export function parseAlertPage(value: unknown): ApiPage<AlertApiRecord> {
  return pageItems(value, "alerts", parseAlertApiRecord);
}

function mapDeviceStatus(status: string): DeviceStatus {
  switch (status) {
    case "pending":
      return "Pending";
    case "active":
      return "Active";
    case "blocked":
      return "Blocked";
    case "error":
      return "Error";
    default:
      throw new Error(`The backend returned an unknown device status: ${status}`);
  }
}

function mapFiscalDayStatus(status: string): FiscalDayStatus {
  switch (status) {
    case "Opened":
      return "Open";
    case "Closed":
      return "Closed";
    case "CloseInitiated":
      return "Closing";
    case "CloseFailed":
      return "Failed";
    default:
      throw new Error(`The backend returned an unknown fiscal-day status: ${status}`);
  }
}

function mapReceiptStatus(receipt: ReceiptApiRecord): ReceiptStatus {
  if (receipt.validation_color !== null) {
    switch (receipt.validation_color) {
      case "Green":
      case "Yellow":
      case "Red":
      case "Grey":
        return receipt.validation_color;
      default:
        throw new Error(
          `The backend returned an unknown receipt validation color: ${receipt.validation_color}`,
        );
    }
  }

  switch (receipt.status) {
    case "queued":
      return "Queued";
    case "signed":
      return "Signed";
    case "submitting":
      return "Submitting";
    case "accepted":
      return "Stored";
    case "failed":
      return "Failed";
    default:
      throw new Error(`The backend returned an unknown receipt status: ${receipt.status}`);
  }
}

function mapAlertSeverity(severity: string): AlertSeverity {
  switch (severity.toLowerCase()) {
    case "critical":
      return "Critical";
    case "warning":
      return "Warning";
    case "info":
      return "Info";
    default:
      throw new Error(`The backend returned an unknown alert severity: ${severity}`);
  }
}

function mapAlertStatus(status: string): AlertStatus {
  switch (status) {
    case "open":
      return "Open";
    case "acknowledged":
      return "Acknowledged";
    case "resolved":
      return "Resolved";
    default:
      throw new Error(`The backend returned an unknown alert status: ${status}`);
  }
}

function alertTitle(type: string): string {
  switch (type) {
    case "device_blocked":
      return "Device blocked";
    case "close_failed":
      return "Fiscal-day close failed";
    case "receipt_red":
      return "Red receipt needs review";
    case "receipt_grey":
      return "Grey receipt needs review";
    default:
      throw new Error(`The backend returned an unknown alert type: ${type}`);
  }
}

function money(value: string, label: string): number {
  const amount = Number(value);
  if (!Number.isFinite(amount)) {
    throw new Error(`The backend returned an invalid ${label}.`);
  }
  return amount;
}

function mapDeviceRecord(
  device: DeviceApiRecord,
  business: Business,
  currentDay: FiscalDayApiRecord | null,
): FiscalDevice {
  return {
    id: device.id,
    businessId: business.id,
    businessName: business.name,
    name: device.branch_name ?? device.serial_no,
    branch: device.branch_name ?? "Branch not set",
    zimraDeviceId: String(device.zimra_device_id),
    serialNumber: device.serial_no,
    model: `${device.model_name} ${device.model_version}`.trim(),
    status: mapDeviceStatus(device.status),
    fiscalDayStatus: currentDay
      ? mapFiscalDayStatus(currentDay.status)
      : "Not opened",
    lastSeen: device.last_ping_at ?? "No ping recorded",
    certificateExpires: device.certificate_valid_till ?? "Not recorded",
    todayReceipts: currentDay?.receipt_count ?? null,
  };
}

function mapReceiptRecord(
  receipt: ReceiptApiRecord,
  businessName: string,
  deviceName: string,
): Receipt {
  return {
    id: receipt.id,
    invoiceNumber: receipt.invoice_no,
    businessName,
    deviceName,
    issuedAt: receipt.receipt_date_local,
    amount: money(receipt.total, "receipt total"),
    currency: receipt.currency,
    status: mapReceiptStatus(receipt),
  };
}

export function mapReceiptSummary(
  receipt: ReceiptApiRecord,
  businessName: string,
  deviceName: string,
): Receipt {
  return mapReceiptRecord(receipt, businessName, deviceName);
}

export function mapAlertSummary(
  alert: AlertApiRecord,
  businessName: string,
  deviceName: string,
): Alert {
  return {
    id: alert.id,
    severity: mapAlertSeverity(alert.severity),
    status: mapAlertStatus(alert.status),
    title: alertTitle(alert.type),
    description: `Stored condition: ${alert.type.replaceAll("_", " ")}.`,
    resourceName: `${businessName} · ${deviceName}`,
    createdAt: alert.opened_at,
    actionLabel: alert.type.startsWith("receipt_")
      ? "View receipt"
      : "View device",
  };
}

export function mapFiscalDaySummary(
  day: FiscalDayApiRecord,
  businessName: string,
  deviceName: string,
): FiscalDay {
  return {
    id: day.id,
    deviceId: day.device_id,
    deviceName,
    businessName,
    dayNumber: day.fiscal_day_no,
    status: mapFiscalDayStatus(day.status),
    openedAt: day.opened_at_local,
    receiptCount: day.receipt_count,
    totalAmount: null,
    currency: "USD",
  };
}

export function mapDashboardRecords(records: DashboardApiRecords): DashboardData {
  const business: Business = {
    id: records.business.id,
    name: records.business.name,
    tin: records.business.tin,
    vatNumber: records.business.vat_number,
    branchCount: new Set(
      records.devices.flatMap((device) =>
        device.branch_name ? [device.branch_name] : [],
      ),
    ).size,
    status: "Linked",
  };
  const allDays = new Map<string, FiscalDayApiRecord>();
  for (const day of [...records.currentFiscalDays, ...records.fiscalDays]) {
    allDays.set(day.id, day);
  }
  const daysByDevice = new Map<string, FiscalDayApiRecord>();
  for (const day of allDays.values()) {
    const current = daysByDevice.get(day.device_id);
    if (!current || current.fiscal_day_no < day.fiscal_day_no) {
      daysByDevice.set(day.device_id, day);
    }
  }
  const devices: FiscalDevice[] = records.devices.map((device) =>
    mapDeviceRecord(device, business, daysByDevice.get(device.id) ?? null),
  );
  const deviceNames = new Map(devices.map((device) => [device.id, device.name]));
  const fiscalDays: FiscalDay[] = [...allDays.values()].map((day) =>
    mapFiscalDaySummary(
      day,
      business.name,
      deviceNames.get(day.device_id) ?? "Unknown device",
    ),
  );

  const receipts: Receipt[] = records.receipts.map((receipt) =>
    mapReceiptSummary(
      receipt,
      business.name,
      deviceNames.get(receipt.device_id) ?? "Unknown device",
    ),
  );
  const alerts: Alert[] = records.alerts.map((alert) =>
    mapAlertSummary(
      alert,
      business.name,
      deviceNames.get(alert.device_id) ?? "Unknown device",
    ),
  );

  return {
    scenario: "standard",
    business,
    devices,
    receipts,
    fiscalDays,
    alerts,
    ...(records.nextCursors ? { nextCursors: records.nextCursors } : {}),
  };
}

export function mapReceiptDetail(
  record: ReceiptDetailApiRecord,
  businessName: string,
  deviceName: string,
): ReceiptDetail {
  const fdms = record.fdms;
  return {
    ...mapReceiptRecord(record, businessName, deviceName),
    type: record.type,
    fiscalDayNumber: record.fiscal_day_no,
    receiptCounter: record.receipt_counter,
    receiptGlobalNumber: record.receipt_global_no,
    createdAt: record.created_at,
    lines: record.lines.map(
      (line): ReceiptLine => ({
        lineNumber: line.line_no,
        type: line.type,
        hsCode: line.hs_code,
        name: line.name,
        price: line.price === null ? null : money(line.price, "line price"),
        quantity: money(line.quantity, "line quantity"),
        total: money(line.total, "line total"),
        taxCode: line.tax_code,
        taxPercent:
          line.tax_percent === null
            ? null
            : money(line.tax_percent, "line tax percent"),
        taxId: line.tax_id,
      }),
    ),
    taxes: record.taxes.map(
      (tax): ReceiptTax => ({
        taxId: tax.tax_id,
        taxCode: tax.tax_code,
        taxPercent:
          tax.tax_percent === null
            ? null
            : money(tax.tax_percent, "tax percent"),
        taxAmount: money(tax.tax_amount, "tax amount"),
        salesAmountWithTax: money(
          tax.sales_amount_with_tax,
          "tax sales amount",
        ),
      }),
    ),
    payments: record.payments.map(
      (payment): ReceiptPayment => ({
        method: payment.method,
        amount: money(payment.amount, "payment amount"),
      }),
    ),
    notes: record.notes,
    buyer: record.buyer,
    creditDebitRef: record.credit_debit_ref,
    verificationCode: record.verification_code,
    qrData: record.qr_data,
    fdms: fdms
      ? ({
          receiptId: fdms.receipt_id,
          serverDate: fdms.server_date,
          validationColor: fdms.validation_color,
          validationErrors: fdms.validation_errors,
        } satisfies ReceiptFdms)
      : null,
  };
}

export function mapDeviceDetail(
  record: DeviceDetailApiRecord,
  business: Business,
  currentDay: FiscalDayApiRecord | null,
): DeviceDetail {
  return {
    ...mapDeviceRecord(record, business, currentDay),
    environment: record.environment,
    branchAddress: record.branch_address,
    branchContacts: record.branch_contacts,
    operatingMode: record.operating_mode,
    dayMaxHours: record.day_max_hrs,
    dayEndNotifyHours: record.day_end_notify_hrs,
    configSyncedAt: record.config_synced_at,
  };
}

function parseEnum<T extends string>(
  value: string,
  values: readonly T[],
  label: string,
): T {
  if (!values.includes(value as T)) {
    throw new Error(`The dashboard returned an invalid ${label}.`);
  }
  return value as T;
}

function parseOptionalString(
  source: JsonRecord,
  key: string,
): string | undefined {
  const value = source[key];
  if (value === undefined || value === null) return undefined;
  if (typeof value !== "string") {
    throw new Error(`The dashboard returned an invalid ${key} value.`);
  }
  return value;
}

function parseDeviceUiRecord(item: unknown): FiscalDevice {
  const source = record(item, "device");
  const todayReceipts = source.todayReceipts;
  if (
    todayReceipts !== null &&
    (typeof todayReceipts !== "number" || !Number.isFinite(todayReceipts))
  ) {
    throw new Error("The dashboard returned an invalid todayReceipts value.");
  }
  return {
    id: stringField(source, "id"),
    businessId: stringField(source, "businessId"),
    businessName: stringField(source, "businessName"),
    name: stringField(source, "name"),
    branch: stringField(source, "branch"),
    zimraDeviceId: stringField(source, "zimraDeviceId"),
    serialNumber: stringField(source, "serialNumber"),
    model: stringField(source, "model"),
    status: parseEnum(
      stringField(source, "status"),
      ["Online", "Attention", "Offline", "Pending", "Active", "Blocked", "Error"],
      "device status",
    ),
    fiscalDayStatus: parseEnum(
      stringField(source, "fiscalDayStatus"),
      ["Open", "Closed", "Closing", "Failed", "Not opened"],
      "fiscal-day status",
    ),
    lastSeen: stringField(source, "lastSeen"),
    certificateExpires: stringField(source, "certificateExpires"),
    todayReceipts,
  };
}

function parseReceiptUiRecord(item: unknown): Receipt {
  const source = record(item, "receipt");
  const validationMessage = parseOptionalString(source, "validationMessage");
  const verificationCode = parseOptionalString(source, "verificationCode");
  const simulated = source.simulated;
  if (simulated !== undefined && typeof simulated !== "boolean") {
    throw new Error("The dashboard returned an invalid simulated value.");
  }
  return {
    id: stringField(source, "id"),
    invoiceNumber: stringField(source, "invoiceNumber"),
    businessName: stringField(source, "businessName"),
    deviceName: stringField(source, "deviceName"),
    issuedAt: stringField(source, "issuedAt"),
    amount: numberField(source, "amount"),
    currency: stringField(source, "currency"),
    status: parseEnum(
      stringField(source, "status"),
      [
        "Accepted",
        "Yellow",
        "Red",
        "Grey",
        "Simulated",
        "Stored",
        "Green",
        "Queued",
        "Signed",
        "Submitting",
        "Failed",
      ],
      "receipt status",
    ),
    ...(validationMessage !== undefined ? { validationMessage } : {}),
    ...(verificationCode !== undefined ? { verificationCode } : {}),
    ...(simulated !== undefined ? { simulated } : {}),
  };
}

function parseAlertUiRecord(item: unknown): Alert {
  const source = record(item, "alert");
  return {
    id: stringField(source, "id"),
    severity: parseEnum(
      stringField(source, "severity"),
      ["Critical", "Warning", "Info"],
      "alert severity",
    ),
    status: parseEnum(
      stringField(source, "status"),
      ["Open", "Acknowledged", "Resolved"],
      "alert status",
    ),
    title: stringField(source, "title"),
    description: stringField(source, "description"),
    resourceName: stringField(source, "resourceName"),
    createdAt: stringField(source, "createdAt"),
    actionLabel: stringField(source, "actionLabel"),
  };
}

function parseReceiptLineUiRecord(item: unknown): ReceiptLine {
  const source = record(item, "receipt line");
  const price = source.price;
  if (
    price !== null &&
    (typeof price !== "number" || !Number.isFinite(price))
  ) {
    throw new Error("The dashboard returned an invalid line price.");
  }
  const taxPercent = source.taxPercent;
  if (
    taxPercent !== null &&
    (typeof taxPercent !== "number" || !Number.isFinite(taxPercent))
  ) {
    throw new Error("The dashboard returned an invalid line tax percent.");
  }
  return {
    lineNumber: numberField(source, "lineNumber"),
    type: stringField(source, "type"),
    hsCode: nullableStringField(source, "hsCode"),
    name: stringField(source, "name"),
    price,
    quantity: numberField(source, "quantity"),
    total: numberField(source, "total"),
    taxCode: nullableStringField(source, "taxCode"),
    taxPercent,
    taxId: numberField(source, "taxId"),
  };
}

function parseReceiptTaxUiRecord(item: unknown): ReceiptTax {
  const source = record(item, "receipt tax");
  const taxPercent = source.taxPercent;
  if (
    taxPercent !== null &&
    (typeof taxPercent !== "number" || !Number.isFinite(taxPercent))
  ) {
    throw new Error("The dashboard returned an invalid tax percent.");
  }
  return {
    taxId: numberField(source, "taxId"),
    taxCode: nullableStringField(source, "taxCode"),
    taxPercent,
    taxAmount: numberField(source, "taxAmount"),
    salesAmountWithTax: numberField(source, "salesAmountWithTax"),
  };
}

function parseReceiptPaymentUiRecord(item: unknown): ReceiptPayment {
  const source = record(item, "receipt payment");
  return {
    method: stringField(source, "method"),
    amount: numberField(source, "amount"),
  };
}

function parseReceiptFdmsUiRecord(item: unknown): ReceiptFdms {
  const source = record(item, "receipt FDMS response");
  const validationErrors = source.validationErrors;
  return {
    receiptId: nullableNumberField(source, "receiptId"),
    serverDate: nullableStringField(source, "serverDate"),
    validationColor: nullableStringField(source, "validationColor"),
    validationErrors:
      validationErrors === null
        ? null
        : arrayField(source, "validationErrors").map((error) =>
            record(error, "validation error"),
          ),
  };
}

export function parseReceiptPageData(value: unknown): {
  items: Receipt[];
  nextCursor: string | null;
} {
  const source = record(value, "receipt page");
  return {
    items: arrayField(source, "items").map(parseReceiptUiRecord),
    nextCursor: nullableStringField(source, "nextCursor"),
  };
}

export function parseAlertPageData(value: unknown): {
  items: Alert[];
  nextCursor: string | null;
} {
  const source = record(value, "alert page");
  return {
    items: arrayField(source, "items").map(parseAlertUiRecord),
    nextCursor: nullableStringField(source, "nextCursor"),
  };
}

function parseFiscalDayUiRecord(item: unknown): FiscalDay {
  const source = record(item, "fiscal day");
  const openedAt = nullableStringField(source, "openedAt");
  const totalAmount = source.totalAmount;
  if (
    totalAmount !== null &&
    (typeof totalAmount !== "number" || !Number.isFinite(totalAmount))
  ) {
    throw new Error("The dashboard returned an invalid fiscal-day total.");
  }
  return {
    id: stringField(source, "id"),
    deviceId: stringField(source, "deviceId"),
    deviceName: stringField(source, "deviceName"),
    businessName: stringField(source, "businessName"),
    dayNumber: numberField(source, "dayNumber"),
    status: parseEnum(
      stringField(source, "status"),
      ["Open", "Closed", "Closing", "Failed", "Not opened"],
      "fiscal-day status",
    ),
    openedAt,
    receiptCount: numberField(source, "receiptCount"),
    totalAmount,
    currency: stringField(source, "currency"),
  };
}

export function parseFiscalDayData(value: unknown): FiscalDay {
  return parseFiscalDayUiRecord(value);
}

export function parseFiscalDayPageData(value: unknown): {
  items: FiscalDay[];
  nextCursor: string | null;
} {
  const source = record(value, "fiscal day page");
  return {
    items: arrayField(source, "items").map(parseFiscalDayUiRecord),
    nextCursor: nullableStringField(source, "nextCursor"),
  };
}

export function parseReceiptDetailData(value: unknown): ReceiptDetail {
  const source = record(value, "receipt detail");
  const fdms = source.fdms;
  return {
    ...parseReceiptUiRecord(source),
    type: stringField(source, "type"),
    fiscalDayNumber: numberField(source, "fiscalDayNumber"),
    receiptCounter: numberField(source, "receiptCounter"),
    receiptGlobalNumber: numberField(source, "receiptGlobalNumber"),
    createdAt: stringField(source, "createdAt"),
    lines: arrayField(source, "lines").map(parseReceiptLineUiRecord),
    taxes: arrayField(source, "taxes").map(parseReceiptTaxUiRecord),
    payments: arrayField(source, "payments").map(parseReceiptPaymentUiRecord),
    notes: nullableStringField(source, "notes"),
    buyer: nullableRecordField(source, "buyer"),
    creditDebitRef: nullableRecordField(source, "creditDebitRef"),
    verificationCode: nullableStringField(source, "verificationCode"),
    qrData: nullableStringField(source, "qrData"),
    fdms: fdms === null ? null : parseReceiptFdmsUiRecord(fdms),
  };
}

export function parseDeviceDetailData(value: unknown): DeviceDetailData {
  const source = record(value, "device detail");
  const deviceRecord = record(source.device, "device");
  const recentReceipts = source.recentReceipts;
  if (!Array.isArray(recentReceipts)) {
    throw new Error("The dashboard returned an invalid recent receipts list.");
  }
  return {
    device: {
      ...parseDeviceUiRecord(deviceRecord),
      environment: stringField(deviceRecord, "environment"),
      branchAddress: nullableRecordField(deviceRecord, "branchAddress"),
      branchContacts: nullableRecordField(deviceRecord, "branchContacts"),
      operatingMode: nullableStringField(deviceRecord, "operatingMode"),
      dayMaxHours: nullableNumberField(deviceRecord, "dayMaxHours"),
      dayEndNotifyHours: nullableNumberField(deviceRecord, "dayEndNotifyHours"),
      configSyncedAt: nullableStringField(deviceRecord, "configSyncedAt"),
    },
    recentReceipts: recentReceipts.map(parseReceiptUiRecord),
  };
}

export function parseDashboardData(value: unknown): DashboardData {
  const source = record(value, "dashboard");
  const businessRecord = record(source.business, "business");
  const businessStatus = stringField(businessRecord, "status");
  if (!["Active", "Pending", "Linked"].includes(businessStatus)) {
    throw new Error("The dashboard returned an invalid business status.");
  }
  const business: Business = {
    id: stringField(businessRecord, "id"),
    name: stringField(businessRecord, "name"),
    tin: stringField(businessRecord, "tin"),
    vatNumber: nullableStringField(businessRecord, "vatNumber"),
    branchCount: numberField(businessRecord, "branchCount"),
    status: businessStatus as Business["status"],
  };
  const scenario = stringField(source, "scenario");
  if (!["standard", "empty", "service-issue"].includes(scenario)) {
    throw new Error("The dashboard returned an invalid demo scenario.");
  }
  const parseArray = <T>(key: string, parse: (item: unknown) => T): T[] => {
    const items = source[key];
    if (!Array.isArray(items)) {
      throw new Error(`The dashboard returned an invalid ${key} list.`);
    }
    return items.map(parse);
  };

  const devices = parseArray("devices", parseDeviceUiRecord);
  const receipts = parseArray("receipts", parseReceiptUiRecord);
  const fiscalDays = parseArray("fiscalDays", parseFiscalDayUiRecord);
  const alerts = parseArray("alerts", parseAlertUiRecord);

  const cursors = source.nextCursors;
  let nextCursors: DashboardData["nextCursors"];
  if (cursors !== undefined) {
    const cursorRecord = record(cursors, "dashboard cursors");
    nextCursors = {
      receipts: nullableStringField(cursorRecord, "receipts"),
      fiscalDays: nullableStringField(cursorRecord, "fiscalDays"),
      alerts: nullableStringField(cursorRecord, "alerts"),
    };
  }

  return {
    scenario: scenario as DashboardData["scenario"],
    business,
    devices,
    receipts,
    fiscalDays,
    alerts,
    ...(nextCursors ? { nextCursors } : {}),
  };
}

function parseApiKeySummaryRecord(value: unknown): ApiKeySummary {
  const source = record(value, "API key");
  const scope = stringField(source, "scope");
  if (scope !== "business" && scope !== "device") {
    throw new Error("The backend returned an invalid API key scope.");
  }
  return {
    id: stringField(source, "id"),
    name: stringField(source, "name"),
    scope,
    deviceId: nullableStringField(source, "device_id"),
    keyPrefix: stringField(source, "key_prefix"),
    lastUsedAt: nullableStringField(source, "last_used_at"),
    revokedAt: nullableStringField(source, "revoked_at"),
    createdAt: stringField(source, "created_at"),
  };
}

export function parseApiKeySummaryList(value: unknown): ApiKeySummary[] {
  if (!Array.isArray(value)) {
    throw new Error("The backend returned an invalid API key list.");
  }
  return value.map(parseApiKeySummaryRecord);
}

export function parseApiKeyCreated(value: unknown): ApiKeyCreated {
  const source = record(value, "API key");
  return {
    ...parseApiKeySummaryRecord(source),
    token: stringField(source, "token"),
  };
}

