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

interface DashboardContextValue {
  data: DashboardData;
  notice: string | null;
  service: DashboardService;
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

const DashboardContext = createContext<DashboardContextValue | null>(null);

export function DashboardProvider({ children }: { children: ReactNode }) {
  const [service] = useState(createMockDashboardService);
  const [data, setData] = useState(() => service.getSnapshot());
  const [notice, setNotice] = useState<string | null>(null);

  const refresh = useCallback(() => setData(service.getSnapshot()), [service]);
  const setScenario = useCallback(
    (scenario: DemoScenario) => {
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
    [refresh, service],
  );
  const submitReceipt = useCallback(
    async (input: SimulatedReceiptInput) => {
      await service.submitReceipt(input);
      refresh();
      setNotice("Demo receipt created. It was not signed or sent to ZIMRA.");
    },
    [refresh, service],
  );
  const performFiscalDayAction = useCallback(
    async (deviceId: string, action: "open" | "close") => {
      await service.performFiscalDayAction(deviceId, action);
      refresh();
      setNotice(
        `Demo fiscal day ${action === "open" ? "opened" : "closed"}. No request was sent to ZIMRA.`,
      );
    },
    [refresh, service],
  );
  const updateAlert = useCallback(
    async (alertId: string, status: AlertStatus) => {
      await service.updateAlert(alertId, status);
      refresh();
      setNotice(`Demo alert marked ${status.toLowerCase()}.`);
    },
    [refresh, service],
  );
  const addDevice = useCallback(
    async (input: NewDeviceInput) => {
      await service.addDevice(input);
      refresh();
      setNotice("Demo device added. It is not registered with ZIMRA.");
    },
    [refresh, service],
  );
  const dismissNotice = useCallback(() => setNotice(null), []);

  const value = useMemo(
    () => ({
      data,
      notice,
      service,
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
      notice,
      performFiscalDayAction,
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
