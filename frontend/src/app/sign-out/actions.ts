"use server";

import { redirect } from "next/navigation";
import { destroySession } from "@/lib/session";

export async function signOutFromWorkspace() {
  await destroySession();
  redirect("/sign-in");
}
