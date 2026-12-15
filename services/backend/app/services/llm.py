import json
import logging
import re
from typing import Any, Optional

from anthropic import Anthropic
from openai import OpenAI
from tenacity import retry, stop_after_attempt, wait_exponential

from app.core.config import get_settings
from app.prompts.clip_detection import (
    CLIP_DETECTION_SYSTEM_PROMPT,
    CLIP_DETECTION_USER_TEMPLATE,
    COPY_REGENERATION_SYSTEM_PROMPT,
    COPY_REGENERATION_USER_TEMPLATE,
)
from app.schemas.llm import ClipDetectionResponse, RegeneratedCopyResponse, ViralClipCandidate

logger = logging.getLogger(__name__)


def _parse_range(length_range: str) -> tuple[int, int]:
    mapping = {
        "15-30s": (15, 30),
        "30-60s": (30, 60),
        "60-90s": (60, 90),
    }
    return mapping.get(length_range, (30, 60))


def _chunk_segments(segments: list[dict[str, Any]], chunk_seconds: float = 480.0, overlap_seconds: float = 60.0) -> list[dict[str, Any]]:
    """Split transcript into overlapping time windows (~8 min each) for LLM analysis."""
    if not segments:
        return []
    total_end = float(segments[-1]["end"])
    chunks: list[dict[str, Any]] = []
    cursor = 0.0

    while cursor < total_end:
        win_end = cursor + chunk_seconds
        win_segs = [s for s in segments if float(s["end"]) >= cursor and float(s["start"]) <= win_end]
        if win_segs:
            lines = [
                f"[{s['start']:.2f}-{s['end']:.2f}] ({s.get('speaker') or 'Speaker'}): {s['text']}"
                for s in win_segs
            ]
            chunks.append(
                {
                    "start": float(win_segs[0]["start"]),
                    "end": float(win_segs[-1]["end"]),
                    "text": "\n".join(lines),
                }
            )
        if win_end >= total_end:
            break
        cursor += chunk_seconds - overlap_seconds

    return chunks


def _extract_json_object(raw: str) -> str:
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        return cleaned[start : end + 1]
    return cleaned


@retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=8), reraise=True)
def _call_llm_json(system_prompt: str, user_prompt: str) -> dict[str, Any]:
    settings = get_settings()
    provider = settings.llm_provider

    if provider == "anthropic":
        if not settings.anthropic_api_key:
            raise RuntimeError("ANTHROPIC_API_KEY is not configured")
        client = Anthropic(api_key=settings.anthropic_api_key)
        msg = client.messages.create(
            model=settings.anthropic_model,
            max_tokens=4096,
            temperature=0.3,
            system=system_prompt,
            messages=[{"role": "user", "content": user_prompt}],
        )
        raw_text = "".join(block.text for block in msg.content if hasattr(block, "text"))
        return json.loads(_extract_json_object(raw_text))

    if not settings.openai_api_key:
        raise RuntimeError("OPENAI_API_KEY is not configured")
    client = OpenAI(api_key=settings.openai_api_key)
    resp = client.chat.completions.create(
        model=settings.openai_model,
        temperature=0.3,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    )
    raw_text = resp.choices[0].message.content or "{}"
    return json.loads(_extract_json_object(raw_text))


def _flatten_words(segments: list[dict[str, Any]]) -> list[dict[str, Any]]:
    words: list[dict[str, Any]] = []
    for seg in segments:
        seg_words = seg.get("words") or []
        if seg_words:
            words.extend(seg_words)
        else:
            words.append({"word": seg["text"], "start": seg["start"], "end": seg["end"]})
    return words


def snap_clip_boundaries(
    start: float,
    end: float,
    segments: list[dict[str, Any]],
    min_len: float,
    max_len: float,
    total_duration: float,
) -> tuple[float, float]:
    """Snap clip start/end to sentence and word boundaries so words are never cut mid-utterance."""
    words = _flatten_words(segments)
    if not words:
        s = max(0.0, round(start, 2))
        e = min(total_duration or end, round(max(s + min_len, end), 2))
        return s, e

    # Snap start to nearest word start (preferring sentence start within +/- 3s)
    best_start = start
    start_candidates = [w for w in words if abs(float(w["start"]) - start) <= 4.0]
    if start_candidates:
        # Prefer word right after sentence-ending punctuation
        sentence_starts = []
        for idx, w in enumerate(words):
            if idx == 0 or words[idx - 1]["word"].strip().endswith((".", "!", "?")):
                if abs(float(w["start"]) - start) <= 4.0:
                    sentence_starts.append(w)
        pool = sentence_starts or start_candidates
        nearest_start = min(pool, key=lambda w: abs(float(w["start"]) - start))
        best_start = max(0.0, float(nearest_start["start"]) - 0.12)

    # Snap end to sentence-ending punctuation within [best_start + min_len, best_start + max_len + 8]
    target_end = max(best_start + min_len, min(end, best_start + max_len + 8.0))
    end_candidates = [
        w
        for w in words
        if float(w["end"]) >= best_start + max(8.0, min_len * 0.7)
        and abs(float(w["end"]) - target_end) <= 6.0
    ]
    best_end = target_end
    if end_candidates:
        sentence_ends = [w for w in end_candidates if w["word"].strip().endswith((".", "!", "?"))]
        pool = sentence_ends or end_candidates
        nearest_end = min(pool, key=lambda w: abs(float(w["end"]) - target_end))
        best_end = float(nearest_end["end"]) + 0.18

    if total_duration > 0:
        best_end = min(total_duration, best_end)
    if best_end <= best_start + 5.0:
        best_end = min(total_duration or (best_start + min_len), best_start + min_len)

    return round(best_start, 2), round(best_end, 2)


def _iou(a_start: float, a_end: float, b_start: float, b_end: float) -> float:
    inter = max(0.0, min(a_end, b_end) - max(a_start, b_start))
    if inter <= 0:
        return 0.0
    union = max(a_end, b_end) - min(a_start, b_start)
    return inter / union if union > 0 else 0.0


def deduplicate_and_rank(candidates: list[ViralClipCandidate], target_count: int) -> list[ViralClipCandidate]:
    ordered = sorted(candidates, key=lambda c: c.virality_score, reverse=True)
    kept: list[ViralClipCandidate] = []
    for cand in ordered:
        if any(_iou(cand.start, cand.end, prev.start, prev.end) > 0.40 for prev in kept):
            continue
        kept.append(cand)
        if len(kept) >= target_count:
            break
    return kept


def _heuristic_fallback_clips(
    segments: list[dict[str, Any]],
    audio_peaks: list[float],
    target_count: int,
    min_len: int,
    max_len: int,
    duration: float,
) -> list[ViralClipCandidate]:
    """Deterministic fallback when no LLM API key is configured in local dev."""
    from app.schemas.llm import ScoreBreakdown

    if not segments:
        return []
    total_dur = duration or float(segments[-1]["end"])
    mid_len = (min_len + max_len) / 2.0

    # Group contiguous transcribed segments (gap <= 12s) into spoken blocks
    blocks: list[list[dict[str, Any]]] = []
    cur_block: list[dict[str, Any]] = []
    for seg in segments:
        if cur_block and (float(seg["start"]) - float(cur_block[-1]["end"])) > 12.0:
            blocks.append(cur_block)
            cur_block = []
        cur_block.append(seg)
    if cur_block:
        blocks.append(cur_block)

    # Rank blocks by audio energy peaks + spoken word density
    scored_blocks: list[tuple[float, float, float]] = []
    for blk in blocks:
        b_start = float(blk[0]["start"])
        b_end = float(blk[-1]["end"])
        if b_end - b_start < max(8.0, min_len * 0.5):
            continue
        peak_hits = sum(1 for p in audio_peaks if b_start <= p <= b_end)
        word_cnt = sum(len(s.get("text", "").split()) for s in blk)
        rank_score = peak_hits * 25.0 + min(50.0, word_cnt * 0.3)
        scored_blocks.append((rank_score, b_start, b_end))

    if not scored_blocks:
        scored_blocks = [(1.0, float(segments[0]["start"]), min(total_dur, float(segments[0]["start"]) + mid_len))]

    scored_blocks.sort(key=lambda x: x[0], reverse=True)
    results: list[ViralClipCandidate] = []
    for i in range(target_count):
        _, b_start, b_end = scored_blocks[i % len(scored_blocks)]
        # Offset slightly if reusing a block when fewer blocks than target_count
        offset = (i // len(scored_blocks)) * min_len
        raw_start = min(max(b_start, b_start + offset), max(b_start, b_end - min_len))
        # Align inside block near highest audio peak if present
        blk_peaks = [p for p in audio_peaks if raw_start <= p <= b_end]
        if blk_peaks and offset == 0:
            raw_start = max(b_start, blk_peaks[0] - 5.0)
        raw_end = min(b_end, raw_start + mid_len)

        s, e = snap_clip_boundaries(raw_start, raw_end, segments, min_len, max_len, total_dur)
        snippet = " ".join(seg["text"] for seg in segments if float(seg["end"]) >= s and float(seg["start"]) <= e)
        first_words = " ".join(snippet.split()[:8]) or f"Key Moment #{i + 1}"
        score = max(65, 91 - i * 3)
        results.append(
            ViralClipCandidate(
                start=s,
                end=e,
                title=first_words[:70],
                hook_text=first_words[:60],
                virality_score=score,
                score_breakdown=ScoreBreakdown(
                    hook=score,
                    emotion=score - 3,
                    novelty=score - 5,
                    shareability=score - 2,
                    completeness=84,
                ),
                reasoning="Selected around high vocal energy peaks and natural sentence boundaries inside spoken segments.",
                suggested_hashtags=["#shorts", "#clips", "#viral", "#gaming", "#highlights"],
                suggested_caption=f"{first_words} — Watch till the end!",
            )
        )
    return deduplicate_and_rank(results, target_count)


def detect_viral_clips(
    segments: list[dict[str, Any]],
    scene_cuts: list[float],
    audio_peaks: list[float],
    video_title: str,
    duration: float,
    num_clips: int = 5,
    length_range: str = "30-60s",
    topic_focus: Optional[str] = None,
) -> list[ViralClipCandidate]:
    settings = get_settings()
    min_len, max_len = _parse_range(length_range)

    has_key = (
        (settings.llm_provider == "openai" and bool(settings.openai_api_key))
        or (settings.llm_provider == "anthropic" and bool(settings.anthropic_api_key))
    )
    if not has_key:
        logger.warning("No LLM API key configured; using heuristic fallback clip selector.")
        return _heuristic_fallback_clips(segments, audio_peaks, num_clips, min_len, max_len, duration)

    chunks = _chunk_segments(segments)
    all_candidates: list[ViralClipCandidate] = []
    per_chunk_max = max(3, min(8, (num_clips // max(1, len(chunks))) + 3))

    for chunk in chunks:
        c_start, c_end = chunk["start"], chunk["end"]
        win_peaks = [p for p in audio_peaks if c_start <= p <= c_end][:25]
        win_cuts = [c for c in scene_cuts if c_start <= c <= c_end][:30]
        user_prompt = CLIP_DETECTION_USER_TEMPLATE.format(
            max_candidates=per_chunk_max,
            min_duration=min_len,
            max_duration=max_len,
            video_title=video_title,
            topic_focus=topic_focus or "None (find highest overall viral potential)",
            audio_peaks=win_peaks,
            scene_cuts=win_cuts,
            transcript_chunk=chunk["text"],
        )
        try:
            raw_json = _call_llm_json(CLIP_DETECTION_SYSTEM_PROMPT, user_prompt)
            parsed = ClipDetectionResponse.model_validate(raw_json)
            for cand in parsed.clips:
                s, e = snap_clip_boundaries(cand.start, cand.end, segments, min_len, max_len, duration)
                cand.start = s
                cand.end = e
                all_candidates.append(cand)
        except Exception as exc:
            logger.exception("LLM chunk analysis failed for window %.1f-%.1f: %s", c_start, c_end, exc)

    if not all_candidates:
        return _heuristic_fallback_clips(segments, audio_peaks, num_clips, min_len, max_len, duration)

    return deduplicate_and_rank(all_candidates, num_clips)


def regenerate_clip_copy(
    clip_transcript: str,
    video_title: str,
    tone: str = "punchy",
) -> RegeneratedCopyResponse:
    settings = get_settings()
    has_key = (
        (settings.llm_provider == "openai" and bool(settings.openai_api_key))
        or (settings.llm_provider == "anthropic" and bool(settings.anthropic_api_key))
    )
    if not has_key:
        words = clip_transcript.strip().split()
        lead = " ".join(words[:7]) or "Must-Watch Clip"
        return RegeneratedCopyResponse(
            title=lead[:80],
            hook_text=f"Wait until you hear this: {lead[:45]}",
            suggested_hashtags=["#shorts", "#reels", "#tiktok", "#clips", "#trending"],
            suggested_caption=f"{lead}... What do you think?",
        )

    user_prompt = COPY_REGENERATION_USER_TEMPLATE.format(
        tone=tone,
        video_title=video_title,
        clip_transcript=clip_transcript[:3500],
    )
    raw = _call_llm_json(COPY_REGENERATION_SYSTEM_PROMPT, user_prompt)
    return RegeneratedCopyResponse.model_validate(raw)
