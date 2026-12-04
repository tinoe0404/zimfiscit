import { describe, expect, it } from "vitest";
import {
  createMockDashboardService,
  SimulatedActionError,
} from "../src/lib/mock-service";

describe("mock dashboard service", () => {
  it("creates a clearly simulated receipt without a verification code", async () => {
    const service = createMockDashboardService();
    const receiptCountBefore = service
      .getSnapshot()
      .devices.find((device) => device.id === "dev-001")?.todayReceipts;

    await service.submitReceipt({
      invoiceNumber: "DEMO-TEST-1",
      deviceId: "dev-001",
      amount: 25.5,
      currency: "USD",
    });

    const receipt = service.getSnapshot().receipts[0];
    expect(receipt.invoiceNumber).toBe("DEMO-TEST-1");
    expect(receipt.status).toBe("Simulated");
    expect(receipt.simulated).toBe(true);
    expect(receipt.verificationCode).toBeUndefined();
    expect(receipt.validationMessage).toContain("not signed or sent");
    expect(
      service.getSnapshot().devices.find((device) => device.id === "dev-001")
        ?.todayReceipts,
    ).toBe(receiptCountBefore);
  });

  it("does not create receipts for devices outside the account", async () => {
    const service = createMockDashboardService();
    const receiptCountBefore = service.getSnapshot().receipts.length;

    await expect(
      service.submitReceipt({
        invoiceNumber: "DEMO-FOREIGN-1",
        deviceId: "foreign-device",
        amount: 25.5,
        currency: "USD",
      }),
    ).rejects.toBeInstanceOf(SimulatedActionError);

    expect(service.getSnapshot().receipts).toHaveLength(receiptCountBefore);
  });

  it("does not close a demo fiscal day when the service-issue scenario fails", async () => {
    const service = createMockDashboardService();
    service.setScenario("service-issue");

    await expect(
      service.performFiscalDayAction("dev-001", "close"),
    ).rejects.toBeInstanceOf(SimulatedActionError);

    expect(
      service.getSnapshot().devices.find((device) => device.id === "dev-001")
        ?.fiscalDayStatus,
    ).toBe("Open");
  });

  it("changes alert status and supports an empty-account scenario", async () => {
    const service = createMockDashboardService();
    await service.updateAlert("alert-001", "Acknowledged");
    expect(service.getSnapshot().alerts[0]?.status).toBe("Acknowledged");

    service.setScenario("empty");
    const emptySnapshot = service.getSnapshot();
    expect(emptySnapshot.business.name).toBe("Mbare Health & Wellness");
    expect(emptySnapshot.business.branchCount).toBe(0);
    expect(emptySnapshot.devices).toHaveLength(0);
    expect(emptySnapshot.receipts).toHaveLength(0);
  });

  it("creates a new demo fiscal day when reopening a closed device", async () => {
    const service = createMockDashboardService();

    await service.performFiscalDayAction("dev-003", "open");

    const days = service
      .getSnapshot()
      .fiscalDays.filter((day) => day.deviceId === "dev-003");
    expect(days).toHaveLength(2);
    expect(days[0]?.status).toBe("Open");
    expect(days[0]?.dayNumber).toBe(194);
    expect(days[1]?.status).toBe("Closed");
  });

  it("adds a demo device without claiming it is registered", async () => {
    const service = createMockDashboardService();
    const branchesBefore = service
      .getSnapshot()
      .business.branchCount;

    await service.addDevice({
      name: "Demo counter",
      branch: "Mount Pleasant",
      serialNumber: "DEMO-SERIAL-TEST",
    });

    const snapshot = service.getSnapshot();
    const device = snapshot.devices[0];
    expect(device?.name).toBe("Demo counter");
    expect(device?.businessId).toBe("biz-001");
    expect(device?.branch).toBe("Mount Pleasant");
    expect(device?.status).toBe("Attention");
    expect(device?.zimraDeviceId).toBe("Demo only");
    expect(device?.certificateExpires).toBe("Not registered");
    expect(snapshot.business.branchCount).toBe((branchesBefore ?? 0) + 1);
  });
});
