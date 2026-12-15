"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useSession } from "next-auth/react";
import { useState } from "react";
import {
  CheckCircle2,
  ChevronDown,
  Clock,
  Film,
  Flame,
  Link2,
  Loader2,
  Play,
  Scissors,
  ShieldCheck,
  Sparkles,
  Upload,
  Wand2,
} from "lucide-react";
import { toast } from "sonner";
import { clipApi, formatTimecode } from "@/lib/api";
import type { VideoMetadata } from "@/lib/types";
import { useClipStore } from "@/store/useClipStore";
import { OptionsPanel } from "@/components/options-panel";

const FAQS = [
  {
    q: "Which video links are supported?",
    a: "YouTube, Vimeo, Twitch VODs, X/Twitter, Instagram, TikTok, Facebook, and direct .mp4/.mov/.webm URLs—or upload local video files up to 2 GB.",
  },
  {
    q: "How does AI virality scoring work?",
    a: "We combine word-level speech transcripts, visual scene cuts, and audio energy peaks, then score each self-contained story arc on Hook, Emotion, Novelty, Shareability, and Completeness.",
  },
  {
    q: "Will my clips cut off mid-sentence?",
    a: "No. ClipForge snaps every start and end boundary to natural sentence boundaries and word timestamps so clips always open cleanly and land their payoff.",
  },
  {
    q: "Is ClipForge free to use?",
    a: "Yes — ClipForge is 100% free of cost with unlimited videos, full 1080p HD exports, zero watermark, batch processing, and all caption styles unlocked.",
  },
];

export default function LandingPage() {
  const router = useRouter();
  const { data: session } = useSession();
  const plan = (session?.user as { plan?: string } | undefined)?.plan || "free";
  const { options } = useClipStore();

  const [mode, setMode] = useState<"url" | "upload">("url");
  const [urlInput, setUrlInput] = useState("");
  const [validating, setValidating] = useState(false);
  const [meta, setMeta] = useState<VideoMetadata | null>(null);
  const [urlError, setUrlError] = useState<string | null>(null);

  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [uploadedS3Key, setUploadedS3Key] = useState<string | null>(null);

  const [tosAccepted, setTosAccepted] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [openFaq, setOpenFaq] = useState<number | null>(0);

  const handleValidateUrl = async () => {
    if (!urlInput.trim()) return;
    setValidating(true);
    setUrlError(null);
    setMeta(null);
    try {
      const result = await clipApi.validateUrl(urlInput.trim());
      setMeta(result);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Could not validate video URL.";
      setUrlError(msg);
      toast.error(msg);
    } finally {
      setValidating(false);
    }
  };

  const handleFileSelect = (file: File | null) => {
    if (!file) return;
    const maxBytes = 2 * 1024 * 1024 * 1024;
    if (file.size > maxBytes) {
      toast.error("File exceeds the 2 GB upload limit.");
      return;
    }
    setUploadFile(file);
    setUploadedS3Key(null);
    setUploadProgress(0);
  };

  const uploadToPresignedUrl = (url: string, file: File) =>
    new Promise<void>((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("PUT", url);
      xhr.setRequestHeader("Content-Type", file.type || "video/mp4");
      xhr.upload.onprogress = (evt) => {
        if (evt.lengthComputable) {
          setUploadProgress(Math.round((evt.loaded / evt.total) * 100));
        }
      };
      xhr.onload = () => {
        if (xhr.status >= 200 && xhr.status < 300) resolve();
        else reject(new Error(`Upload failed with status ${xhr.status}`));
      };
      xhr.onerror = () => reject(new Error("Network error during upload."));
      xhr.send(file);
    });

  const handleGenerate = async () => {
    if (!session) {
      toast.info("Please sign in first to generate and save your clips.");
      router.push("/login");
      return;
    }
    if (!tosAccepted) {
      toast.error("Please confirm you own the content or have permission to repurpose it.");
      return;
    }

    setSubmitting(true);
    try {
      let s3Key = uploadedS3Key;
      let title = meta?.title;

      if (mode === "upload") {
        if (!uploadFile) {
          toast.error("Please select a video file first.");
          setSubmitting(false);
          return;
        }
        if (!s3Key) {
          const presign = await clipApi.presignUpload(
            uploadFile.name,
            uploadFile.type || "video/mp4",
            uploadFile.size
          );
          await uploadToPresignedUrl(presign.upload_url, uploadFile);
          s3Key = presign.s3_key;
          setUploadedS3Key(s3Key);
        }
        title = uploadFile.name.replace(/\.[^.]+$/, "");
      } else {
        if (!urlInput.trim()) {
          toast.error("Paste a video URL first.");
          setSubmitting(false);
          return;
        }
      }

      const project = await clipApi.createProject({
        url: mode === "url" ? urlInput.trim() : undefined,
        source_s3_key: mode === "upload" ? s3Key || undefined : undefined,
        title,
        duration: meta?.duration,
        thumbnail: meta?.thumbnail,
        channel: meta?.channel,
        tos_accepted: tosAccepted,
        options,
      });

      toast.success("Project queued! Tracking live AI progress...");
      router.push(`/projects/${project.id}`);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to start clipping job.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="relative overflow-hidden">
      {/* Background Glow */}
      <div className="pointer-events-none absolute -top-40 left-1/2 -translate-x-1/2 h-[480px] w-[820px] rounded-full bg-primary/20 blur-[140px]" />

      {/* Hero Section */}
      <section className="mx-auto max-w-6xl px-4 pt-14 pb-16 sm:px-6">
        <div className="text-center max-w-3xl mx-auto space-y-5">
          <div className="inline-flex items-center gap-2 rounded-full border border-primary/30 bg-primary/10 px-4 py-1.5 text-xs font-semibold text-primary">
            <Sparkles className="h-3.5 w-3.5" />
            AI Video Repurposing · Word-Level Captions · Face Tracking
          </div>

          <h1 className="text-4xl sm:text-6xl font-extrabold tracking-tight text-white leading-[1.08]">
            Turn One Long Video Into{" "}
            <span className="bg-brand-gradient bg-clip-text text-transparent">
              10 Viral Shorts
            </span>{" "}
            in Minutes
          </h1>

          <p className="text-base sm:text-lg text-muted-foreground max-w-2xl mx-auto">
            Paste a YouTube, Twitch, X, TikTok, or podcast link. ClipForge transcribes, detects viral
            hooks, reframes speakers to 9:16, and burns animated Hormozi-style captions automatically.
          </p>
        </div>

        {/* Main Input Card */}
        <div className="mt-10 mx-auto max-w-4xl rounded-3xl border border-border bg-card/90 p-5 sm:p-7 shadow-2xl space-y-5 backdrop-blur">
          <div className="flex items-center gap-2 border-b border-border pb-3">
            <button
              type="button"
              onClick={() => setMode("url")}
              className={`inline-flex items-center gap-2 rounded-lg px-3.5 py-2 text-xs font-semibold transition-colors ${
                mode === "url" ? "bg-primary/20 text-white border border-primary/40" : "text-muted-foreground hover:text-white"
              }`}
            >
              <Link2 className="h-4 w-4" /> Paste Video Link
            </button>
            <button
              type="button"
              onClick={() => setMode("upload")}
              className={`inline-flex items-center gap-2 rounded-lg px-3.5 py-2 text-xs font-semibold transition-colors ${
                mode === "upload" ? "bg-primary/20 text-white border border-primary/40" : "text-muted-foreground hover:text-white"
              }`}
            >
              <Upload className="h-4 w-4" /> Upload Video File (up to 2 GB)
            </button>
          </div>

          {mode === "url" ? (
            <div className="space-y-3">
              <div className="flex flex-col sm:flex-row gap-3">
                <input
                  type="url"
                  value={urlInput}
                  onChange={(e) => setUrlInput(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && handleValidateUrl()}
                  placeholder="https://www.youtube.com/watch?v=... or Twitch / X / TikTok / .mp4"
                  className="flex-1 rounded-xl border border-border bg-background px-4 py-3.5 text-sm text-white placeholder:text-muted-foreground/60 focus:border-primary focus:outline-none"
                />
                <button
                  type="button"
                  onClick={handleValidateUrl}
                  disabled={validating || !urlInput.trim()}
                  className="inline-flex items-center justify-center gap-2 rounded-xl border border-border bg-muted px-5 py-3.5 text-sm font-semibold text-white hover:border-primary/50 disabled:opacity-50 transition-colors"
                >
                  {validating ? <Loader2 className="h-4 w-4 animate-spin" /> : <Film className="h-4 w-4 text-primary" />}
                  {validating ? "Checking..." : "Preview Video"}
                </button>
              </div>

              {urlError && (
                <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-xs text-rose-300">
                  {urlError}
                </div>
              )}

              {meta && (
                <div className="flex flex-col sm:flex-row items-start sm:items-center gap-4 rounded-2xl border border-emerald-500/30 bg-emerald-500/5 p-3.5">
                  {meta.thumbnail && (
                    <img
                      src={meta.thumbnail}
                      alt={meta.title}
                      className="h-20 w-36 rounded-xl object-cover border border-border shrink-0"
                    />
                  )}
                  <div className="min-w-0 flex-1 space-y-1">
                    <div className="flex items-center gap-2 text-xs text-emerald-400 font-medium">
                      <CheckCircle2 className="h-3.5 w-3.5" /> Validated ({meta.extractor})
                    </div>
                    <h3 className="font-semibold text-white text-sm truncate">{meta.title}</h3>
                    <div className="flex items-center gap-4 text-xs text-muted-foreground">
                      {meta.channel && <span>{meta.channel}</span>}
                      <span className="inline-flex items-center gap-1">
                        <Clock className="h-3.5 w-3.5" /> {formatTimecode(meta.duration)}
                      </span>
                    </div>
                  </div>
                </div>
              )}
            </div>
          ) : (
            <div className="rounded-2xl border-2 border-dashed border-border bg-background/60 p-6 text-center space-y-3">
              <input
                id="video-upload-input"
                type="file"
                accept=".mp4,.mov,.mkv,.webm,.m4v,.avi,video/*"
                className="hidden"
                onChange={(e) => handleFileSelect(e.target.files?.[0] || null)}
              />
              <label
                htmlFor="video-upload-input"
                className="cursor-pointer flex flex-col items-center gap-2"
              >
                <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-primary/15 text-primary">
                  <Upload className="h-6 w-6" />
                </div>
                <span className="text-sm font-semibold text-white">
                  {uploadFile ? uploadFile.name : "Click to choose MP4, MOV, MKV, or WebM"}
                </span>
                <span className="text-xs text-muted-foreground">
                  {uploadFile
                    ? `${(uploadFile.size / (1024 * 1024)).toFixed(1)} MB ready`
                    : "Supports files up to 2 GB · Max 3 hours duration"}
                </span>
              </label>
              {uploadProgress > 0 && uploadProgress < 100 && (
                <div className="max-w-sm mx-auto space-y-1">
                  <div className="h-2 rounded-full bg-muted overflow-hidden">
                    <div className="h-full bg-brand-gradient" style={{ width: `${uploadProgress}%` }} />
                  </div>
                  <p className="text-xs text-muted-foreground">Uploading to S3... {uploadProgress}%</p>
                </div>
              )}
            </div>
          )}

          {/* Options Configurator */}
          <OptionsPanel isPro={plan === "pro"} />

          {/* ToS Ownership Checkbox + Submit */}
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pt-2">
            <label className="inline-flex items-start gap-2.5 text-xs text-muted-foreground cursor-pointer max-w-xl">
              <input
                type="checkbox"
                checked={tosAccepted}
                onChange={(e) => setTosAccepted(e.target.checked)}
                className="mt-0.5 rounded border-border bg-background accent-primary"
              />
              <span>
                I confirm that I own this content or have permission from the rights holder to
                repurpose it under the{" "}
                <Link href="/dmca" className="text-primary underline hover:text-white">
                  Terms &amp; DMCA Policy
                </Link>
                .
              </span>
            </label>

            <button
              type="button"
              onClick={handleGenerate}
              disabled={submitting}
              className="inline-flex items-center justify-center gap-2 rounded-xl bg-brand-gradient px-7 py-3.5 text-sm font-bold text-white shadow-xl shadow-primary/30 hover:opacity-95 disabled:opacity-60 transition-all shrink-0"
            >
              {submitting ? <Loader2 className="h-4 w-4 animate-spin" /> : <Wand2 className="h-4 w-4" />}
              {submitting ? "Starting Pipeline..." : "Get Viral Clips"}
            </button>
          </div>
        </div>
      </section>

      {/* Demo Preview Showcase */}
      <section className="mx-auto max-w-6xl px-4 py-12 sm:px-6">
        <div className="rounded-3xl border border-border bg-card/60 p-6 sm:p-10 grid grid-cols-1 lg:grid-cols-2 gap-8 items-center">
          <div className="space-y-4">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-500/10 border border-emerald-500/30 px-3 py-1 text-xs font-semibold text-emerald-400">
              <Flame className="h-3.5 w-3.5" /> Interactive Output Preview
            </span>
            <h2 className="text-2xl sm:text-3xl font-bold text-white">
              Horizontal Podcast In.{" "}
              <span className="text-primary">Ranked Vertical Shorts Out.</span>
            </h2>
            <p className="text-sm text-muted-foreground leading-relaxed">
              ClipForge tracks speakers with MediaPipe face detection, applies -14 LUFS broadcast
              loudness normalization, and burns word-by-word animated captions with custom colors and
              emojis—ready for YouTube Shorts, TikTok, and Instagram Reels.
            </p>
            <div className="grid grid-cols-3 gap-3 pt-2">
              {[
                ["94/100", "Virality Score"],
                ["-14 LUFS", "Broadcast Audio"],
                ["1080p60", "H.264 + AAC"],
              ].map(([val, lbl]) => (
                <div key={lbl} className="rounded-xl border border-border bg-background/70 p-3">
                  <div className="text-lg font-bold text-white">{val}</div>
                  <div className="text-[11px] text-muted-foreground">{lbl}</div>
                </div>
              ))}
            </div>
          </div>

          <div className="flex items-center justify-center gap-4">
            <div className="w-44 sm:w-52 rounded-2xl border border-border bg-black p-3 space-y-2 shadow-xl">
              <div className="aspect-video rounded-lg bg-gradient-to-br from-slate-800 to-slate-900 flex items-center justify-center relative">
                <Play className="h-7 w-7 text-white/70" />
                <span className="absolute bottom-1.5 right-1.5 rounded bg-black/70 px-1.5 py-0.5 text-[10px]">
                  16:9 · 1h 42m
                </span>
              </div>
              <p className="text-[11px] text-muted-foreground text-center">Long-form Source</p>
            </div>

            <div className="text-primary font-bold text-xl">→</div>

            <div className="w-44 sm:w-48 rounded-2xl border-2 border-primary/60 bg-black p-2.5 shadow-2xl shadow-primary/20">
              <div className="aspect-[9/16] rounded-xl bg-gradient-to-b from-violet-950/60 via-slate-900 to-black relative flex flex-col justify-between p-3">
                <div className="flex justify-between items-center">
                  <span className="rounded-full bg-emerald-500/20 border border-emerald-400/40 px-2 py-0.5 text-[10px] font-bold text-emerald-300">
                    Score 94
                  </span>
                  <span className="rounded bg-black/70 px-1.5 py-0.5 text-[10px]">9:16</span>
                </div>
                <div className="rounded-lg bg-black/75 px-2 py-1 text-center text-[11px] font-bold text-white border border-white/10">
                  “Nobody tells founders THIS...”
                </div>
                <div className="text-center space-y-1">
                  <p className="text-sm font-black uppercase tracking-tight">
                    <span className="text-white">THE </span>
                    <span className="text-yellow-400">SECRET </span>
                    <span className="text-white">RULE 🔥</span>
                  </p>
                  <div className="h-1 w-full rounded-full bg-white/20 overflow-hidden">
                    <div className="h-full w-2/3 bg-primary" />
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Features Bento */}
      <section className="mx-auto max-w-6xl px-4 py-12 sm:px-6">
        <h2 className="text-2xl sm:text-3xl font-bold text-white text-center mb-10">
          Everything You Need to Dominate Short-Form
        </h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-5">
          {[
            {
              icon: Sparkles,
              title: "AI Virality Ranking",
              desc: "Chunked LLM analysis scores every candidate on Hook, Emotion, Novelty, Shareability, and Completeness.",
            },
            {
              icon: Scissors,
              title: "Transcript Timeline Editor",
              desc: "Click any word to trim start/end handles, edit burned-in captions live, merge clips, or split in two.",
            },
            {
              icon: Film,
              title: "Face-Tracked 9:16 Reframing",
              desc: "MediaPipe & OpenCV track speakers smoothly across frames, or switch to blurred-background letterbox.",
            },
            {
              icon: Wand2,
              title: "Hormozi-Style Captions",
              desc: "Word-by-word highlight animations across Bold Pop, Karaoke, Classic, and Minimal presets with emojis.",
            },
            {
              icon: ShieldCheck,
              title: "SSRF-Safe & Cached",
              desc: "Strict URL sanitization, rate limiting, automatic S3 retention cleanup, and cached URL transcripts.",
            },
            {
              icon: Link2,
              title: "Batch & Webhooks",
              desc: "Queue up to 10 videos at once, share public preview links, and receive HMAC-signed webhooks on completion.",
            },
          ].map((feat) => (
            <div key={feat.title} className="rounded-2xl border border-border bg-card p-5 space-y-2.5">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-primary/15 text-primary">
                <feat.icon className="h-5 w-5" />
              </div>
              <h3 className="font-semibold text-white">{feat.title}</h3>
              <p className="text-sm text-muted-foreground leading-relaxed">{feat.desc}</p>
            </div>
          ))}
        </div>
      </section>

      {/* FAQ */}
      <section className="mx-auto max-w-3xl px-4 py-12 sm:px-6">
        <h2 className="text-2xl font-bold text-white text-center mb-8">Frequently Asked Questions</h2>
        <div className="space-y-3">
          {FAQS.map((item, idx) => (
            <div key={item.q} className="rounded-2xl border border-border bg-card overflow-hidden">
              <button
                type="button"
                onClick={() => setOpenFaq(openFaq === idx ? null : idx)}
                className="flex w-full items-center justify-between px-5 py-4 text-left text-sm font-semibold text-white"
              >
                <span>{item.q}</span>
                <ChevronDown
                  className={`h-4 w-4 text-muted-foreground transition-transform ${
                    openFaq === idx ? "rotate-180" : ""
                  }`}
                />
              </button>
              {openFaq === idx && (
                <div className="px-5 pb-4 text-sm text-muted-foreground leading-relaxed">{item.a}</div>
              )}
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
