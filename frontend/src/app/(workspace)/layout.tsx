import { redirect } from "next/navigation";
import { AppShell } from "@/components/app-shell";
import { DashboardProvider } from "@/components/dashboard-provider";
import { getSession } from "@/lib/session";
import { isLocalDemoMode } from "@/lib/session-token";
import {
  DashboardApiError,
  getDashboardData,
} from "@/lib/dashboard-api";
import type { DashboardData } from "@/lib/types";

export const dynamic = "force-dynamic";

export default async function WorkspaceLayout({
  children,
}: LayoutProps<"/">) {
  const localDemo = isLocalDemoMode();
  const session = localDemo ? null : await getSession();

  if (!localDemo && !session) {
    redirect("/sign-in");
  }

  let initialData: DashboardData | null = null;
  let initialLoadError: string | null = null;
  if (!localDemo && session) {
    try {
      initialData = await getDashboardData(session.subject);
    } catch (error) {
      if (!(error instanceof DashboardApiError)) throw error;
      initialLoadError = error.message;
    }
  }

  return (
    <DashboardProvider
      initialData={initialData}
      initialLoadError={initialLoadError}
      mode={localDemo ? "local-demo" : "live"}
    >
      <AppShell
        canSignOut={Boolean(session)}
        identityLabel={localDemo ? "Local demo" : "Signed in"}
        userName={
          session?.name ??
          session?.email ??
          (localDemo ? "Local demo account" : "Business account")
        }
      >
        {children}
      </AppShell>
    </DashboardProvider>
  );
}
