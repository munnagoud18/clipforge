"use client";

import { useState } from "react";
import { Info } from "lucide-react";
import type { ScoreBreakdown } from "@/lib/types";

interface ViralityRingProps {
  score: number;
  breakdown?: ScoreBreakdown;
  reasoning?: string;
}

export function ViralityRing({ score, breakdown, reasoning }: ViralityRingProps) {
  const [showTip, setShowTip] = useState(false);
  const clamped = Math.max(0, Math.min(100, score));
  const radius = 20;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference - (clamped / 100) * circumference;

  const colorClass =
    clamped >= 85 ? "text-emerald-400" : clamped >= 70 ? "text-violet-400" : "text-amber-400";
  const strokeHex = clamped >= 85 ? "#34d399" : clamped >= 70 ? "#a78bfa" : "#fbbf24";

  return (
    <div
      className="relative inline-flex items-center gap-2"
      onMouseEnter={() => setShowTip(true)}
      onMouseLeave={() => setShowTip(false)}
    >
      <div className="relative h-12 w-12 flex items-center justify-center">
        <svg className="h-12 w-12 -rotate-90" viewBox="0 0 48 48">
          <circle cx="24" cy="24" r={radius} stroke="#1f2233" strokeWidth="4" fill="none" />
          <circle
            cx="24"
            cy="24"
            r={radius}
            stroke={strokeHex}
            strokeWidth="4"
            strokeLinecap="round"
            fill="none"
            strokeDasharray={circumference}
            strokeDashoffset={offset}
          />
        </svg>
        <span className={`absolute text-xs font-bold ${colorClass}`}>{clamped}</span>
      </div>

      <button
        type="button"
        onClick={() => setShowTip((v) => !v)}
        className="inline-flex items-center gap-1 rounded-md border border-border bg-muted/60 px-2 py-1 text-[11px] text-muted-foreground hover:text-white transition-colors"
      >
        <Info className="h-3 w-3 text-primary" />
        Why this works
      </button>

      {showTip && (
        <div className="absolute right-0 top-14 z-40 w-72 rounded-xl border border-border bg-card p-3.5 shadow-2xl">
          <p className="text-xs font-semibold text-white mb-1.5">AI Virality Breakdown</p>
          {reasoning && <p className="text-xs text-muted-foreground leading-relaxed mb-3">{reasoning}</p>}
          {breakdown && (
            <div className="space-y-1.5">
              {(
                [
                  ["Hook (0-3s)", breakdown.hook],
                  ["Emotion", breakdown.emotion],
                  ["Novelty", breakdown.novelty],
                  ["Shareability", breakdown.shareability],
                  ["Completeness", breakdown.completeness],
                ] as const
              ).map(([label, val]) => (
                <div key={label} className="space-y-0.5">
                  <div className="flex justify-between text-[11px]">
                    <span className="text-muted-foreground">{label}</span>
                    <span className="font-medium text-white">{val}/100</span>
                  </div>
                  <div className="h-1.5 w-full rounded-full bg-muted overflow-hidden">
                    <div
                      className="h-full rounded-full bg-brand-gradient"
                      style={{ width: `${Math.max(0, Math.min(100, val))}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
