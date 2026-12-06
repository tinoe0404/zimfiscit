import {
  ArrowDownRight,
  ArrowUpRight,
  Check,
  CircleAlert,
  Info,
  OctagonAlert,
  ShieldCheck,
} from "lucide-react";
import type { ReactNode } from "react";
import type {
  AlertSeverity,
  AlertStatus,
  DeviceStatus,
  FiscalDayStatus,
  ReceiptStatus,
} from "@/lib/types";

export function PageHeader({
  eyebrow,
  title,
  description,
  action,
}: {
  eyebrow?: string;
  title: string;
  description?: string;
  action?: ReactNode;
}) {
  return (
    <div className="section-heading">
      <div>
        {eyebrow && <div className="eyebrow">{eyebrow}</div>}
        <h1>{title}</h1>
        {description && <p>{description}</p>}
      </div>
      {action && <div className="section-heading-action">{action}</div>}
    </div>
  );
}

export function StatusBadge({
  status,
}: {
  status:
    | DeviceStatus
    | FiscalDayStatus
    | ReceiptStatus
    | AlertSeverity
    | AlertStatus
    | "Active"
    | "Pending"
    | "Linked";
}) {
  const normalized = status.toLowerCase().replaceAll(" ", "-");
  return (
    <span className={`status-badge badge-${normalized}`}>
      <span className="badge-dot" />
      {status}
    </span>
  );
}

export function MetricCard({
  label,
  value,
  detail,
  trend,
  icon,
  tone = "green",
}: {
  label: string;
  value: string;
  detail: string;
  trend?: "up" | "down";
  icon: ReactNode;
  tone?: "green" | "blue" | "amber" | "violet";
}) {
  return (
    <article className="metric-card">
      <div className={`metric-icon metric-icon-${tone}`}>{icon}</div>
      <div className="metric-label">{label}</div>
      <div className="metric-value">{value}</div>
      <div className="metric-detail">
        {trend === "up" ? (
          <ArrowUpRight aria-hidden="true" className="trend-up" size={15} />
        ) : trend === "down" ? (
          <ArrowDownRight aria-hidden="true" className="trend-down" size={15} />
        ) : null}
        {detail}
      </div>
    </article>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="empty-state">
      <div className="empty-state-icon">
        <CircleAlert size={22} />
      </div>
      <h3>{title}</h3>
      <p>{description}</p>
      {action}
    </div>
  );
}

export function ScenarioNote({ children }: { children: ReactNode }) {
  return (
    <div className="scenario-note">
      <Info size={15} />
      <span>{children}</span>
    </div>
  );
}

export function DemoStatusNote() {
  return (
    <div className="demo-status-note">
      <ShieldCheck size={15} />
      <span>Demo-only status. Not verified against ZIMRA.</span>
    </div>
  );
}

export function SeverityIcon({ severity }: { severity: AlertSeverity }) {
  if (severity === "Critical") {
    return <OctagonAlert aria-hidden="true" size={17} />;
  }
  if (severity === "Warning") {
    return <CircleAlert aria-hidden="true" size={17} />;
  }
  return <Check aria-hidden="true" size={17} />;
}
