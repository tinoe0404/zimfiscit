import { redirect } from "next/navigation";
import { AppShell } from "@/components/app-shell";
import { DashboardProvider } from "@/components/dashboard-provider";
import { auth, isGoogleAuthConfigured, isLocalDemoMode } from "@/auth";
import {
  DashboardApiError,
  getDashboardData,
} from "@/lib/dashboard-api";
import type { DashboardData } from "@/lib/types";

export const dynamic = "force-dynamic";

export default async function WorkspaceLayout({
  children,
}: LayoutProps<"/">) {
  const session = isGoogleAuthConfigured ? await auth() : null;

  if (!isLocalDemoMode && !session?.user) {
    redirect("/sign-in");
  }

  let initialData: DashboardData | null = null;
  let initialLoadError: string | null = null;
  if (!isLocalDemoMode && session?.user?.id) {
    try {
      initialData = await getDashboardData(session.user.id);
    } catch (error) {
      if (!(error instanceof DashboardApiError)) throw error;
      initialLoadError = error.message;
    }
  }

  return (
    <DashboardProvider
      initialData={initialData}
      initialLoadError={initialLoadError}
      mode={isLocalDemoMode ? "local-demo" : "live"}
    >
      <AppShell
        canSignOut={Boolean(session?.user)}
        identityLabel={isLocalDemoMode ? "Local demo" : "Google account"}
        userName={
          session?.user?.name ??
          session?.user?.email ??
          (isLocalDemoMode ? "Local demo account" : "Business account")
        }
      >
        {children}
      </AppShell>
    </DashboardProvider>
  );
}
