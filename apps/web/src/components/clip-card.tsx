"use client";

import Link from "next/link";
import { useState } from "react";
import { Check, Copy, Download, Edit3, Loader2, Share2, Sparkles } from "lucide-react";
import { toast } from "sonner";
import { clipApi, formatTimecode } from "@/lib/api";
import type { ClipItem } from "@/lib/types";
import { ViralityRing } from "./virality-ring";

interface ClipCardProps {
  clip: ClipItem;
  readOnly?: boolean;
}

export function ClipCard({ clip, readOnly = false }: ClipCardProps) {
  const [copied, setCopied] = useState(false);
  const [downloading, setDownloading] = useState(false);

  const duration = Math.max(0, Math.round(clip.end - clip.start));

  const handleCopyMeta = async () => {
    const text = `${clip.title}\n\n${clip.suggested_caption}\n\n${clip.hashtags.join(" ")}`;
    await navigator.clipboard.writeText(text);
    setCopied(true);
    toast.success("Title, caption & hashtags copied!");
    setTimeout(() => setCopied(false), 2000);
  };

  const handleDownload = async () => {
    if (readOnly && clip.output_url) {
      window.open(clip.output_url, "_blank");
      return;
    }
    setDownloading(true);
    try {
      const { download_url, filename } = await clipApi.downloadClip(clip.id);
      const a = document.createElement("a");
      a.href = download_url;
      a.download = filename;
      a.target = "_blank";
      a.click();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Download failed");
    } finally {
      setDownloading(false);
    }
  };

  return (
    <div className="group flex flex-col rounded-2xl border border-border bg-card overflow-hidden hover:border-primary/40 transition-all">
      {/* Video Preview */}
      <div className="relative aspect-[9/16] max-h-[420px] w-full bg-black flex items-center justify-center overflow-hidden">
        {clip.status === "ready" && clip.output_url ? (
          <video
            src={clip.output_url}
            controls
            playsInline
            preload="metadata"
            className="h-full w-full object-contain"
          />
        ) : clip.status === "failed" ? (
          <div className="p-6 text-center text-xs text-rose-400">
            Render failed: {clip.error_message || "Unknown FFmpeg error"}
          </div>
        ) : (
          <div className="flex flex-col items-center gap-2 text-muted-foreground">
            <Loader2 className="h-7 w-7 animate-spin text-primary" />
            <span className="text-xs font-medium">Rendering MP4...</span>
          </div>
        )}

        <div className="pointer-events-none absolute top-3 left-3 rounded-full bg-black/70 backdrop-blur px-2.5 py-1 text-[11px] font-medium text-white border border-white/10">
          {formatTimecode(clip.start)} – {formatTimecode(clip.end)} ({duration}s)
        </div>
      </div>

      {/* Content */}
      <div className="flex flex-1 flex-col p-4 space-y-3">
        <div className="flex items-start justify-between gap-2">
          <h3 className="font-semibold text-white text-base leading-snug line-clamp-2">{clip.title}</h3>
          <ViralityRing
            score={clip.score}
            breakdown={clip.score_breakdown}
            reasoning={clip.reasoning}
          />
        </div>

        <div className="rounded-lg border border-primary/20 bg-primary/10 px-3 py-2">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-primary flex items-center gap-1 mb-0.5">
            <Sparkles className="h-3 w-3" /> 3s Hook
          </p>
          <p className="text-xs text-slate-200">{clip.hook}</p>
        </div>

        <p className="text-xs text-muted-foreground line-clamp-2">{clip.suggested_caption}</p>

        <div className="flex flex-wrap gap-1.5">
          {clip.hashtags.slice(0, 5).map((tag) => (
            <span
              key={tag}
              className="rounded-md bg-muted px-2 py-0.5 text-[11px] text-slate-300 border border-border"
            >
              {tag}
            </span>
          ))}
        </div>

        <div className="mt-auto pt-3 border-t border-border/70 space-y-2">
          <div className="grid grid-cols-3 gap-2">
            <button
              type="button"
              onClick={handleDownload}
              disabled={clip.status !== "ready" || downloading}
              className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-brand-gradient px-3 py-2 text-xs font-semibold text-white disabled:opacity-40 hover:opacity-95 transition-opacity"
            >
              {downloading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Download className="h-3.5 w-3.5" />}
              MP4
            </button>

            {!readOnly && (
              <Link
                href={`/clips/${clip.id}/edit`}
                className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-border bg-muted/60 px-3 py-2 text-xs font-medium text-white hover:border-primary/50 transition-colors"
              >
                <Edit3 className="h-3.5 w-3.5" />
                Edit
              </Link>
            )}

            <button
              type="button"
              onClick={handleCopyMeta}
              className={`inline-flex items-center justify-center gap-1.5 rounded-lg border border-border bg-muted/60 px-3 py-2 text-xs font-medium text-white hover:border-primary/50 transition-colors ${
                readOnly ? "col-span-2" : ""
              }`}
            >
              {copied ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
              {copied ? "Copied" : "Copy"}
            </button>
          </div>

          <div className="flex items-center justify-between text-[10px] text-muted-foreground pt-1">
            <span className="inline-flex items-center gap-1">
              <Share2 className="h-3 w-3" /> Direct Publish:
            </span>
            <div className="flex gap-1.5">
              <span className="rounded bg-muted px-1.5 py-0.5 border border-border/80">
                YouTube Shorts · Soon
              </span>
              <span className="rounded bg-muted px-1.5 py-0.5 border border-border/80">
                TikTok · Soon
              </span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
