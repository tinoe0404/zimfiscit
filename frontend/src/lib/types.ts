export type DeviceStatus = "Online" | "Attention" | "Offline";
export type FiscalDayStatus = "Open" | "Closed" | "Closing";
export type ReceiptStatus = "Accepted" | "Yellow" | "Red" | "Grey" | "Simulated";
export type AlertSeverity = "Critical" | "Warning" | "Info";
export type AlertStatus = "Open" | "Acknowledged" | "Resolved";
export type DemoScenario = "standard" | "empty" | "service-issue";

export interface Business {
  id: string;
  name: string;
  tin: string;
  vatNumber: string;
  branchCount: number;
  status: "Active" | "Pending";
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
  todayReceipts: number;
}

export interface Receipt {
  id: string;
  invoiceNumber: string;
  businessName: string;
  deviceName: string;
  issuedAt: string;
  amount: number;
  currency: "USD" | "ZWG";
  status: ReceiptStatus;
  validationMessage?: string;
  verificationCode?: string;
  simulated?: boolean;
}

export interface FiscalDay {
  id: string;
  deviceId: string;
  deviceName: string;
  businessName: string;
  dayNumber: number;
  status: FiscalDayStatus;
  openedAt: string;
  receiptCount: number;
  totalAmount: number;
  currency: "USD" | "ZWG";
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
}
