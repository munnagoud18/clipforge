"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useSession } from "next-auth/react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import {
  Clock,
  Film,
  Layers,
  Loader2,
  Plus,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";
import { toast } from "sonner";
import { clipApi, formatTimecode } from "@/lib/api";
import { useClipStore } from "@/store/useClipStore";

export default function DashboardPage() {
  const { data: session, status: authStatus } = useSession();
  const router = useRouter();
  const qc = useQueryClient();
  const { options } = useClipStore();

  const [batchOpen, setBatchOpen] = useState(false);
  const [batchText, setBatchText] = useState("");
  const [batchTos, setBatchTos] = useState(false);

  const { data: projects, isLoading } = useQuery({
    queryKey: ["projects"],
    queryFn: clipApi.listProjects,
    enabled: !!session,
    refetchInterval: 8000,
  });

  const { data: usage } = useQuery({
    queryKey: ["usage"],
    queryFn: clipApi.getUsage,
    enabled: !!session,
  });

  const deleteMutation = useMutation({
    mutationFn: clipApi.deleteProject,
    onSuccess: () => {
      toast.success("Project deleted");
      qc.invalidateQueries({ queryKey: ["projects"] });
    },
    onError: (e: Error) => toast.error(e.message),
  });

  const batchMutation = useMutation({
    mutationFn: async () => {
      const urls = batchText
        .split(/\r?\n/)
        .map((u) => u.trim())
        .filter(Boolean);
      if (urls.length === 0) throw new Error("Paste at least one video URL.");
      return clipApi.createBatchProjects(urls, batchTos, options);
    },
    onSuccess: (created) => {
      toast.success(`Queued ${created.length} video projects!`);
      setBatchOpen(false);
      setBatchText("");
      qc.invalidateQueries({ queryKey: ["projects"] });
    },
    onError: (e: Error) => toast.error(e.message),
  });

  if (authStatus === "unauthenticated") {
    return (
      <div className="mx-auto max-w-lg px-4 py-20 text-center space-y-4">
        <h1 className="text-2xl font-bold text-white">Sign in to view your dashboard</h1>
        <p className="text-sm text-muted-foreground">
          Track active AI clipping jobs, edit transcripts, and manage exports.
        </p>
        <Link
          href="/login"
          className="inline-flex rounded-xl bg-brand-gradient px-6 py-3 text-sm font-bold text-white"
        >
          Sign In
        </Link>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6 space-y-8">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-bold text-white">Your Projects</h1>
          <p className="text-sm text-muted-foreground">
            Manage your video repurposing pipeline and viral clip exports.
          </p>
        </div>
        <div className="flex flex-wrap gap-3">
          <button
            type="button"
            onClick={() => setBatchOpen(true)}
            className="inline-flex items-center gap-2 rounded-xl border border-border bg-card px-4 py-2.5 text-sm font-medium text-white hover:border-primary/50 transition-colors"
          >
            <Layers className="h-4 w-4 text-primary" />
            Batch Mode
          </button>
          <Link
            href="/"
            className="inline-flex items-center gap-2 rounded-xl bg-brand-gradient px-5 py-2.5 text-sm font-bold text-white shadow-lg shadow-primary/25 hover:opacity-95"
          >
            <Plus className="h-4 w-4" />
            New Video
          </Link>
        </div>
      </div>

      {/* Usage Banner */}
      {usage && (
        <div className="rounded-2xl border border-border bg-card p-5 grid grid-cols-1 sm:grid-cols-3 gap-4 items-center">
          <div>
            <p className="text-xs text-muted-foreground">Current Plan</p>
            <p className="text-lg font-bold text-white flex items-center gap-2">
              Free Forever
              <span className="rounded-full bg-emerald-500/15 border border-emerald-500/30 px-2 py-0.5 text-[11px] font-semibold text-emerald-300">
                1080p · No Watermark
              </span>
            </p>
          </div>
          <div>
            <div className="flex justify-between text-xs mb-1">
              <span className="text-muted-foreground">Videos Processed</span>
              <span className="font-semibold text-white">
                {usage.monthly_videos_used} / Unlimited
              </span>
            </div>
            <div className="h-2 rounded-full bg-muted overflow-hidden">
              <div className="h-full bg-brand-gradient w-full opacity-70" />
            </div>
          </div>
          <div>
            <div className="flex justify-between text-xs mb-1">
              <span className="text-muted-foreground">Processed Minutes</span>
              <span className="font-semibold text-white">
                {usage.monthly_minutes_used} min / Unlimited
              </span>
            </div>
            <div className="h-2 rounded-full bg-muted overflow-hidden">
              <div className="h-full bg-cyan-400 w-full opacity-70" />
            </div>
          </div>
        </div>
      )}

      {/* Projects Grid */}
      {isLoading ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-5">
          {[1, 2, 3].map((n) => (
            <div key={n} className="h-64 rounded-2xl border border-border bg-card animate-pulse" />
          ))}
        </div>
      ) : !projects || projects.length === 0 ? (
        <div className="rounded-3xl border border-dashed border-border bg-card/50 p-14 text-center space-y-4">
          <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-primary/15 text-primary">
            <Sparkles className="h-7 w-7" />
          </div>
          <h2 className="text-xl font-semibold text-white">No projects yet</h2>
          <p className="text-sm text-muted-foreground max-w-md mx-auto">
            Paste a YouTube, Twitch, X, or podcast URL on the home page to generate your first batch
            of viral clips.
          </p>
          <button
            type="button"
            onClick={() => router.push("/")}
            className="inline-flex items-center gap-2 rounded-xl bg-brand-gradient px-6 py-3 text-sm font-bold text-white"
          >
            <Plus className="h-4 w-4" /> Create First Project
          </button>
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-5">
          {projects.map((p) => (
            <div
              key={p.id}
              className="group rounded-2xl border border-border bg-card overflow-hidden hover:border-primary/40 transition-all flex flex-col"
            >
              <Link href={`/projects/${p.id}`} className="relative aspect-video bg-black block overflow-hidden">
                {p.thumbnail ? (
                  <img
                    src={p.thumbnail}
                    alt={p.title}
                    className="h-full w-full object-cover group-hover:scale-105 transition-transform duration-300"
                  />
                ) : (
                  <div className="h-full w-full flex items-center justify-center text-muted-foreground">
                    <Film className="h-10 w-10" />
                  </div>
                )}
                <span
                  className={`absolute top-3 left-3 rounded-full px-2.5 py-0.5 text-[11px] font-semibold border backdrop-blur ${
                    p.status === "completed"
                      ? "bg-emerald-500/20 border-emerald-400/40 text-emerald-300"
                      : p.status === "failed"
                      ? "bg-rose-500/20 border-rose-400/40 text-rose-300"
                      : "bg-primary/25 border-primary/40 text-white"
                  }`}
                >
                  {p.status === "completed" ? "Ready" : p.status === "failed" ? "Failed" : `${p.current_stage} · ${p.progress}%`}
                </span>
              </Link>

              <div className="p-4 flex-1 flex flex-col justify-between space-y-3">
                <div>
                  <Link href={`/projects/${p.id}`} className="font-semibold text-white text-sm line-clamp-2 hover:text-primary">
                    {p.title}
                  </Link>
                  <div className="mt-1.5 flex items-center gap-4 text-xs text-muted-foreground">
                    <span className="inline-flex items-center gap-1">
                      <Clock className="h-3.5 w-3.5" /> {formatTimecode(p.duration)}
                    </span>
                    <span>{p.clip_count} clips</span>
                  </div>
                </div>

                <div className="flex items-center justify-between pt-2 border-t border-border/70">
                  <Link
                    href={`/projects/${p.id}`}
                    className="text-xs font-semibold text-primary hover:underline"
                  >
                    Open Clips →
                  </Link>
                  <button
                    type="button"
                    onClick={() => deleteMutation.mutate(p.id)}
                    className="rounded-lg p-1.5 text-muted-foreground hover:text-rose-400 hover:bg-muted transition-colors"
                    title="Delete project"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Batch Modal */}
      {batchOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
          <div className="w-full max-w-lg rounded-3xl border border-border bg-card p-6 space-y-4 shadow-2xl">
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-bold text-white">Batch Mode (Up to 10 URLs)</h2>
              <button onClick={() => setBatchOpen(false)} className="text-muted-foreground hover:text-white">
                <X className="h-5 w-5" />
              </button>
            </div>
            <p className="text-xs text-muted-foreground">
              Paste one video URL per line. All videos will use your current preset options ({options.num_clips} clips, {options.aspect_ratio}).
            </p>
            <textarea
              rows={5}
              value={batchText}
              onChange={(e) => setBatchText(e.target.value)}
              placeholder={"https://www.youtube.com/watch?v=...\nhttps://www.youtube.com/watch?v=..."}
              className="w-full rounded-xl border border-border bg-background p-3 text-xs text-white focus:border-primary focus:outline-none"
            />
            <label className="flex items-start gap-2 text-xs text-muted-foreground">
              <input
                type="checkbox"
                checked={batchTos}
                onChange={(e) => setBatchTos(e.target.checked)}
                className="mt-0.5 accent-primary"
              />
              <span>I confirm I own or have permission to repurpose all listed videos.</span>
            </label>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setBatchOpen(false)}
                className="rounded-xl border border-border px-4 py-2 text-xs font-medium text-muted-foreground"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={batchMutation.isPending || !batchTos}
                onClick={() => batchMutation.mutate()}
                className="inline-flex items-center gap-2 rounded-xl bg-brand-gradient px-5 py-2 text-xs font-bold text-white disabled:opacity-50"
              >
                {batchMutation.isPending && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                Queue Batch
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
