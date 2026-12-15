import {
  ArrowRight,
  BellRing,
  Building2,
  CheckCircle2,
  KeyRound,
  ReceiptText,
  Server,
  ShieldCheck,
} from "lucide-react";
import Link from "next/link";
import { getSession } from "@/lib/session";
import {
  isDashboardAuthConfigured,
  isLocalDemoMode,
} from "@/lib/session-token";

export const dynamic = "force-dynamic";

const features = [
  {
    icon: Building2,
    tone: "green",
    title: "Multi-branch device inventory",
    description:
      "Organize fiscal devices by branch with serial numbers, model metadata, and clear local-vs-registered status.",
  },
  {
    icon: ReceiptText,
    tone: "gold",
    title: "Queue-only receipt intake",
    description:
      "Idempotent ingestion with decimal validation, transactional numbering, and unambiguous zero or exempt tax handling.",
  },
  {
    icon: BellRing,
    tone: "red",
    title: "Fiscal-day & alert monitoring",
    description:
      "Track open fiscal days, provisional counters, and device or close-failure alerts with acknowledge and resolve workflows.",
  },
  {
    icon: KeyRound,
    tone: "black",
    title: "Scoped API keys & BFF security",
    description:
      "Issue business- or device-scoped zfg_ tokens shown once at creation, with all secrets kept strictly server-side.",
  },
] as const;

const workflowSteps = [
  {
    step: "01",
    title: "Create your business workspace",
    description:
      "Register your business name, 10-digit TIN, and operator credentials in one step.",
  },
  {
    step: "02",
    title: "Configure devices & API keys",
    description:
      "Add local branch device metadata and issue scoped API keys for your POS or ERP systems.",
  },
  {
    step: "03",
    title: "Queue receipts & monitor days",
    description:
      "Ingest receipts reliably, inspect line and tax breakdowns, and resolve operational alerts.",
  },
] as const;

export default async function LandingPage() {
  const configured = isDashboardAuthConfigured();
  const demoMode = isLocalDemoMode();
  const session = configured ? await getSession() : null;
  const primaryHref = session
    ? "/dashboard"
    : demoMode
      ? "/dashboard"
      : "/sign-up";
  const primaryLabel = session
    ? "Open dashboard"
    : demoMode
      ? "Explore local demo"
      : "Create business account";

  return (
    <div className="landing-page">
      <div aria-hidden="true" className="zim-ribbon">
        <span className="zim-ribbon-green" />
        <span className="zim-ribbon-gold" />
        <span className="zim-ribbon-red" />
        <span className="zim-ribbon-black" />
        <span className="zim-ribbon-white" />
      </div>

      <header className="landing-nav">
        <div className="landing-container landing-nav-inner">
          <Link className="landing-brand" href="/">
            <span className="landing-brand-mark">
              <ShieldCheck aria-hidden="true" size={20} />
            </span>
            <span className="landing-brand-text">
              <strong>zimfiscit</strong>
              <span>ZIMBABWE FISCAL GATEWAY</span>
            </span>
          </Link>

          <nav aria-label="Primary" className="landing-nav-actions">
            <a className="landing-nav-link" href="#capabilities">
              Capabilities
            </a>
            <a className="landing-nav-link" href="#workflow">
              How it works
            </a>
            {session ? (
              <Link className="landing-btn landing-btn-primary" href="/dashboard">
                Dashboard <ArrowRight aria-hidden="true" size={16} />
              </Link>
            ) : (
              <>
                <Link className="landing-btn landing-btn-ghost" href="/sign-in">
                  Sign in
                </Link>
                <Link className="landing-btn landing-btn-primary" href={primaryHref}>
                  {demoMode ? "Open demo" : "Get started"}
                </Link>
              </>
            )}
          </nav>
        </div>
      </header>

      <main>
        <section className="landing-hero">
          <div className="landing-container landing-hero-grid">
            <div className="landing-hero-copy">
              <div className="landing-pill">
                <span className="landing-pill-dot" />
                Built for Zimbabwean multi-branch fiscal operations
              </div>
              <h1>
                One clear workspace for your{" "}
                <span className="landing-highlight">fiscal devices</span>,
                receipts, and day-end operations.
              </h1>
              <p className="landing-lead">
                Zimfiscit gives Zimbabwean businesses a reliable gateway to
                manage branch devices, queue receipts with strict decimal
                validation, and stay ahead of fiscal-day alerts.
              </p>
              <div className="landing-hero-ctas">
                <Link className="landing-btn landing-btn-primary landing-btn-lg" href={primaryHref}>
                  {primaryLabel} <ArrowRight aria-hidden="true" size={18} />
                </Link>
                {!session && !demoMode ? (
                  <Link className="landing-btn landing-btn-outline landing-btn-lg" href="/sign-in">
                    Sign in to workspace
                  </Link>
                ) : null}
              </div>
              <div className="landing-trust-row">
                <span>
                  <CheckCircle2 aria-hidden="true" size={15} /> Server-side BFF
                  &amp; HTTP-only sessions
                </span>
                <span>
                  <CheckCircle2 aria-hidden="true" size={15} /> Scoped{" "}
                  <code>zfg_</code> API keys
                </span>
                <span>
                  <CheckCircle2 aria-hidden="true" size={15} /> Strict
                  Harare-time fiscal tracking
                </span>
              </div>
            </div>

            <div aria-label="Workspace preview" className="landing-preview">
              <div className="landing-preview-header">
                <div className="landing-preview-title">
                  <Server aria-hidden="true" size={16} />
                  <span>Harare Retail · Live Workspace</span>
                </div>
                <span className="landing-preview-badge">MVP · Queue-Only</span>
              </div>

              <div className="landing-preview-kpis">
                <div className="landing-kpi landing-kpi-green">
                  <span>Active devices</span>
                  <strong>3</strong>
                  <small>Harare &amp; Bulawayo</small>
                </div>
                <div className="landing-kpi landing-kpi-gold">
                  <span>Fiscal day #14</span>
                  <strong>Open</strong>
                  <small>Provisional counters</small>
                </div>
                <div className="landing-kpi landing-kpi-red">
                  <span>Open alerts</span>
                  <strong>1</strong>
                  <small>Needs review</small>
                </div>
              </div>

              <div className="landing-preview-list">
                <div className="landing-preview-row">
                  <div>
                    <strong>INV-2026-0142</strong>
                    <span>Zero-rated bread · USD 4.50</span>
                  </div>
                  <span className="landing-tag landing-tag-green">Queued</span>
                </div>
                <div className="landing-preview-row">
                  <div>
                    <strong>DEV-BORROWDALE-02</strong>
                    <span>Local metadata saved</span>
                  </div>
                  <span className="landing-tag landing-tag-gold">Pending ZIMRA</span>
                </div>
                <div className="landing-preview-row">
                  <div>
                    <strong>Device blocked alert</strong>
                    <span>Bulawayo branch · Action required</span>
                  </div>
                  <span className="landing-tag landing-tag-red">Warning</span>
                </div>
              </div>
            </div>
          </div>
        </section>

        <section className="landing-section" id="capabilities">
          <div className="landing-container">
            <div className="landing-section-head">
              <span className="landing-eyebrow">PLATFORM CAPABILITIES</span>
              <h2>Built for clarity, auditability, and control.</h2>
              <p>
                Every workflow keeps secrets off the browser and separates
                verified local state from unverified external protocol steps.
              </p>
            </div>

            <div className="landing-feature-grid">
              {features.map((item) => {
                const Icon = item.icon;
                return (
                  <article className="landing-feature-card" key={item.title}>
                    <div className={`landing-feature-icon landing-tone-${item.tone}`}>
                      <Icon aria-hidden="true" size={20} />
                    </div>
                    <h3>{item.title}</h3>
                    <p>{item.description}</p>
                  </article>
                );
              })}
            </div>
          </div>
        </section>

        <section className="landing-section landing-section-dark" id="workflow">
          <div className="landing-container">
            <div className="landing-section-head landing-section-head-dark">
              <span className="landing-eyebrow landing-eyebrow-gold">
                GETTING STARTED
              </span>
              <h2>From sign-up to queued receipts in minutes.</h2>
            </div>

            <div className="landing-steps-grid">
              {workflowSteps.map((item) => (
                <div className="landing-step-card" key={item.step}>
                  <span className="landing-step-num">{item.step}</span>
                  <h3>{item.title}</h3>
                  <p>{item.description}</p>
                </div>
              ))}
            </div>

            <div className="landing-readiness-note">
              <strong>Current MVP scope:</strong> Receipt intake is queue-only
              (unambiguous zero and exempt tax derivation). Live ZIMRA FDMS
              signing, QR generation, and fiscal-day close submissions remain
              disabled until verified test access and vectors are configured.
            </div>
          </div>
        </section>

        <section className="landing-cta-band">
          <div className="landing-container landing-cta-inner">
            <div>
              <h2>Ready to set up your business workspace?</h2>
              <p>
                Create your account online or sign in to manage your devices,
                API keys, and queued receipts.
              </p>
            </div>
            <div className="landing-hero-ctas">
              <Link className="landing-btn landing-btn-primary landing-btn-lg" href={primaryHref}>
                {primaryLabel} <ArrowRight aria-hidden="true" size={18} />
              </Link>
              <Link className="landing-btn landing-btn-outline landing-btn-lg" href="/sign-in">
                Sign in
              </Link>
            </div>
          </div>
        </section>
      </main>

      <footer className="landing-footer">
        <div className="landing-container landing-footer-inner">
          <div className="landing-brand">
            <span className="landing-brand-mark">
              <ShieldCheck aria-hidden="true" size={18} />
            </span>
            <span className="landing-brand-text">
              <strong>zimfiscit</strong>
              <span>Fiscal operations, made clear.</span>
            </span>
          </div>
          <div className="landing-footer-links">
            <Link href="/sign-in">Sign in</Link>
            <Link href="/sign-up">Create account</Link>
            <Link href="/dashboard">Dashboard</Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
