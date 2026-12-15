"use server";

import { redirect } from "next/navigation";
import {
  DashboardApiError,
  signupDashboardUser,
} from "@/lib/dashboard-api";
import { createSession } from "@/lib/session";
import { isDashboardAuthConfigured } from "@/lib/session-token";

export async function signUpWithPassword(formData: FormData) {
  if (!isDashboardAuthConfigured()) {
    redirect("/sign-up?error=unconfigured");
  }

  const email = String(formData.get("email") ?? "").trim();
  const name = String(formData.get("name") ?? "").trim();
  const businessName = String(formData.get("businessName") ?? "").trim();
  const tin = String(formData.get("tin") ?? "").trim();
  const vatNumber = String(formData.get("vatNumber") ?? "").trim();
  const password = String(formData.get("password") ?? "");
  const confirmPassword = String(formData.get("confirmPassword") ?? "");

  if (!email || !businessName || !tin || !password) {
    redirect("/sign-up?error=missing");
  }
  if (password.length < 12) {
    redirect("/sign-up?error=short_password");
  }
  if (password !== confirmPassword) {
    redirect("/sign-up?error=mismatch");
  }
  if (!/^\d{10}$/.test(tin)) {
    redirect("/sign-up?error=invalid_tin");
  }
  if (vatNumber && !/^\d{9}$/.test(vatNumber)) {
    redirect("/sign-up?error=invalid_vat");
  }

  let user: { subject: string; email: string; name: string | null };
  try {
    user = await signupDashboardUser({
      email,
      password,
      name: name || null,
      businessName,
      tin,
      vatNumber: vatNumber || null,
    });
  } catch (error) {
    if (error instanceof DashboardApiError) {
      if (error.code === "ACCOUNT_OR_BUSINESS_EXISTS") {
        redirect("/sign-up?error=conflict");
      }
      if (
        error.code === "INVALID_SIGNUP_REQUEST" ||
        error.code === "REQUEST_VALIDATION_ERROR"
      ) {
        redirect("/sign-up?error=invalid");
      }
      redirect("/sign-up?error=unavailable");
    }
    throw error;
  }

  await createSession(user);
  redirect("/dashboard");
}
