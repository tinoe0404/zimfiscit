export type DeviceStatus =
  | "Online"
  | "Attention"
  | "Offline"
  | "Pending"
  | "Active"
  | "Blocked"
  | "Error";
export type FiscalDayStatus =
  | "Open"
  | "Closed"
  | "Closing"
  | "Failed"
  | "Not opened";
export type ReceiptStatus =
  | "Accepted"
  | "Yellow"
  | "Red"
  | "Grey"
  | "Simulated"
  | "Stored"
  | "Green"
  | "Queued"
  | "Signed"
  | "Submitting"
  | "Failed";
export type AlertSeverity = "Critical" | "Warning" | "Info";
export type AlertStatus = "Open" | "Acknowledged" | "Resolved";
export type DemoScenario = "standard" | "empty" | "service-issue";

export interface Business {
  id: string;
  name: string;
  tin: string;
  vatNumber: string | null;
  branchCount: number;
  status: "Active" | "Pending" | "Linked";
}

export interface FiscalDevice {
  id: string;
  businessId: string;
  businessName: string;
  name: string;
  branch: string;
  zimraDeviceId: string;
  serialNumber: string;
  model: string;
  status: DeviceStatus;
  fiscalDayStatus: FiscalDayStatus;
  lastSeen: string;
  certificateExpires: string;
  todayReceipts: number | null;
}

export interface Receipt {
  id: string;
  invoiceNumber: string;
  businessName: string;
  deviceName: string;
  issuedAt: string;
  amount: number;
  currency: string;
  status: ReceiptStatus;
  validationMessage?: string;
  verificationCode?: string | null;
  simulated?: boolean;
}

export interface ReceiptLine {
  lineNumber: number;
  type: string;
  hsCode: string | null;
  name: string;
  price: number | null;
  quantity: number;
  total: number;
  taxCode: string | null;
  taxPercent: number | null;
  taxId: number;
}

export interface ReceiptTax {
  taxId: number;
  taxCode: string | null;
  taxPercent: number | null;
  taxAmount: number;
  salesAmountWithTax: number;
}

export interface ReceiptPayment {
  method: string;
  amount: number;
}

export interface ReceiptFdms {
  receiptId: number | null;
  serverDate: string | null;
  validationColor: string | null;
  validationErrors: Record<string, unknown>[] | null;
}

export interface ReceiptDetail extends Receipt {
  type: string;
  fiscalDayNumber: number;
  receiptCounter: number;
  receiptGlobalNumber: number;
  createdAt: string;
  lines: ReceiptLine[];
  taxes: ReceiptTax[];
  payments: ReceiptPayment[];
  notes: string | null;
  buyer: Record<string, unknown> | null;
  creditDebitRef: Record<string, unknown> | null;
  verificationCode: string | null;
  qrData: string | null;
  fdms: ReceiptFdms | null;
}

export interface DeviceDetail extends FiscalDevice {
  environment: string;
  branchAddress: Record<string, unknown> | null;
  branchContacts: Record<string, unknown> | null;
  operatingMode: string | null;
  dayMaxHours: number | null;
  dayEndNotifyHours: number | null;
  configSyncedAt: string | null;
}

export interface DeviceDetailData {
  device: DeviceDetail;
  recentReceipts: Receipt[];
}

export interface DashboardPageCursors {
  receipts: string | null;
  fiscalDays: string | null;
  alerts: string | null;
}

export interface FiscalDay {
  id: string;
  deviceId: string;
  deviceName: string;
  businessName: string;
  dayNumber: number;
  status: FiscalDayStatus;
  openedAt: string | null;
  receiptCount: number;
  totalAmount: number | null;
  currency: string;
}

export interface Alert {
  id: string;
  severity: AlertSeverity;
  status: AlertStatus;
  title: string;
  description: string;
  resourceName: string;
  createdAt: string;
  actionLabel: string;
}

export interface DashboardData {
  scenario: DemoScenario;
  business: Business;
  devices: FiscalDevice[];
  receipts: Receipt[];
  fiscalDays: FiscalDay[];
  alerts: Alert[];
  nextCursors?: DashboardPageCursors;
}

export interface SimulatedReceiptInput {
  invoiceNumber: string;
  deviceId: string;
  amount: number;
  currency: "USD" | "ZWG";
}

export interface NewDeviceInput {
  name: string;
  branch: string;
  serialNumber: string;
  environment?: "test" | "production";
  zimraDeviceId?: number;
  modelName?: string;
  modelVersion?: string;
  operatingMode?: string;
}

export interface ApiKeySummary {
  id: string;
  name: string;
  scope: "business" | "device";
  deviceId: string | null;
  keyPrefix: string;
  lastUsedAt: string | null;
  revokedAt: string | null;
  createdAt: string;
}

export interface ApiKeyCreated extends ApiKeySummary {
  token: string;
}

export interface TaxClearanceCertificate {
  id: string;
  certificate_number: string;
  tax_year: number;
  issued_date: string;
  expiry_date: string;
  verification_code: string | null;
  status: string;
  effective_status: "valid" | "expiring_soon" | "expired" | "revoked" | string;
  days_until_expiry: number;
  notes: string | null;
  has_document: boolean;
  document_filename: string | null;
  created_at: string;
}

export interface ComplianceObligation {
  id: string;
  obligation_type: string;
  title: string;
  period_label: string;
  due_date: string;
  status: string;
  effective_status: "pending" | "overdue" | "completed" | string;
  completed_at: string | null;
  notes: string | null;
  created_at: string;
}

export interface TaxClearanceWarning {
  code: string;
  severity: string;
  title: string;
  detail: string;
}

export interface TaxClearanceOverview {
  as_of: string;
  certificates: TaxClearanceCertificate[];
  obligations: ComplianceObligation[];
  warnings: TaxClearanceWarning[];
}

export interface TaxPeriodCurrencySummary {
  currency: string;
  receipt_count: number;
  queued_count: number;
  accepted_count: number;
  gross_sales: string;
}

export interface TaxPeriodBreakdown {
  currency: string;
  tax_code: string | null;
  tax_percent: string | null;
  tax_amount: string;
  sales_amount_with_tax: string;
}

export interface TaxClearancePeriodSummary {
  from_date: string;
  to_date: string;
  provisional: boolean;
  zimra_verified: boolean;
  currencies: TaxPeriodCurrencySummary[];
  tax_breakdown: TaxPeriodBreakdown[];
}

export interface AlertContact {
  id: string;
  channel: string;
  address: string;
  active: boolean;
}

export interface WebhookEndpoint {
  id: string;
  url: string;
  events: string[];
  active: boolean;
}

export interface WebhookEndpointCreated extends WebhookEndpoint {
  secret: string;
}

export interface WebhookDelivery {
  id: string;
  endpoint_id: string;
  event: string;
  status: string;
  attempts: number;
  last_response_code: number | null;
  next_attempt_at: string | null;
  created_at: string;
}

export interface AuditLogEntry {
  id: string;
  at: string;
  actor_type: string;
  actor_id: string;
  action: string;
  device_id: string | null;
  details: Record<string, unknown> | null;
}
