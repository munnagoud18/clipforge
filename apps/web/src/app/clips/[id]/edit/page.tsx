"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useSession } from "next-auth/react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowLeft,
  Download,
  GitMerge,
  Loader2,
  RefreshCw,
  Save,
  Scissors,
  Sparkles,
  Wand2,
} from "lucide-react";
import { toast } from "sonner";
import { clipApi, formatTimecode } from "@/lib/api";
import type { CaptionStyleConfig, TranscriptWord } from "@/lib/types";

export default function ClipEditorPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { data: session } = useSession();
  const qc = useQueryClient();
  const videoRef = useRef<HTMLVideoElement | null>(null);

  const { data: clip, isLoading } = useQuery({
    queryKey: ["clip", id],
    queryFn: () => clipApi.getClip(id),
    enabled: !!session && !!id,
    refetchInterval: (q) => (q.state.data?.status === "rendering" ? 3000 : false),
  });

  const { data: project } = useQuery({
    queryKey: ["project", clip?.project_id],
    queryFn: () => clipApi.getProject(clip!.project_id),
    enabled: !!session && !!clip?.project_id,
  });

  const [start, setStart] = useState(0);
  const [end, setEnd] = useState(30);
  const [title, setTitle] = useState("");
  const [hook, setHook] = useState("");
  const [captionText, setCaptionText] = useState("");
  const [hashtagsText, setHashtagsText] = useState("");
  const [captionStyle, setCaptionStyle] = useState<CaptionStyleConfig>({
    preset: "bold_pop",
    font_family: "DejaVu Sans",
    primary_color: "#FFFFFF",
    highlight_color: "#FACC15",
    position: "bottom",
    show_emojis: true,
    font_size: 64,
  });
  const [editableWords, setEditableWords] = useState<TranscriptWord[]>([]);
  const [trimMode, setTrimMode] = useState<"start" | "end">("start");
  const [currentTime, setCurrentTime] = useState(0);
  const [mergeTargetId, setMergeTargetId] = useState("");
  const [splitTimestamp, setSplitTimestamp] = useState(0);
  const [tone, setTone] = useState("punchy");

  // Hydrate local editor state when clip & transcript load
  useEffect(() => {
    if (!clip) return;
    setStart(clip.start);
    setEnd(clip.end);
    setTitle(clip.title);
    setHook(clip.hook);
    setCaptionText(clip.suggested_caption);
    setHashtagsText(clip.hashtags.join(" "));
    if (clip.caption_style) {
      setCaptionStyle((prev) => ({ ...prev, ...clip.caption_style }));
    }
    setSplitTimestamp(Number(((clip.start + clip.end) / 2).toFixed(1)));
  }, [clip]);

  const transcriptWords = useMemo(() => {
    if (!project?.transcript?.segments) return [];
    const all: TranscriptWord[] = [];
    for (const seg of project.transcript.segments) {
      if (seg.words?.length) {
        all.push(...seg.words);
      } else {
        all.push({ word: seg.text, start: seg.start, end: seg.end });
      }
    }
    return all;
  }, [project?.transcript]);

  useEffect(() => {
    if (!clip) return;
    if (clip.caption_overrides && clip.caption_overrides.length > 0) {
      setEditableWords(clip.caption_overrides);
      return;
    }
    const inside = transcriptWords.filter((w) => w.end >= start && w.start <= end);
    setEditableWords(inside);
  }, [clip, transcriptWords, start, end]);

  const activeLiveWord = useMemo(() => {
    const absTime = start + currentTime;
    return editableWords.find((w) => absTime >= w.start && absTime <= w.end) || null;
  }, [editableWords, start, currentTime]);

  const activePhrase = useMemo(() => {
    const absTime = start + currentTime;
    const idx = editableWords.findIndex((w) => absTime >= w.start && absTime <= w.end);
    if (idx === -1) return editableWords.slice(0, 3);
    const chunkStart = Math.floor(idx / 3) * 3;
    return editableWords.slice(chunkStart, chunkStart + 3);
  }, [editableWords, start, currentTime]);

  const saveAndRenderMutation = useMutation({
    mutationFn: async (rerender: boolean) => {
      const tags = hashtagsText
        .split(/[\s,]+/)
        .map((t) => t.trim())
        .filter(Boolean);
      await clipApi.updateClip(id, {
        start,
        end,
        title,
        hook,
        suggested_caption: captionText,
        hashtags: tags,
        caption_style: captionStyle,
        caption_overrides: editableWords,
      });
      if (rerender) {
        return clipApi.renderClip(id);
      }
      return clipApi.getClip(id);
    },
    onSuccess: (_data, rerender) => {
      toast.success(rerender ? "Changes saved & re-rendering MP4..." : "Clip metadata saved!");
      qc.invalidateQueries({ queryKey: ["clip", id] });
      if (clip?.project_id) qc.invalidateQueries({ queryKey: ["project", clip.project_id] });
    },
    onError: (e: Error) => toast.error(e.message),
  });

  const regenMutation = useMutation({
    mutationFn: () => clipApi.regenerateCopy(id, tone),
    onSuccess: (updated) => {
      setTitle(updated.title);
      setHook(updated.hook);
      setCaptionText(updated.suggested_caption);
      setHashtagsText(updated.hashtags.join(" "));
      toast.success("Regenerated title, hook, and hashtags!");
      qc.invalidateQueries({ queryKey: ["clip", id] });
    },
    onError: (e: Error) => toast.error(e.message),
  });

  const mergeMutation = useMutation({
    mutationFn: () => clipApi.mergeClips(id, mergeTargetId),
    onSuccess: () => {
      toast.success("Clips merged & re-rendering!");
      qc.invalidateQueries({ queryKey: ["clip", id] });
      if (clip?.project_id) qc.invalidateQueries({ queryKey: ["project", clip.project_id] });
    },
    onError: (e: Error) => toast.error(e.message),
  });

  const splitMutation = useMutation({
    mutationFn: () => clipApi.splitClip(id, splitTimestamp),
    onSuccess: () => {
      toast.success("Clip split into two parts!");
      router.push(`/projects/${clip?.project_id}`);
    },
    onError: (e: Error) => toast.error(e.message),
  });

  const handleDownload = async () => {
    try {
      const { download_url, filename } = await clipApi.downloadClip(id);
      const a = document.createElement("a");
      a.href = download_url;
      a.download = filename;
      a.target = "_blank";
      a.click();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Download failed");
    }
  };

  if (isLoading || !clip) {
    return (
      <div className="mx-auto max-w-6xl px-4 py-16 text-center text-muted-foreground">
        Loading Clip Editor...
      </div>
    );
  }

  const maxDur = project?.duration && project.duration > 0 ? project.duration : Math.max(120, end + 30);
  const siblingClips = (project?.clips || []).filter((c) => c.id !== clip.id);

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 space-y-6">
      {/* Top Bar */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <Link
            href={`/projects/${clip.project_id}`}
            className="inline-flex items-center gap-1.5 text-xs text-muted-foreground hover:text-white"
          >
            <ArrowLeft className="h-3.5 w-3.5" /> Back to Project Clips
          </Link>
          <h1 className="text-xl sm:text-2xl font-bold text-white mt-1">Clip Studio Editor</h1>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            disabled={saveAndRenderMutation.isPending}
            onClick={() => saveAndRenderMutation.mutate(false)}
            className="inline-flex items-center gap-1.5 rounded-xl border border-border bg-card px-4 py-2 text-xs font-semibold text-white hover:border-primary/50"
          >
            <Save className="h-3.5 w-3.5" /> Save Copy
          </button>
          <button
            type="button"
            disabled={saveAndRenderMutation.isPending}
            onClick={() => saveAndRenderMutation.mutate(true)}
            className="inline-flex items-center gap-1.5 rounded-xl bg-brand-gradient px-4 py-2 text-xs font-bold text-white shadow-lg shadow-primary/25"
          >
            {saveAndRenderMutation.isPending ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <RefreshCw className="h-3.5 w-3.5" />
            )}
            Save &amp; Re-Render MP4
          </button>
          <button
            type="button"
            disabled={clip.status !== "ready"}
            onClick={handleDownload}
            className="inline-flex items-center gap-1.5 rounded-xl border border-emerald-500/40 bg-emerald-500/15 px-4 py-2 text-xs font-semibold text-emerald-300 disabled:opacity-40"
          >
            <Download className="h-3.5 w-3.5" /> Download
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left: Preview Player + Live Caption Overlay */}
        <div className="lg:col-span-5 space-y-4">
          <div className="relative mx-auto aspect-[9/16] max-h-[560px] w-full max-w-[330px] rounded-2xl border border-border bg-black overflow-hidden shadow-2xl">
            {clip.output_url ? (
              <video
                ref={videoRef}
                src={clip.output_url}
                controls
                onTimeUpdate={(e) => setCurrentTime(e.currentTarget.currentTime)}
                className="h-full w-full object-contain"
              />
            ) : (
              <div className="h-full flex flex-col items-center justify-center text-muted-foreground gap-2">
                <Loader2 className="h-6 w-6 animate-spin text-primary" />
                <span className="text-xs">Rendering preview ({clip.status})...</span>
              </div>
            )}

            {/* Live Caption Style Preview Overlay */}
            <div
              className={`pointer-events-none absolute inset-x-4 flex justify-center text-center ${
                captionStyle.position === "top"
                  ? "top-10"
                  : captionStyle.position === "center"
                  ? "top-1/2 -translate-y-1/2"
                  : "bottom-16"
              }`}
            >
              <div className="rounded-lg bg-black/45 px-2.5 py-1 backdrop-blur-[2px]">
                {activePhrase.map((w, idx) => {
                  const isActive = activeLiveWord && w.start === activeLiveWord.start;
                  return (
                    <span
                      key={`${w.start}-${idx}`}
                      className={`mx-1 font-extrabold drop-shadow-[0_2px_4px_rgba(0,0,0,0.9)] ${
                        captionStyle.preset === "bold_pop" ? "uppercase text-base" : "text-sm"
                      }`}
                      style={{
                        color: isActive ? captionStyle.highlight_color : captionStyle.primary_color,
                      }}
                    >
                      {w.word}
                    </span>
                  );
                })}
              </div>
            </div>
          </div>

          {/* Caption Style Controls */}
          <div className="rounded-2xl border border-border bg-card p-4 space-y-3">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
              Caption Styling
            </h3>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-[11px] text-muted-foreground mb-1">Preset</label>
                <select
                  value={captionStyle.preset}
                  onChange={(e) =>
                    setCaptionStyle({
                      ...captionStyle,
                      preset: e.target.value as CaptionStyleConfig["preset"],
                    })
                  }
                  className="w-full rounded-lg border border-border bg-background px-2.5 py-1.5 text-xs text-white"
                >
                  <option value="bold_pop">Bold Pop (Hormozi)</option>
                  <option value="karaoke">Karaoke</option>
                  <option value="classic">Classic</option>
                  <option value="minimal">Minimal</option>
                </select>
              </div>
              <div>
                <label className="block text-[11px] text-muted-foreground mb-1">Position</label>
                <select
                  value={captionStyle.position}
                  onChange={(e) =>
                    setCaptionStyle({
                      ...captionStyle,
                      position: e.target.value as CaptionStyleConfig["position"],
                    })
                  }
                  className="w-full rounded-lg border border-border bg-background px-2.5 py-1.5 text-xs text-white"
                >
                  <option value="bottom">Bottom</option>
                  <option value="center">Center</option>
                  <option value="top">Top</option>
                </select>
              </div>
              <div className="flex items-center justify-between rounded-lg border border-border bg-background px-2.5 py-1.5">
                <span className="text-[11px] text-muted-foreground">Primary</span>
                <input
                  type="color"
                  value={captionStyle.primary_color}
                  onChange={(e) => setCaptionStyle({ ...captionStyle, primary_color: e.target.value })}
                  className="h-5 w-7 bg-transparent cursor-pointer"
                />
              </div>
              <div className="flex items-center justify-between rounded-lg border border-border bg-background px-2.5 py-1.5">
                <span className="text-[11px] text-muted-foreground">Highlight</span>
                <input
                  type="color"
                  value={captionStyle.highlight_color}
                  onChange={(e) => setCaptionStyle({ ...captionStyle, highlight_color: e.target.value })}
                  className="h-5 w-7 bg-transparent cursor-pointer"
                />
              </div>
            </div>
            <label className="inline-flex items-center gap-2 text-xs text-muted-foreground cursor-pointer">
              <input
                type="checkbox"
                checked={captionStyle.show_emojis}
                onChange={(e) => setCaptionStyle({ ...captionStyle, show_emojis: e.target.checked })}
                className="accent-primary"
              />
              Include auto-emojis in burned captions
            </label>
          </div>
        </div>

        {/* Right: Timeline Trim, Transcript Word Editor, AI Copy, Merge/Split */}
        <div className="lg:col-span-7 space-y-5">
          {/* Trim Timeline */}
          <div className="rounded-2xl border border-border bg-card p-5 space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-white">Timeline Trim Handles</h2>
              <span className="text-xs font-mono text-primary">
                {formatTimecode(start)} → {formatTimecode(end)} ({Math.max(0, end - start).toFixed(1)}s)
              </span>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <div className="flex justify-between text-[11px] text-muted-foreground mb-1">
                  <span>Start ({start.toFixed(1)}s)</span>
                </div>
                <input
                  type="range"
                  min={0}
                  max={Math.max(0, end - 2)}
                  step={0.1}
                  value={start}
                  onChange={(e) => setStart(Number(e.target.value))}
                  className="w-full accent-emerald-400"
                />
              </div>
              <div>
                <div className="flex justify-between text-[11px] text-muted-foreground mb-1">
                  <span>End ({end.toFixed(1)}s)</span>
                </div>
                <input
                  type="range"
                  min={start + 2}
                  max={maxDur}
                  step={0.1}
                  value={end}
                  onChange={(e) => setEnd(Number(e.target.value))}
                  className="w-full accent-pink-400"
                />
              </div>
            </div>

            {/* Interactive Click-Word-To-Trim Transcript */}
            <div className="space-y-2 pt-2 border-t border-border/60">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-xs text-muted-foreground">
                  Click any transcript word to snap trim boundary:
                </span>
                <div className="inline-flex rounded-lg border border-border bg-background p-0.5 text-[11px]">
                  <button
                    type="button"
                    onClick={() => setTrimMode("start")}
                    className={`rounded-md px-2.5 py-1 font-medium ${
                      trimMode === "start" ? "bg-emerald-500/20 text-emerald-300" : "text-muted-foreground"
                    }`}
                  >
                    Set Start
                  </button>
                  <button
                    type="button"
                    onClick={() => setTrimMode("end")}
                    className={`rounded-md px-2.5 py-1 font-medium ${
                      trimMode === "end" ? "bg-pink-500/20 text-pink-300" : "text-muted-foreground"
                    }`}
                  >
                    Set End
                  </button>
                </div>
              </div>

              <div className="max-h-44 overflow-y-auto rounded-xl border border-border bg-background p-3 leading-relaxed text-xs flex flex-wrap gap-1">
                {transcriptWords
                  .filter((w) => w.end >= Math.max(0, start - 20) && w.start <= end + 20)
                  .map((w, idx) => {
                    const inside = w.end >= start && w.start <= end;
                    return (
                      <button
                        key={`${w.start}-${idx}`}
                        type="button"
                        onClick={() => {
                          if (trimMode === "start" && w.start < end - 2) setStart(Number(w.start.toFixed(2)));
                          if (trimMode === "end" && w.end > start + 2) setEnd(Number(w.end.toFixed(2)));
                        }}
                        className={`rounded px-1 py-0.5 transition-colors ${
                          inside
                            ? "bg-primary/25 text-white border border-primary/40"
                            : "text-muted-foreground hover:text-white hover:bg-muted"
                        }`}
                        title={`${w.start.toFixed(2)}s - ${w.end.toFixed(2)}s`}
                      >
                        {w.word}
                      </button>
                    );
                  })}
              </div>
            </div>
          </div>

          {/* Live Caption Text Override */}
          <div className="rounded-2xl border border-border bg-card p-5 space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-white">Edit Burned-In Caption Words</h2>
              <span className="text-[11px] text-muted-foreground">{editableWords.length} words</span>
            </div>
            <div className="max-h-36 overflow-y-auto flex flex-wrap gap-1.5 rounded-xl border border-border bg-background p-3">
              {editableWords.map((w, idx) => (
                <input
                  key={`${w.start}-${idx}`}
                  value={w.word}
                  onChange={(e) => {
                    const next = [...editableWords];
                    next[idx] = { ...next[idx], word: e.target.value };
                    setEditableWords(next);
                  }}
                  style={{ width: `${Math.max(4, w.word.length + 2)}ch` }}
                  className="rounded border border-border bg-card px-1.5 py-0.5 text-xs text-white focus:border-primary focus:outline-none"
                />
              ))}
            </div>
          </div>

          {/* Metadata & AI Copy Regeneration */}
          <div className="rounded-2xl border border-border bg-card p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-white flex items-center gap-1.5">
                <Sparkles className="h-4 w-4 text-primary" /> Copy, Hook &amp; Hashtags
              </h2>
              <div className="flex items-center gap-2">
                <select
                  value={tone}
                  onChange={(e) => setTone(e.target.value)}
                  className="rounded-lg border border-border bg-background px-2.5 py-1.5 text-xs text-white"
                >
                  <option value="punchy">Punchy / Bold</option>
                  <option value="curiosity">Curiosity Gap</option>
                  <option value="storytelling">Storytelling</option>
                  <option value="educational">Educational</option>
                </select>
                <button
                  type="button"
                  disabled={regenMutation.isPending}
                  onClick={() => regenMutation.mutate()}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-primary/40 bg-primary/15 px-3 py-1.5 text-xs font-semibold text-primary hover:bg-primary/25"
                >
                  {regenMutation.isPending ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Wand2 className="h-3.5 w-3.5" />
                  )}
                  Regenerate AI Copy
                </button>
              </div>
            </div>

            <div className="space-y-3">
              <div>
                <label className="block text-[11px] text-muted-foreground mb-1">Clip Title</label>
                <input
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  className="w-full rounded-xl border border-border bg-background px-3 py-2 text-sm text-white"
                />
              </div>
              <div>
                <label className="block text-[11px] text-muted-foreground mb-1">3-Second Intro Hook</label>
                <input
                  value={hook}
                  onChange={(e) => setHook(e.target.value)}
                  className="w-full rounded-xl border border-border bg-background px-3 py-2 text-sm text-white"
                />
              </div>
              <div>
                <label className="block text-[11px] text-muted-foreground mb-1">Social Post Caption</label>
                <textarea
                  rows={2}
                  value={captionText}
                  onChange={(e) => setCaptionText(e.target.value)}
                  className="w-full rounded-xl border border-border bg-background px-3 py-2 text-xs text-white"
                />
              </div>
              <div>
                <label className="block text-[11px] text-muted-foreground mb-1">Hashtags</label>
                <input
                  value={hashtagsText}
                  onChange={(e) => setHashtagsText(e.target.value)}
                  className="w-full rounded-xl border border-border bg-background px-3 py-2 text-xs text-white"
                />
              </div>
            </div>
          </div>

          {/* Merge & Split Controls */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="rounded-2xl border border-border bg-card p-4 space-y-2.5">
              <h3 className="text-xs font-semibold text-white flex items-center gap-1.5">
                <Scissors className="h-3.5 w-3.5 text-primary" /> Split This Clip
              </h3>
              <div className="flex gap-2">
                <input
                  type="number"
                  step={0.5}
                  min={start + 3}
                  max={end - 3}
                  value={splitTimestamp}
                  onChange={(e) => setSplitTimestamp(Number(e.target.value))}
                  className="w-28 rounded-lg border border-border bg-background px-2.5 py-1.5 text-xs text-white"
                />
                <button
                  type="button"
                  disabled={splitMutation.isPending}
                  onClick={() => splitMutation.mutate()}
                  className="flex-1 rounded-lg border border-border bg-muted px-3 py-1.5 text-xs font-medium text-white hover:border-primary/50"
                >
                  Split at {splitTimestamp}s
                </button>
              </div>
            </div>

            <div className="rounded-2xl border border-border bg-card p-4 space-y-2.5">
              <h3 className="text-xs font-semibold text-white flex items-center gap-1.5">
                <GitMerge className="h-3.5 w-3.5 text-primary" /> Merge With Another Clip
              </h3>
              <div className="flex gap-2">
                <select
                  value={mergeTargetId}
                  onChange={(e) => setMergeTargetId(e.target.value)}
                  className="flex-1 min-w-0 rounded-lg border border-border bg-background px-2 py-1.5 text-xs text-white"
                >
                  <option value="">Select clip...</option>
                  {siblingClips.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.title.slice(0, 28)} ({formatTimecode(c.start)})
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  disabled={!mergeTargetId || mergeMutation.isPending}
                  onClick={() => mergeMutation.mutate()}
                  className="rounded-lg border border-border bg-muted px-3 py-1.5 text-xs font-medium text-white disabled:opacity-40"
                >
                  Merge
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
