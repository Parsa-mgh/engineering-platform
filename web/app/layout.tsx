import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";
export const metadata: Metadata = {
  title: "P&ID Intelligence",
  description: "P&ID revision comparison and instrument tag extraction"
};
export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en"><body><div className="min-h-screen">
      <header className="border-b border-line bg-white">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-5 py-4">
          <Link href="/" className="text-lg font-bold tracking-tight text-ink">P&amp;ID Intelligence</Link>
          <nav className="flex items-center gap-2 text-sm font-semibold">
            <Link href="/" className="rounded-lg px-4 py-2 text-slate-600 hover:bg-slate-100 hover:text-ink">Dashboard</Link>
            <Link href="/extract" className="rounded-lg px-4 py-2 text-slate-600 hover:bg-slate-100 hover:text-ink">Extract</Link>
            <Link href="/revisions" className="rounded-lg px-4 py-2 text-slate-600 hover:bg-slate-100 hover:text-ink">Revisions</Link>
          </nav>
        </div>
      </header>
      <main className="mx-auto max-w-7xl px-5 py-8">{children}</main>
      <footer className="mx-auto max-w-7xl px-5 pb-8 text-xs text-muted">Scan2CAD · P&amp;ID revision intelligence</footer>
    </div></body></html>
  );
}
