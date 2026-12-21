"use client";

import {
  AlertTriangle,
  Check,
  Download,
  FileCheck2,
  Plus,
  ShieldCheck,
  Trash2,
  Upload,
} from "lucide-react";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useDashboard } from "@/components/dashboard-provider";
import { EmptyState, MetricCard, PageHeader, ScenarioNote } from "@/components/ui";
import type { TaxClearanceOverview, TaxClearancePeriodSummary } from "@/lib/types";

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

async function readJson(response: Response): Promise<unknown> {
  if (response.status === 204) return null;
  try {
    return await response.json();
  } catch {
    throw new Error("The dashboard returned an invalid response.");
  }
}

const demoOverview: TaxClearanceOverview = {
  as_of: "2026-12-21",
  certificates: [
    {
      id: "demo-cert-1",
      certificate_number: "ITF263-2026-88412",
      tax_year: 2026,
      issued_date: "2026-01-15",
      expiry_date: "2026-12-31",
      verification_code: "ZIMRA-VER-88412",
      status: "active",
      effective_status: "expiring_soon",
      days_until_expiry: 10,
      notes: "Sample ITF263 record in local demo mode.",
      has_document: false,
      document_filename: null,
      created_at: "2026-01-15T08:00:00Z",
    },
  ],
  obligations: [
    {
      id: "demo-ob-1",
      obligation_type: "VAT",
      title: "VAT7 Return — November 2026",
      period_label: "Nov 2026",
      due_date: "2026-12-25",
      status: "pending",
      effective_status: "pending",
      completed_at: null,
      notes: "Sample compliance checklist item.",
      created_at: "2026-12-01T08:00:00Z",
    },
  ],
  warnings: [
    {
      code: "ITF263_EXPIRING_SOON",
      severity: "Warning",
      title: "ITF263 ITF263-2026-88412 expires in 10 day(s)",
      detail:
        "Expires on 2026-12-31. Prepare ZIMRA TaRMS renewal before corporate buyers withhold 30%.",
    },
  ],
};

function certBadgeClass(status: string): string {
  switch (status) {
    case "valid":
      return "badge badge-success";
    case "expiring_soon":
      return "badge badge-warning";
    case "expired":
    case "revoked":
      return "badge badge-danger";
    default:
      return "badge badge-neutral";
  }
}

function obligationBadgeClass(status: string): string {
  switch (status) {
    case "completed":
      return "badge badge-success";
    case "overdue":
      return "badge badge-danger";
    default:
      return "badge badge-warning";
  }
}

export default function TaxClearancePage() {
  const { mode } = useDashboard();
  const [overview, setOverview] = useState<TaxClearanceOverview | null>(
    mode === "local-demo" ? demoOverview : null,
  );
  const [loading, setLoading] = useState(mode === "live");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  // Certificate form
  const [certNumber, setCertNumber] = useState("");
  const [taxYear, setTaxYear] = useState(String(new Date().getFullYear()));
  const [issuedDate, setIssuedDate] = useState("");
  const [expiryDate, setExpiryDate] = useState("");
  const [verificationCode, setVerificationCode] = useState("");
  const [certNotes, setCertNotes] = useState("");
  const [savingCert, setSavingCert] = useState(false);

  // Obligation form
  const [obType, setObType] = useState("VAT");
  const [obTitle, setObTitle] = useState("");
  const [obPeriod, setObPeriod] = useState("");
  const [obDueDate, setObDueDate] = useState("");
  const [savingOb, setSavingOb] = useState(false);

  // Period summary (Stage B)
  const [periodSummary, setPeriodSummary] = useState<TaxClearancePeriodSummary | null>(
    null,
  );
  const [fromDate, setFromDate] = useState(() => {
    const now = new Date();
    return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-01`;
  });
  const [toDate, setToDate] = useState(() => new Date().toISOString().slice(0, 10));

  const fetchOverview = useCallback(async (): Promise<TaxClearanceOverview> => {
    const response = await fetch("/api/tax-clearance", { cache: "no-store" });
    const payload = await readJson(response);
    if (!response.ok) {
      throw new Error(
        errorMessage(payload, "Tax clearance records could not be loaded."),
      );
    }
    return payload as TaxClearanceOverview;
  }, []);

  const fetchSummary = useCallback(
    async (from: string, to: string): Promise<TaxClearancePeriodSummary> => {
      const params = new URLSearchParams({ from_date: from, to_date: to });
      const response = await fetch(
        `/api/tax-clearance/period-summary?${params.toString()}`,
        { cache: "no-store" },
      );
      const payload = await readJson(response);
      if (!response.ok) {
        throw new Error(
          errorMessage(payload, "Period summary could not be loaded."),
        );
      }
      return payload as TaxClearancePeriodSummary;
    },
    [],
  );

  const loadOverview = useCallback(async () => {
    if (mode !== "live") return;
    const data = await fetchOverview();
    setOverview(data);
  }, [fetchOverview, mode]);

  useEffect(() => {
    if (mode !== "live") return;
    let active = true;
    void Promise.all([fetchOverview(), fetchSummary(fromDate, toDate)])
      .then(([data, summary]) => {
        if (!active) return;
        setOverview(data);
        setPeriodSummary(summary);
        setError("");
      })
      .catch((loadErr: unknown) => {
        if (!active) return;
        setError(
          loadErr instanceof Error
            ? loadErr.message
            : "Tax clearance records could not be loaded.",
        );
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [fetchOverview, fetchSummary, fromDate, mode, toDate]);

  async function addCertificate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (mode !== "live") return;
    setSavingCert(true);
    setError("");
    setNotice("");
    try {
      const response = await fetch("/api/tax-clearance/certificates", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          certificateNumber: certNumber,
          taxYear: Number(taxYear),
          issuedDate,
          expiryDate,
          verificationCode: verificationCode || null,
          notes: certNotes || null,
        }),
      });
      const payload = await readJson(response);
      if (!response.ok) {
        throw new Error(errorMessage(payload, "Certificate could not be saved."));
      }
      setCertNumber("");
      setIssuedDate("");
      setExpiryDate("");
      setVerificationCode("");
      setCertNotes("");
      setNotice("ITF263 certificate saved.");
      await loadOverview();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Certificate could not be saved.");
    } finally {
      setSavingCert(false);
    }
  }

  async function revokeCertificate(id: string) {
    if (mode !== "live") return;
    setError("");
    setNotice("");
    try {
      const response = await fetch(
        `/api/tax-clearance/certificates/${encodeURIComponent(id)}`,
        { method: "POST" },
      );
      const payload = await readJson(response);
      if (!response.ok) {
        throw new Error(errorMessage(payload, "Certificate could not be revoked."));
      }
      setNotice("Certificate marked revoked.");
      await loadOverview();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Certificate could not be revoked.",
      );
    }
  }

  async function removeCertificate(id: string) {
    if (mode !== "live") return;
    setError("");
    setNotice("");
    try {
      const response = await fetch(
        `/api/tax-clearance/certificates/${encodeURIComponent(id)}`,
        { method: "DELETE" },
      );
      const payload = await readJson(response);
      if (!response.ok) {
        throw new Error(errorMessage(payload, "Certificate could not be deleted."));
      }
      setNotice("Certificate deleted.");
      await loadOverview();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Certificate could not be deleted.",
      );
    }
  }

  async function uploadDocument(certificateId: string, file: File | null) {
    if (mode !== "live" || !file) return;
    setError("");
    setNotice("");
    try {
      const formData = new FormData();
      formData.append("file", file);
      const response = await fetch(
        `/api/tax-clearance/certificates/${encodeURIComponent(certificateId)}/document`,
        { method: "POST", body: formData },
      );
      const payload = await readJson(response);
      if (!response.ok) {
        throw new Error(errorMessage(payload, "PDF upload failed."));
      }
      setNotice("ITF263 PDF attached.");
      await loadOverview();
    } catch (err) {
      setError(err instanceof Error ? err.message : "PDF upload failed.");
    }
  }

  async function addObligation(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (mode !== "live") return;
    setSavingOb(true);
    setError("");
    setNotice("");
    try {
      const response = await fetch("/api/tax-clearance/obligations", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          obligationType: obType,
          title: obTitle,
          periodLabel: obPeriod,
          dueDate: obDueDate,
        }),
      });
      const payload = await readJson(response);
      if (!response.ok) {
        throw new Error(errorMessage(payload, "Obligation could not be saved."));
      }
      setObTitle("");
      setObPeriod("");
      setObDueDate("");
      setNotice("Compliance obligation added.");
      await loadOverview();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Obligation could not be saved.");
    } finally {
      setSavingOb(false);
    }
  }

  async function completeObligation(id: string) {
    if (mode !== "live") return;
    setError("");
    setNotice("");
    try {
      const response = await fetch(
        `/api/tax-clearance/obligations/${encodeURIComponent(id)}`,
        { method: "POST" },
      );
      const payload = await readJson(response);
      if (!response.ok) {
        throw new Error(errorMessage(payload, "Obligation could not be completed."));
      }
      setNotice("Compliance obligation marked completed.");
      await loadOverview();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Obligation could not be completed.",
      );
    }
  }

  async function removeObligation(id: string) {
    if (mode !== "live") return;
    setError("");
    setNotice("");
    try {
      const response = await fetch(
        `/api/tax-clearance/obligations/${encodeURIComponent(id)}`,
        { method: "DELETE" },
      );
      const payload = await readJson(response);
      if (!response.ok) {
        throw new Error(errorMessage(payload, "Obligation could not be deleted."));
      }
      setNotice("Compliance obligation deleted.");
      await loadOverview();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Obligation could not be deleted.",
      );
    }
  }

  const certs = overview?.certificates ?? [];
  const obligations = overview?.obligations ?? [];
  const warnings = overview?.warnings ?? [];
  const activeCert = certs.find(
    (c) => c.effective_status === "valid" || c.effective_status === "expiring_soon",
  );
  const pendingObligations = obligations.filter(
    (o) => o.effective_status !== "completed",
  ).length;

  return (
    <>
      <PageHeader
        eyebrow="MODULE 2 · TAX CLEARANCE"
        title="Tax clearance & ITF263"
        description="Track ZIMRA ITF263 certificates, expiry warnings, and recurring tax compliance obligations."
      />

      {error && (
        <div className="form-error" role="alert">
          {error}
        </div>
      )}
      {notice && (
        <div className="inline-hint" role="status">
          <Check size={16} />
          <span>{notice}</span>
        </div>
      )}

      <section aria-label="Tax clearance metrics" className="metrics-grid metrics-grid-three">
        <MetricCard
          detail={activeCert ? `Expires ${activeCert.expiry_date}` : "Add current ITF263"}
          icon={<FileCheck2 size={19} />}
          label="ITF263 standing"
          tone={
            activeCert?.effective_status === "valid" ? "green" : "amber"
          }
          value={
            activeCert
              ? `${activeCert.days_until_expiry}d left`
              : "Not on file"
          }
        />
        <MetricCard
          detail="Active & historical records"
          icon={<ShieldCheck size={19} />}
          label="Stored certificates"
          tone="blue"
          value={String(certs.length).padStart(2, "0")}
        />
        <MetricCard
          detail="Pending or overdue items"
          icon={<AlertTriangle size={19} />}
          label="Open obligations"
          tone={warnings.length > 0 ? "amber" : "green"}
          value={String(pendingObligations).padStart(2, "0")}
        />
      </section>

      {warnings.length > 0 && (
        <section className="panel directory-panel">
          <div className="panel-heading">
            <div>
              <div className="eyebrow">COMPLIANCE ALERTS</div>
              <h2>Active warnings</h2>
            </div>
          </div>
          <div className="stack-list">
            {warnings.map((warning) => (
              <div className="inline-hint" key={warning.code}>
                <AlertTriangle size={16} />
                <span>
                  <strong>{warning.title}:</strong> {warning.detail}
                </span>
              </div>
            ))}
          </div>
        </section>
      )}

      <section className="panel directory-panel">
        <div className="panel-heading">
          <div>
            <div className="eyebrow">ITF263 VAULT</div>
            <h2>Tax clearance certificates</h2>
          </div>
        </div>

        {mode === "live" && (
          <form className="form-grid" onSubmit={(e) => void addCertificate(e)}>
            <label className="form-field">
              <span>Certificate number *</span>
              <input
                onChange={(e) => setCertNumber(e.target.value)}
                placeholder="e.g. ITF263-2026-001"
                required
                value={certNumber}
              />
            </label>
            <label className="form-field">
              <span>Tax year *</span>
              <input
                max={2100}
                min={2020}
                onChange={(e) => setTaxYear(e.target.value)}
                required
                type="number"
                value={taxYear}
              />
            </label>
            <label className="form-field">
              <span>Issued date *</span>
              <input
                onChange={(e) => setIssuedDate(e.target.value)}
                required
                type="date"
                value={issuedDate}
              />
            </label>
            <label className="form-field">
              <span>Expiry date *</span>
              <input
                onChange={(e) => setExpiryDate(e.target.value)}
                required
                type="date"
                value={expiryDate}
              />
            </label>
            <label className="form-field">
              <span>ZIMRA verification code</span>
              <input
                onChange={(e) => setVerificationCode(e.target.value)}
                placeholder="Optional TaRMS ref"
                value={verificationCode}
              />
            </label>
            <label className="form-field">
              <span>Notes</span>
              <input
                onChange={(e) => setCertNotes(e.target.value)}
                placeholder="Optional notes"
                value={certNotes}
              />
            </label>
            <div className="form-actions">
              <button className="button button-primary" disabled={savingCert} type="submit">
                <Plus size={16} />
                {savingCert ? "Saving…" : "Add ITF263 certificate"}
              </button>
            </div>
          </form>
        )}

        {loading ? (
          <p className="muted-cell">Loading certificates…</p>
        ) : certs.length === 0 ? (
          <EmptyState
            description="Record your current ZIMRA ITF263 certificate to track expiry and prevent 30% withholding tax."
            title="No certificates recorded"
          />
        ) : (
          <div className="table-scroll">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Certificate</th>
                  <th>Tax year</th>
                  <th>Issued</th>
                  <th>Expires</th>
                  <th>Status</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {certs.map((cert) => (
                  <tr key={cert.id}>
                    <td>
                      <div className="table-main-cell">{cert.certificate_number}</div>
                      {cert.verification_code && (
                        <div className="table-sub-cell mono-cell">
                          Ref: {cert.verification_code}
                        </div>
                      )}
                    </td>
                    <td>{cert.tax_year}</td>
                    <td className="muted-cell">{cert.issued_date}</td>
                    <td className="muted-cell">{cert.expiry_date}</td>
                    <td>
                      <span className={certBadgeClass(cert.effective_status)}>
                        {cert.effective_status.replace("_", " ")}
                      </span>
                    </td>
                    <td>
                      {mode === "live" ? (
                        <div className="detail-action-row">
                          <label className="button button-table button-secondary">
                            <Upload size={13} />
                            <span>{cert.has_document ? "Replace PDF" : "Upload PDF"}</span>
                            <input
                              accept="application/pdf,.pdf"
                              hidden
                              onChange={(e) => {
                                const file = e.target.files?.[0] ?? null;
                                e.target.value = "";
                                void uploadDocument(cert.id, file);
                              }}
                              type="file"
                            />
                          </label>
                          {cert.has_document && (
                            <a
                              className="button button-table button-secondary"
                              href={`/api/tax-clearance/certificates/${encodeURIComponent(cert.id)}/document`}
                            >
                              <Download size={13} /> PDF
                            </a>
                          )}
                          {cert.status === "active" && (
                            <button
                              className="button button-table button-secondary"
                              onClick={() => void revokeCertificate(cert.id)}
                              type="button"
                            >
                              Revoke
                            </button>
                          )}
                          <button
                            aria-label={`Delete ${cert.certificate_number}`}
                            className="button button-table button-danger-quiet"
                            onClick={() => void removeCertificate(cert.id)}
                            type="button"
                          >
                            <Trash2 size={14} />
                          </button>
                        </div>
                      ) : (
                        <span className="muted-cell">Demo</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="panel directory-panel">
        <div className="panel-heading">
          <div>
            <div className="eyebrow">COMPLIANCE CHECKLIST</div>
            <h2>Tax obligations</h2>
          </div>
        </div>

        {mode === "live" && (
          <form className="form-grid" onSubmit={(e) => void addObligation(e)}>
            <label className="form-field">
              <span>Type *</span>
              <select onChange={(e) => setObType(e.target.value)} value={obType}>
                <option value="VAT">VAT</option>
                <option value="PAYE">PAYE</option>
                <option value="QPD">QPD</option>
                <option value="ITF263_RENEWAL">ITF263 Renewal</option>
                <option value="INCOME_TAX">Income Tax</option>
                <option value="OTHER">Other</option>
              </select>
            </label>
            <label className="form-field">
              <span>Title *</span>
              <input
                onChange={(e) => setObTitle(e.target.value)}
                placeholder="e.g. Monthly VAT7 Return"
                required
                value={obTitle}
              />
            </label>
            <label className="form-field">
              <span>Period *</span>
              <input
                onChange={(e) => setObPeriod(e.target.value)}
                placeholder="e.g. Dec 2026"
                required
                value={obPeriod}
              />
            </label>
            <label className="form-field">
              <span>Due date *</span>
              <input
                onChange={(e) => setObDueDate(e.target.value)}
                required
                type="date"
                value={obDueDate}
              />
            </label>
            <div className="form-actions">
              <button className="button button-primary" disabled={savingOb} type="submit">
                <Plus size={16} />
                {savingOb ? "Saving…" : "Add obligation"}
              </button>
            </div>
          </form>
        )}

        {loading ? (
          <p className="muted-cell">Loading obligations…</p>
        ) : obligations.length === 0 ? (
          <EmptyState
            description="Add VAT, PAYE, QPD, or ITF263 renewal deadlines to keep your tax clearance standing current."
            title="No compliance obligations recorded"
          />
        ) : (
          <div className="table-scroll">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Obligation</th>
                  <th>Type</th>
                  <th>Period</th>
                  <th>Due date</th>
                  <th>Status</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {obligations.map((ob) => (
                  <tr key={ob.id}>
                    <td className="table-main-cell">{ob.title}</td>
                    <td>{ob.obligation_type}</td>
                    <td>{ob.period_label}</td>
                    <td className="muted-cell">{ob.due_date}</td>
                    <td>
                      <span className={obligationBadgeClass(ob.effective_status)}>
                        {ob.effective_status}
                      </span>
                    </td>
                    <td>
                      {mode === "live" ? (
                        <div className="detail-action-row">
                          {ob.status !== "completed" && (
                            <button
                              className="button button-table button-secondary"
                              onClick={() => void completeObligation(ob.id)}
                              type="button"
                            >
                              <Check size={14} /> Mark complete
                            </button>
                          )}
                          <button
                            aria-label={`Delete ${ob.title}`}
                            className="button button-table button-danger-quiet"
                            onClick={() => void removeObligation(ob.id)}
                            type="button"
                          >
                            <Trash2 size={14} />
                          </button>
                        </div>
                      ) : (
                        <span className="muted-cell">Demo</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {mode === "live" && (
        <section className="panel directory-panel">
          <div className="panel-heading">
            <div>
              <div className="eyebrow">TARMS RETURN PREP · PROVISIONAL</div>
              <h2>Period sales &amp; tax summary</h2>
            </div>
            <span className="table-caption">
              Aggregated from stored receipts (not ZIMRA-verified)
            </span>
          </div>
          <div className="form-grid">
            <label className="form-field">
              <span>From date</span>
              <input
                onChange={(e) => setFromDate(e.target.value)}
                type="date"
                value={fromDate}
              />
            </label>
            <label className="form-field">
              <span>To date</span>
              <input
                onChange={(e) => setToDate(e.target.value)}
                type="date"
                value={toDate}
              />
            </label>
          </div>
          {!periodSummary || periodSummary.currencies.length === 0 ? (
            <EmptyState
              description="No receipts recorded in this date range."
              title="No period activity"
            />
          ) : (
            <div className="table-scroll">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Currency</th>
                    <th>Total receipts</th>
                    <th>Queued</th>
                    <th>Accepted</th>
                    <th>Gross sales</th>
                  </tr>
                </thead>
                <tbody>
                  {periodSummary.currencies.map((row) => (
                    <tr key={row.currency}>
                      <td className="table-main-cell">{row.currency}</td>
                      <td>{row.receipt_count}</td>
                      <td>{row.queued_count}</td>
                      <td>{row.accepted_count}</td>
                      <td className="amount-cell">
                        {row.currency} {row.gross_sales}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      <ScenarioNote>
        Module 2 (Tax Clearance) tracks ITF263 certificates, PDF uploads,
        compliance deadlines, and provisional sales/tax summaries locally. It
        does not file returns or request certificates from ZIMRA TaRMS.
      </ScenarioNote>
    </>
  );
}
