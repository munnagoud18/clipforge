import Link from "next/link";
import { Sparkles } from "lucide-react";

export function Footer() {
  return (
    <footer className="border-t border-border bg-card/40 mt-20">
      <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6 flex flex-col sm:flex-row items-center justify-between gap-4 text-sm text-muted-foreground">
        <div className="flex items-center gap-2">
          <Sparkles className="h-4 w-4 text-primary" />
          <span className="font-semibold text-foreground">ClipForge</span>
          <span>— AI Viral Video Repurposing Studio</span>
        </div>
        <div className="flex flex-wrap items-center gap-6">
          <Link href="/pricing" className="hover:text-white transition-colors">
            Pricing
          </Link>
          <Link href="/dashboard" className="hover:text-white transition-colors">
            Dashboard
          </Link>
          <Link href="/dmca" className="hover:text-white transition-colors">
            Terms &amp; DMCA Takedown
          </Link>
        </div>
      </div>
    </footer>
  );
}
