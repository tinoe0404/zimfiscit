"use client";

import { Building2, Plus } from "lucide-react";
import Link from "next/link";
import { EmptyState, PageHeader, StatusBadge } from "@/components/ui";
import { useDashboard } from "@/components/dashboard-provider";

export default function BusinessesPage() {
  const { data, mode } = useDashboard();
  const business = data.business;

  return (
    <>
      <PageHeader
        eyebrow="BUSINESS ACCOUNT"
        title="Business profile"
        description={
          mode === "local-demo"
            ? "Taxpayer details and fiscal devices for this account."
            : "Business details associated with the signed-in Google account."
        }
        action={mode === "local-demo" ? (
          <Link className="button button-primary" href="/devices/new">
            <Plus size={17} />
            Add a device
          </Link>
        ) : undefined}
      />
      {business ? (
        <section className="panel">
          <div className="panel-heading">
            <div className="business-cell">
              <div className="business-avatar">
                <Building2 size={18} />
              </div>
              <div>
                <div className="eyebrow">TAXPAYER PROFILE</div>
                <h2>{business.name}</h2>
              </div>
            </div>
            <StatusBadge status={business.status} />
          </div>
          <dl className="detail-list detail-list-grid">
            <div>
              <dt>TIN</dt>
              <dd className="mono-cell">{business.tin}</dd>
            </div>
            <div>
              <dt>VAT number</dt>
              <dd className="mono-cell">{business.vatNumber ?? "Not provided"}</dd>
            </div>
            <div>
              <dt>Branches with devices</dt>
              <dd>{business.branchCount}</dd>
            </div>
          </dl>
        </section>
      ) : (
        <EmptyState
          action={
            <Link className="button button-secondary" href="/devices/new">
              Start demo onboarding
            </Link>
          }
          description="This demo account does not have a taxpayer profile yet."
          title="Business profile unavailable"
        />
      )}
      <div className="inline-hint">
        <Building2 size={16} />
        <span>
          {mode === "local-demo"
            ? "Business details are demo records. Taxpayer information has not been verified with ZIMRA."
            : "The business profile is linked to this account; these fields have not been independently verified with ZIMRA."}
        </span>
      </div>
    </>
  );
}
