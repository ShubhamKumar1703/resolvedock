import type { Metadata } from "next";
import { AppShell } from "@/components/shared/AppShell";
import { AuthProvider } from "@/lib/auth";
import "./globals.css";

export const metadata: Metadata = {
  title: "ResolveDock | Warehouse Receiving Exception Orchestration",
  description:
    "Voice-and-visual workflow orchestration platform for resolving warehouse receiving exceptions.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased">
        <AuthProvider>
          <AppShell>{children}</AppShell>
        </AuthProvider>
      </body>
    </html>
  );
}
