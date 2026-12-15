"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useSession } from "next-auth/react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { ArrowLeft, Check, Clock, FileText, Share2 } from "lucide-react";
import { toast } from "sonner";
import { API_BASE, clipApi, formatTimecode, getApiToken } from "@/lib/api";
import { ClipCard } from "@/components/clip-card";
import { ProgressStepper } from "@/components/progress-stepper";

export default function ProjectDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { data: session } = useSession();
  const qc = useQueryClient();

  const [liveStage, setLiveStage] = useState<string | null>(null);
  const [liveProgress, setLiveProgress] = useState<number | null>(null);
  const [liveStatus, setLiveStatus] = useState<string | null>(null);
  const [liveMessage, setLiveMessage] = useState<string>("");
  const [liveError, setLiveError] = useState<string | null>(null);
  const [showTranscript, setShowTranscript] = useState(false);
  const [copiedShare, setCopiedShare] = useState(false);

  const [retrying, setRetrying] = useState(false);

  const { data: project, isLoading, error } = useQuery({
    queryKey: ["project", id],
    queryFn: () => clipApi.getProject(id),
    enabled: !!session && !!id,
    refetchInterval: (q) => {
      const s = q.state.data?.status;
      return s === "completed" || s === "failed" ? false : 3000;
    },
  });

  const handleRetry = async () => {
    setRetrying(true);
    setLiveError(null);
    try {
      const updated = await clipApi.retryProject(id);
      setLiveStage(updated.current_stage);
      setLiveProgress(updated.progress);
      setLiveStatus(updated.status);
      setLiveMessage("Resuming pipeline...");
      qc.invalidateQueries({ queryKey: ["project", id] });
      toast.success("Pipeline resumed!");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Retry failed");
    } finally {
      setRetrying(false);
    }
  };

  // Subscribe to SSE live progress stream
  useEffect(() => {
    if (!session || !id) return;
    if (project?.status === "completed" || project?.status === "failed") return;

    let es: EventSource | null = null;
    let cancelled = false;

    (async () => {
      const token = await getApiToken();
      if (!token || cancelled) return;

      es = new EventSource(`${API_BASE}/api/projects/${id}/events?token=${encodeURIComponent(token)}`);
      es.onmessage = (evt) => {
        try {
          const payload = JSON.parse(evt.data);
          if (payload.stage) setLiveStage(payload.stage);
          if (typeof payload.progress === "number") setLiveProgress(payload.progress);
          if (payload.status) setLiveStatus(payload.status);
          if (payload.message) setLiveMessage(payload.message);
          if (payload.error) setLiveError(payload.error);

          if (["clip_ready", "project_completed", "project_failed"].includes(payload.type)) {
            qc.invalidateQueries({ queryKey: ["project", id] });
          }
          if (payload.type === "project_completed" || payload.type === "project_failed") {
            es?.close();
          }
        } catch {
          // ignore malformed keepalive
        }
      };
    })();

    return () => {
      cancelled = true;
      es?.close();
    };
  }, [id, session, project?.status, qc]);

  const copyShareLink = async () => {
    if (!project) return;
    const url = `${window.location.origin}/share/${project.share_token}`;
    await navigator.clipboard.writeText(url);
    setCopiedShare(true);
    toast.success("Shareable preview link copied!");
    setTimeout(() => setCopiedShare(false), 2000);
  };

  if (isLoading) {
    return (
      <div className="mx-auto max-w-7xl px-4 py-10 space-y-6">
        <div className="h-32 rounded-2xl bg-card border border-border animate-pulse" />
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-6">
          {[1, 2, 3].map((i) => (
            <div key={i} className="h-[460px] rounded-2xl bg-card border border-border animate-pulse" />
          ))}
        </div>
      </div>
    );
  }

  if (error || !project) {
    return (
      <div className="mx-auto max-w-xl px-4 py-20 text-center space-y-4">
        <p className="text-rose-400 text-sm">
          {error instanceof Error ? error.message : "Project not found."}
        </p>
        <Link href="/dashboard" className="text-primary text-sm underline">
          Back to Dashboard
        </Link>
      </div>
    );
  }

  const stage = liveStage ?? project.current_stage;
  const progress = liveProgress ?? project.progress;
  const status = liveStatus ?? project.status;
  const errMsg = liveError ?? project.error_message;

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 space-y-8">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="space-y-1">
          <Link href="/dashboard" className="inline-flex items-center gap-1.5 text-xs text-muted-foreground hover:text-white">
            <ArrowLeft className="h-3.5 w-3.5" /> Back to Dashboard
          </Link>
          <h1 className="text-2xl font-bold text-white">{project.title}</h1>
          <div className="flex flex-wrap items-center gap-4 text-xs text-muted-foreground">
            {project.channel && <span>{project.channel}</span>}
            <span className="inline-flex items-center gap-1">
              <Clock className="h-3.5 w-3.5" /> {formatTimecode(project.duration)}
            </span>
            <span>{project.clips.length} clips generated</span>
          </div>
        </div>

        <div className="flex items-center gap-2.5">
          {project.transcript && (
            <button
              type="button"
              onClick={() => setShowTranscript((v) => !v)}
              className="inline-flex items-center gap-1.5 rounded-xl border border-border bg-card px-4 py-2 text-xs font-medium text-white hover:border-primary/50"
            >
              <FileText className="h-4 w-4 text-primary" />
              {showTranscript ? "Hide Transcript" : "Full Transcript"}
            </button>
          )}
          <button
            type="button"
            onClick={copyShareLink}
            className="inline-flex items-center gap-1.5 rounded-xl border border-border bg-card px-4 py-2 text-xs font-medium text-white hover:border-primary/50"
          >
            {copiedShare ? <Check className="h-4 w-4 text-emerald-400" /> : <Share2 className="h-4 w-4 text-primary" />}
            {copiedShare ? "Link Copied" : "Share Preview"}
          </button>
        </div>
      </div>

      <ProgressStepper
        stage={stage}
        progress={progress}
        status={status}
        message={liveMessage}
        error={errMsg}
        onRetry={handleRetry}
        retrying={retrying}
      />

      {showTranscript && project.transcript && (
        <div className="rounded-2xl border border-border bg-card p-5 max-h-80 overflow-y-auto space-y-2">
          <h3 className="text-sm font-semibold text-white mb-2">
            Source Transcript ({project.transcript.language.toUpperCase()})
          </h3>
          {project.transcript.segments.map((seg) => (
            <div key={seg.id} className="text-xs leading-relaxed text-slate-300">
              <span className="text-primary font-mono mr-2">[{formatTimecode(seg.start)}]</span>
              {seg.speaker && <span className="text-cyan-400 font-semibold mr-1.5">{seg.speaker}:</span>}
              <span>{seg.text}</span>
            </div>
          ))}
        </div>
      )}

      {project.clips.length > 0 && (
        <section className="space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-xl font-bold text-white">AI-Ranked Viral Clips</h2>
            <span className="text-xs text-muted-foreground">Sorted highest virality score first</span>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-6">
            {project.clips.map((clip) => (
              <ClipCard key={clip.id} clip={clip} />
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
