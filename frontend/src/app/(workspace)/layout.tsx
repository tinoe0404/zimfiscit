import { redirect } from "next/navigation";
import { AppShell } from "@/components/app-shell";
import { DashboardProvider } from "@/components/dashboard-provider";
import { auth, isGoogleAuthConfigured, isLocalDemoMode } from "@/auth";

export const dynamic = "force-dynamic";

export default async function WorkspaceLayout({
  children,
}: LayoutProps<"/">) {
  const session = isGoogleAuthConfigured ? await auth() : null;

  if (!isLocalDemoMode && !session?.user) {
    redirect("/sign-in");
  }

  return (
    <DashboardProvider>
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
