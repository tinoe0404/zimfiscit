"use client";

import { ArrowRight, BellRing, Check, CircleCheck } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { useDashboard } from "@/components/dashboard-provider";
import {
  EmptyState,
  PageHeader,
  ScenarioNote,
  SeverityIcon,
  StatusBadge,
} from "@/components/ui";
import { formatDateTime } from "@/lib/format";
import type { AlertStatus } from "@/lib/types";

const alertStatuses: AlertStatus[] = ["Open", "Acknowledged", "Resolved"];

function getAlertDestination(title: string) {
  const normalizedTitle = title.toLowerCase();
  if (normalizedTitle.includes("receipt")) return "/receipts";
  if (normalizedTitle.includes("fiscal day")) return "/fiscal-days";
  if (normalizedTitle.includes("device") || normalizedTitle.includes("certificate")) {
    return "/devices";
  }
  return "/alerts";
}

export default function AlertsPage() {
  const { data, mode, updateAlert, hasMoreAlerts, loadMoreAlerts } =
    useDashboard();
  const [filter, setFilter] = useState<AlertStatus | "All">("All");
  const [busyAlert, setBusyAlert] = useState<string | null>(null);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState("");
  const visibleAlerts = data.alerts.filter(
    (alert) => filter === "All" || alert.status === filter,
  );
  const openCount = data.alerts.filter((alert) => alert.status === "Open").length;

  async function loadMore() {
    setLoadingMore(true);
    setError("");
    try {
      await loadMoreAlerts();
    } catch (actionError) {
      setError(
        actionError instanceof Error
          ? actionError.message
          : "More alerts could not be loaded.",
      );
    } finally {
      setLoadingMore(false);
    }
  }

  async function changeStatus(alertId: string, status: AlertStatus) {
    setBusyAlert(alertId);
    setError("");
    try {
      await updateAlert(alertId, status);
    } catch (actionError) {
      setError(
        actionError instanceof Error
          ? actionError.message
          : "The demo alert could not be updated.",
      );
    } finally {
      setBusyAlert(null);
    }
  }

  return (
    <>
      <PageHeader
        eyebrow="OPERATIONS INBOX"
        title="Alerts"
        description={
          mode === "local-demo"
            ? "Understand what needs attention and what to do next."
            : "Review generated alerts and acknowledge or resolve them."
        }
        action={
          <div className="alert-count-card">
            <BellRing size={17} />
            <strong>{openCount}</strong>
            <span>open</span>
          </div>
        }
      />
      {error && <div className="form-error" role="alert">{error}</div>}
      <section className="panel alerts-directory">
        <div className="list-toolbar">
          <div className="filter-tabs" aria-label="Filter alerts">
            {(["All", ...alertStatuses] as const).map((status) => (
              <button
                aria-pressed={filter === status}
                className={`filter-tab ${filter === status ? "filter-tab-active" : ""}`}
                key={status}
                onClick={() => setFilter(status)}
                type="button"
              >
                {status}
                {status === "Open" && <span className="filter-tab-count">{openCount}</span>}
              </button>
            ))}
          </div>
          <span className="result-count">{visibleAlerts.length} alerts</span>
        </div>
        {visibleAlerts.length === 0 ? (
          <EmptyState
            description={
              filter === "All"
                ? mode === "local-demo"
                  ? "There are no alerts in this scenario."
                  : "There are no stored alerts for this business."
                : `There are no ${filter.toLowerCase()} alerts right now.`
            }
            title="Nothing to review"
          />
        ) : (
          <div className="alert-list">
            {visibleAlerts.map((alert) => (
              <article className={`alert-card alert-card-${alert.severity.toLowerCase()}`} key={alert.id}>
                <div className={`alert-severity-icon severity-${alert.severity.toLowerCase()}`}>
                  <SeverityIcon severity={alert.severity} />
                </div>
                <div className="alert-card-content">
                  <div className="alert-card-topline">
                    <StatusBadge status={alert.severity} />
                    <StatusBadge status={alert.status} />
                    <time>{formatDateTime(alert.createdAt)}</time>
                  </div>
                  <h2>{alert.title}</h2>
                  <p>{alert.description}</p>
                  <div className="alert-resource-line">
                    <span>Affected resource</span>
                    <strong>{alert.resourceName}</strong>
                  </div>
                  <div className="alert-card-actions">
                    <Link
                      className="text-link"
                      href={getAlertDestination(alert.title)}
                    >
                      {alert.actionLabel} <ArrowRight size={14} />
                    </Link>
                    {alert.status === "Open" && (
                      <button
                        className="button button-table button-secondary"
                        disabled={busyAlert === alert.id}
                        onClick={() => void changeStatus(alert.id, "Acknowledged")}
                        type="button"
                      >
                        <Check size={14} /> Acknowledge
                      </button>
                    )}
                    {alert.status === "Acknowledged" && (
                      <button
                        className="button button-table button-secondary"
                        disabled={busyAlert === alert.id}
                        onClick={() => void changeStatus(alert.id, "Resolved")}
                        type="button"
                      >
                        <CircleCheck size={14} /> Mark resolved
                      </button>
                    )}
                  </div>
                </div>
              </article>
            ))}
          </div>
        )}
      </section>
      {mode === "live" && hasMoreAlerts && (
        <div className="load-more-row">
          <button
            className="button button-secondary"
            disabled={loadingMore}
            onClick={() => void loadMore()}
            type="button"
          >
            {loadingMore ? "Loading more…" : "Load more alerts"}
          </button>
        </div>
      )}
      <ScenarioNote>
        {mode === "local-demo"
          ? "Alert states and recommended actions are mock workflow examples, not live monitoring."
          : "Alerts are generated from stored backend conditions. Device connectivity and ZIMRA status are not monitored here."}
      </ScenarioNote>
    </>
  );
}
