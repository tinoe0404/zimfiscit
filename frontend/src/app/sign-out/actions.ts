"use server";

import { signOut } from "@/auth";

export async function signOutFromWorkspace() {
  await signOut({ redirectTo: "/sign-in" });
}
