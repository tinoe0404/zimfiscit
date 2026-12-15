"use server";

import { redirect } from "next/navigation";
import {
  DashboardApiError,
  loginDashboardUser,
} from "@/lib/dashboard-api";
import { createSession } from "@/lib/session";
import { isDashboardAuthConfigured } from "@/lib/session-token";

export async function signInWithPassword(formData: FormData) {
  if (!isDashboardAuthConfigured()) {
    redirect("/sign-in?error=unconfigured");
  }

  const email = String(formData.get("email") ?? "").trim();
  const password = String(formData.get("password") ?? "");
  if (!email || !password) {
    redirect("/sign-in?error=missing");
  }

  let user: { subject: string; email: string; name: string | null };
  try {
    user = await loginDashboardUser(email, password);
  } catch (error) {
    if (error instanceof DashboardApiError) {
      if (error.code === "INVALID_CREDENTIALS") {
        redirect("/sign-in?error=invalid");
      }
      redirect("/sign-in?error=unavailable");
    }
    throw error;
  }

  await createSession(user);
  redirect("/dashboard");
}
