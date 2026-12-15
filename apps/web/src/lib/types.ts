import { z } from "zod";

export const CaptionStyleSchema = z.object({
  preset: z.enum(["classic", "bold_pop", "karaoke", "minimal"]).default("bold_pop"),
  font_family: z.string().default("Arial"),
  primary_color: z.string().default("#FFFFFF"),
  highlight_color: z.string().default("#22D3EE"),
  position: z.enum(["bottom", "center", "top"]).default("bottom"),
  show_emojis: z.boolean().default(true),
  font_size: z.number().min(24).max(120).default(72),
});

export type CaptionStyleConfig = z.infer<typeof CaptionStyleSchema>;

export const ProjectOptionsSchema = z.object({
  num_clips: z.number().min(3).max(15).default(5),
  length_range: z.enum(["15-30s", "30-60s", "60-90s"]).default("30-60s"),
  aspect_ratio: z.enum(["9:16", "1:1", "16:9"]).default("9:16"),
  language: z.string().default("auto"),
  caption_style: CaptionStyleSchema.default({}),
  topic_focus: z.string().optional(),
  reframe_mode: z.enum(["auto_track", "blur_letterbox", "center_crop"]).default("blur_letterbox"),
  intro_hook_overlay: z.boolean().default(true),
  progress_bar: z.boolean().default(false),
  watermark: z.boolean().default(false),
  bg_music_preset: z.enum(["none", "upbeat", "ambient", "dramatic"]).default("none"),
  resolution: z.enum(["720p", "1080p"]).default("1080p"),
});

export type ProjectOptions = z.infer<typeof ProjectOptionsSchema>;

export interface VideoMetadata {
  url: string;
  title: string;
  duration: number;
  thumbnail?: string | null;
  channel?: string | null;
  extractor?: string | null;
  is_direct_file: boolean;
}

export interface ScoreBreakdown {
  hook: number;
  emotion: number;
  novelty: number;
  shareability: number;
  completeness: number;
}

export interface TranscriptWord {
  word: string;
  start: number;
  end: number;
  probability?: number;
}

export interface TranscriptSegment {
  id: number;
  start: number;
  end: number;
  text: string;
  speaker?: string | null;
  words: TranscriptWord[];
}

export interface TranscriptData {
  language: string;
  full_text: string;
  segments: TranscriptSegment[];
  scene_cuts: number[];
  audio_peaks: number[];
}

export interface ClipItem {
  id: string;
  project_id: string;
  start: number;
  end: number;
  title: string;
  hook: string;
  score: number;
  score_breakdown: ScoreBreakdown;
  reasoning: string;
  hashtags: string[];
  suggested_caption: string;
  caption_style: CaptionStyleConfig;
  caption_overrides?: TranscriptWord[] | null;
  render_options: Record<string, unknown>;
  status: string;
  output_url?: string | null;
  error_message?: string | null;
  order_index: number;
  created_at: string;
  updated_at: string;
}

export interface JobItem {
  id: string;
  type: string;
  status: string;
  progress: number;
  error?: string | null;
  logs: Array<{ ts: string; msg: string }>;
  attempts: number;
}

export interface ProjectDetail {
  id: string;
  source_url?: string | null;
  source_type: string;
  title: string;
  channel?: string | null;
  duration: number;
  thumbnail?: string | null;
  status: string;
  current_stage: string;
  progress: number;
  error_message?: string | null;
  options: ProjectOptions;
  share_token: string;
  created_at: string;
  updated_at: string;
  clips: ClipItem[];
  jobs: JobItem[];
  transcript?: TranscriptData | null;
}

export interface ProjectSummary {
  id: string;
  source_url?: string | null;
  source_type: string;
  title: string;
  channel?: string | null;
  duration: number;
  thumbnail?: string | null;
  status: string;
  current_stage: string;
  progress: number;
  share_token: string;
  clip_count: number;
  created_at: string;
}

export interface UsageStats {
  plan: "free" | "pro";
  credits: number;
  monthly_videos_used: number;
  monthly_videos_limit: number;
  monthly_minutes_used: number;
  monthly_minutes_limit: number;
  max_resolution: "720p" | "1080p";
  watermark_required: boolean;
  usage_reset_at: string;
}
