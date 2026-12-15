import logging
import os
import subprocess
import wave
from pathlib import Path
from typing import Any, Callable, Optional

import httpx
import numpy as np
from openai import OpenAI

from app.core.config import get_settings

logger = logging.getLogger(__name__)

_whisper_model_cache: dict[str, Any] = {}


def extract_wav_16k(video_path: str | Path, wav_path: str | Path) -> Path:
    dest = Path(wav_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(video_path),
        "-vn",
        "-acodec",
        "pcm_s16le",
        "-ar",
        "16000",
        "-ac",
        "1",
        str(dest),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg audio extraction failed: {proc.stderr[-500:]}")
    return dest


def _get_faster_whisper_model():
    from faster_whisper import WhisperModel

    settings = get_settings()
    key = f"{settings.whisper_model}:{settings.whisper_device}:{settings.whisper_compute_type}"
    if key not in _whisper_model_cache:
        logger.info("Loading faster-whisper model %s", key)
        _whisper_model_cache[key] = WhisperModel(
            settings.whisper_model,
            device=settings.whisper_device,
            compute_type=settings.whisper_compute_type,
            cpu_threads=max(4, os.cpu_count() or 4),
        )
    return _whisper_model_cache[key]


def _assign_pause_based_speakers(segments: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Lightweight speaker turn heuristic when external diarization is unavailable."""
    current_speaker = 1
    prev_end = 0.0
    for seg in segments:
        if prev_end > 0 and (seg["start"] - prev_end) > 1.4:
            current_speaker = 2 if current_speaker == 1 else 1
        seg["speaker"] = seg.get("speaker") or f"Speaker {current_speaker}"
        prev_end = seg["end"]
    return segments


def _transcribe_faster_whisper(
    wav_path: Path,
    language: str,
    progress_cb: Optional[Callable[[float], None]] = None,
) -> dict[str, Any]:
    model = _get_faster_whisper_model()
    lang_arg = None if not language or language == "auto" else language
    raw_segments, info = model.transcribe(
        str(wav_path),
        language=lang_arg,
        beam_size=1,
        best_of=1,
        condition_on_previous_text=False,
        word_timestamps=True,
        vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 500},
    )

    segments: list[dict[str, Any]] = []
    full_parts: list[str] = []
    for idx, seg in enumerate(raw_segments):
        if progress_cb is not None:
            progress_cb(float(seg.end))
        words = []
        for w in seg.words or []:
            words.append(
                {
                    "word": w.word.strip(),
                    "start": round(float(w.start), 3),
                    "end": round(float(w.end), 3),
                    "probability": round(float(getattr(w, "probability", 1.0)), 3),
                }
            )
        text = seg.text.strip()
        if not text:
            continue
        full_parts.append(text)
        segments.append(
            {
                "id": idx,
                "start": round(float(seg.start), 3),
                "end": round(float(seg.end), 3),
                "text": text,
                "speaker": None,
                "words": words,
            }
        )

    segments = _assign_pause_based_speakers(segments)
    return {
        "language": getattr(info, "language", lang_arg or "en") or "en",
        "full_text": " ".join(full_parts),
        "segments": segments,
    }


def _transcribe_openai(wav_path: Path, language: str) -> dict[str, Any]:
    settings = get_settings()
    if not settings.openai_api_key:
        raise RuntimeError("OPENAI_API_KEY is required when STT_PROVIDER=openai")
    client = OpenAI(api_key=settings.openai_api_key)

    # OpenAI Whisper API accepts up to 25MB; compress wav -> mp3 if needed
    upload_path = wav_path
    if wav_path.stat().st_size > 24 * 1024 * 1024:
        mp3_path = wav_path.with_suffix(".mp3")
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(wav_path), "-b:a", "64k", str(mp3_path)],
            check=True,
            capture_output=True,
        )
        upload_path = mp3_path

    kwargs: dict[str, Any] = {
        "model": "whisper-1",
        "response_format": "verbose_json",
        "timestamp_granularities": ["word", "segment"],
    }
    if language and language != "auto":
        kwargs["language"] = language

    with open(upload_path, "rb") as f:
        resp = client.audio.transcriptions.create(file=f, **kwargs)

    words_all = [
        {
            "word": str(w.word).strip(),
            "start": round(float(w.start), 3),
            "end": round(float(w.end), 3),
            "probability": 1.0,
        }
        for w in (getattr(resp, "words", None) or [])
    ]

    segments: list[dict[str, Any]] = []
    for idx, seg in enumerate(getattr(resp, "segments", None) or []):
        s_start = round(float(seg.start), 3)
        s_end = round(float(seg.end), 3)
        seg_words = [w for w in words_all if w["start"] >= s_start - 0.05 and w["end"] <= s_end + 0.05]
        segments.append(
            {
                "id": idx,
                "start": s_start,
                "end": s_end,
                "text": str(seg.text).strip(),
                "speaker": None,
                "words": seg_words,
            }
        )

    segments = _assign_pause_based_speakers(segments)
    return {
        "language": getattr(resp, "language", language or "en") or "en",
        "full_text": getattr(resp, "text", "").strip(),
        "segments": segments,
    }


def _transcribe_deepgram(wav_path: Path, language: str) -> dict[str, Any]:
    settings = get_settings()
    if not settings.deepgram_api_key:
        raise RuntimeError("DEEPGRAM_API_KEY is required when STT_PROVIDER=deepgram")

    params = {
        "model": "nova-2",
        "smart_format": "true",
        "punctuate": "true",
        "diarize": "true",
        "utterances": "true",
    }
    if language and language != "auto":
        params["language"] = language
    else:
        params["detect_language"] = "true"

    headers = {
        "Authorization": f"Token {settings.deepgram_api_key}",
        "Content-Type": "audio/wav",
    }
    with open(wav_path, "rb") as f:
        resp = httpx.post(
            "https://api.deepgram.com/v1/listen",
            params=params,
            headers=headers,
            content=f.read(),
            timeout=300.0,
        )
    resp.raise_for_status()
    data = resp.json()

    results = data.get("results", {})
    channel = (results.get("channels") or [{}])[0]
    alt = (channel.get("alternatives") or [{}])[0]
    detected_lang = channel.get("detected_language") or (language if language != "auto" else "en")

    utterances = results.get("utterances") or []
    segments: list[dict[str, Any]] = []
    if utterances:
        for idx, utt in enumerate(utterances):
            words = [
                {
                    "word": w.get("punctuated_word") or w.get("word", ""),
                    "start": round(float(w["start"]), 3),
                    "end": round(float(w["end"]), 3),
                    "probability": round(float(w.get("confidence", 1.0)), 3),
                }
                for w in utt.get("words", [])
            ]
            segments.append(
                {
                    "id": idx,
                    "start": round(float(utt["start"]), 3),
                    "end": round(float(utt["end"]), 3),
                    "text": utt.get("transcript", "").strip(),
                    "speaker": f"Speaker {int(utt.get('speaker', 0)) + 1}",
                    "words": words,
                }
            )
    else:
        words = [
            {
                "word": w.get("punctuated_word") or w.get("word", ""),
                "start": round(float(w["start"]), 3),
                "end": round(float(w["end"]), 3),
                "probability": round(float(w.get("confidence", 1.0)), 3),
            }
            for w in alt.get("words", [])
        ]
        if words:
            segments.append(
                {
                    "id": 0,
                    "start": words[0]["start"],
                    "end": words[-1]["end"],
                    "text": alt.get("transcript", "").strip(),
                    "speaker": "Speaker 1",
                    "words": words,
                }
            )

    return {
        "language": detected_lang,
        "full_text": alt.get("transcript", "").strip(),
        "segments": segments,
    }


def transcribe_audio_windows(
    wav_path: str | Path,
    windows: list[tuple[float, float]],
    language: str = "auto",
    progress_cb: Optional[Callable[[int, int], None]] = None,
) -> dict[str, Any]:
    """Transcribe only selected high-energy windows from 16kHz WAV for sub-2-minute processing."""
    model = _get_faster_whisper_model()
    lang_arg = None if not language or language == "auto" else language

    with wave.open(str(wav_path), "rb") as wf:
        sr = wf.getframerate()
        raw = wf.readframes(wf.getnframes())
    audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0

    segments: list[dict[str, Any]] = []
    full_parts: list[str] = []
    detected_lang = lang_arg or "en"
    seg_id = 0

    for w_idx, (w_start, w_end) in enumerate(windows):
        s_idx = max(0, int(w_start * sr))
        e_idx = min(len(audio), int(w_end * sr))
        chunk = audio[s_idx:e_idx]
        if len(chunk) < sr * 2:
            continue

        raw_segments, info = model.transcribe(
            chunk,
            language=lang_arg,
            beam_size=1,
            best_of=1,
            condition_on_previous_text=False,
            word_timestamps=True,
            vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 500},
        )
        if w_idx == 0 and getattr(info, "language", None):
            detected_lang = info.language

        for seg in raw_segments:
            text = seg.text.strip()
            if not text:
                continue
            words = [
                {
                    "word": w.word.strip(),
                    "start": round(float(w.start) + w_start, 3),
                    "end": round(float(w.end) + w_start, 3),
                    "probability": round(float(getattr(w, "probability", 1.0)), 3),
                }
                for w in (seg.words or [])
            ]
            full_parts.append(text)
            segments.append(
                {
                    "id": seg_id,
                    "start": round(float(seg.start) + w_start, 3),
                    "end": round(float(seg.end) + w_start, 3),
                    "text": text,
                    "speaker": None,
                    "words": words,
                }
            )
            seg_id += 1

        if progress_cb is not None:
            progress_cb(w_idx + 1, len(windows))

    segments = _assign_pause_based_speakers(segments)
    return {
        "language": detected_lang,
        "full_text": " ".join(full_parts),
        "segments": segments,
    }


def transcribe_audio(
    wav_path: str | Path,
    language: str = "auto",
    progress_cb: Optional[Callable[[float], None]] = None,
) -> dict[str, Any]:
    settings = get_settings()
    path = Path(wav_path)
    provider = settings.stt_provider

    if provider == "openai":
        return _transcribe_openai(path, language)
    if provider == "deepgram":
        return _transcribe_deepgram(path, language)
    return _transcribe_faster_whisper(path, language, progress_cb=progress_cb)
