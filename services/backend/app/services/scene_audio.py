import logging
import wave
from pathlib import Path

import numpy as np
from scenedetect import ContentDetector, SceneManager, open_video

logger = logging.getLogger(__name__)


def detect_scene_cuts(
    video_path: str | Path,
    threshold: float = 27.0,
    windows: list[tuple[float, float]] | None = None,
) -> list[float]:
    """Detect visual scene transitions using PySceneDetect ContentDetector (windowed & subsampled for speed)."""
    try:
        cuts: list[float] = []
        if windows:
            for w_start, w_end in windows:
                video = open_video(str(video_path))
                video.seek(w_start)
                scene_manager = SceneManager()
                scene_manager.auto_downscale = True
                scene_manager.add_detector(ContentDetector(threshold=threshold))
                scene_manager.detect_scenes(video, end_time=w_end, frame_skip=12, show_progress=False)
                scene_list = scene_manager.get_scene_list()
                for scene in scene_list[1:]:
                    cuts.append(round(scene[0].get_seconds(), 2))
            return sorted(set(cuts))

        video = open_video(str(video_path))
        scene_manager = SceneManager()
        scene_manager.auto_downscale = True
        scene_manager.add_detector(ContentDetector(threshold=threshold))
        scene_manager.detect_scenes(video, frame_skip=14, show_progress=False)
        scene_list = scene_manager.get_scene_list()
        cuts = [round(scene[0].get_seconds(), 2) for scene in scene_list[1:]]
        return cuts
    except Exception as exc:
        logger.warning("PySceneDetect failed, returning empty scene cuts: %s", exc)
        return []


def select_candidate_windows(
    wav_path: str | Path,
    total_duration: float,
    num_windows: int = 8,
    window_sec: float = 75.0,
) -> list[tuple[float, float]]:
    """Select the highest-energy non-overlapping time windows across a long video in <0.5s."""
    if total_duration <= window_sec * num_windows:
        return [(0.0, total_duration)]

    try:
        with wave.open(str(wav_path), "rb") as wf:
            sr = wf.getframerate()
            raw = wf.readframes(wf.getnframes())
        samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32)
        actual_dur = len(samples) / max(1, sr)
        dur = total_duration or actual_dur

        win_samples = max(1, int(sr * window_sec))
        step_samples = max(1, int(sr * (window_sec * 0.75)))
        scored: list[tuple[float, float, float]] = []
        pos = 0
        while pos < len(samples):
            chunk = samples[pos : pos + win_samples]
            if len(chunk) < sr * 10:
                break
            rms = float(np.sqrt(np.mean(chunk ** 2)))
            s_t = round(pos / sr, 2)
            e_t = round(min(dur, s_t + window_sec), 2)
            scored.append((rms, s_t, e_t))
            pos += step_samples

        scored.sort(key=lambda x: x[0], reverse=True)
        chosen: list[tuple[float, float]] = []
        for _, s_t, e_t in scored:
            if any(not (e_t <= cs + 5 or s_t >= ce - 5) for cs, ce in chosen):
                continue
            chosen.append((s_t, e_t))
            if len(chosen) >= num_windows:
                break

        if chosen:
            return sorted(chosen)
    except Exception as exc:
        logger.warning("Candidate window scoring failed, falling back to even spacing: %s", exc)

    step = max(window_sec, total_duration / max(1, num_windows))
    return [
        (round(i * step, 2), round(min(total_duration, i * step + window_sec), 2))
        for i in range(num_windows)
        if i * step < total_duration - 10
    ]


def detect_audio_peaks(wav_path: str | Path, window_sec: float = 0.5, min_gap_sec: float = 2.5) -> list[float]:
    """Detect high-energy audio moments (laughter, applause, vocal emphasis) from 16kHz WAV."""
    try:
        with wave.open(str(wav_path), "rb") as wf:
            sample_rate = wf.getframerate()
            n_frames = wf.getnframes()
            raw = wf.readframes(n_frames)

        samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32)
        if samples.size == 0:
            return []

        win_samples = max(1, int(sample_rate * window_sec))
        n_windows = samples.size // win_samples
        if n_windows < 4:
            return []

        trimmed = samples[: n_windows * win_samples].reshape(n_windows, win_samples)
        rms = np.sqrt(np.mean(trimmed ** 2, axis=1))
        mean_rms = float(np.mean(rms))
        std_rms = float(np.std(rms))
        threshold = mean_rms + 1.6 * std_rms

        candidate_indices = [
            i
            for i in range(1, n_windows - 1)
            if rms[i] > threshold and rms[i] >= rms[i - 1] and rms[i] >= rms[i + 1]
        ]

        peaks: list[float] = []
        for idx in candidate_indices:
            ts = round(idx * window_sec, 2)
            if not peaks or (ts - peaks[-1]) >= min_gap_sec:
                peaks.append(ts)
            elif rms[idx] > rms[int(peaks[-1] / window_sec)]:
                peaks[-1] = ts

        return peaks[:120]
    except Exception as exc:
        logger.warning("Audio peak detection failed: %s", exc)
        return []
