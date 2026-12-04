import {
  cloneDashboardData,
  initialDashboardData,
} from "@/lib/mock-data";
import type {
  AlertStatus,
  DashboardData,
  DemoScenario,
  FiscalDevice,
  NewDeviceInput,
  SimulatedReceiptInput,
} from "@/lib/types";

export interface DashboardService {
  getSnapshot(): DashboardData;
  setScenario(scenario: DemoScenario): void;
  submitReceipt(input: SimulatedReceiptInput): Promise<void>;
  performFiscalDayAction(
    deviceId: string,
    action: "open" | "close",
  ): Promise<void>;
  updateAlert(alertId: string, status: AlertStatus): Promise<void>;
  addDevice(input: NewDeviceInput): Promise<void>;
  reset(): void;
}

const delay = (duration = 240) =>
  new Promise<void>((resolve) => setTimeout(resolve, duration));

const createDemoId = (kind: string) =>
  `demo-${kind}-${globalThis.crypto.randomUUID()}`;

export class SimulatedActionError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "SimulatedActionError";
  }
}

export function createMockDashboardService(): DashboardService {
  let data = cloneDashboardData(initialDashboardData);

  return {
    getSnapshot: () => cloneDashboardData(data),

    setScenario(scenario) {
      data = cloneDashboardData(initialDashboardData);
      data.scenario = scenario;
      if (scenario === "empty") {
        data.business.branchCount = 0;
        data.devices = [];
        data.receipts = [];
        data.fiscalDays = [];
        data.alerts = [];
      }
      if (scenario === "service-issue") {
        data.alerts.unshift({
          id: "alert-demo-service",
          severity: "Critical",
          status: "Open",
          title: "Simulated FDMS connection issue",
          description:
            "The demo scenario is simulating an unavailable external service. No real request was made.",
          resourceName: "Demo environment",
          createdAt: "2026-12-04T10:55:00",
          actionLabel: "Review alert",
        });
      }
    },

    async submitReceipt(input) {
      await delay();
      const device = data.devices.find(
        (candidate) =>
          candidate.id === input.deviceId &&
          candidate.businessId === data.business.id,
      );
      if (!device) {
        throw new SimulatedActionError(
          "Choose an available demo device in this business account.",
        );
      }

      data.receipts.unshift({
        id: createDemoId("receipt"),
        invoiceNumber: input.invoiceNumber,
        businessName: data.business.name,
        deviceName: device.name,
        issuedAt: new Date().toISOString(),
        amount: input.amount,
        currency: input.currency,
        status: "Simulated",
        validationMessage:
          "Demo only. This receipt was not signed or sent to ZIMRA.",
        simulated: true,
      });
    },

    async performFiscalDayAction(deviceId, action) {
      await delay();
      if (data.scenario === "service-issue" && action === "close") {
        throw new SimulatedActionError(
          "Simulated close failure: the external service is unavailable. No real request was made.",
        );
      }
      const device = data.devices.find((candidate) => candidate.id === deviceId);
      if (!device) {
        throw new SimulatedActionError("That demo device no longer exists.");
      }

      const fiscalDay = data.fiscalDays.find(
        (candidate) => candidate.deviceId === deviceId,
      );
      if (action === "open" && device.fiscalDayStatus !== "Closed") {
        throw new SimulatedActionError(
          "Only a closed demo fiscal day can be opened.",
        );
      }
      if (action === "close" && device.fiscalDayStatus !== "Open") {
        throw new SimulatedActionError("There is no open demo fiscal day to close.");
      }

      device.fiscalDayStatus = action === "open" ? "Open" : "Closed";
      if (action === "open") {
        data.fiscalDays.unshift({
          id: createDemoId("day"),
          deviceId: device.id,
          deviceName: device.name,
          businessName: device.businessName,
          dayNumber: (fiscalDay?.dayNumber ?? 0) + 1,
          status: "Open",
          openedAt: new Date().toISOString(),
          receiptCount: 0,
          totalAmount: 0,
          currency: "USD",
        });
      } else if (fiscalDay) {
        fiscalDay.status = "Closed";
      }
    },

    async updateAlert(alertId, status) {
      await delay(120);
      const alert = data.alerts.find((candidate) => candidate.id === alertId);
      if (!alert) {
        throw new SimulatedActionError("That demo alert no longer exists.");
      }
      alert.status = status;
    },

    async addDevice(input) {
      await delay();
      const business = data.business;
      const device: FiscalDevice = {
        id: createDemoId("device"),
        businessId: business.id,
        businessName: business.name,
        name: input.name,
        branch: input.branch,
        zimraDeviceId: "Demo only",
        serialNumber: input.serialNumber,
        model: "Demo model placeholder",
        status: "Attention",
        fiscalDayStatus: "Closed",
        lastSeen: "Not connected",
        certificateExpires: "Not registered",
        todayReceipts: 0,
      };
      data.devices.unshift(device);
      business.branchCount = new Set(
        data.devices
          .filter((candidate) => candidate.businessId === business.id)
          .map((candidate) => candidate.branch),
      ).size;
    },

    reset() {
      data = cloneDashboardData(initialDashboardData);
    },
  };
}
