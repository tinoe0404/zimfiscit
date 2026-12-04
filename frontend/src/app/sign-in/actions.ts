"use server";

import { isGoogleAuthConfigured, signIn } from "@/auth";

export async function signInWithGoogle() {
  if (!isGoogleAuthConfigured) {
    throw new Error("Google authentication is not configured.");
  }

  await signIn("google", { redirectTo: "/dashboard" });
}
