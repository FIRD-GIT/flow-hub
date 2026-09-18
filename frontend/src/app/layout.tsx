import type { Metadata } from "next";
import "./globals.css";
import { AppShell } from "@/components/layout/AppShell";

export const metadata: Metadata = {
  title: "FLOW Hub",
  description: "Full Life Ops Web - Multi-agent AI workforce platform",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body className="bg-flow-bg text-flow-text min-h-screen">
        <AppShell>{children}</AppShell>
      </body>
    </html>
  );
}