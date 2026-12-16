import json
import logging
import subprocess
import wave
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from app.services.captions import extract_clip_words, generate_ass_subtitles
from app.services.reframing import compute_smooth_crop_x_expression

logger = logging.getLogger(__name__)

TARGET_DIMENSIONS = {
    ("9:16", "1080p"): (1080, 1920),
    ("9:16", "720p"): (720, 1280),
    ("1:1", "1080p"): (1080, 1080),
    ("1:1", "720p"): (720, 720),
    ("16:9", "1080p"): (1920, 1080),
    ("16:9", "720p"): (1280, 720),
}


def probe_video_stream(video_path: str | Path) -> dict[str, Any]:
    cmd = [
        "ffprobe",
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_streams",
        str(video_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
    if res.returncode != 0:
        return {"width": 1280, "height": 720, "has_audio": True}
    data = json.loads(res.stdout or "{}")
    streams = data.get("streams", [])
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), {})
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    return {
        "width": int(v_stream.get("width") or 1280),
        "height": int(v_stream.get("height") or 720),
        "has_audio": a_stream is not None,
    }


def _find_default_fontfile() -> str | None:
    for candidate in (
        "C:/Windows/Fonts/arialbd.ttf",
        "C:/Windows/Fonts/segoeuib.ttf",
        "C:/Windows/Fonts/arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ):
        if Path(candidate).exists():
            return candidate
    return None


def _generate_hook_banner_png(hook_text: str, out_w: int, out_h: int, dest_path: Path) -> Path:
    """Render a tilted purple rounded hook banner card (matching viral short-form top card style)."""
    text = " ".join(hook_text.strip().split())[:72]
    font_path = _find_default_fontfile()
    font_size = max(24, int(out_w * 0.052))
    font = ImageFont.truetype(font_path, font_size) if font_path else ImageFont.load_default()

    max_text_w = int(out_w * 0.66)
    dummy = ImageDraw.Draw(Image.new("RGBA", (10, 10)))

    # Word-wrap into 1-2 balanced lines
    words = text.split()
    lines: list[str] = []
    cur = ""
    for w in words:
        cand = f"{cur} {w}".strip()
        bbox = dummy.textbbox((0, 0), cand, font=font)
        if (bbox[2] - bbox[0]) <= max_text_w or not cur:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    lines = lines[:2]

    line_sizes = [dummy.textbbox((0, 0), ln, font=font) for ln in lines]
    text_w = max((b[2] - b[0]) for b in line_sizes) if line_sizes else 100
    line_h = max((b[3] - b[1]) for b in line_sizes) if line_sizes else font_size
    line_gap = int(font_size * 0.35)
    total_text_h = line_h * len(lines) + line_gap * max(0, len(lines) - 1)

    pad_x = int(out_w * 0.055)
    pad_y = int(out_w * 0.036)
    box_w = text_w + pad_x * 2
    box_h = total_text_h + pad_y * 2
    margin = 24

    canvas = Image.new("RGBA", (box_w + margin * 2, box_h + margin * 2), (0, 0, 0, 0))
    shadow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    s_draw = ImageDraw.Draw(shadow)
    radius = max(12, int(out_w * 0.022))
    s_draw.rounded_rectangle(
        (margin, margin + 6, margin + box_w, margin + box_h + 6),
        radius=radius,
        fill=(0, 0, 0, 110),
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(8))
    canvas = Image.alpha_composite(canvas, shadow)

    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle(
        (margin, margin, margin + box_w, margin + box_h),
        radius=radius,
        fill=(124, 58, 237, 255),  # #7C3AED vibrant purple badge
    )

    y_cursor = margin + pad_y
    for idx, ln in enumerate(lines):
        b = line_sizes[idx]
        lw = b[2] - b[0]
        x_pos = margin + (box_w - lw) // 2 - b[0]
        draw.text((x_pos, y_cursor - b[1]), ln, font=font, fill=(255, 255, 255, 255))
        y_cursor += line_h + line_gap

    tilted = canvas.rotate(1.6, resample=Image.Resampling.BICUBIC, expand=True)
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    tilted.save(str(dest_path), format="PNG")
    return dest_path


def _escape_drawtext(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("'", "\\'")
        .replace("%", "\\%")
        .replace(",", "\\,")
    )


def _generate_bg_music_bed(preset: str, duration: float, dest_path: Path) -> Path:
    """Synthesize a clean royalty-free ambient/upbeat/dramatic background pad WAV for auto-ducking."""
    sr = 44100
    n = int(sr * max(1.0, duration + 0.5))
    t = np.linspace(0.0, duration + 0.5, n, endpoint=False)

    if preset == "upbeat":
        freqs = (261.63, 329.63, 392.00, 523.25)
        pulse = 0.5 + 0.5 * np.sin(2 * np.pi * 2.0 * t)
        sig = sum(np.sin(2 * np.pi * f * t) for f in freqs) * 0.08 * pulse
    elif preset == "dramatic":
        freqs = (110.0, 164.81, 220.0, 261.63)
        swell = 0.6 + 0.4 * np.sin(2 * np.pi * 0.25 * t)
        sig = sum(np.sin(2 * np.pi * f * t) for f in freqs) * 0.09 * swell
    else:  # ambient
        freqs = (174.61, 220.0, 261.63, 329.63)
        sig = sum(np.sin(2 * np.pi * f * t) for f in freqs) * 0.06

    pcm = np.clip(sig * 32767.0, -32768, 32767).astype(np.int16)
    stereo = np.column_stack([pcm, pcm])
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(dest_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(stereo.tobytes())
    return dest_path


def build_clip_ffmpeg_command(
    source_video: str | Path,
    output_mp4: str | Path,
    work_dir: str | Path,
    start: float,
    end: float,
    segments: list[dict[str, Any]],
    hook_text: str,
    caption_style: dict[str, Any],
    caption_overrides: list[dict[str, Any]] | None,
    render_options: dict[str, Any],
    audio_source: str | Path | None = None,
    video_user_agent: str | None = None,
    source_offset: float = 0.0,
) -> tuple[list[str], str]:
    """
    Build the exact FFmpeg command to cut, reframe, burn animated captions, add overlays/music,
    normalize to -14 LUFS, and encode H.264 + AAC.
    When `audio_source` is supplied (audio-first remote stream mode), input 0 is video stream
    and input 1 is the local audio file.
    """
    work = Path(work_dir)
    work.mkdir(parents=True, exist_ok=True)

    probe = probe_video_stream(source_video)
    src_w, src_h = probe["width"], probe["height"]
    has_audio = True if audio_source is not None else probe["has_audio"]

    aspect_ratio = render_options.get("aspect_ratio", "9:16")
    resolution = render_options.get("resolution", "1080p")
    reframe_mode = render_options.get("reframe_mode", "blur_letterbox")
    intro_hook_overlay = bool(render_options.get("intro_hook_overlay", True))
    progress_bar = bool(render_options.get("progress_bar", False))
    watermark = bool(render_options.get("watermark", False))
    bg_music_preset = render_options.get("bg_music_preset", "none")

    out_w, out_h = TARGET_DIMENSIONS.get((aspect_ratio, resolution), (1080, 1920))
    duration = max(1.0, round(end - start, 3))
    seek_start = max(0.0, round(start - source_offset, 3))

    # 1. Generate animated .ass subtitles
    words = extract_clip_words(segments, start, end, caption_overrides)
    ass_path = work / "captions.ass"
    generate_ass_subtitles(words, ass_path, out_w, out_h, caption_style)
    ass_escaped = str(ass_path).replace("\\", "/").replace(":", "\\:")

    # 2. Build video filtergraph
    v_filters: list[str] = []
    if reframe_mode == "blur_letterbox":
        # Blur at 270x480 then upscale bilinear -> ~50x faster than blurring 1080x1920 with identical look
        vf_reframe = (
            f"[0:v]split=2[bg][fg];"
            f"[bg]scale=270:480:force_original_aspect_ratio=increase,"
            f"crop=270:480,boxblur=10:2,scale={out_w}:{out_h}:flags=bilinear[bg_blur];"
            f"[fg]scale={out_w}:{out_h}:force_original_aspect_ratio=decrease[fg_scaled];"
            f"[bg_blur][fg_scaled]overlay=(W-w)/2:(H-h)/2,setsar=1[v_base]"
        )
        v_filters.append(vf_reframe)
        current_v = "[v_base]"
    else:
        target_ar = out_w / out_h
        src_ar = src_w / max(1, src_h)
        if src_ar > target_ar:
            crop_h = src_h
            crop_w = int(round(src_h * target_ar))
            crop_w -= crop_w % 2
            if reframe_mode == "auto_track":
                x_expr = compute_smooth_crop_x_expression(source_video, seek_start, seek_start + duration, src_w, src_h, crop_w)
            else:
                x_expr = str(max(0, (src_w - crop_w) // 2))
            crop_filter = f"crop={crop_w}:{crop_h}:'{x_expr}':0"
        else:
            crop_w = src_w
            crop_h = int(round(src_w / target_ar))
            crop_h -= crop_h % 2
            y_offset = max(0, (src_h - crop_h) // 2)
            crop_filter = f"crop={crop_w}:{crop_h}:0:{y_offset}"

        v_filters.append(f"[0:v]{crop_filter},scale={out_w}:{out_h},setsar=1[v_base]")
        current_v = "[v_base]"

    # Burn-in ASS animated captions
    v_filters.append(f"{current_v}ass='{ass_escaped}'[v_cap]")
    current_v = "[v_cap]"

    fontfile = _find_default_fontfile()
    font_esc = fontfile.replace(":", "\\:") if fontfile else ""
    font_opt = f":fontfile='{font_esc}'" if font_esc else ""
    extra_inputs: list[str] = []

    # Persistent top-third tilted purple hook banner (matching viral short-form layout)
    next_input_idx = 2 if audio_source is not None else 1
    if intro_hook_overlay and hook_text.strip():
        banner_png = _generate_hook_banner_png(hook_text, out_w, out_h, work / "hook_banner.png")
        banner_idx = next_input_idx
        next_input_idx += 1
        extra_inputs.extend(["-i", str(banner_png)])
        v_filters.append(
            f"{current_v}[{banner_idx}:v]overlay=(W-w)/2:{int(out_h * 0.13)}[v_hook]"
        )
        current_v = "[v_hook]"

    # Progress bar along bottom edge (sliding color bar overlay)
    if progress_bar:
        bar_h = max(6, int(out_h * 0.006))
        v_filters.append(
            f"color=c=#8B5CF6@0.92:s={out_w}x{bar_h}:d={duration:.3f}[pbar];"
            f"{current_v}[pbar]overlay=x='-w+(w*t/{duration:.3f})':y=H-{bar_h}:shortest=1[v_bar]"
        )
        current_v = "[v_bar]"

    # Watermark badge (Free tier or explicit watermark option)
    if watermark:
        wm_size = max(20, int(out_w * 0.025))
        v_filters.append(
            f"{current_v}drawtext=text='ClipForge'{font_opt}:fontsize={wm_size}:fontcolor=white@0.65:"
            f"x=w-text_w-28:y=28[v_wm]"
        )
        current_v = "[v_wm]"

    # Rename final video pad to [v_out]
    v_filters[-1] = v_filters[-1].rsplit("[", 1)[0] + "[v_out]"

    # 3. Audio filtergraph (-14 LUFS loudness normalization + optional auto-ducked bg music)
    is_remote_video = str(source_video).startswith(("http://", "https://"))
    v_input_opts: list[str] = []
    if is_remote_video:
        v_input_opts.extend(["-reconnect", "1", "-reconnect_streamed", "1", "-reconnect_delay_max", "5"])
        if video_user_agent:
            v_input_opts.extend(["-user_agent", video_user_agent])
    inputs = [*v_input_opts, "-ss", f"{seek_start:.3f}", "-t", f"{duration:.3f}", "-i", str(source_video)]
    audio_pad = "[0:a]"
    if audio_source is not None:
        inputs.extend(["-ss", f"{start:.3f}", "-t", f"{duration:.3f}", "-i", str(audio_source)])
        audio_pad = "[1:a]"
    inputs.extend(extra_inputs)
    music_input_idx = next_input_idx
    a_filters: list[str] = []
    audio_map = []

    if has_audio:
        if bg_music_preset and bg_music_preset != "none":
            music_path = _generate_bg_music_bed(bg_music_preset, duration, work / "bg_music.wav")
            inputs.extend(["-i", str(music_path)])
            a_filters.append(f"{audio_pad}loudnorm=I=-14:TP=-1.5:LRA=11[voice]")
            a_filters.append(f"[{music_input_idx}:a]volume=0.35[music]")
            a_filters.append("[music][voice]sidechaincompress=threshold=0.02:ratio=6:attack=50:release=300[ducked]")
            a_filters.append("[voice][ducked]amix=inputs=2:duration=first:dropout_transition=2[a_out]")
        else:
            a_filters.append(f"{audio_pad}loudnorm=I=-14:TP=-1.5:LRA=11[a_out]")
        audio_map = ["-map", "[a_out]", "-c:a", "aac", "-b:a", "192k", "-ar", "48000"]

    filter_complex = ";".join(v_filters + a_filters)
    cmd = [
        "ffmpeg",
        "-y",
        *inputs,
        "-filter_complex",
        filter_complex,
        "-map",
        "[v_out]",
        *audio_map,
        "-r",
        "30",
        "-c:v",
        "libx264",
        "-preset",
        "superfast",
        "-crf",
        "22",
        "-threads",
        "0",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(output_mp4),
    ]
    return cmd, " ".join(cmd)
