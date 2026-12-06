import { describe, expect, it } from "vitest";
import {
  mapDashboardRecords,
  mapDeviceDetail,
  mapReceiptDetail,
  parseAlertPageData,
  parseDeviceDetailData,
  parseFiscalDayPageData,
  parseReceiptDetailData,
  parseReceiptPageData,
  type DashboardApiRecords,
  type DeviceDetailApiRecord,
  type ReceiptDetailApiRecord,
} from "../src/lib/dashboard-mapping";
import type { Business } from "../src/lib/types";

const records: DashboardApiRecords = {
  business: {
    id: "business-1",
    name: "Example Ltd",
    tin: "1234567890",
    vat_number: null,
  },
  devices: [
    {
      id: "device-1",
      environment: "test",
      status: "active",
      zimra_device_id: 321,
      serial_no: "SERIAL-1",
      model_name: "Fiscal model",
      model_version: "1",
      branch_name: "Harare",
      certificate_valid_till: null,
      last_ping_at: null,
    },
  ],
  receipts: [
    {
      id: "receipt-1",
      status: "accepted",
      invoice_no: "INV-1",
      device_id: "device-1",
      receipt_date_local: "2026-12-05T10:00:00",
      currency: "USD",
      total: "12.50",
      validation_color: "Red",
    },
  ],
  fiscalDays: [
    {
      id: "day-1",
      device_id: "device-1",
      fiscal_day_no: 7,
      status: "CloseFailed",
      opened_at_local: null,
      receipt_count: 1,
      red_receipt_count: 1,
      grey_receipt_count: 0,
    },
  ],
  currentFiscalDays: [],
  alerts: [
    {
      id: "alert-1",
      device_id: "device-1",
      type: "close_failed",
      severity: "critical",
      status: "open",
      opened_at: "2026-12-05T10:00:00Z",
      details: null,
    },
  ],
};

describe("dashboard API mapping", () => {
  it("maps stored values without inventing health or fiscal-day totals", () => {
    const result = mapDashboardRecords(records);

    expect(result.business.status).toBe("Linked");
    expect(result.business.branchCount).toBe(1);
    expect(result.devices[0]).toMatchObject({
      status: "Active",
      fiscalDayStatus: "Failed",
      todayReceipts: 1,
      lastSeen: "No ping recorded",
    });
    expect(result.receipts[0]).toMatchObject({
      status: "Red",
      amount: 12.5,
    });
    expect(result.fiscalDays[0]).toMatchObject({
      openedAt: null,
      totalAmount: null,
    });
    expect(result.alerts[0]).toMatchObject({
      severity: "Critical",
      status: "Open",
      title: "Fiscal-day close failed",
    });
  });

  it("does not label a stored accepted record as verified acceptance", () => {
    const result = mapDashboardRecords({
      ...records,
      receipts: [{ ...records.receipts[0]!, validation_color: null }],
    });

    expect(result.receipts[0]?.status).toBe("Stored");
  });

  it("rejects unknown backend states instead of silently displaying them", () => {
    expect(() =>
      mapDashboardRecords({
        ...records,
        devices: [{ ...records.devices[0]!, status: "connected" }],
      }),
    ).toThrow("unknown device status");
  });
});

const receiptDetailRecord: ReceiptDetailApiRecord = {
  ...records.receipts[0]!,
  type: "FiscalInvoice",
  fiscal_day_no: 7,
  receipt_counter: 3,
  receipt_global_no: 42,
  created_at: "2026-12-05T10:00:01Z",
  lines: [
    {
      line_no: 1,
      type: "Sale",
      hs_code: "0101",
      name: "Sample item",
      price: "12.50",
      quantity: "1.00",
      total: "12.50",
      tax_code: "VAT",
      tax_percent: "15.00",
      tax_id: 1,
    },
  ],
  taxes: [
    {
      tax_id: 1,
      tax_code: "VAT",
      tax_percent: "15.00",
      tax_amount: "1.63",
      sales_amount_with_tax: "12.50",
    },
  ],
  payments: [{ method: "Cash", amount: "12.50" }],
  notes: "Stored note",
  buyer: { name: "Example buyer" },
  credit_debit_ref: null,
  verification_code: "VERIFY-1",
  qr_data: "qr-payload",
  fdms: {
    receipt_id: 9,
    server_date: null,
    validation_color: "Red",
    validation_errors: [{ code: "RED" }],
  },
};

const business: Business = {
  id: "business-1",
  name: "Example Ltd",
  tin: "1234567890",
  vatNumber: null,
  branchCount: 1,
  status: "Linked",
};

const deviceDetailRecord: DeviceDetailApiRecord = {
  ...records.devices[0]!,
  branch_address: { city: "Harare" },
  branch_contacts: { email: "shop@example.com" },
  operating_mode: "Online",
  day_max_hrs: 24,
  day_end_notify_hrs: 1,
  config_synced_at: "2026-12-05T09:00:00Z",
};

describe("live detail mapping", () => {
  it("maps and re-parses a full receipt detail without losing fiscal fields", () => {
    const mapped = mapReceiptDetail(
      receiptDetailRecord,
      "Example Ltd",
      "Harare",
    );
    const parsed = parseReceiptDetailData(mapped);

    expect(parsed).toMatchObject({
      verificationCode: "VERIFY-1",
      qrData: "qr-payload",
      fiscalDayNumber: 7,
      receiptCounter: 3,
      receiptGlobalNumber: 42,
      notes: "Stored note",
    });
    expect(parsed.lines[0]).toMatchObject({
      name: "Sample item",
      total: 12.5,
      taxCode: "VAT",
    });
    expect(parsed.taxes[0]).toMatchObject({ taxAmount: 1.63 });
    expect(parsed.payments[0]).toMatchObject({ method: "Cash", amount: 12.5 });
    expect(parsed.fdms).toMatchObject({
      receiptId: 9,
      validationColor: "Red",
    });
  });

  it("maps and re-parses a full device detail with scoped receipts", () => {
    const mapped = mapDeviceDetail(deviceDetailRecord, business, null);
    const parsed = parseDeviceDetailData({
      device: mapped,
      recentReceipts: mapDashboardRecords(records).receipts,
    });

    expect(parsed.device).toMatchObject({
      environment: "test",
      operatingMode: "Online",
      dayMaxHours: 24,
      configSyncedAt: "2026-12-05T09:00:00Z",
      branchAddress: { city: "Harare" },
    });
    expect(parsed.recentReceipts[0]).toMatchObject({
      invoiceNumber: "INV-1",
      amount: 12.5,
    });
  });

  it("parses paged receipts, alerts and fiscal days with cursors", () => {
    const receiptPage = parseReceiptPageData({
      items: [
        {
          id: "receipt-1",
          invoiceNumber: "INV-1",
          businessName: "Example Ltd",
          deviceName: "Harare",
          issuedAt: "2026-12-05T10:00:00",
          amount: 12.5,
          currency: "USD",
          status: "Red",
        },
      ],
      nextCursor: "next-receipt",
    });
    const alertPage = parseAlertPageData({
      items: [
        {
          id: "alert-1",
          severity: "Critical",
          status: "Open",
          title: "Fiscal-day close failed",
          description: "Stored condition.",
          resourceName: "Example Ltd · Harare",
          createdAt: "2026-12-05T10:00:00Z",
          actionLabel: "View device",
        },
      ],
      nextCursor: null,
    });
    const fiscalDayPage = parseFiscalDayPageData({
      items: [
        {
          id: "day-1",
          deviceId: "device-1",
          deviceName: "Harare",
          businessName: "Example Ltd",
          dayNumber: 7,
          status: "Failed",
          openedAt: null,
          receiptCount: 1,
          totalAmount: null,
          currency: "USD",
        },
      ],
      nextCursor: "next-day",
    });

    expect(receiptPage.nextCursor).toBe("next-receipt");
    expect(receiptPage.items[0]?.status).toBe("Red");
    expect(alertPage.items[0]?.severity).toBe("Critical");
    expect(alertPage.nextCursor).toBeNull();
    expect(fiscalDayPage.nextCursor).toBe("next-day");
    expect(fiscalDayPage.items[0]?.status).toBe("Failed");
  });

  it("rejects malformed paged responses", () => {
    expect(() => parseReceiptPageData([])).toThrow("receipt page");
    expect(() =>
      parseFiscalDayPageData({ items: [], nextCursor: 7 }),
    ).toThrow("invalid nextCursor");
  });
});
