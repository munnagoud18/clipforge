"use client";

import { useClipStore } from "@/store/useClipStore";

export function OptionsPanel({ isPro = false }: { isPro?: boolean }) {
  const { options, setOptions, setCaptionStyle } = useClipStore();

  return (
    <div className="rounded-2xl border border-border bg-card/80 p-5 space-y-5">
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div>
          <label className="block text-xs font-medium text-muted-foreground mb-1.5">
            Number of Clips ({options.num_clips})
          </label>
          <input
            type="range"
            min={3}
            max={15}
            value={options.num_clips}
            onChange={(e) => setOptions({ num_clips: Number(e.target.value) })}
            className="w-full accent-primary cursor-pointer"
          />
          <div className="flex justify-between text-[11px] text-muted-foreground mt-0.5">
            <span>3</span>
            <span>9</span>
            <span>15</span>
          </div>
        </div>

        <div>
          <label className="block text-xs font-medium text-muted-foreground mb-1.5">Clip Length</label>
          <select
            value={options.length_range}
            onChange={(e) =>
              setOptions({ length_range: e.target.value as "15-30s" | "30-60s" | "60-90s" })
            }
            className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-white focus:border-primary focus:outline-none"
          >
            <option value="15-30s">15–30s (Fast Reels)</option>
            <option value="30-60s">30–60s (Sweet Spot)</option>
            <option value="60-90s">60–90s (Story / Deep Dive)</option>
          </select>
        </div>

        <div>
          <label className="block text-xs font-medium text-muted-foreground mb-1.5">Aspect Ratio</label>
          <div className="grid grid-cols-3 gap-1.5">
            {(["9:16", "1:1", "16:9"] as const).map((ar) => (
              <button
                key={ar}
                type="button"
                onClick={() => setOptions({ aspect_ratio: ar })}
                className={`rounded-lg border py-2 text-xs font-semibold transition-colors ${
                  options.aspect_ratio === ar
                    ? "border-primary bg-primary/20 text-white"
                    : "border-border bg-background text-muted-foreground hover:text-white"
                }`}
              >
                {ar}
              </button>
            ))}
          </div>
        </div>

        <div>
          <label className="block text-xs font-medium text-muted-foreground mb-1.5">Language</label>
          <select
            value={options.language}
            onChange={(e) => setOptions({ language: e.target.value })}
            className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-white focus:border-primary focus:outline-none"
          >
            <option value="auto">Auto-detect</option>
            <option value="en">English</option>
            <option value="es">Spanish</option>
            <option value="fr">French</option>
            <option value="de">German</option>
            <option value="hi">Hindi</option>
            <option value="pt">Portuguese</option>
            <option value="ja">Japanese</option>
          </select>
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 pt-2 border-t border-border/60">
        <div>
          <label className="block text-xs font-medium text-muted-foreground mb-1.5">Caption Style</label>
          <select
            value={options.caption_style.preset}
            onChange={(e) =>
              setCaptionStyle({
                preset: e.target.value as "classic" | "bold_pop" | "karaoke" | "minimal",
              })
            }
            className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-white focus:border-primary focus:outline-none"
          >
            <option value="bold_pop">Bold Pop (Hormozi / MrBeast)</option>
            <option value="karaoke">Karaoke Fill</option>
            <option value="classic">Classic Highlight</option>
            <option value="minimal">Minimal Clean</option>
          </select>
        </div>

        <div>
          <label className="block text-xs font-medium text-muted-foreground mb-1.5">Reframe Tracking</label>
          <select
            value={options.reframe_mode}
            onChange={(e) =>
              setOptions({
                reframe_mode: e.target.value as "auto_track" | "blur_letterbox" | "center_crop",
              })
            }
            className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-white focus:border-primary focus:outline-none"
          >
            <option value="blur_letterbox">Blurred Split Card (Viral Default)</option>
            <option value="auto_track">AI Face Auto-Track</option>
            <option value="center_crop">Center Crop</option>
          </select>
        </div>

        <div>
          <label className="block text-xs font-medium text-muted-foreground mb-1.5">Background Music</label>
          <select
            value={options.bg_music_preset}
            onChange={(e) =>
              setOptions({
                bg_music_preset: e.target.value as "none" | "upbeat" | "ambient" | "dramatic",
              })
            }
            className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-white focus:border-primary focus:outline-none"
          >
            <option value="none">None (Voice Only)</option>
            <option value="ambient">Ambient Pad (Auto-ducked)</option>
            <option value="upbeat">Upbeat Pulse (Auto-ducked)</option>
            <option value="dramatic">Dramatic Swell (Auto-ducked)</option>
          </select>
        </div>

        <div>
          <label className="block text-xs font-medium text-muted-foreground mb-1.5">
            Topic / Keyword Focus (Optional)
          </label>
          <input
            type="text"
            placeholder="e.g. pricing, AI agents, mindset"
            value={options.topic_focus || ""}
            onChange={(e) => setOptions({ topic_focus: e.target.value })}
            className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-white placeholder:text-muted-foreground/60 focus:border-primary focus:outline-none"
          />
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-5 pt-2 border-t border-border/60 text-xs text-muted-foreground">
        <label className="inline-flex items-center gap-2 cursor-pointer">
          <input
            type="checkbox"
            checked={options.intro_hook_overlay}
            onChange={(e) => setOptions({ intro_hook_overlay: e.target.checked })}
            className="rounded border-border bg-background accent-primary"
          />
          <span>Top Purple Hook Banner</span>
        </label>
        <label className="inline-flex items-center gap-2 cursor-pointer">
          <input
            type="checkbox"
            checked={options.progress_bar}
            onChange={(e) => setOptions({ progress_bar: e.target.checked })}
            className="rounded border-border bg-background accent-primary"
          />
          <span>Bottom Progress Bar</span>
        </label>
        <label className="inline-flex items-center gap-2 cursor-pointer">
          <input
            type="checkbox"
            checked={options.caption_style.show_emojis}
            onChange={(e) => setCaptionStyle({ show_emojis: e.target.checked })}
            className="rounded border-border bg-background accent-primary"
          />
          <span>Auto Emojis</span>
        </label>
        <div className="flex items-center gap-2">
          <span>Highlight:</span>
          <input
            type="color"
            value={options.caption_style.highlight_color}
            onChange={(e) => setCaptionStyle({ highlight_color: e.target.value })}
            className="h-6 w-8 rounded border border-border bg-transparent cursor-pointer"
          />
        </div>
        <div className="ml-auto flex items-center gap-2">
          <span>Export:</span>
          <select
            value={options.resolution}
            onChange={(e) => setOptions({ resolution: e.target.value as "720p" | "1080p" })}
            className="rounded-md border border-border bg-background px-2 py-1 text-xs text-white"
          >
            <option value="1080p">1080p HD (No Watermark)</option>
            <option value="720p">720p</option>
          </select>
        </div>
      </div>
    </div>
  );
}
