import { auth, isGoogleAuthConfigured, isLocalDemoMode } from "@/auth";
import {
  NextResponse,
  type NextFetchEvent,
  type NextRequest,
} from "next/server";
import type { NextAuthRequest } from "next-auth";

const authenticatedProxy = auth(
  (request: NextAuthRequest, _event: NextFetchEvent) => {
    void _event;

    if (request.auth?.user) {
      return NextResponse.next();
    }

    return NextResponse.redirect(new URL("/sign-in", request.nextUrl));
  },
);

export default function proxy(request: NextRequest, event: NextFetchEvent) {
  if (isLocalDemoMode) {
    return NextResponse.next();
  }

  if (!isGoogleAuthConfigured) {
    return NextResponse.redirect(new URL("/sign-in", request.nextUrl));
  }

  return authenticatedProxy(request, event);
}

export const config = {
  matcher: [
    "/dashboard/:path*",
    "/businesses/:path*",
    "/devices/:path*",
    "/receipts/:path*",
    "/fiscal-days/:path*",
    "/alerts/:path*",
    "/settings/:path*",
  ],
};
