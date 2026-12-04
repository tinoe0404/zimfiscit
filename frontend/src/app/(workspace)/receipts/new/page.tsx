"use client";

import { ArrowLeft, ArrowRight, CircleAlert, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { useDashboard } from "@/components/dashboard-provider";
import { PageHeader, ScenarioNote } from "@/components/ui";

export default function NewReceiptPage() {
  const router = useRouter();
  const { data, submitReceipt } = useDashboard();
  const [invoiceNumber, setInvoiceNumber] = useState("");
  const business = data.business;
  const [deviceId, setDeviceId] = useState(
    data.devices.find((device) => device.businessId === business.id)?.id ?? "",
  );
  const [amount, setAmount] = useState("");
  const [currency, setCurrency] = useState<"USD" | "ZWG">("USD");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  const availableDevices = data.devices.filter(
    (device) => device.businessId === business.id,
  );

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const parsedAmount = Number(amount);
    if (
      !invoiceNumber.trim() ||
      !deviceId ||
      !Number.isFinite(parsedAmount) ||
      parsedAmount <= 0
    ) {
      setError("Enter an invoice number, select a demo device, and use an amount greater than zero.");
      return;
    }
    setSaving(true);
    setError("");
    try {
      await submitReceipt({
        invoiceNumber: invoiceNumber.trim(),
        deviceId,
        amount: parsedAmount,
        currency,
      });
      router.push("/receipts");
    } catch (actionError) {
      setError(
        actionError instanceof Error
          ? actionError.message
          : "The simulated receipt could not be created.",
      );
    } finally {
      setSaving(false);
    }
  }

  return (
    <>
      <div className="detail-back-row">
        <Link className="text-link" href="/receipts"><ArrowLeft size={15} /> All receipts</Link>
        <span className="detail-id">LOCAL SIMULATION</span>
      </div>
      <PageHeader
        eyebrow="RECEIPT WORKFLOW · DEMO"
        title="Create a demo receipt"
        description="See how a POS submission could appear. This form does not create a fiscal receipt."
      />
      <div className="form-page-layout">
        <form className="panel form-panel" onSubmit={onSubmit}>
          <div className="form-panel-heading">
            <div className="form-panel-icon"><ShieldCheck size={19} /></div>
            <div>
              <h2>Receipt details</h2>
              <p>All values stay in this browser session.</p>
            </div>
          </div>
          <label className="form-field">
            <span>Invoice number <span className="required-mark">*</span></span>
            <input
              onChange={(event) => setInvoiceNumber(event.target.value)}
              placeholder="e.g. DEMO-INV-001"
              required
              value={invoiceNumber}
            />
          </label>
          <div className="form-two-columns">
            <div className="form-field">
              <span>Business account</span>
              <input aria-readonly="true" readOnly value={business?.name ?? "Unavailable"} />
            </div>
            <label className="form-field">
              <span>Fiscal device <span className="required-mark">*</span></span>
              <select
                onChange={(event) => setDeviceId(event.target.value)}
                required
                value={deviceId}
              >
                <option value="">Select a demo device</option>
                {availableDevices.map((device) => (
                  <option key={device.id} value={device.id}>{device.name}</option>
                ))}
              </select>
            </label>
          </div>
          <div className="form-two-columns">
            <label className="form-field">
              <span>Receipt total <span className="required-mark">*</span></span>
              <div className="amount-input">
                <span>{currency}</span>
                <input
                  inputMode="decimal"
                  min="0.01"
                  onChange={(event) => setAmount(event.target.value)}
                  placeholder="0.00"
                  required
                  step="0.01"
                  type="number"
                  value={amount}
                />
              </div>
            </label>
            <label className="form-field">
              <span>Currency</span>
              <select
                onChange={(event) => setCurrency(event.target.value as "USD" | "ZWG")}
                value={currency}
              >
                <option value="USD">USD · US Dollar</option>
                <option value="ZWG">ZWG · Zimbabwe Gold</option>
              </select>
            </label>
          </div>
          <ScenarioNote>
            This demo creates a local record marked <strong>Simulated</strong>.
            It is not signed, submitted, or printable as a fiscal receipt.
          </ScenarioNote>
          {error && <div className="form-error" role="alert">{error}</div>}
          <div className="form-actions">
            <Link className="button button-secondary" href="/receipts">
              Cancel
            </Link>
            <button className="button button-primary" disabled={saving || data.devices.length === 0} type="submit">
              {saving ? "Creating demo record…" : "Create demo record"}
              <ArrowRight size={16} />
            </button>
          </div>
          {data.devices.length === 0 && (
            <div className="form-error form-inline-error" role="status">
              <CircleAlert size={16} />
              Add a demo device before creating a receipt.
            </div>
          )}
        </form>
        <aside className="form-aside">
          <div className="form-aside-icon"><CircleAlert size={19} /></div>
          <h3>Not a live fiscal receipt</h3>
          <p>
            The real receipt flow requires validated line items, tax and payment
            details, an open fiscal day, and verified signing behavior. This
            lightweight form only demonstrates the dashboard interaction.
          </p>
        </aside>
      </div>
    </>
  );
}
