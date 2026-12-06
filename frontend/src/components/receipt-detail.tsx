"use client";

import {
  ArrowLeft,
  FileText,
  QrCode,
  ShieldAlert,
  ShieldCheck,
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
import { parseReceiptDetailData } from "@/lib/dashboard-mapping";
import { formatDateTime, formatMoney } from "@/lib/format";
import type { ReceiptDetail as ReceiptDetailRecord } from "@/lib/types";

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
        title="Receipt could not be loaded"
        description="The protected API did not return this receipt."
      />
      <EmptyState
        action={
          <div className="detail-action-row">
            <button className="button button-secondary" onClick={onRetry} type="button">
              Try again
            </button>
            <Link className="button button-secondary" href="/receipts">
              <ArrowLeft size={16} /> Back to receipts
            </Link>
          </div>
        }
        description={error}
        title="Unable to load receipt"
      />
    </>
  );
}

export function ReceiptDetail({ receiptId }: { receiptId: string }) {
  const { data, mode } = useDashboard();
  const snapshot = data.receipts.find((candidate) => candidate.id === receiptId);
  const [detail, setDetail] = useState<ReceiptDetailRecord | null>(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const loading =
    mode === "live" && error === "" && detail?.id !== receiptId;

  useEffect(() => {
    if (mode !== "live") return;
    let active = true;
    void fetch(`/api/receipts/${encodeURIComponent(receiptId)}`, {
      cache: "no-store",
    })
      .then(async (response) => {
        const payload: unknown = await response.json().catch(() => null);
        if (!response.ok) {
          throw new Error(
            errorMessage(payload, "The receipt could not be loaded."),
          );
        }
        return parseReceiptDetailData(payload);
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
            : "The receipt could not be loaded.",
        );
      });
    return () => {
      active = false;
    };
  }, [mode, receiptId, attempt]);

  const retry = () => {
    setDetail(null);
    setError("");
    setAttempt((current) => current + 1);
  };

  if (mode === "live" && loading) {
    return (
      <>
        <PageHeader
          title="Loading receipt…"
          description="Loading the stored receipt from the protected API."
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

  const receipt = mode === "live" ? detail : snapshot;

  if (!receipt) {
    return (
      <>
        <PageHeader
          title="Receipt not found"
          description={
            mode === "local-demo"
              ? "This receipt is not in the current demo scenario."
              : "This receipt is not available to the current business."
          }
        />
        <EmptyState
          action={<Link className="button button-secondary" href="/receipts"><ArrowLeft size={16} /> Back to receipts</Link>}
          description={
            mode === "local-demo"
              ? "It may not exist in this scenario, or the scenario may have changed."
              : "It may not exist or may belong to a different business."
          }
          title="No matching receipt"
        />
      </>
    );
  }

  const isFlagged = receipt.status === "Red" || receipt.status === "Grey";
  const detailRecord =
    mode === "live" && detail && detail.id === receipt.id ? detail : null;
  const fdms = detailRecord?.fdms ?? null;

  return (
    <>
      <div className="detail-back-row">
        <Link className="text-link" href="/receipts"><ArrowLeft size={15} /> All receipts</Link>
        <span className="detail-id">
          {mode === "local-demo" ? "DEMO RECORD" : "STORED RECORD"} · {receipt.id.toUpperCase()}
        </span>
      </div>
      <PageHeader
        title={receipt.invoiceNumber}
        description={`${receipt.businessName} · ${receipt.deviceName}`}
        action={<StatusBadge status={receipt.status} />}
      />
      <div className={`receipt-status-card ${isFlagged ? "receipt-status-card-warning" : ""}`}>
        <div className="receipt-status-icon">
          {isFlagged ? <ShieldAlert size={20} /> : <ShieldCheck size={20} />}
        </div>
        <div>
          <strong>
            {mode === "local-demo"
              ? receipt.status === "Simulated"
                ? "Local demo record only"
                : `Sample outcome: ${receipt.status}`
              : `Stored backend status: ${receipt.status}`}
          </strong>
          <p>
            {receipt.validationMessage ??
              (mode === "local-demo"
                ? "This fixture illustrates a sample outcome and does not represent a verified ZIMRA response."
                : "This stored record is not independently verified as a ZIMRA response.")}
          </p>
        </div>
        <span className="receipt-status-chip">{mode === "local-demo" ? "DEMO" : "STORED"}</span>
      </div>
      <div className="detail-grid receipt-detail-grid">
        <section className="panel detail-main-panel">
          <div className="panel-heading">
            <div>
              <div className="eyebrow">RECEIPT SUMMARY</div>
              <h2>{mode === "local-demo" ? "Demo record details" : "Stored record details"}</h2>
            </div>
            <FileText size={20} className="muted-icon" />
          </div>
          <dl className="detail-list detail-list-grid">
            <div><dt>Invoice number</dt><dd className="mono-cell">{receipt.invoiceNumber}</dd></div>
            <div><dt>Issued</dt><dd>{formatDateTime(receipt.issuedAt)}</dd></div>
            <div><dt>Business</dt><dd>{receipt.businessName}</dd></div>
            <div><dt>Fiscal device</dt><dd>{receipt.deviceName}</dd></div>
            <div><dt>Amount</dt><dd className="detail-amount">{formatMoney(receipt.amount, receipt.currency)}</dd></div>
            <div><dt>Record type</dt><dd>{receipt.simulated ? "Locally simulated" : mode === "local-demo" ? "Fixture sample" : "Backend record"}</dd></div>
            {detailRecord && (
              <>
                <div><dt>Fiscal day</dt><dd>#{detailRecord.fiscalDayNumber}</dd></div>
                <div><dt>Receipt counter</dt><dd className="mono-cell">{detailRecord.receiptCounter}</dd></div>
                <div><dt>Global number</dt><dd className="mono-cell">{detailRecord.receiptGlobalNumber}</dd></div>
                <div><dt>Receipt type</dt><dd>{detailRecord.type}</dd></div>
              </>
            )}
          </dl>
          {detailRecord && detailRecord.notes && (
            <div className="detail-note-block">
              <span>Notes</span>
              <p>{detailRecord.notes}</p>
            </div>
          )}
          {detailRecord && detailRecord.buyer && (
            <div className="detail-note-block">
              <span>Buyer</span>
              <pre className="detail-json">
                {JSON.stringify(detailRecord.buyer, null, 2)}
              </pre>
            </div>
          )}
          {detailRecord && detailRecord.creditDebitRef && (
            <div className="detail-note-block">
              <span>Credit / debit reference</span>
              <pre className="detail-json">
                {JSON.stringify(detailRecord.creditDebitRef, null, 2)}
              </pre>
            </div>
          )}
          {mode === "local-demo" && <DemoStatusNote />}
        </section>
        <section className="panel detail-side-panel">
          <div className="panel-heading panel-heading-tight">
            <div>
              <div className="eyebrow">VERIFICATION</div>
              <h2>Fiscal data</h2>
            </div>
          </div>
          <div className="verification-card">
            {mode === "local-demo" && (
              <div className="verification-qr" aria-hidden="true">
                <span className="qr-corner qr-corner-a" />
                <span className="qr-corner qr-corner-b" />
                <span className="qr-corner qr-corner-c" />
                <span className="qr-center">DEMO</span>
              </div>
            )}
            {detailRecord?.qrData ? (
              <>
                <QrCode size={20} />
                <strong>QR data available</strong>
                <p className="qr-data-text">{detailRecord.qrData}</p>
              </>
            ) : (
              <>
                <strong>QR code not available</strong>
                <p>
                  {mode === "local-demo"
                    ? "Real QR data is not available in this demo."
                    : "No QR data was stored for this receipt."}
                </p>
              </>
            )}
          </div>
          <dl className="detail-list">
            <div>
              <dt>Verification code</dt>
              <dd className="mono-cell">{receipt.verificationCode ?? "Not available"}</dd>
            </div>
            <div>
              <dt>FDMS receipt ID</dt>
              <dd>
                {mode === "local-demo"
                  ? "Not submitted"
                  : fdms?.receiptId ?? "Not provided"}
              </dd>
            </div>
            {fdms && (
              <>
                <div><dt>FDMS server date</dt><dd>{fdms.serverDate ? formatDateTime(fdms.serverDate) : "Not recorded"}</dd></div>
                <div><dt>Validation colour</dt><dd>{fdms.validationColor ?? "Not recorded"}</dd></div>
              </>
            )}
          </dl>
          {fdms?.validationErrors && fdms.validationErrors.length > 0 && (
            <div className="detail-note-block">
              <span>Validation errors</span>
              <pre className="detail-json">
                {JSON.stringify(fdms.validationErrors, null, 2)}
              </pre>
            </div>
          )}
        </section>
      </div>

      {detailRecord && (
        <div className="detail-grid receipt-detail-grid">
          <section className="panel detail-activity-panel">
            <div className="panel-heading">
              <div>
                <div className="eyebrow">LINE ITEMS</div>
                <h2>Receipt lines</h2>
              </div>
            </div>
            <div className="table-scroll">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>#</th>
                    <th>Item</th>
                    <th>Qty</th>
                    <th>Total</th>
                    <th>Tax</th>
                  </tr>
                </thead>
                <tbody>
                  {detailRecord.lines.length === 0 ? (
                    <tr>
                      <td className="table-empty-cell" colSpan={5}>
                        No line items were stored for this receipt.
                      </td>
                    </tr>
                  ) : (
                    detailRecord.lines.map((line) => (
                      <tr key={`${line.lineNumber}-${line.name}`}>
                        <td className="muted-cell">{line.lineNumber}</td>
                        <td>
                          <span className="table-primary-link">{line.name}</span>
                          {line.hsCode && (
                            <span className="table-subtle">HS {line.hsCode}</span>
                          )}
                        </td>
                        <td>{line.quantity}</td>
                        <td>{formatMoney(line.total, receipt.currency)}</td>
                        <td className="muted-cell">
                          {line.taxCode ?? "None"}
                          {line.taxPercent !== null ? ` · ${line.taxPercent}%` : ""}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </section>
          <section className="panel detail-side-panel">
            <div className="panel-heading panel-heading-tight">
              <div>
                <div className="eyebrow">TAXES & PAYMENTS</div>
                <h2>Totals</h2>
              </div>
            </div>
            <dl className="detail-list">
              {detailRecord.taxes.length === 0 ? (
                <div><dt>Taxes</dt><dd>No tax rows stored</dd></div>
              ) : (
                detailRecord.taxes.map((tax) => (
                  <div key={`${tax.taxId}-${tax.taxCode ?? "none"}`}>
                    <dt>
                      {tax.taxCode ?? `Tax ${tax.taxId}`}
                      {tax.taxPercent !== null ? ` · ${tax.taxPercent}%` : ""}
                    </dt>
                    <dd>{formatMoney(tax.taxAmount, receipt.currency)}</dd>
                  </div>
                ))
              )}
              {detailRecord.payments.map((payment) => (
                <div key={`${payment.method}-${payment.amount}`}>
                  <dt>Payment · {payment.method}</dt>
                  <dd>{formatMoney(payment.amount, receipt.currency)}</dd>
                </div>
              ))}
            </dl>
          </section>
        </div>
      )}
    </>
  );
}
