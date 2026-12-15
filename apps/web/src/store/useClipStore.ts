import { create } from "zustand";
import type { ProjectOptions } from "@/lib/types";

interface ClipForgeState {
  options: ProjectOptions;
  setOptions: (patch: Partial<ProjectOptions>) => void;
  setCaptionStyle: (patch: Partial<ProjectOptions["caption_style"]>) => void;
  resetOptions: () => void;
}

const defaultOptions: ProjectOptions = {
  num_clips: 5,
  length_range: "30-60s",
  aspect_ratio: "9:16",
  language: "auto",
  caption_style: {
    preset: "bold_pop",
    font_family: "Arial",
    primary_color: "#FFFFFF",
    highlight_color: "#22D3EE",
    position: "bottom",
    show_emojis: true,
    font_size: 72,
  },
  topic_focus: "",
  reframe_mode: "blur_letterbox",
  intro_hook_overlay: true,
  progress_bar: false,
  watermark: false,
  bg_music_preset: "none",
  resolution: "1080p",
};

export const useClipStore = create<ClipForgeState>((set) => ({
  options: defaultOptions,
  setOptions: (patch) => set((s) => ({ options: { ...s.options, ...patch } })),
  setCaptionStyle: (patch) =>
    set((s) => ({
      options: {
        ...s.options,
        caption_style: { ...s.options.caption_style, ...patch },
      },
    })),
  resetOptions: () => set({ options: defaultOptions }),
}));
