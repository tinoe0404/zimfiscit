"use client";

import {
  ArrowLeft,
  CalendarDays,
  Clock3,
  Wifi,
} from "lucide-react";
import Link from "next/link";
import { useDashboard } from "@/components/dashboard-provider";
import { DemoStatusNote, EmptyState, PageHeader, StatusBadge } from "@/components/ui";
import { formatDateTime } from "@/lib/format";

export function DeviceDetail({ deviceId }: { deviceId: string }) {
  const { data } = useDashboard();
  const device = data.devices.find((candidate) => candidate.id === deviceId);
  const business = data.business;

  if (!device) {
    return (
      <>
        <PageHeader title="Device not found" description="This device is not in the current demo scenario." />
        <EmptyState
          action={
            <Link className="button button-secondary" href="/devices">
              <ArrowLeft size={16} />
              Back to devices
            </Link>
          }
          description="It may have been removed when the demo scenario changed."
          title="No matching demo device"
        />
      </>
    );
  }

  return (
    <>
      <div className="detail-back-row">
        <Link className="text-link" href="/devices">
          <ArrowLeft size={15} /> All devices
        </Link>
        <span className="detail-id">DEMO DEVICE · {device.id.toUpperCase()}</span>
      </div>
      <PageHeader
        title={device.name}
        description={`${device.businessName} · ${device.branch}`}
        action={<StatusBadge status={device.status} />}
      />
      <div className="detail-grid">
        <section className="panel detail-main-panel">
          <div className="panel-heading">
            <div>
              <div className="eyebrow">DEVICE OVERVIEW</div>
              <h2>Connection & fiscal day</h2>
            </div>
          </div>
          <div className="detail-stat-grid">
            <div className="detail-stat">
              <div className="detail-stat-label"><Wifi size={15} /> Connection</div>
              <StatusBadge status={device.status} />
              <span className="detail-stat-caption">Last seen {device.lastSeen}</span>
            </div>
            <div className="detail-stat">
              <div className="detail-stat-label"><CalendarDays size={15} /> Fiscal day</div>
              <StatusBadge status={device.fiscalDayStatus} />
              <span className="detail-stat-caption">
                {data.fiscalDays.find((day) => day.deviceId === device.id)?.receiptCount ?? 0} demo receipts
              </span>
            </div>
          </div>
          <DemoStatusNote />
        </section>
        <section className="panel detail-side-panel">
          <div className="panel-heading panel-heading-tight">
            <div>
              <div className="eyebrow">DEVICE IDENTITY</div>
              <h2>Configuration</h2>
            </div>
          </div>
          <dl className="detail-list">
            <div><dt>Business</dt><dd>{business?.name ?? device.businessName}</dd></div>
            <div><dt>TIN</dt><dd className="mono-cell">{business?.tin ?? "Demo only"}</dd></div>
            <div><dt>FDMS device ID</dt><dd className="mono-cell">{device.zimraDeviceId}</dd></div>
            <div><dt>Serial number</dt><dd className="mono-cell">{device.serialNumber}</dd></div>
            <div><dt>Model</dt><dd>{device.model}</dd></div>
            <div><dt>Certificate expires</dt><dd>{device.certificateExpires}</dd></div>
          </dl>
        </section>
      </div>
      <section className="panel detail-activity-panel">
        <div className="panel-heading">
          <div>
            <div className="eyebrow">RECENT ACTIVITY</div>
            <h2>Recent receipts for this device</h2>
          </div>
          <Link className="text-link" href="/receipts">
            All receipts <ArrowLeft className="rotate-180" size={14} />
          </Link>
        </div>
        <div className="table-scroll">
          <table className="data-table">
            <thead>
              <tr><th>Invoice</th><th>Issued</th><th>Amount</th><th>Status</th></tr>
            </thead>
            <tbody>
              {data.receipts.filter((receipt) => receipt.deviceName === device.name).length === 0 ? (
                <tr><td className="table-empty-cell" colSpan={4}>No demo receipts for this device.</td></tr>
              ) : (
                data.receipts
                  .filter((receipt) => receipt.deviceName === device.name)
                  .slice(0, 5)
                  .map((receipt) => (
                    <tr key={receipt.id}>
                      <td><Link className="table-primary-link" href={`/receipts/${receipt.id}`}>{receipt.invoiceNumber}</Link></td>
                      <td className="muted-cell">{formatDateTime(receipt.issuedAt)}</td>
                      <td>{receipt.currency} {receipt.amount.toFixed(2)}</td>
                      <td><StatusBadge status={receipt.status} /></td>
                    </tr>
                  ))
              )}
            </tbody>
          </table>
        </div>
      </section>
      <div className="device-detail-footnote">
        <Clock3 size={15} />
        <span>Last updated moments ago · demo data only</span>
      </div>
    </>
  );
}
