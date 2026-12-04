"use client";

import { ArrowRight, Plus, Search } from "lucide-react";
import Link from "next/link";
import { useMemo, useState } from "react";
import { EmptyState, PageHeader, StatusBadge } from "@/components/ui";
import { useDashboard } from "@/components/dashboard-provider";
import { formatDateTime, formatMoney } from "@/lib/format";

const receiptStatuses = [
  "All statuses",
  "Accepted",
  "Yellow",
  "Red",
  "Grey",
  "Simulated",
] as const;

export default function ReceiptsPage() {
  const { data } = useDashboard();
  const [query, setQuery] = useState("");
  const [status, setStatus] =
    useState<(typeof receiptStatuses)[number]>("All statuses");
  const filtered = useMemo(
    () =>
      data.receipts.filter((receipt) => {
        const matchesText =
          `${receipt.invoiceNumber} ${receipt.businessName} ${receipt.deviceName}`
            .toLowerCase()
            .includes(query.toLowerCase());
        return (
          matchesText &&
          (status === "All statuses" || receipt.status === status)
        );
      }),
    [data.receipts, query, status],
  );
  const flagged = data.receipts.filter((receipt) =>
    ["Red", "Grey"].includes(receipt.status),
  ).length;

  return (
    <>
      <PageHeader
        eyebrow="RECEIPT ACTIVITY"
        title="Receipts"
        description="Inspect receipt outcomes and understand what needs attention."
        action={
          <Link className="button button-primary" href="/receipts/new">
            <Plus size={17} />
            Create demo receipt
          </Link>
        }
      />
      {flagged > 0 && (
        <div className="notice-card notice-card-warning">
          <span className="notice-symbol">!</span>
          <div>
            <strong>{flagged} demo receipt{flagged === 1 ? "" : "s"} need attention</strong>
            <p>Red and Grey outcomes are examples only. Review the rule explanation before taking action.</p>
          </div>
        </div>
      )}
      <section className="panel directory-panel">
        <div className="list-toolbar list-toolbar-wrap">
          <div className="search-field">
            <Search aria-hidden="true" size={17} />
            <input
              aria-label="Search receipts"
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search invoice, business, or device"
              value={query}
            />
          </div>
          <label className="filter-select">
            <span className="sr-only">Filter by receipt status</span>
            <select
              onChange={(event) =>
                setStatus(event.target.value as (typeof receiptStatuses)[number])
              }
              value={status}
            >
              {receiptStatuses.map((option) => (
                <option key={option}>{option}</option>
              ))}
            </select>
          </label>
          <span className="result-count">
            {filtered.length} {filtered.length === 1 ? "receipt" : "receipts"}
          </span>
        </div>
        {filtered.length === 0 ? (
          <EmptyState
            action={
              <Link className="button button-secondary" href="/receipts/new">
                Create a demo receipt
              </Link>
            }
            description={
              data.receipts.length === 0
                ? "There are no demo receipts in this scenario."
                : "No receipts match those filters. Try changing the search or status."
            }
            title="No receipts found"
          />
        ) : (
          <div className="table-scroll">
            <table className="data-table receipts-table">
              <thead>
                <tr>
                  <th>Invoice number</th>
                  <th>Business / device</th>
                  <th>Issued</th>
                  <th>Amount</th>
                  <th>Outcome</th>
                  <th aria-label="Actions" />
                </tr>
              </thead>
              <tbody>
                {filtered.map((receipt) => (
                  <tr key={receipt.id}>
                    <td>
                      <Link className="table-primary-link" href={`/receipts/${receipt.id}`}>
                        {receipt.invoiceNumber}
                      </Link>
                      {receipt.simulated && <span className="demo-row-label">DEMO</span>}
                    </td>
                    <td>
                      <div className="table-main-cell">{receipt.businessName}</div>
                      <div className="table-sub-cell">{receipt.deviceName}</div>
                    </td>
                    <td className="muted-cell">{formatDateTime(receipt.issuedAt)}</td>
                    <td className="amount-cell">{formatMoney(receipt.amount, receipt.currency)}</td>
                    <td><StatusBadge status={receipt.status} /></td>
                    <td>
                      <Link
                        aria-label={`View receipt ${receipt.invoiceNumber}`}
                        className="icon-link"
                        href={`/receipts/${receipt.id}`}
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
        All receipt records and validation outcomes shown here are fixtures or
        local simulations; none represent a verified FDMS response.
      </div>
    </>
  );
}
