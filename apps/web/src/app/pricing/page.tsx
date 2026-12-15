"use client";

import Link from "next/link";
import { useSession } from "next-auth/react";
import { Check, Sparkles } from "lucide-react";

export default function PricingPage() {
  const { data: session } = useSession();

  return (
    <div className="mx-auto max-w-3xl px-4 py-16 sm:px-6 space-y-10">
      <div className="text-center space-y-3">
        <h1 className="text-3xl sm:text-5xl font-extrabold text-white">
          100% Free Forever
        </h1>
        <p className="text-muted-foreground max-w-xl mx-auto text-sm sm:text-base">
          Every ClipForge feature—1080p HD exports, zero watermark, batch mode, face tracking, and
          animated captions—is unlocked for everyone at zero cost.
        </p>
      </div>

      <div className="relative rounded-3xl border-2 border-primary bg-card p-8 flex flex-col justify-between space-y-6 shadow-2xl shadow-primary/15">
        <span className="absolute -top-3.5 right-6 rounded-full bg-brand-gradient px-3.5 py-1 text-[11px] font-bold uppercase tracking-wider text-white">
          All Features Unlocked
        </span>
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-2xl font-bold text-white">ClipForge Open Studio</h2>
            <Sparkles className="h-6 w-6 text-primary" />
          </div>
          <div className="text-5xl font-extrabold text-white">
            $0 <span className="text-sm font-normal text-muted-foreground">/ forever</span>
          </div>
          <ul className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-sm text-slate-200 pt-3">
            {[
              "Unlimited source videos & minutes",
              "Full 1080p HD H.264 MP4 exports",
              "Zero watermark — clean studio output",
              "Batch Mode (up to 10 links at once)",
              "AI Face Tracking & Blurred Letterbox",
              "Word-by-word Hormozi / Karaoke captions",
              "Auto-ducked music & -14 LUFS loudness",
              "Transcript timeline editor & webhooks",
            ].map((item) => (
              <li key={item} className="flex items-center gap-2.5">
                <Check className="h-4 w-4 text-emerald-400 shrink-0" />
                <span>{item}</span>
              </li>
            ))}
          </ul>
        </div>

        <Link
          href={session ? "/" : "/login?tab=register"}
          className="block text-center rounded-xl bg-brand-gradient py-3.5 text-sm font-bold text-white shadow-lg shadow-primary/25 hover:opacity-95"
        >
          {session ? "Start Creating Clips" : "Create Free Account"}
        </Link>
      </div>
    </div>
  );
}
