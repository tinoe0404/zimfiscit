"use client";

import {
  Activity,
  ArrowRight,
  BellRing,
  CircleCheck,
  Clock3,
  Plus,
  ReceiptText,
  ShieldAlert,
  Wallet,
} from "lucide-react";
import Link from "next/link";
import { useMemo } from "react";
import { EmptyState, MetricCard, PageHeader, StatusBadge } from "@/components/ui";
import { useDashboard } from "@/components/dashboard-provider";
import { formatDateTime, formatMoney } from "@/lib/format";

const chartValues = [34, 48, 41, 58, 52, 74, 62, 86, 69, 92, 80, 100];

export default function DashboardPage() {
  const { data, mode } = useDashboard();
  const openDays = data.fiscalDays.filter((day) => day.status === "Open").length;
  const acceptedReceipts = data.receipts.filter(
    (receipt) => receipt.status === "Accepted" || receipt.status === "Yellow",
  ).length;
  const alerts = data.alerts.filter((alert) => alert.status === "Open");
  const totalToday = useMemo(
    () => {
      if (mode === "live") return null;
      return data.fiscalDays
        .filter((day) => day.status === "Open")
        .reduce((sum, day) => sum + (day.totalAmount ?? 0), 0);
    },
    [data.fiscalDays, mode],
  );

  return (
    <>
      <PageHeader
        eyebrow={mode === "local-demo" ? "FRIDAY, DECEMBER 4" : "BUSINESS OVERVIEW"}
        title="Operations at a glance"
        description={
          mode === "local-demo"
            ? "A clear view of your demo fiscal devices, receipts, and day activity."
            : "Current stored business, device, receipt, fiscal-day, and alert records."
        }
        action={mode === "local-demo" ? (
          <Link className="button button-primary" href="/receipts/new">
            <Plus size={17} />
            Create demo receipt
          </Link>
        ) : undefined}
      />

      <section aria-label="Key metrics" className="metrics-grid">
        <MetricCard
          detail={
            mode === "local-demo"
              ? `${data.devices.filter((device) => device.status === "Online").length} online in demo`
              : `${data.devices.filter((device) => device.status === "Active").length} stored as active`
          }
          icon={<Activity size={19} />}
          label="Fiscal devices"
          tone="blue"
          value={String(data.devices.length).padStart(2, "0")}
        />
        <MetricCard
          detail={
            mode === "local-demo"
              ? `${acceptedReceipts} demo records`
              : `${data.receipts.length} latest stored records`
          }
          icon={<ReceiptText size={19} />}
          label="Receipts today"
          tone="green"
          trend="up"
          value={String(data.receipts.length).padStart(2, "0")}
        />
        <MetricCard
          detail={`${openDays} stored as open`}
          icon={<Clock3 size={19} />}
          label="Fiscal days"
          tone="violet"
          value={String(data.fiscalDays.length).padStart(2, "0")}
        />
        <MetricCard
          detail={
            mode === "local-demo"
              ? "Across open demo days"
              : "Not provided by the API"
          }
          icon={<Wallet size={19} />}
          label="Recorded sales"
          tone="amber"
          value={totalToday === null ? "Unavailable" : formatMoney(totalToday, "USD")}
        />
      </section>

      <div className="dashboard-grid">
        <section className="panel sales-panel">
          <div className="panel-heading">
            <div>
              <div className="eyebrow">ACTIVITY</div>
              <h2>Sales overview</h2>
              <p>
                {mode === "local-demo"
                  ? "Illustrative totals for open demo fiscal days."
                  : "The current API does not provide consolidated fiscal-day sales totals."}
              </p>
            </div>
            <span className="select-button">
              Today <span aria-hidden="true">⌄</span>
            </span>
          </div>
          {mode === "local-demo" ? (
            <div className="sales-total-row">
              <div>
                <div className="sales-total">
                  {formatMoney(totalToday ?? 0, "USD")}
                </div>
                <div className="muted-copy">Demo total · USD</div>
              </div>
              <div className="sales-change">Illustrative trend</div>
            </div>
          ) : (
            <div className="dashboard-load-state">
              Sales totals are not available from the current API.
            </div>
          )}
          {mode === "local-demo" && <>
          <div aria-label="Illustrative sales chart" className="chart-area" role="img">
            <div className="chart-y-labels">
              <span>$3k</span>
              <span>$2k</span>
              <span>$1k</span>
              <span>$0</span>
            </div>
            <div className="chart-bars">
              {chartValues.map((value, index) => (
                <div className="chart-column" key={`${value}-${index}`}>
                  <div
                    className={`chart-bar ${index === 9 ? "chart-bar-highlight" : ""}`}
                    style={{ height: `${value}%` }}
                    title={`Demo activity sample ${index + 1}`}
                  />
                </div>
              ))}
            </div>
            <div className="chart-x-labels">
              <span>05:00</span>
              <span>08:00</span>
              <span>11:00</span>
              <span>14:00</span>
              <span>17:00</span>
              <span>20:00</span>
            </div>
          </div>
          <div className="chart-footnote">
            <span className="chart-legend-dot" />
            <span>Illustrative hourly activity</span>
            <span className="chart-footnote-spacer" />
            <span>Sample data only</span>
          </div>
          </>}
        </section>

        <section className="panel alerts-panel">
          <div className="panel-heading panel-heading-tight">
            <div>
              <div className="eyebrow">NEEDS ATTENTION</div>
              <h2>Open alerts</h2>
            </div>
            <Link aria-label="View all alerts" className="icon-link" href="/alerts">
              <ArrowRight size={18} />
            </Link>
          </div>
          {alerts.length === 0 ? (
            <EmptyState
              description={
                mode === "local-demo"
                  ? "No open demo alerts right now. Try the service-issue scenario to explore an alert."
                  : "There are no stored open alerts."
              }
              title="All clear"
            />
          ) : (
            <div className="alert-stack">
              {alerts.slice(0, 3).map((alert) => (
                <Link
                  className={`alert-item alert-item-${alert.severity.toLowerCase()}`}
                  href={alert.title.includes("receipt") ? "/receipts" : "/devices"}
                  key={alert.id}
                >
                  <div className="alert-icon">
                    {alert.severity === "Critical" ? (
                      <ShieldAlert size={18} />
                    ) : (
                      <BellRing size={18} />
                    )}
                  </div>
                  <div className="alert-item-copy">
                    <div className="alert-item-title">{alert.title}</div>
                    <div className="alert-item-resource">{alert.resourceName}</div>
                  </div>
                  <ArrowRight className="alert-arrow" size={16} />
                </Link>
              ))}
            </div>
          )}
          <Link className="text-link alert-view-link" href="/alerts">
            View all alerts <ArrowRight size={14} />
          </Link>
        </section>
      </div>

      <div className="dashboard-grid dashboard-grid-lower">
        <section className="panel table-panel">
          <div className="panel-heading">
            <div>
              <div className="eyebrow">LATEST ACTIVITY</div>
              <h2>Recent receipts</h2>
            </div>
            <Link className="text-link" href="/receipts">
              View all <ArrowRight size={14} />
            </Link>
          </div>
          {data.receipts.length === 0 ? (
            <EmptyState
              action={mode === "local-demo" ? (
                <Link className="button button-secondary" href="/receipts/new">
                  Create a demo receipt
                </Link>
              ) : undefined}
              description={
                mode === "local-demo"
                  ? "Create a simulated receipt to explore how receipt activity appears."
                  : "No receipts are stored for this business."
              }
              title="No receipts yet"
            />
          ) : (
            <div className="table-scroll">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Invoice</th>
                    <th>Business / device</th>
                    <th>Amount</th>
                    <th>Status</th>
                    <th>Time</th>
                  </tr>
                </thead>
                <tbody>
                  {data.receipts.slice(0, 5).map((receipt) => (
                    <tr key={receipt.id}>
                      <td>
                        <Link className="table-primary-link" href={`/receipts/${receipt.id}`}>
                          {receipt.invoiceNumber}
                        </Link>
                      </td>
                      <td>
                        <div className="table-main-cell">{receipt.businessName}</div>
                        <div className="table-sub-cell">{receipt.deviceName}</div>
                      </td>
                      <td className="amount-cell">
                        {formatMoney(receipt.amount, receipt.currency)}
                      </td>
                      <td>
                        <StatusBadge status={receipt.status} />
                      </td>
                      <td className="muted-cell">{formatDateTime(receipt.issuedAt)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <section className="panel fleet-panel">
          <div className="panel-heading panel-heading-tight">
            <div>
              <div className="eyebrow">{mode === "local-demo" ? "DEVICE HEALTH" : "DEVICE STATES"}</div>
              <h2>Fleet status</h2>
            </div>
            <Link aria-label="View devices" className="icon-link" href="/devices">
              <ArrowRight size={18} />
            </Link>
          </div>
          {data.devices.length === 0 ? (
            <EmptyState
              description={
                mode === "local-demo"
                  ? "Add a demo device to see it in the fleet list."
                  : "No devices are linked to this business."
              }
              title="No devices"
            />
          ) : (
            <div className="fleet-list">
              {data.devices.slice(0, 4).map((device) => (
                <Link className="fleet-row" href={`/devices/${device.id}`} key={device.id}>
                  <span
                    className={`fleet-dot fleet-dot-${device.status.toLowerCase()}`}
                  />
                  <span className="fleet-device">
                    <strong>{device.name}</strong>
                    <span>{device.businessName}</span>
                  </span>
                  <StatusBadge status={device.status} />
                </Link>
              ))}
            </div>
          )}
          <div className="fleet-footer">
            <CircleCheck size={15} />
            <span>Device statuses are illustrative</span>
          </div>
        </section>
      </div>
    </>
  );
}
