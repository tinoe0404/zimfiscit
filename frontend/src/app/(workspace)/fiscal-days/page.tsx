"use client";

import { CalendarDays, Check, Clock3, Play, Square, Wallet } from "lucide-react";
import { useState } from "react";
import {
  useDashboard,
} from "@/components/dashboard-provider";
import {
  EmptyState,
  MetricCard,
  PageHeader,
  ScenarioNote,
  StatusBadge,
} from "@/components/ui";
import { formatDateTime, formatMoney } from "@/lib/format";
import type { FiscalDevice } from "@/lib/types";

export default function FiscalDaysPage() {
  const {
    data,
    mode,
    performFiscalDayAction,
    hasMoreFiscalDays,
    loadMoreFiscalDays,
  } = useDashboard();
  const [selected, setSelected] = useState<{
    device: FiscalDevice;
    action: "open" | "close";
  } | null>(null);
  const [busy, setBusy] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState("");
  const openDays = data.fiscalDays.filter((day) => day.status === "Open");
  const fiscalDayHistory = [...data.fiscalDays].sort((a, b) => {
    const byDay = b.dayNumber - a.dayNumber;
    if (byDay !== 0) return byDay;
    return a.deviceName.localeCompare(b.deviceName);
  });
  const total =
    mode === "local-demo" &&
    openDays.every((day) => day.totalAmount !== null)
      ? openDays.reduce((sum, day) => sum + (day.totalAmount ?? 0), 0)
      : null;

  async function confirmAction() {
    if (!selected) return;
    setBusy(true);
    setError("");
    try {
      await performFiscalDayAction(selected.device.id, selected.action);
      setSelected(null);
    } catch (actionError) {
      setError(
        actionError instanceof Error
          ? actionError.message
          : "The simulated action could not be completed.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function loadMore() {
    setLoadingMore(true);
    setError("");
    try {
      await loadMoreFiscalDays();
    } catch (actionError) {
      setError(
        actionError instanceof Error
          ? actionError.message
          : "More fiscal days could not be loaded.",
      );
    } finally {
      setLoadingMore(false);
    }
  }

  return (
    <>
      <PageHeader
        eyebrow="DAILY OPERATIONS"
        title="Fiscal days"
        description={
          mode === "local-demo"
            ? "Review open/closed day states and explore the operator workflow."
            : "Review stored fiscal-day status and receipt counts. Live actions are not enabled."
        }
      />
      {error && !selected && (
        <div className="form-error" role="alert">
          {error}
        </div>
      )}
      <section aria-label="Fiscal day metrics" className="metrics-grid metrics-grid-three">
        <MetricCard
          detail={mode === "local-demo" ? "In this demo workspace" : "Stored records"}
          icon={<CalendarDays size={19} />}
          label="Fiscal days today"
          tone="blue"
          value={String(data.fiscalDays.length).padStart(2, "0")}
        />
        <MetricCard
          detail={mode === "local-demo" ? "Require a close action" : "Stored as open"}
          icon={<Clock3 size={19} />}
          label="Currently open"
          tone="amber"
          value={String(openDays.length).padStart(2, "0")}
        />
        <MetricCard
          detail={mode === "local-demo" ? "Open demo days · USD" : "Not provided by API"}
          icon={<Wallet size={19} />}
          label="Sales total"
          tone="green"
          value={total === null ? "Unavailable" : formatMoney(total, "USD")}
        />
      </section>
      <section className="panel directory-panel">
        <div className="panel-heading">
          <div>
            <div className="eyebrow">DEVICE DAY STATE</div>
            <h2>Fiscal day activity</h2>
          </div>
          <span className="table-caption">
            {mode === "local-demo" ? "All states are simulated" : "Stored backend state"}
          </span>
        </div>
        {data.devices.length === 0 ? (
          <EmptyState
            description="Add a demo device to explore fiscal-day operations."
            title="No devices to show"
          />
        ) : (
          <div className="table-scroll">
            <table className="data-table fiscal-days-table">
              <thead>
                <tr>
                  <th>Business / device</th>
                  <th>Fiscal day</th>
                  <th>Opened</th>
                  <th>Receipts</th>
                  <th>Sales total</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {data.devices.map((device) => {
                  const fiscalDay = data.fiscalDays.find(
                    (day) => day.deviceId === device.id,
                  );
                  return (
                    <tr key={device.id}>
                      <td>
                        <div className="table-main-cell">{device.businessName}</div>
                        <div className="table-sub-cell">{device.name}</div>
                      </td>
                      <td>
                        <div className="fiscal-day-number">
                          {fiscalDay ? `Day ${fiscalDay.dayNumber}` : "Not opened"}
                        </div>
                        <StatusBadge status={device.fiscalDayStatus} />
                      </td>
                      <td className="muted-cell">
                        {fiscalDay?.openedAt ? formatDateTime(fiscalDay.openedAt) : "—"}
                      </td>
                      <td>{fiscalDay ? fiscalDay.receiptCount : "—"}</td>
                      <td className="amount-cell">
                        {fiscalDay?.totalAmount === null || !fiscalDay
                          ? "Unavailable"
                          : formatMoney(fiscalDay.totalAmount, fiscalDay.currency)}
                      </td>
                      <td>
                        {mode === "live" ? (
                          <span className="muted-cell">Read only</span>
                        ) : device.fiscalDayStatus === "Open" ? (
                          <button
                            className="button button-table button-danger-quiet"
                            onClick={() => {
                              setError("");
                              setSelected({ device, action: "close" });
                            }}
                            type="button"
                          >
                            <Square size={14} /> Close day
                          </button>
                        ) : device.fiscalDayStatus === "Closed" ? (
                          <button
                            className="button button-table button-secondary"
                            onClick={() => {
                              setError("");
                              setSelected({ device, action: "open" });
                            }}
                            type="button"
                          >
                            <Play size={14} /> Open day
                          </button>
                        ) : (
                          <span className="muted-cell">Action in progress</span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
      <section className="panel directory-panel">
        <div className="panel-heading">
          <div>
            <div className="eyebrow">STORED HISTORY</div>
            <h2>Fiscal day history</h2>
          </div>
          <span className="table-caption">
            {fiscalDayHistory.length} loaded
          </span>
        </div>
        {fiscalDayHistory.length === 0 ? (
          <EmptyState
            description={
              mode === "local-demo"
                ? "This demo scenario has no fiscal-day history."
                : "No stored fiscal days are available for this business."
            }
            title="No fiscal-day history"
          />
        ) : (
          <div className="table-scroll">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Business / device</th>
                  <th>Fiscal day</th>
                  <th>Opened</th>
                  <th>Receipts</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {fiscalDayHistory.map((day) => (
                  <tr key={day.id}>
                    <td>
                      <div className="table-main-cell">{day.deviceName}</div>
                      <div className="table-sub-cell">{day.businessName}</div>
                    </td>
                    <td>Day {day.dayNumber}</td>
                    <td className="muted-cell">
                      {day.openedAt ? formatDateTime(day.openedAt) : "—"}
                    </td>
                    <td>{day.receiptCount}</td>
                    <td><StatusBadge status={day.status} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
      {mode === "live" && hasMoreFiscalDays && (
        <div className="load-more-row">
          <button
            className="button button-secondary"
            disabled={loadingMore}
            onClick={() => void loadMore()}
            type="button"
          >
            {loadingMore ? "Loading more…" : "Load more fiscal days"}
          </button>
        </div>
      )}
      <ScenarioNote>
        {mode === "local-demo"
          ? "Opening or closing a demo day only changes local sample state. Real fiscal-day actions require verified signing, server communication, and an eligible device."
          : "Fiscal-day status and counts are stored backend data. Totals and live open/close operations are not available in this integration."}
      </ScenarioNote>

      {mode === "local-demo" && selected && (
        <div className="modal-backdrop" onMouseDown={() => !busy && setSelected(null)}>
          <section
            aria-labelledby="fiscal-action-title"
            aria-modal="true"
            className="confirm-modal"
            onMouseDown={(event) => event.stopPropagation()}
            role="dialog"
          >
            <div className="modal-icon">
              {selected.action === "open" ? <Play size={20} /> : <Square size={20} />}
            </div>
            <h2 id="fiscal-action-title">
              {selected.action === "open" ? "Open demo fiscal day?" : "Close demo fiscal day?"}
            </h2>
            <p>
              {selected.device.businessName} · {selected.device.name}
            </p>
            <ScenarioNote>
              This is a local simulation. No fiscal report will be signed or submitted.
            </ScenarioNote>
            {error && <div className="form-error" role="alert">{error}</div>}
            <div className="modal-actions">
              <button
                className="button button-secondary"
                disabled={busy}
                onClick={() => setSelected(null)}
                type="button"
              >
                Cancel
              </button>
              <button
                className="button button-primary"
                disabled={busy}
                onClick={() => void confirmAction()}
                type="button"
              >
                {busy ? "Simulating…" : "Confirm demo action"}
                <Check size={16} />
              </button>
            </div>
          </section>
        </div>
      )}
    </>
  );
}
