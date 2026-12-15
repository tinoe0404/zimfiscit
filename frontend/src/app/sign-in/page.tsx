import { ArrowRight, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { redirect } from "next/navigation";
import { getSession } from "@/lib/session";
import {
  isDashboardAuthConfigured,
  isLocalDemoMode,
} from "@/lib/session-token";
import { signInWithPassword } from "./actions";

export const dynamic = "force-dynamic";

const errorMessages: Record<string, string> = {
  missing: "Enter your email address and password.",
  invalid: "The email address or password is incorrect.",
  unavailable: "Sign-in is temporarily unavailable. Try again shortly.",
  unconfigured: "Dashboard sign-in is not configured.",
};

export default async function SignInPage({ searchParams }: PageProps<"/sign-in">) {
  const params = await searchParams;
  const errorValue = Array.isArray(params.error)
    ? params.error[0]
    : params.error;
  const error = errorValue
    ? (errorMessages[errorValue] ?? "Sign-in failed. Try again.")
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
          <p className="auth-eyebrow">BUSINESS ACCOUNT</p>
          <h1>Sign in to your workspace</h1>
          <p className="auth-intro">
            Manage fiscal devices, receipts, and fiscal days from one place.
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
            <form action={signInWithPassword} className="auth-form">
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
                Password
                <input
                  autoComplete="current-password"
                  minLength={12}
                  name="password"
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
                Sign in
              </button>
            </form>
          ) : (
            <div className="auth-setup-notice" role="status">
              <strong>Dashboard sign-in is not configured</strong>
              <span>
                Set DASHBOARD_SESSION_SECRET, BACKEND_API_URL, and
                DASHBOARD_BFF_SECRET in frontend/.env.local to enable sign-in.
              </span>
            </div>
          )}

          <p className="auth-footnote">
            {configured ? (
              <>
                New here?{" "}
                <Link className="text-link" href="/sign-up">
                  Create a business account
                </Link>
              </>
            ) : (
              <>
                Only sign in with an account issued by your fiscal operator.
                Business access is linked to your account during onboarding.
              </>
            )}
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
