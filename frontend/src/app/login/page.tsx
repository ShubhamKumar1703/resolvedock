"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { FormEvent, Suspense, useEffect, useState } from "react";
import { AlertCircle, CheckCircle2, Loader2, Lock, LogOut } from "lucide-react";
import { useAuth } from "@/lib/auth";
import type { ActorProfile } from "@/types/auth";

function getDefaultRouteForRole(role: ActorProfile["role"]): string {
  return role === "SUPERVISOR" ? "/supervisor" : "/receiving";
}

function LoginFormContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const rawNext = searchParams.get("next");
  const explicitNext =
    rawNext &&
    rawNext.startsWith("/") &&
    !rawNext.startsWith("//") &&
    rawNext !== "/login"
      ? rawNext
      : null;

  const {
    firebaseUser,
    profile,
    loading,
    error,
    firebaseConfigured,
    missingConfigKeys,
    signIn,
    signOut,
    clearError,
  } = useAuth();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);

  useEffect(() => {
    if (!loading && firebaseUser && profile && explicitNext) {
      router.replace(explicitNext);
    }
  }, [loading, firebaseUser, profile, explicitNext, router]);

  const handleSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setLocalError(null);
    clearError();

    if (!email.trim() || !password) {
      setLocalError("Enter both email and password.");
      return;
    }

    setSubmitting(true);
    try {
      const verifiedProfile = await signIn(email, password);
      router.replace(explicitNext ?? getDefaultRouteForRole(verifiedProfile.role));
    } catch (err) {
      setLocalError(err instanceof Error ? err.message : "Sign-in failed.");
    } finally {
      setSubmitting(false);
    }
  };

  if (!firebaseConfigured) {
    return (
      <div className="bg-white border border-amber-300 rounded-lg p-6 max-w-lg mx-auto space-y-3">
        <div className="flex items-center gap-2 text-amber-800 font-semibold text-base">
          <AlertCircle className="h-5 w-5" />
          <span>Firebase Web Configuration Missing</span>
        </div>
        <p className="text-xs text-[#4b5d73]">
          Copy <code className="font-mono">frontend/.env.example</code> to{" "}
          <code className="font-mono">frontend/.env.local</code> and supply the
          registered Firebase Web App values from Firebase Console:
        </p>
        <ul className="list-disc pl-5 text-xs font-mono text-[#0b192c] space-y-1">
          {missingConfigKeys.map((k) => (
            <li key={k}>{k}</li>
          ))}
        </ul>
      </div>
    );
  }

  if (!loading && firebaseUser && profile) {
    return (
      <div className="bg-white border border-[#d8e0e8] rounded-lg p-6 max-w-md mx-auto space-y-4">
        <div className="flex items-center gap-2 text-emerald-700 font-semibold text-sm">
          <CheckCircle2 className="h-5 w-5" />
          <span>Authenticated Session Active</span>
        </div>
        <dl className="space-y-2 text-xs bg-[#f4f6f8] border border-[#e6ecf2] rounded p-3">
          <div className="flex justify-between gap-2">
            <dt className="text-[#4b5d73]">Email</dt>
            <dd className="font-mono text-[#0b192c]">{profile.email}</dd>
          </div>
          <div className="flex justify-between gap-2">
            <dt className="text-[#4b5d73]">UID</dt>
            <dd className="font-mono text-[#0b192c]">{profile.uid}</dd>
          </div>
          <div className="flex justify-between gap-2">
            <dt className="text-[#4b5d73]">Server Role</dt>
            <dd className="font-mono font-semibold text-[#165a62]">{profile.role}</dd>
          </div>
        </dl>
        <div className="flex flex-wrap items-center gap-2">
          <Link
            href="/receiving"
            className="px-3 py-2 rounded-md bg-[#1e6f78] text-white text-xs font-medium hover:bg-[#165a62]"
          >
            Receiving Dock
          </Link>
          {profile.role === "SUPERVISOR" && (
            <Link
              href="/supervisor"
              className="px-3 py-2 rounded-md bg-[#0b192c] text-white text-xs font-medium hover:bg-[#132843]"
            >
              Supervisor Review
            </Link>
          )}
          <button
            type="button"
            onClick={() => void signOut()}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-md border border-[#d8e0e8] text-xs font-medium text-[#0b192c] hover:bg-[#f4f6f8] cursor-pointer"
          >
            <LogOut className="h-3.5 w-3.5" />
            Sign Out
          </button>
        </div>
      </div>
    );
  }

  const displayError = localError || error;

  return (
    <div className="bg-white border border-[#d8e0e8] rounded-lg p-6 max-w-md mx-auto space-y-5">
      <div className="space-y-1">
        <div className="inline-flex items-center gap-1.5 text-xs font-mono uppercase tracking-wider text-[#1e6f78]">
          <Lock className="h-3.5 w-3.5" />
          <span>Firebase Authentication</span>
        </div>
        <h1 className="text-xl font-semibold text-[#0b192c]">
          Sign in to ResolveDock
        </h1>
        <p className="text-xs text-[#4b5d73]">
          Sign in with your warehouse operator or supervisor email and password.
          Access roles are verified on the backend.
        </p>
      </div>

      {displayError && (
        <div
          role="alert"
          className="flex items-start gap-2 p-3 rounded bg-red-50 border border-red-200 text-red-800 text-xs"
        >
          <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
          <span>{displayError}</span>
        </div>
      )}

      <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
        <div className="space-y-1">
          <label
            htmlFor="email"
            className="block text-xs font-medium text-[#0b192c]"
          >
            Email address
          </label>
          <input
            id="email"
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="supervisor@resolvedock.demo"
            className="w-full px-3 py-2 rounded-md border border-[#d8e0e8] text-sm text-[#0b192c] focus:outline-none focus:border-[#1e6f78]"
          />
        </div>

        <div className="space-y-1">
          <label
            htmlFor="password"
            className="block text-xs font-medium text-[#0b192c]"
          >
            Password
          </label>
          <input
            id="password"
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="Enter password"
            className="w-full px-3 py-2 rounded-md border border-[#d8e0e8] text-sm text-[#0b192c] focus:outline-none focus:border-[#1e6f78]"
          />
        </div>

        <button
          type="submit"
          disabled={submitting || loading}
          className="w-full inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-md bg-[#0b192c] hover:bg-[#132843] text-white text-sm font-medium disabled:opacity-60 cursor-pointer"
        >
          {(submitting || loading) && <Loader2 className="h-4 w-4 animate-spin" />}
          <span>{submitting ? "Signing in..." : "Sign In"}</span>
        </button>
      </form>
    </div>
  );
}

export default function LoginPage() {
  return (
    <Suspense
      fallback={
        <div className="bg-white border border-[#d8e0e8] rounded-lg p-6 max-w-md mx-auto text-sm text-[#4b5d73]">
          Loading sign-in...
        </div>
      }
    >
      <LoginFormContent />
    </Suspense>
  );
}
