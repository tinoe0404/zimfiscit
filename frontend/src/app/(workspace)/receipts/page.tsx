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
  "Stored",
  "Green",
  "Queued",
  "Signed",
  "Submitting",
  "Failed",
] as const;

export default function ReceiptsPage() {
  const { data, mode, hasMoreReceipts, loadMoreReceipts } = useDashboard();
  const [query, setQuery] = useState("");
  const [status, setStatus] =
    useState<(typeof receiptStatuses)[number]>("All statuses");
  const [loadingMore, setLoadingMore] = useState(false);
  const [pageError, setPageError] = useState("");

  async function loadMore() {
    setLoadingMore(true);
    setPageError("");
    try {
      await loadMoreReceipts();
    } catch (error) {
      setPageError(
        error instanceof Error ? error.message : "More receipts could not be loaded.",
      );
    } finally {
      setLoadingMore(false);
    }
  }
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
        description={
          mode === "local-demo"
            ? "Inspect receipt outcomes and understand what needs attention."
            : "Review the latest stored receipt records and validation colors."
        }
        action={
          <Link className="button button-primary" href="/receipts/new">
            <Plus size={17} />
            {mode === "local-demo" ? "Create demo receipt" : "Queue receipt"}
          </Link>
        }
      />
      {flagged > 0 && (
        <div className="notice-card notice-card-warning">
          <span className="notice-symbol">!</span>
          <div>
            <strong>{flagged} receipt{flagged === 1 ? "" : "s"} need attention</strong>
            <p>
              {mode === "local-demo"
                ? "Red and Grey outcomes are examples only. Review the rule explanation before taking action."
                : "Red and Grey are stored validation colors; they are not proof of a verified ZIMRA response."}
            </p>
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
            action={mode === "local-demo" ? (
              <Link className="button button-secondary" href="/receipts/new">
                Create a demo receipt
              </Link>
            ) : undefined}
            description={
              data.receipts.length === 0
                ? mode === "local-demo"
                  ? "There are no demo receipts in this scenario."
                  : "No receipts are stored for this business."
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
      {pageError && (
        <div className="form-error" role="alert">
          {pageError}
        </div>
      )}
      {mode === "live" && hasMoreReceipts && (
        <div className="load-more-row">
          <button
            className="button button-secondary"
            disabled={loadingMore}
            onClick={() => void loadMore()}
            type="button"
          >
            {loadingMore ? "Loading more…" : "Load more receipts"}
          </button>
        </div>
      )}
      <div className="inline-hint">
        {mode === "local-demo"
          ? "All receipt records and validation outcomes shown here are fixtures or local simulations; none represent a verified FDMS response."
          : "Receipt status and validation colors are stored backend values and do not by themselves establish verified fiscal acceptance."}
      </div>
    </>
  );
}
