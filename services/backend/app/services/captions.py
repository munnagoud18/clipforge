import re
from pathlib import Path
from typing import Any


def _hex_to_ass_bgr(hex_color: str, alpha: str = "00") -> str:
    clean = hex_color.strip().lstrip("#")
    if len(clean) != 6 or not re.fullmatch(r"[0-9a-fA-F]{6}", clean):
        clean = "FFFFFF"
    r, g, b = clean[0:2], clean[2:4], clean[4:6]
    return f"&H{alpha}{b.upper()}{g.upper()}{r.upper()}"


def _format_ass_time(seconds: float) -> str:
    sec = max(0.0, seconds)
    hrs = int(sec // 3600)
    mins = int((sec % 3600) // 60)
    secs = int(sec % 60)
    centis = int(round((sec - int(sec)) * 100))
    if centis >= 100:
        centis = 99
    return f"{hrs}:{mins:02d}:{secs:02d}.{centis:02d}"


def _escape_ass_text(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")


def extract_clip_words(
    segments: list[dict[str, Any]],
    clip_start: float,
    clip_end: float,
    caption_overrides: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Return relative-timestamped words within [clip_start, clip_end]."""
    if caption_overrides:
        result: list[dict[str, Any]] = []
        for item in caption_overrides:
            w_start = float(item.get("start", 0.0))
            w_end = float(item.get("end", w_start + 0.3))
            text = str(item.get("word", "")).strip()
            if text:
                result.append(
                    {
                        "word": text,
                        "start": max(0.0, round(w_start - clip_start if w_start >= clip_start else w_start, 3)),
                        "end": max(0.05, round(w_end - clip_start if w_end >= clip_start else w_end, 3)),
                    }
                )
        if result:
            return result

    words: list[dict[str, Any]] = []
    for seg in segments:
        seg_words = seg.get("words") or []
        if seg_words:
            for w in seg_words:
                ws = float(w["start"])
                we = float(w["end"])
                if we >= clip_start and ws <= clip_end:
                    token = str(w["word"]).strip()
                    if token:
                        words.append(
                            {
                                "word": token,
                                "start": max(0.0, round(ws - clip_start, 3)),
                                "end": min(round(clip_end - clip_start, 3), max(0.05, round(we - clip_start, 3))),
                            }
                        )
        else:
            ss = float(seg["start"])
            se = float(seg["end"])
            if se >= clip_start and ss <= clip_end:
                tokens = str(seg.get("text", "")).split()
                if tokens:
                    dt = (se - ss) / len(tokens)
                    for idx, tok in enumerate(tokens):
                        ws = ss + idx * dt
                        we = ws + dt
                        if we >= clip_start and ws <= clip_end:
                            words.append(
                                {
                                    "word": tok,
                                    "start": max(0.0, round(ws - clip_start, 3)),
                                    "end": min(round(clip_end - clip_start, 3), max(0.05, round(we - clip_start, 3))),
                                }
                            )
    return words


def _group_words_into_phrases(words: list[dict[str, Any]], max_words: int = 4, max_chars: int = 24) -> list[list[dict[str, Any]]]:
    phrases: list[list[dict[str, Any]]] = []
    buf: list[dict[str, Any]] = []
    char_count = 0

    for w in words:
        wlen = len(w["word"])
        gap = (w["start"] - buf[-1]["end"]) if buf else 0.0
        if buf and (len(buf) >= max_words or char_count + wlen > max_chars or gap > 0.75):
            phrases.append(buf)
            buf = []
            char_count = 0
        buf.append(w)
        char_count += wlen + 1
        if w["word"].endswith((".", "!", "?")):
            phrases.append(buf)
            buf = []
            char_count = 0

    if buf:
        phrases.append(buf)
    return phrases


def _maybe_add_emoji(phrase_text: str, show_emojis: bool) -> str:
    if not show_emojis:
        return phrase_text
    low = phrase_text.lower()
    if any(k in low for k in ("money", "dollar", "million", "rich", "profit")):
        return f"{phrase_text} 💰"
    if any(k in low for k in ("secret", "truth", "never", "crazy", "insane", "wild")):
        return f"{phrase_text} 🔥"
    if any(k in low for k in ("laugh", "funny", "joke", "hilarious")):
        return f"{phrase_text} 😂"
    if any(k in low for k in ("stop", "mistake", "warning", "wrong")):
        return f"{phrase_text} ⚠️"
    return phrase_text


def generate_ass_subtitles(
    words: list[dict[str, Any]],
    output_ass_path: str | Path,
    play_res_x: int,
    play_res_y: int,
    caption_style: dict[str, Any],
) -> Path:
    """Create an Advanced SubStation Alpha (.ass) file with word-level highlight animation."""
    preset = caption_style.get("preset", "bold_pop")
    font_family = caption_style.get("font_family", "Arial")
    primary_hex = caption_style.get("primary_color", "#FFFFFF")
    highlight_hex = caption_style.get("highlight_color", "#22D3EE")
    position = caption_style.get("position", "bottom")
    show_emojis = bool(caption_style.get("show_emojis", True))
    font_size = int(caption_style.get("font_size", 72))

    if play_res_x < 900:
        font_size = int(font_size * 0.72)

    alignment = {"bottom": 2, "center": 5, "top": 8}.get(position, 2)
    margin_v = {"bottom": int(play_res_y * 0.21), "center": 0, "top": int(play_res_y * 0.14)}.get(position, 240)

    primary_ass = _hex_to_ass_bgr(primary_hex)
    highlight_ass = _hex_to_ass_bgr(highlight_hex)

    if preset == "minimal":
        outline, shadow, bold, italic = 1, 2, 0, 0
        max_words, max_chars = 6, 34
    elif preset == "classic":
        outline, shadow, bold, italic = 3, 1, -1, 0
        max_words, max_chars = 5, 32
    elif preset == "karaoke":
        outline, shadow, bold, italic = 4, 2, -1, 0
        max_words, max_chars = 4, 28
    else:  # bold_pop (Viral short-form cyan/italic pop)
        outline, shadow, bold, italic = 6, 2, -1, -1
        max_words, max_chars = 2, 16

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {play_res_x}
PlayResY: {play_res_y}
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font_family},{font_size},{primary_ass},{highlight_ass},&H00000000,&H90000000,{bold},{italic},0,0,102,100,0,0,1,{outline},{shadow},{alignment},48,48,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    phrases = _group_words_into_phrases(words, max_words=max_words, max_chars=max_chars)
    events: list[str] = []

    for phrase in phrases:
        if not phrase:
            continue
        if preset == "karaoke":
            p_start = _format_ass_time(phrase[0]["start"])
            p_end = _format_ass_time(phrase[-1]["end"])
            karaoke_tokens = []
            for w in phrase:
                dur_cs = max(5, int(round((w["end"] - w["start"]) * 100)))
                token = _escape_ass_text(w["word"].upper() if preset == "bold_pop" else w["word"])
                karaoke_tokens.append(f"{{\\kf{dur_cs}}}{token}")
            line = _maybe_add_emoji(" ".join(karaoke_tokens), show_emojis)
            events.append(f"Dialogue: 0,{p_start},{p_end},Default,,0,0,0,,{line}")
            continue

        if preset in ("bold_pop", "classic"):
            # Word-by-word highlight pass: emit one Dialogue line per active word in the phrase
            for active_idx, active_w in enumerate(phrase):
                w_start = _format_ass_time(active_w["start"])
                next_start = phrase[active_idx + 1]["start"] if active_idx + 1 < len(phrase) else active_w["end"]
                w_end = _format_ass_time(max(active_w["end"], next_start))
                rendered_tokens: list[str] = []
                for idx, w in enumerate(phrase):
                    raw_tok = w["word"].upper() if preset == "bold_pop" else w["word"]
                    tok = _escape_ass_text(raw_tok)
                    if idx == active_idx:
                        pop = r"\fscx110\fscy110\t(0,80,\fscx100\fscy100)" if preset == "bold_pop" else ""
                        rendered_tokens.append(f"{{\\c{highlight_ass}{pop}}}{tok}{{\\c{primary_ass}\\fscx100\\fscy100}}")
                    else:
                        rendered_tokens.append(tok)
                line = _maybe_add_emoji(" ".join(rendered_tokens), show_emojis and active_idx == len(phrase) - 1)
                events.append(f"Dialogue: 0,{w_start},{w_end},Default,,0,0,0,,{line}")
        else:
            # Minimal static phrase
            p_start = _format_ass_time(phrase[0]["start"])
            p_end = _format_ass_time(phrase[-1]["end"])
            text = _escape_ass_text(" ".join(w["word"] for w in phrase))
            events.append(f"Dialogue: 0,{p_start},{p_end},Default,,0,0,0,,{text}")

    dest = Path(output_ass_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(header + "\n".join(events) + "\n", encoding="utf-8")
    return dest
