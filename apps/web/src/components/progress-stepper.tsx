"use client";

import { AlertCircle, CheckCircle2, Loader2 } from "lucide-react";

const STAGES = [
  { key: "downloading", label: "Downloading" },
  { key: "transcribing", label: "Transcribing" },
  { key: "analyzing", label: "Analyzing" },
  { key: "clipping", label: "Clipping" },
  { key: "rendering", label: "Rendering" },
];

const STAGE_RANK: Record<string, number> = {
  queued: -1,
  downloading: 0,
  transcribing: 1,
  analyzing: 2,
  clipping: 3,
  rendering: 4,
  completed: 5,
  failed: -2,
};

interface ProgressStepperProps {
  stage: string;
  progress: number;
  status: string;
  message?: string;
  error?: string | null;
  onRetry?: () => void;
  retrying?: boolean;
}

export function ProgressStepper({ stage, progress, status, message, error, onRetry, retrying }: ProgressStepperProps) {
  const rank = STAGE_RANK[stage] ?? 0;
  const isFailed = status === "failed" || stage === "failed";
  const isDone = status === "completed" || stage === "completed";

  return (
    <div className="rounded-2xl border border-border bg-card p-6 space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
        <div>
          <h3 className="text-base font-semibold text-white">
            {isFailed ? "Processing Failed" : isDone ? "All Clips Ready!" : "AI Processing Pipeline"}
          </h3>
          <p className="text-sm text-muted-foreground">
            {error || message || "Extracting high-retention moments and burning animated captions..."}
          </p>
        </div>
        <div className="flex items-center gap-3">
          {isFailed && onRetry && (
            <button
              type="button"
              disabled={retrying}
              onClick={onRetry}
              className="rounded-xl bg-brand-gradient px-4 py-2 text-xs font-bold text-white disabled:opacity-50"
            >
              {retrying ? "Retrying..." : "Retry Pipeline"}
            </button>
          )}
          <span className="text-2xl font-bold bg-brand-gradient bg-clip-text text-transparent">
            {isFailed ? "Error" : `${progress}%`}
          </span>
        </div>
      </div>

      <div className="h-2.5 w-full rounded-full bg-muted overflow-hidden">
        <div
          className={`h-full transition-all duration-500 ${
            isFailed ? "bg-rose-500" : "bg-brand-gradient"
          }`}
          style={{ width: `${isFailed ? 100 : Math.max(4, progress)}%` }}
        />
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
        {STAGES.map((s, idx) => {
          const completed = isDone || rank > idx;
          const active = !isDone && !isFailed && rank === idx;
          return (
            <div
              key={s.key}
              className={`flex items-center gap-2 rounded-xl border px-3 py-2.5 text-xs font-medium transition-colors ${
                completed
                  ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                  : active
                  ? "border-primary/50 bg-primary/15 text-white"
                  : isFailed && rank === idx
                  ? "border-rose-500/40 bg-rose-500/10 text-rose-300"
                  : "border-border bg-muted/40 text-muted-foreground"
              }`}
            >
              {completed ? (
                <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" />
              ) : active ? (
                <Loader2 className="h-4 w-4 shrink-0 animate-spin text-primary" />
              ) : isFailed && rank === idx ? (
                <AlertCircle className="h-4 w-4 shrink-0 text-rose-400" />
              ) : (
                <div className="h-2 w-2 rounded-full bg-border shrink-0" />
              )}
              <span>{s.label}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
}
