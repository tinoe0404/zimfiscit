import { ArrowRight, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { redirect } from "next/navigation";
import { getSession } from "@/lib/session";
import {
  isDashboardAuthConfigured,
  isLocalDemoMode,
} from "@/lib/session-token";
import { signUpWithPassword } from "./actions";

export const dynamic = "force-dynamic";

const errorMessages: Record<string, string> = {
  missing: "Complete all required fields before continuing.",
  short_password: "Password must be at least 12 characters.",
  mismatch: "Passwords do not match.",
  invalid_tin: "TIN must be exactly 10 digits.",
  invalid_vat: "VAT number must be 9 digits when provided.",
  conflict: "An account with this email or business TIN already exists.",
  invalid: "Check your business and account details and try again.",
  unavailable: "Sign-up is temporarily unavailable. Try again shortly.",
  unconfigured: "Dashboard sign-up is not configured.",
};

export default async function SignUpPage({ searchParams }: PageProps<"/sign-up">) {
  const params = await searchParams;
  const errorValue = Array.isArray(params.error)
    ? params.error[0]
    : params.error;
  const error = errorValue
    ? (errorMessages[errorValue] ?? "Sign-up failed. Try again.")
    : null;
  const configured = isDashboardAuthConfigured();

  if (configured) {
    const session = await getSession();
    if (session) {
      redirect("/dashboard");
    }
  }

  return (
    <main className="auth-page">
      <section className="auth-main">
        <Link aria-label="Zimfiscit home" className="auth-brand" href="/">
          <span className="auth-brand-mark">
            <ShieldCheck aria-hidden="true" size={20} />
          </span>
          <span>zimfiscit</span>
        </Link>

        <div className="auth-card">
          <p className="auth-eyebrow">NEW BUSINESS ACCOUNT</p>
          <h1>Create your workspace</h1>
          <p className="auth-intro">
            Register your business and operator login to manage devices,
            receipts, and fiscal days.
          </p>

          {isLocalDemoMode() ? (
            <div className="auth-demo-notice">
              <strong>Local demo mode</strong>
              <span>
                This development build uses mock data only. No account or ZIMRA
                requests are made.
              </span>
              <Link className="auth-demo-link" href="/dashboard">
                Open the demo <ArrowRight aria-hidden="true" size={16} />
              </Link>
            </div>
          ) : configured ? (
            <form action={signUpWithPassword} className="auth-form">
              <label className="auth-field">
                Business name
                <input
                  maxLength={200}
                  name="businessName"
                  placeholder="e.g. Harare Retail (Pvt) Ltd"
                  required
                  type="text"
                />
              </label>
              <label className="auth-field">
                TIN (10 digits)
                <input
                  inputMode="numeric"
                  maxLength={10}
                  minLength={10}
                  name="tin"
                  pattern="\d{10}"
                  placeholder="1234567890"
                  required
                  type="text"
                />
              </label>
              <label className="auth-field">
                VAT number (optional, 9 digits)
                <input
                  inputMode="numeric"
                  maxLength={9}
                  minLength={9}
                  name="vatNumber"
                  pattern="\d{9}"
                  placeholder="Optional"
                  type="text"
                />
              </label>
              <label className="auth-field">
                Your name (optional)
                <input
                  autoComplete="name"
                  maxLength={200}
                  name="name"
                  placeholder="e.g. Jane Moyo"
                  type="text"
                />
              </label>
              <label className="auth-field">
                Email address
                <input
                  autoComplete="email"
                  name="email"
                  placeholder="you@example.com"
                  required
                  type="email"
                />
              </label>
              <label className="auth-field">
                Password (min 12 characters)
                <input
                  autoComplete="new-password"
                  minLength={12}
                  name="password"
                  required
                  type="password"
                />
              </label>
              <label className="auth-field">
                Confirm password
                <input
                  autoComplete="new-password"
                  minLength={12}
                  name="confirmPassword"
                  required
                  type="password"
                />
              </label>
              {error ? (
                <p className="auth-error" role="alert">
                  {error}
                </p>
              ) : null}
              <button className="auth-submit" type="submit">
                Create account
              </button>
            </form>
          ) : (
            <div className="auth-setup-notice" role="status">
              <strong>Dashboard sign-up is not configured</strong>
              <span>
                Set DASHBOARD_SESSION_SECRET, BACKEND_API_URL, and
                DASHBOARD_BFF_SECRET in frontend/.env.local to enable sign-up.
              </span>
            </div>
          )}

          <p className="auth-footnote">
            Already have an account?{" "}
            <Link className="text-link" href="/sign-in">
              Sign in
            </Link>
          </p>
        </div>

        <p className="auth-footer">Fiscal operations, made clear.</p>
      </section>

      <aside aria-hidden="true" className="auth-aside">
        <div className="auth-aside-content">
          <span className="auth-aside-label">FISCAL OPERATIONS</span>
          <h2>One clear view of your fiscal day.</h2>
          <p>
            Keep your devices, receipts, and day-end status together in a
            purpose-built workspace.
          </p>
        </div>
      </aside>
    </main>
  );
}
