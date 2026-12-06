"use client";

import { Activity, ArrowRight, Plus, Search } from "lucide-react";
import Link from "next/link";
import { useMemo, useState } from "react";
import { EmptyState, PageHeader, StatusBadge } from "@/components/ui";
import { useDashboard } from "@/components/dashboard-provider";

const statusOptions = [
  "All statuses",
  "Online",
  "Attention",
  "Offline",
  "Pending",
  "Active",
  "Blocked",
  "Error",
] as const;

export function DevicesList() {
  const { data, mode } = useDashboard();
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState<(typeof statusOptions)[number]>("All statuses");
  const filtered = useMemo(
    () =>
      data.devices.filter((device) => {
        const matchesText = `${device.name} ${device.branch} ${device.serialNumber}`
          .toLowerCase()
          .includes(query.toLowerCase());
        return matchesText && (status === "All statuses" || device.status === status);
      }),
    [data.devices, query, status],
  );

  return (
    <>
      <PageHeader
        eyebrow="FISCAL DEVICE FLEET"
        title="Devices"
        description={
          mode === "local-demo"
            ? "Monitor connectivity, fiscal-day state, and certificate dates."
            : "Review stored device registration state and the latest reported fields."
        }
        action={mode === "local-demo" ? (
          <Link className="button button-primary" href="/devices/new">
            <Plus size={17} />
            Add a device
          </Link>
        ) : undefined}
      />
      <section className="panel directory-panel">
        <div className="list-toolbar list-toolbar-wrap">
          <div className="search-field">
            <Search aria-hidden="true" size={17} />
            <input
              aria-label="Search devices"
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search device, branch, or serial"
              value={query}
            />
          </div>
          <div className="toolbar-filters">
            <label className="filter-select">
              <span className="sr-only">Filter by status</span>
              <select
                onChange={(event) =>
                  setStatus(event.target.value as (typeof statusOptions)[number])
                }
                value={status}
              >
                {statusOptions.map((option) => (
                  <option key={option}>{option}</option>
                ))}
              </select>
            </label>
          </div>
          <span className="result-count">
            {filtered.length} {filtered.length === 1 ? "device" : "devices"}
          </span>
        </div>
        {filtered.length === 0 ? (
          <EmptyState
            action={
              mode === "local-demo" ? (
                <Link className="button button-secondary" href="/devices/new">
                  Add a demo device
                </Link>
              ) : undefined
            }
            description={
              data.devices.length === 0
              ? mode === "local-demo"
                ? "There are no demo devices in this scenario."
                : "No devices are linked to this business."
                : "No devices match those filters. Try changing the search or status."
            }
            title="No devices found"
          />
        ) : (
          <div className="table-scroll">
            <table className="data-table devices-table">
              <thead>
                <tr>
                  <th>Device</th>
                  <th>Branch</th>
                  <th>Device status</th>
                  <th>Fiscal day</th>
                  <th>{mode === "local-demo" ? "Today" : "Fiscal-day receipts"}</th>
                  <th>{mode === "local-demo" ? "Last seen" : "Last reported"}</th>
                  <th aria-label="Actions" />
                </tr>
              </thead>
              <tbody>
                {filtered.map((device) => (
                  <tr key={device.id}>
                    <td>
                      <Link className="device-table-link" href={`/devices/${device.id}`}>
                        <div className="device-table-icon">
                          <Activity size={18} />
                        </div>
                        <div>
                          <div className="table-main-cell">{device.name}</div>
                          <div className="table-sub-cell">{device.serialNumber}</div>
                        </div>
                      </Link>
                    </td>
                    <td>
                      <div className="table-main-cell">{device.branch}</div>
                      <div className="table-sub-cell">FDMS ID {device.zimraDeviceId}</div>
                    </td>
                    <td>
                      <StatusBadge status={device.status} />
                    </td>
                    <td>
                      <StatusBadge status={device.fiscalDayStatus} />
                    </td>
                    <td>
                      {device.todayReceipts === null
                        ? "—"
                        : `${device.todayReceipts} receipts`}
                    </td>
                    <td className="muted-cell">{device.lastSeen}</td>
                    <td>
                      <Link
                        aria-label={`View ${device.name} device details`}
                        className="icon-link"
                        href={`/devices/${device.id}`}
                      >
                        <ArrowRight size={17} />
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
      <div className="inline-hint">
        <Activity size={16} />
        <span>
          {mode === "local-demo"
            ? "Device health and connection times are illustrative; this dashboard does not contact FDMS."
            : "Device status and ping timestamps are stored backend fields, not live connectivity checks."}
        </span>
      </div>
    </>
  );
}
