"use client";

import { ArrowLeft, FileText, ShieldAlert, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { useDashboard } from "@/components/dashboard-provider";
import { DemoStatusNote, EmptyState, PageHeader, StatusBadge } from "@/components/ui";
import { formatDateTime, formatMoney } from "@/lib/format";

export function ReceiptDetail({ receiptId }: { receiptId: string }) {
  const { data } = useDashboard();
  const receipt = data.receipts.find((candidate) => candidate.id === receiptId);

  if (!receipt) {
    return (
      <>
        <PageHeader title="Receipt not found" description="This receipt is not in the current demo scenario." />
        <EmptyState
          action={<Link className="button button-secondary" href="/receipts"><ArrowLeft size={16} /> Back to receipts</Link>}
          description="It may not exist in this scenario, or the scenario may have changed."
          title="No matching demo receipt"
        />
      </>
    );
  }

  const isFlagged = receipt.status === "Red" || receipt.status === "Grey";

  return (
    <>
      <div className="detail-back-row">
        <Link className="text-link" href="/receipts"><ArrowLeft size={15} /> All receipts</Link>
        <span className="detail-id">DEMO RECORD · {receipt.id.toUpperCase()}</span>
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
            {receipt.status === "Simulated"
              ? "Local demo record only"
              : `Sample outcome: ${receipt.status}`}
          </strong>
          <p>
            {receipt.validationMessage ??
              "This fixture illustrates a sample outcome and does not represent a verified ZIMRA response."}
          </p>
        </div>
        <span className="receipt-status-chip">DEMO</span>
      </div>
      <div className="detail-grid receipt-detail-grid">
        <section className="panel detail-main-panel">
          <div className="panel-heading">
            <div>
              <div className="eyebrow">RECEIPT SUMMARY</div>
              <h2>Demo record details</h2>
            </div>
            <FileText size={20} className="muted-icon" />
          </div>
          <dl className="detail-list detail-list-grid">
            <div><dt>Invoice number</dt><dd className="mono-cell">{receipt.invoiceNumber}</dd></div>
            <div><dt>Issued</dt><dd>{formatDateTime(receipt.issuedAt)}</dd></div>
            <div><dt>Business</dt><dd>{receipt.businessName}</dd></div>
            <div><dt>Fiscal device</dt><dd>{receipt.deviceName}</dd></div>
            <div><dt>Amount</dt><dd className="detail-amount">{formatMoney(receipt.amount, receipt.currency)}</dd></div>
            <div><dt>Record type</dt><dd>{receipt.simulated ? "Locally simulated" : "Fixture sample"}</dd></div>
          </dl>
          <DemoStatusNote />
        </section>
        <section className="panel detail-side-panel">
          <div className="panel-heading panel-heading-tight">
            <div>
              <div className="eyebrow">VERIFICATION</div>
              <h2>Fiscal data</h2>
            </div>
          </div>
          <div className="verification-card">
            <div className="verification-qr" aria-hidden="true">
              <span className="qr-corner qr-corner-a" />
              <span className="qr-corner qr-corner-b" />
              <span className="qr-corner qr-corner-c" />
              <span className="qr-center">DEMO</span>
            </div>
            <strong>QR code not generated</strong>
            <p>Real QR data is not available in this demo.</p>
          </div>
          <dl className="detail-list">
            <div>
              <dt>Verification code</dt>
              <dd className="mono-cell">{receipt.verificationCode ?? "Not available"}</dd>
            </div>
            <div><dt>FDMS receipt ID</dt><dd>Not submitted</dd></div>
          </dl>
        </section>
      </div>
    </>
  );
}
