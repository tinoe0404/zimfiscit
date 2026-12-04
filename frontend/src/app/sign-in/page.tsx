import { ArrowRight, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { redirect } from "next/navigation";
import { auth, isGoogleAuthConfigured, isLocalDemoMode } from "@/auth";
import { signInWithGoogle } from "./actions";

export const dynamic = "force-dynamic";

export default async function SignInPage() {
  if (isGoogleAuthConfigured) {
    const session = await auth();
    if (session?.user) {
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

          {isLocalDemoMode ? (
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
          ) : isGoogleAuthConfigured ? (
            <form action={signInWithGoogle}>
              <button className="auth-google-button" type="submit">
                <span aria-hidden="true" className="auth-google-mark">
                  G
                </span>
                Continue with Google
              </button>
            </form>
          ) : (
            <div className="auth-setup-notice" role="status">
              <strong>Google sign-in is not configured</strong>
              <span>
                Set AUTH_SECRET, AUTH_GOOGLE_ID, and AUTH_GOOGLE_SECRET in
                frontend/.env.local to enable sign-in.
              </span>
            </div>
          )}

          <p className="auth-footnote">
            Only sign in with an account you control. Business access will be
            linked to a verified account during onboarding.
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
