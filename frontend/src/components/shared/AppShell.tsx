"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  ClipboardCheck,
  FileSearch,
  LogIn,
  LogOut,
  PackageCheck,
  ShieldCheck,
  UserCheck,
} from "lucide-react";
import { useAuth } from "@/lib/auth";

const NAV_ITEMS = [
  { href: "/", label: "Overview", icon: PackageCheck },
  { href: "/receiving", label: "Receiving Dock", icon: ClipboardCheck },
  { href: "/supervisor", label: "Supervisor Review", icon: ShieldCheck },
  { href: "/cases", label: "Cases & Audit", icon: FileSearch },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { profile, firebaseUser, loading, signOut } = useAuth();

  const handleSignOut = async () => {
    await signOut();
    router.push("/login");
  };

  const visibleNavItems = NAV_ITEMS.filter(
    (item) => item.href !== "/supervisor" || profile?.role !== "OPERATOR"
  );

  return (
    <div className="min-h-screen flex flex-col bg-[#f4f6f8] text-[#0f1f33]">
      <header className="bg-[#0b192c] text-white border-b border-[#1b3557]">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 min-h-16 py-2 flex flex-wrap items-center justify-between gap-x-3 gap-y-2">
          <Link href="/" className="flex items-center gap-3 shrink-0">
            <div className="h-9 w-9 rounded-md bg-[#1e6f78] flex items-center justify-center font-bold text-sm tracking-tight">
              RD
            </div>
            <div>
              <div className="text-sm font-semibold tracking-wide leading-tight">
                ResolveDock
              </div>
              <div className="hidden xl:block text-[11px] text-slate-300 leading-tight">
                Receiving Exception Orchestration
              </div>
            </div>
          </Link>

          <div className="flex flex-wrap items-center justify-end gap-x-2.5 gap-y-2 ml-auto">
            <nav
              aria-label="Primary navigation"
              className="flex flex-wrap items-center gap-1"
            >
              {visibleNavItems.map(({ href, label, icon: Icon }) => {
                const active =
                  href === "/" ? pathname === "/" : pathname.startsWith(href);
                return (
                  <Link
                    key={href}
                    href={href}
                    className={`inline-flex items-center gap-1.5 px-2.5 xl:px-3 py-1.5 xl:py-2 rounded-md text-xs xl:text-sm font-medium transition-colors whitespace-nowrap ${
                      active
                        ? "bg-[#1e6f78] text-white"
                        : "text-slate-200 hover:bg-[#132843] hover:text-white"
                    }`}
                  >
                    <Icon className="h-3.5 w-3.5 xl:h-4 xl:w-4 shrink-0" />
                    <span>{label}</span>
                  </Link>
                );
              })}
            </nav>

            <div className="hidden sm:block h-5 w-px bg-[#1b3557] shrink-0" />

            {!loading && firebaseUser && profile ? (
              <div className="flex items-center gap-2 shrink-0">
                <div
                  title={profile.email || profile.uid}
                  className="flex items-center gap-1.5 px-2 py-1 rounded bg-[#132843] border border-[#1b3557] text-xs"
                >
                  <UserCheck className="h-3.5 w-3.5 text-[#6fd3dc] shrink-0" />
                  <span className="text-slate-200 max-w-[120px] xl:max-w-[175px] truncate">
                    {profile.email || profile.uid}
                  </span>
                  <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-[#1e6f78] text-white shrink-0">
                    {profile.role}
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => void handleSignOut()}
                  className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-md text-xs font-medium text-slate-200 hover:bg-[#132843] hover:text-white border border-[#1b3557] cursor-pointer whitespace-nowrap shrink-0"
                >
                  <LogOut className="h-3.5 w-3.5 shrink-0" />
                  <span>Sign Out</span>
                </button>
              </div>
            ) : (
              <Link
                href="/login"
                className={`inline-flex items-center gap-1.5 px-2.5 xl:px-3 py-1.5 xl:py-2 rounded-md text-xs xl:text-sm font-medium whitespace-nowrap shrink-0 ${
                  pathname.startsWith("/login")
                    ? "bg-[#1e6f78] text-white"
                    : "bg-[#132843] text-slate-100 hover:bg-[#1e6f78]"
                }`}
              >
                <LogIn className="h-3.5 w-3.5 xl:h-4 xl:w-4 shrink-0" />
                <span>Sign In</span>
              </Link>
            )}
          </div>
        </div>
      </header>

      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 py-6">
        {children}
      </main>

      <footer className="border-t border-[#d8e0e8] bg-white text-xs text-[#4b5d73]">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 py-3 flex flex-wrap items-center justify-between gap-2">
          <span>ResolveDock &middot; Evidence-to-Resolution Orchestration</span>
          <span>GCP Project: resolvedock-hackathon &middot; Region: asia-south1</span>
        </div>
      </footer>
    </div>
  );
}
