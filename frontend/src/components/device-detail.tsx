"use client";

import {
  ArrowLeft,
  CalendarDays,
  Clock3,
  Wifi,
} from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { useDashboard } from "@/components/dashboard-provider";
import {
  DemoStatusNote,
  EmptyState,
  PageHeader,
  StatusBadge,
} from "@/components/ui";
import { parseDeviceDetailData } from "@/lib/dashboard-mapping";
import { formatDateTime, formatMoney } from "@/lib/format";
import type { DeviceDetailData, Receipt } from "@/lib/types";

function errorMessage(payload: unknown, fallback: string): string {
  if (
    typeof payload === "object" &&
    payload !== null &&
    !Array.isArray(payload) &&
    "error" in payload &&
    typeof payload.error === "string"
  ) {
    return payload.error;
  }
  return fallback;
}

function RetryState({
  error,
  onRetry,
}: {
  error: string;
  onRetry: () => void;
}) {
  return (
    <>
      <PageHeader
        title="Device could not be loaded"
        description="The protected API did not return this device."
      />
      <EmptyState
        action={
          <div className="detail-action-row">
            <button className="button button-secondary" onClick={onRetry} type="button">
              Try again
            </button>
            <Link className="button button-secondary" href="/devices">
              <ArrowLeft size={16} />
              Back to devices
            </Link>
          </div>
        }
        description={error}
        title="Unable to load device"
      />
    </>
  );
}

function RecentReceipts({
  mode,
  receipts,
  deviceName,
}: {
  mode: "local-demo" | "live";
  receipts: Receipt[];
  deviceName: string;
}) {
  const visible = receipts
    .filter((receipt) => receipt.deviceName === deviceName)
    .slice(0, 5);

  return (
    <div className="table-scroll">
      <table className="data-table">
        <thead>
          <tr><th>Invoice</th><th>Issued</th><th>Amount</th><th>Status</th></tr>
        </thead>
        <tbody>
          {visible.length === 0 ? (
            <tr><td className="table-empty-cell" colSpan={4}>
              {mode === "local-demo" ? "No demo receipts for this device." : "No recent receipts for this device."}
            </td></tr>
          ) : (
            visible.map((receipt) => (
              <tr key={receipt.id}>
                <td><Link className="table-primary-link" href={`/receipts/${receipt.id}`}>{receipt.invoiceNumber}</Link></td>
                <td className="muted-cell">{formatDateTime(receipt.issuedAt)}</td>
                <td>{formatMoney(receipt.amount, receipt.currency)}</td>
                <td><StatusBadge status={receipt.status} /></td>
              </tr>
            ))
          )}
        </tbody>
      </table>
    </div>
  );
}

export function DeviceDetail({ deviceId }: { deviceId: string }) {
  const { data, mode } = useDashboard();
  const snapshot = data.devices.find((candidate) => candidate.id === deviceId);
  const snapshotDay = data.fiscalDays.find((day) => day.deviceId === deviceId);
  const [detail, setDetail] = useState<DeviceDetailData | null>(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const loading =
    mode === "live" && error === "" && detail?.device.id !== deviceId;

  useEffect(() => {
    if (mode !== "live") return;
    let active = true;
    void fetch(`/api/devices/${encodeURIComponent(deviceId)}`, {
      cache: "no-store",
    })
      .then(async (response) => {
        const payload: unknown = await response.json().catch(() => null);
        if (!response.ok) {
          throw new Error(
            errorMessage(payload, "The device could not be loaded."),
          );
        }
        return parseDeviceDetailData(payload);
      })
      .then((result) => {
        if (!active) return;
        setDetail(result);
        setError("");
      })
      .catch((loadError: unknown) => {
        if (!active) return;
        setError(
          loadError instanceof Error
            ? loadError.message
            : "The device could not be loaded.",
        );
      });
    return () => {
      active = false;
    };
  }, [mode, deviceId, attempt]);

  const retry = () => {
    setDetail(null);
    setError("");
    setAttempt((current) => current + 1);
  };

  if (mode === "live" && loading) {
    return (
      <>
        <PageHeader
          title="Loading device…"
          description="Loading the stored device from the protected API."
        />
        <section className="panel detail-main-panel">
          <div className="detail-list" aria-busy="true">
            <div>
              <dt>Status</dt>
              <dd>Fetching stored record</dd>
            </div>
          </div>
        </section>
      </>
    );
  }

  if (mode === "live" && error) {
    return <RetryState error={error} onRetry={retry} />;
  }

  const device = mode === "live" ? detail?.device ?? null : snapshot ?? null;
  const business = data.business;
  const fiscalDay = mode === "live" ? null : snapshotDay;
  const recentReceipts =
    mode === "live" ? detail?.recentReceipts ?? [] : data.receipts;

  if (!device) {
    return (
      <>
        <PageHeader
          title="Device not found"
          description={
            mode === "local-demo"
              ? "This device is not in the current demo scenario."
              : "This device is not linked to the current business."
          }
        />
        <EmptyState
          action={
            <Link className="button button-secondary" href="/devices">
              <ArrowLeft size={16} />
              Back to devices
            </Link>
          }
          description={
            mode === "local-demo"
              ? "It may have been removed when the demo scenario changed."
              : "It may have been removed or belongs to a different business."
          }
          title="No matching device"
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
        <span className="detail-id">
          {mode === "local-demo" ? "DEMO DEVICE" : "STORED DEVICE"} · {device.id.toUpperCase()}
        </span>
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
              <div className="detail-stat-label"><Wifi size={15} /> {mode === "local-demo" ? "Connection" : "Stored status"}</div>
              <StatusBadge status={device.status} />
              <span className="detail-stat-caption">
                {mode === "local-demo" ? "Last seen" : "Last reported"} {device.lastSeen}
              </span>
            </div>
            <div className="detail-stat">
              <div className="detail-stat-label"><CalendarDays size={15} /> Fiscal day</div>
              <StatusBadge status={device.fiscalDayStatus} />
              <span className="detail-stat-caption">
                {fiscalDay
                  ? `${fiscalDay.receiptCount} stored receipts`
                  : device.todayReceipts !== null
                    ? `${device.todayReceipts} stored receipts today`
                    : "No fiscal-day record"}
              </span>
            </div>
          </div>
          {mode === "local-demo" ? (
            <DemoStatusNote />
          ) : device.status === "Pending" ? (
            <div className="inline-hint">
              Not registered with ZIMRA. Local metadata only — registration,
              certificates, and FDMS sync are not yet implemented.
            </div>
          ) : (
            <div className="inline-hint">
              Stored status and ping timestamps do not indicate a live connection.
            </div>
          )}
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
            {mode === "live" && detail && (
              <>
                <div><dt>Environment</dt><dd>{detail.device.environment}</dd></div>
                <div><dt>Operating mode</dt><dd>{detail.device.operatingMode ?? "Not recorded"}</dd></div>
                <div><dt>Day max hours</dt><dd>{detail.device.dayMaxHours ?? "Not recorded"}</dd></div>
                <div><dt>Day end notify hours</dt><dd>{detail.device.dayEndNotifyHours ?? "Not recorded"}</dd></div>
                <div><dt>Config synced</dt><dd>{detail.device.configSyncedAt ? formatDateTime(detail.device.configSyncedAt) : "Not recorded"}</dd></div>
              </>
            )}
          </dl>
          {mode === "live" && detail && detail.device.branchAddress && (
            <div className="detail-note-block">
              <span>Branch address</span>
              <pre className="detail-json">
                {JSON.stringify(detail.device.branchAddress, null, 2)}
              </pre>
            </div>
          )}
          {mode === "live" && detail && detail.device.branchContacts && (
            <div className="detail-note-block">
              <span>Branch contacts</span>
              <pre className="detail-json">
                {JSON.stringify(detail.device.branchContacts, null, 2)}
              </pre>
            </div>
          )}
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
        <RecentReceipts
          deviceName={device.name}
          mode={mode}
          receipts={recentReceipts}
        />
      </section>
      <div className="device-detail-footnote">
        <Clock3 size={15} />
        <span>
          {mode === "local-demo"
            ? "Last updated moments ago · demo data only"
            : "Data reflects the latest protected API response for this device."}
        </span>
      </div>
    </>
  );
}
