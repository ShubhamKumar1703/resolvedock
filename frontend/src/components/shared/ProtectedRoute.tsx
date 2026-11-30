"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect } from "react";
import { Loader2, ShieldAlert } from "lucide-react";
import { useAuth } from "@/lib/auth";
import type { UserRole } from "@/types/auth";

interface ProtectedRouteProps {
  children: React.ReactNode;
  allowedRoles?: UserRole[];
}

export function ProtectedRoute({
  children,
  allowedRoles,
}: ProtectedRouteProps) {
  const { firebaseUser, profile, loading, error } = useAuth();
  const router = useRouter();
  const pathname = usePathname();

  useEffect(() => {
    if (!loading && !firebaseUser) {
      const next = encodeURIComponent(pathname || "/");
      router.replace(`/login?next=${next}`);
    }
  }, [loading, firebaseUser, pathname, router]);

  if (loading) {
    return (
      <div className="bg-white border border-[#d8e0e8] rounded-lg p-8 flex items-center justify-center gap-3 text-sm text-[#4b5d73]">
        <Loader2 className="h-4 w-4 animate-spin text-[#1e6f78]" />
        <span>Verifying authenticated session...</span>
      </div>
    );
  }

  if (!firebaseUser) {
    return (
      <div className="bg-white border border-[#d8e0e8] rounded-lg p-8 text-sm text-[#4b5d73]">
        Redirecting to sign in...
      </div>
    );
  }

  if (!profile) {
    return (
      <div className="bg-white border border-amber-300 rounded-lg p-6 max-w-xl mx-auto space-y-3">
        <div className="flex items-center gap-2 text-amber-800 font-semibold text-sm">
          <ShieldAlert className="h-5 w-5" />
          <span>Backend Authorization Pending</span>
        </div>
        <p className="text-xs text-[#4b5d73]">
          {error ||
            "Signed in with Firebase, but no server-assigned role could be verified."}
        </p>
        <Link
          href="/login"
          className="inline-flex items-center px-3 py-1.5 rounded-md bg-[#0b192c] text-white text-xs font-medium"
        >
          Return to Sign In
        </Link>
      </div>
    );
  }

  if (allowedRoles && !allowedRoles.includes(profile.role)) {
    return (
      <div className="bg-white border border-red-200 rounded-lg p-6 max-w-xl mx-auto space-y-3">
        <div className="flex items-center gap-2 text-red-700 font-semibold text-base">
          <ShieldAlert className="h-5 w-5" />
          <span>Supervisor Authorization Required</span>
        </div>
        <p className="text-sm text-[#4b5d73]">
          Signed in as <span className="font-mono text-[#0b192c]">{profile.email}</span>{" "}
          with verified role <span className="font-mono font-semibold">{profile.role}</span>.
          Access to this workspace requires{" "}
          <span className="font-mono font-semibold">{allowedRoles.join(" or ")}</span>.
        </p>
        <div className="flex items-center gap-3 pt-1">
          <Link
            href="/receiving"
            className="inline-flex items-center px-3 py-2 rounded-md bg-[#1e6f78] text-white text-xs font-medium hover:bg-[#165a62]"
          >
            Go to Receiving Dock
          </Link>
          <Link
            href="/"
            className="inline-flex items-center px-3 py-2 rounded-md border border-[#d8e0e8] text-[#0b192c] text-xs font-medium hover:bg-[#f4f6f8]"
          >
            Overview
          </Link>
        </div>
      </div>
    );
  }

  return <>{children}</>;
}
