import { NextResponse, type NextFetchEvent, type NextRequest } from "next/server";
import {
  isDashboardAuthConfigured,
  isLocalDemoMode,
  SESSION_COOKIE_NAME,
  verifySessionToken,
} from "@/lib/session-token";

export default async function proxy(
  request: NextRequest,
  _event: NextFetchEvent,
) {
  void _event;

  if (isLocalDemoMode()) {
    return NextResponse.next();
  }

  if (!isDashboardAuthConfigured()) {
    return NextResponse.redirect(new URL("/sign-in", request.nextUrl));
  }

  const session = await verifySessionToken(
    request.cookies.get(SESSION_COOKIE_NAME)?.value,
  );
  if (session) {
    return NextResponse.next();
  }

  return NextResponse.redirect(new URL("/sign-in", request.nextUrl));
}

export const config = {
  matcher: [
    "/dashboard/:path*",
    "/businesses/:path*",
    "/devices/:path*",
    "/receipts/:path*",
    "/fiscal-days/:path*",
    "/alerts/:path*",
    "/tax-clearance/:path*",
    "/settings/:path*",
  ],
};
