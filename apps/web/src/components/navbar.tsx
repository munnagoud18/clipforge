"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { signOut, useSession } from "next-auth/react";
import { Crown, LayoutDashboard, LogOut, Menu, Settings, Sparkles, X } from "lucide-react";
import { useState } from "react";

export function Navbar() {
  const { data: session } = useSession();
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  const plan = (session?.user as { plan?: string } | undefined)?.plan || "free";

  const navLinks = [
    { href: "/", label: "Create" },
    { href: "/dashboard", label: "Dashboard" },
    { href: "/pricing", label: "Pricing" },
    { href: "/settings", label: "Settings" },
  ];

  return (
    <header className="sticky top-0 z-50 border-b border-border/80 bg-background/80 backdrop-blur-xl">
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6">
        <Link href="/" className="flex items-center gap-2.5 group">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-gradient shadow-lg shadow-primary/25 transition-transform group-hover:scale-105">
            <Sparkles className="h-5 w-5 text-white" />
          </div>
          <span className="text-lg font-bold tracking-tight">
            Clip<span className="bg-brand-gradient bg-clip-text text-transparent">Forge</span>
          </span>
        </Link>

        <nav className="hidden md:flex items-center gap-1">
          {navLinks.map((item) => {
            const active = pathname === item.href;
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`rounded-lg px-3.5 py-2 text-sm font-medium transition-colors ${
                  active ? "bg-muted text-white" : "text-muted-foreground hover:text-white hover:bg-muted/50"
                }`}
              >
                {item.label}
              </Link>
            );
          })}
        </nav>

        <div className="hidden md:flex items-center gap-3">
          {session ? (
            <>
              <span className="inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold border border-emerald-500/40 bg-emerald-500/15 text-emerald-300">
                <Crown className="h-3.5 w-3.5" />
                FREE · UNLIMITED
              </span>
              <Link
                href="/dashboard"
                className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-card px-3 py-1.5 text-sm font-medium hover:border-primary/50 transition-colors"
              >
                <LayoutDashboard className="h-4 w-4 text-primary" />
                Projects
              </Link>
              <button
                onClick={() => signOut({ callbackUrl: "/" })}
                className="inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm text-muted-foreground hover:text-white hover:bg-muted transition-colors"
                title="Sign out"
              >
                <LogOut className="h-4 w-4" />
              </button>
            </>
          ) : (
            <>
              <Link href="/login" className="text-sm font-medium text-muted-foreground hover:text-white px-3 py-2">
                Sign in
              </Link>
              <Link
                href="/login?tab=register"
                className="rounded-lg bg-brand-gradient px-4 py-2 text-sm font-semibold text-white shadow-lg shadow-primary/25 hover:opacity-95 transition-opacity"
              >
                Get Started Free
              </Link>
            </>
          )}
        </div>

        <button
          className="md:hidden rounded-lg p-2 text-muted-foreground hover:bg-muted hover:text-white"
          onClick={() => setOpen(!open)}
          aria-label="Toggle Menu"
        >
          {open ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
        </button>
      </div>

      {open && (
        <div className="md:hidden border-t border-border bg-card px-4 py-4 space-y-2">
          {navLinks.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              onClick={() => setOpen(false)}
              className="block rounded-lg px-3 py-2 text-sm font-medium text-muted-foreground hover:bg-muted hover:text-white"
            >
              {item.label}
            </Link>
          ))}
          {session ? (
            <div className="pt-2 border-t border-border flex items-center justify-between">
              <Link href="/settings" onClick={() => setOpen(false)} className="flex items-center gap-2 text-sm">
                <Settings className="h-4 w-4" /> Account ({plan.toUpperCase()})
              </Link>
              <button onClick={() => signOut({ callbackUrl: "/" })} className="text-sm text-rose-400">
                Sign out
              </button>
            </div>
          ) : (
            <Link
              href="/login"
              onClick={() => setOpen(false)}
              className="block text-center rounded-lg bg-brand-gradient px-4 py-2 text-sm font-semibold text-white"
            >
              Sign in / Get Started
            </Link>
          )}
        </div>
      )}
    </header>
  );
}
