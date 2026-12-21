"use client";

import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import {
  createMockDashboardService,
  type DashboardService,
} from "@/lib/mock-service";
import type {
  AlertStatus,
  DashboardData,
  DemoScenario,
  NewDeviceInput,
  SimulatedReceiptInput,
} from "@/lib/types";
import {
  parseAlertPageData,
  parseDashboardData,
  parseDeviceDetailData,
  parseFiscalDayData,
  parseFiscalDayPageData,
  parseReceiptPageData,
} from "@/lib/dashboard-mapping";

export type DashboardMode = "local-demo" | "live";

interface DashboardContextValue {
  data: DashboardData;
  mode: DashboardMode;
  loading: boolean;
  loadError: string | null;
  notice: string | null;
  service: DashboardService;
  hasMoreReceipts: boolean;
  hasMoreAlerts: boolean;
  hasMoreFiscalDays: boolean;
  reload(): Promise<void>;
  loadMoreReceipts(): Promise<void>;
  loadMoreAlerts(): Promise<void>;
  loadMoreFiscalDays(): Promise<void>;
  setScenario(scenario: DemoScenario): void;
  submitReceipt(input: SimulatedReceiptInput): Promise<void>;
  performFiscalDayAction(
    deviceId: string,
    action: "open" | "close",
  ): Promise<void>;
  updateAlert(alertId: string, status: AlertStatus): Promise<void>;
  addDevice(input: NewDeviceInput): Promise<void>;
  dismissNotice(): void;
}

const emptyDashboardData: DashboardData = {
  scenario: "standard",
  business: {
    id: "",
    name: "",
    tin: "",
    vatNumber: null,
    branchCount: 0,
    status: "Pending",
  },
  devices: [],
  receipts: [],
  fiscalDays: [],
  alerts: [],
};

async function readJson(response: Response): Promise<unknown> {
  try {
    return await response.json();
  } catch {
    throw new Error("The dashboard returned an invalid response.");
  }
}

async function requestDashboard(): Promise<DashboardData> {
  const response = await fetch("/api/dashboard", {
    cache: "no-store",
  });
  const payload = await readJson(response);
  if (!response.ok) {
    const message =
      typeof payload === "object" &&
      payload !== null &&
      !Array.isArray(payload) &&
      "error" in payload &&
      typeof payload.error === "string"
        ? payload.error
        : "Dashboard data could not be loaded.";
    throw new Error(message);
  }
  return parseDashboardData(payload);
}

const DashboardContext = createContext<DashboardContextValue | null>(null);

export function DashboardProvider({
  children,
  mode,
  initialData,
  initialLoadError,
}: {
  children: ReactNode;
  mode: DashboardMode;
  initialData?: DashboardData | null;
  initialLoadError?: string | null;
}) {
  const [service] = useState(createMockDashboardService);
  const [data, setData] = useState(() =>
    mode === "local-demo"
      ? service.getSnapshot()
      : initialData ?? emptyDashboardData,
  );
  const [loading, setLoading] = useState(
    mode === "live" && initialData == null && initialLoadError == null,
  );
  const [loadError, setLoadError] = useState<string | null>(
    initialLoadError ?? null,
  );
  const [notice, setNotice] = useState<string | null>(null);

  const refresh = useCallback(() => setData(service.getSnapshot()), [service]);
  const reload = useCallback(async () => {
    if (mode === "local-demo") {
      refresh();
      return;
    }
    setLoading(true);
    setLoadError(null);
    try {
      setData(await requestDashboard());
    } catch (error) {
      setLoadError(
        error instanceof Error ? error.message : "Dashboard data could not be loaded.",
      );
    } finally {
      setLoading(false);
    }
  }, [mode, refresh]);

  const loadMoreReceipts = useCallback(async () => {
    if (mode !== "live") return;
    const cursor = data.nextCursors?.receipts;
    if (!cursor) return;
    const response = await fetch(
      `/api/receipts?limit=100&cursor=${encodeURIComponent(cursor)}`,
      { cache: "no-store" },
    );
    const payload = await readJson(response);
    if (!response.ok) {
      const message =
        typeof payload === "object" &&
        payload !== null &&
        !Array.isArray(payload) &&
        "error" in payload &&
        typeof payload.error === "string"
          ? payload.error
          : "More receipts could not be loaded.";
      throw new Error(message);
    }
    const page = parseReceiptPageData(payload);
    setData((current) => {
      const existing = new Set(current.receipts.map((receipt) => receipt.id));
      return {
        ...current,
        receipts: [
          ...current.receipts,
          ...page.items.filter((receipt) => !existing.has(receipt.id)),
        ],
        nextCursors: {
          receipts: page.nextCursor,
          fiscalDays: current.nextCursors?.fiscalDays ?? null,
          alerts: current.nextCursors?.alerts ?? null,
        },
      };
    });
  }, [data.nextCursors?.receipts, mode]);

  const loadMoreAlerts = useCallback(async () => {
    if (mode !== "live") return;
    const cursor = data.nextCursors?.alerts;
    if (!cursor) return;
    const response = await fetch(
      `/api/alerts?limit=100&cursor=${encodeURIComponent(cursor)}`,
      { cache: "no-store" },
    );
    const payload = await readJson(response);
    if (!response.ok) {
      const message =
        typeof payload === "object" &&
        payload !== null &&
        !Array.isArray(payload) &&
        "error" in payload &&
        typeof payload.error === "string"
          ? payload.error
          : "More alerts could not be loaded.";
      throw new Error(message);
    }
    const page = parseAlertPageData(payload);
    setData((current) => {
      const existing = new Set(current.alerts.map((alert) => alert.id));
      return {
        ...current,
        alerts: [
          ...current.alerts,
          ...page.items.filter((alert) => !existing.has(alert.id)),
        ],
        nextCursors: {
          receipts: current.nextCursors?.receipts ?? null,
          fiscalDays: current.nextCursors?.fiscalDays ?? null,
          alerts: page.nextCursor,
        },
      };
    });
  }, [data.nextCursors?.alerts, mode]);

  const loadMoreFiscalDays = useCallback(async () => {
    if (mode !== "live") return;
    const cursor = data.nextCursors?.fiscalDays;
    if (!cursor) return;
    const response = await fetch(
      `/api/fiscal-days?limit=100&cursor=${encodeURIComponent(cursor)}`,
      { cache: "no-store" },
    );
    const payload = await readJson(response);
    if (!response.ok) {
      const message =
        typeof payload === "object" &&
        payload !== null &&
        !Array.isArray(payload) &&
        "error" in payload &&
        typeof payload.error === "string"
          ? payload.error
          : "More fiscal days could not be loaded.";
      throw new Error(message);
    }
    const page = parseFiscalDayPageData(payload);
    setData((current) => {
      const existing = new Set(current.fiscalDays.map((day) => day.id));
      return {
        ...current,
        fiscalDays: [
          ...current.fiscalDays,
          ...page.items.filter((day) => !existing.has(day.id)),
        ],
        nextCursors: {
          receipts: current.nextCursors?.receipts ?? null,
          fiscalDays: page.nextCursor,
          alerts: current.nextCursors?.alerts ?? null,
        },
      };
    });
  }, [data.nextCursors?.fiscalDays, mode]);

  const setScenario = useCallback(
    (scenario: DemoScenario) => {
      if (mode !== "local-demo") {
        throw new Error("Demo scenarios are available only in local demo mode.");
      }
      service.setScenario(scenario);
      refresh();
      setNotice(
        scenario === "standard"
          ? "Standard demo data restored."
          : scenario === "empty"
            ? "Switched to the empty-account demo."
            : "Service-issue scenario enabled. All actions remain simulated.",
      );
    },
    [mode, refresh, service],
  );
  const submitReceipt = useCallback(
    async (input: SimulatedReceiptInput) => {
      if (mode !== "local-demo") {
        throw new Error("Receipt creation is not available in live mode.");
      }
      await service.submitReceipt(input);
      refresh();
      setNotice("Demo receipt created. It was not signed or sent to ZIMRA.");
    },
    [mode, refresh, service],
  );
  const performFiscalDayAction = useCallback(
    async (deviceId: string, action: "open" | "close") => {
      if (mode === "local-demo") {
        await service.performFiscalDayAction(deviceId, action);
        refresh();
        setNotice(
          `Demo fiscal day ${action === "open" ? "opened" : "closed"}. No request was sent to ZIMRA.`,
        );
        return;
      }
      const response = await fetch(
        `/api/fiscal-days/${encodeURIComponent(deviceId)}`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ action }),
        },
      );
      const result = await readJson(response);
      if (!response.ok) {
        const message =
          typeof result === "object" &&
          result !== null &&
          !Array.isArray(result) &&
          "error" in result &&
          typeof result.error === "string"
            ? result.error
            : "The fiscal-day action could not be completed.";
        throw new Error(message);
      }
      const updatedDay = parseFiscalDayData(result);
      setData((current) => {
        const existingIndex = current.fiscalDays.findIndex(
          (day) => day.id === updatedDay.id,
        );
        const fiscalDays =
          existingIndex >= 0
            ? current.fiscalDays.map((day) =>
                day.id === updatedDay.id ? updatedDay : day,
              )
            : [updatedDay, ...current.fiscalDays];
        return {
          ...current,
          devices: current.devices.map((device) =>
            device.id === deviceId
              ? { ...device, fiscalDayStatus: updatedDay.status }
              : device,
          ),
          fiscalDays,
        };
      });
      setNotice(
        `Local fiscal day ${action === "open" ? "opened" : "closed"}. Not submitted to ZIMRA.`,
      );
    },
    [mode, refresh, service],
  );
  const updateAlert = useCallback(
    async (alertId: string, status: AlertStatus) => {
      if (mode === "local-demo") {
        await service.updateAlert(alertId, status);
        refresh();
        setNotice(`Demo alert marked ${status.toLowerCase()}.`);
        return;
      }
      if (status === "Open") {
        throw new Error("Alerts cannot be moved back to open.");
      }
      const response = await fetch(`/api/alerts/${encodeURIComponent(alertId)}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status }),
      });
      const result = await readJson(response);
      if (!response.ok) {
        const message =
          typeof result === "object" &&
          result !== null &&
          !Array.isArray(result) &&
          "error" in result &&
          typeof result.error === "string"
            ? result.error
            : "The alert could not be updated.";
        throw new Error(message);
      }
      setData((current) => ({
        ...current,
        alerts: current.alerts.map((alert) =>
          alert.id === alertId ? { ...alert, status } : alert,
        ),
      }));
      setNotice(`Alert marked ${status.toLowerCase()}.`);
    },
    [mode, refresh, service],
  );
  const addDevice = useCallback(
    async (input: NewDeviceInput) => {
      if (mode === "local-demo") {
        await service.addDevice(input);
        refresh();
        setNotice("Demo device added. It is not registered with ZIMRA.");
        return;
      }
      const response = await fetch("/api/devices", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(input),
      });
      const result = await readJson(response);
      if (!response.ok) {
        const message =
          typeof result === "object" &&
          result !== null &&
          !Array.isArray(result) &&
          "error" in result &&
          typeof result.error === "string"
            ? result.error
            : "The device could not be saved.";
        throw new Error(message);
      }
      const detail = parseDeviceDetailData(result);
      setData((current) => ({
        ...current,
        devices: [detail.device, ...current.devices],
      }));
      setNotice("Device saved locally. It is not registered with ZIMRA.");
    },
    [mode, refresh, service],
  );
  const dismissNotice = useCallback(() => setNotice(null), []);

  const value = useMemo(
    () => ({
      data,
      mode,
      loading,
      loadError,
      notice,
      service,
      hasMoreReceipts: Boolean(data.nextCursors?.receipts),
      hasMoreAlerts: Boolean(data.nextCursors?.alerts),
      hasMoreFiscalDays: Boolean(data.nextCursors?.fiscalDays),
      reload,
      loadMoreReceipts,
      loadMoreAlerts,
      loadMoreFiscalDays,
      setScenario,
      submitReceipt,
      performFiscalDayAction,
      updateAlert,
      addDevice,
      dismissNotice,
    }),
    [
      addDevice,
      data,
      dismissNotice,
      loadError,
      loadMoreAlerts,
      loadMoreFiscalDays,
      loadMoreReceipts,
      loading,
      mode,
      notice,
      performFiscalDayAction,
      reload,
      service,
      setScenario,
      submitReceipt,
      updateAlert,
    ],
  );

  return (
    <DashboardContext.Provider value={value}>
      {children}
      {notice && (
        <div className="toast" role="status">
          <span>{notice}</span>
          <button
            aria-label="Dismiss notification"
            className="toast-close"
            onClick={dismissNotice}
            type="button"
          >
            ×
          </button>
        </div>
      )}
    </DashboardContext.Provider>
  );
}

export function useDashboard() {
  const context = useContext(DashboardContext);
  if (!context) {
    throw new Error("useDashboard must be used within DashboardProvider.");
  }
  return context;
}
