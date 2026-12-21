"use client";

import {
  Activity,
  AlertTriangle,
  Building2,
  CalendarDays,
  ChevronDown,
  FileCheck2,
  LayoutDashboard,
  LogOut,
  Menu,
  ReceiptText,
  Settings2,
  ShieldCheck,
  X,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Suspense, useState } from "react";
import { useDashboard } from "@/components/dashboard-provider";
import type { DemoScenario } from "@/lib/types";
import { signOutFromWorkspace } from "@/app/sign-out/actions";

const navigation = [
  { href: "/dashboard", label: "Overview", icon: LayoutDashboard },
  { href: "/businesses", label: "Business", icon: Building2 },
  { href: "/devices", label: "Devices", icon: Activity },
  { href: "/receipts", label: "Receipts", icon: ReceiptText },
  { href: "/fiscal-days", label: "Fiscal days", icon: CalendarDays },
  { href: "/alerts", label: "Alerts", icon: AlertTriangle, badge: true },
  { href: "/tax-clearance", label: "Tax clearance", icon: FileCheck2 },
];

const pageTitles: Record<string, string> = {
  "/dashboard": "Overview",
  "/businesses": "Business profile",
  "/devices": "Devices",
  "/devices/new": "Add a device",
  "/receipts": "Receipts",
  "/receipts/new": "Create a demo receipt",
  "/fiscal-days": "Fiscal days",
  "/alerts": "Alerts",
  "/tax-clearance": "Tax clearance",
  "/settings": "Settings",
};

function isActive(pathname: string, href: string) {
  return pathname === href || pathname.startsWith(`${href}/`);
}

export function AppShell({
  children,
  canSignOut,
  identityLabel,
  userName,
}: {
  children: React.ReactNode;
  canSignOut: boolean;
  identityLabel: string;
  userName: string;
}) {
  return (
    <Suspense fallback={<div aria-label="Loading workspace" className="app-loading-shell" />}>
      <AppShellContent
        canSignOut={canSignOut}
        identityLabel={identityLabel}
        userName={userName}
      >
        {children}
      </AppShellContent>
    </Suspense>
  );
}

function AppShellContent({
  children,
  canSignOut,
  identityLabel,
  userName,
}: {
  children: React.ReactNode;
  canSignOut: boolean;
  identityLabel: string;
  userName: string;
}) {
  const pathname = usePathname();
  const { data, mode, loading, loadError, reload, setScenario } = useDashboard();
  const [mobileOpen, setMobileOpen] = useState(false);
  const activePageTitle =
    pageTitles[pathname] ??
    (pathname.startsWith("/devices/")
      ? "Device details"
      : pathname.startsWith("/receipts/")
        ? "Receipt details"
        : pageTitles["/dashboard"]);
  const openAlerts = data.alerts.filter((alert) => alert.status === "Open").length;

  return (
    <div className="app-frame">
      {mobileOpen && (
        <button
          aria-label="Close navigation"
          className="mobile-backdrop"
          onClick={() => setMobileOpen(false)}
          type="button"
        />
      )}
      <aside className={`sidebar ${mobileOpen ? "sidebar-open" : ""}`}>
        <div className="brand-lockup">
          <div className="brand-mark">
            <ShieldCheck size={21} strokeWidth={2.25} />
          </div>
          <div>
            <div className="brand-name">zimfiscit</div>
            <div className="brand-caption">FISCAL OPERATIONS</div>
          </div>
          <button
            aria-label="Close navigation"
            className="sidebar-close"
            onClick={() => setMobileOpen(false)}
            type="button"
          >
            <X size={18} />
          </button>
        </div>

        <div className="business-account-summary">
          <div className="workspace-avatar">Z</div>
          <div className="workspace-copy">
            <strong>
              {loading ? "Loading business…" : data.business.name || "Business account"}
            </strong>
            <span>Business account</span>
          </div>
        </div>

        <div className="nav-section-label">WORKSPACE</div>
        <nav aria-label="Main navigation" className="main-nav">
          {navigation.map(({ href, label, icon: Icon, badge }) => (
            <Link
              aria-current={isActive(pathname, href) ? "page" : undefined}
              className={`nav-link ${isActive(pathname, href) ? "nav-link-active" : ""}`}
              href={href}
              key={href}
              onClick={() => setMobileOpen(false)}
            >
              <Icon size={18} strokeWidth={1.9} />
              <span>{label}</span>
              {badge && openAlerts > 0 && (
                <span className="nav-count">{openAlerts}</span>
              )}
            </Link>
          ))}
        </nav>

        <div className="nav-section-label nav-section-spaced">PREFERENCES</div>
        <nav aria-label="Preferences">
          <Link
            aria-current={pathname === "/settings" ? "page" : undefined}
            className={`nav-link ${pathname === "/settings" ? "nav-link-active" : ""}`}
            href="/settings"
            onClick={() => setMobileOpen(false)}
          >
            <Settings2 size={18} strokeWidth={1.9} />
            <span>Settings</span>
          </Link>
        </nav>

        <div className="sidebar-bottom">
          <div className="sidebar-status">
            <span className="status-dot status-dot-green" />
            <span>{mode === "local-demo" ? "Demo environment" : "Protected API"}</span>
            <span className="sidebar-status-label">
              {mode === "local-demo" ? "LOCAL" : "READ"}
            </span>
          </div>
          <div className="profile-card">
            <div aria-hidden="true" className="profile-avatar">
              {userName.slice(0, 1).toUpperCase()}
            </div>
            <div className="profile-copy">
              <strong title={userName}>{userName}</strong>
              <span>{identityLabel}</span>
            </div>
            {canSignOut && (
              <form action={signOutFromWorkspace} className="profile-sign-out-form">
                <button
                  aria-label="Sign out"
                  className="profile-sign-out"
                  title="Sign out"
                  type="submit"
                >
                  <LogOut aria-hidden="true" size={16} />
                </button>
              </form>
            )}
          </div>
        </div>
      </aside>

      <div className="main-column">
        <header className="topbar">
          <button
            aria-label="Open navigation"
            className="mobile-menu-button"
            onClick={() => setMobileOpen(true)}
            type="button"
          >
            <Menu size={20} />
          </button>
          <div className="breadcrumb">
            <span>Workspace</span>
            <span className="breadcrumb-separator">/</span>
            <strong>{activePageTitle}</strong>
          </div>
          <div className="topbar-actions">
            {mode === "local-demo" && (
              <label className="scenario-picker">
                <span className="sr-only">Demo scenario</span>
                <select
                  aria-label="Demo scenario"
                  onChange={(event) =>
                    setScenario(event.target.value as DemoScenario)
                  }
                  value={data.scenario}
                >
                  <option value="standard">Standard demo</option>
                  <option value="empty">Empty account</option>
                  <option value="service-issue">Service issue</option>
                </select>
                <ChevronDown aria-hidden="true" size={14} />
              </label>
            )}
            <div className="topbar-date">
              {new Intl.DateTimeFormat("en-GB", {
                weekday: "short",
                day: "numeric",
                month: "short",
                year: "numeric",
              }).format(new Date())}
            </div>
            <Link aria-label="Notifications" className="notification-button" href="/alerts">
              <AlertTriangle size={18} />
              {openAlerts > 0 && <span className="notification-dot" />}
            </Link>
          </div>
        </header>

        <div className={`demo-banner ${mode === "live" ? "live-data-banner" : ""}`}>
          <span className="demo-banner-icon">
            <ShieldCheck size={16} />
          </span>
          <div>
            <strong>{mode === "local-demo" ? "DEMO MODE" : "LIVE API · READ ONLY"}</strong>
            <span>
              {mode === "local-demo"
                ? "All records and actions are simulated. Nothing is sent to ZIMRA."
                : "Protected business data is loaded. Signing, FDMS submission, and unsupported actions are disabled."}
            </span>
          </div>
          <span className="demo-banner-pill">
            {mode === "local-demo" ? "MOCK DATA" : "API DATA"}
          </span>
        </div>

        <main className="page-main">
          {loading ? (
            <div aria-live="polite" className="dashboard-load-state">
              Loading protected business data…
            </div>
          ) : loadError ? (
            <section aria-labelledby="dashboard-load-error" className="dashboard-load-state dashboard-load-error" role="alert">
              <h1 id="dashboard-load-error">Business data is unavailable</h1>
              <p>{loadError}</p>
              <button className="button button-primary" onClick={() => void reload()} type="button">
                Retry connection
              </button>
            </section>
          ) : (
            children
          )}
        </main>
      </div>
    </div>
  );
}
