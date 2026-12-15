import tempfile
from pathlib import Path

import pytest

from app.core.security import UnsafeURLError, normalize_url_for_cache, validate_external_media_url
from app.schemas.llm import ScoreBreakdown, ViralClipCandidate
from app.services.captions import generate_ass_subtitles
from app.services.llm import deduplicate_and_rank, snap_clip_boundaries


def test_ssrf_blocks_private_and_metadata_urls():
    for bad in [
        "http://localhost:8000/video.mp4",
        "http://127.0.0.1/test.mp4",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.5/internal.mp4",
        "file:///etc/passwd",
    ]:
        with pytest.raises(UnsafeURLError):
            validate_external_media_url(bad)


def test_normalize_url_strips_tracking():
    u1, h1 = normalize_url_for_cache("https://youtu.be/dQw4w9WgXcQ?si=abc123")
    u2, h2 = normalize_url_for_cache("https://www.youtube.com/watch?v=dQw4w9WgXcQ&utm_source=x")
    assert u1 == u2
    assert h1 == h2


def test_snap_clip_boundaries_avoids_mid_word():
    segments = [
        {
            "id": 0,
            "start": 0.0,
            "end": 5.0,
            "text": "First sentence ends here.",
            "words": [
                {"word": "First", "start": 0.1, "end": 0.5},
                {"word": "sentence", "start": 0.6, "end": 1.2},
                {"word": "ends", "start": 1.3, "end": 1.7},
                {"word": "here.", "start": 1.8, "end": 2.4},
            ],
        },
        {
            "id": 1,
            "start": 2.5,
            "end": 18.0,
            "text": "Hook starts right now and ends cleanly.",
            "words": [
                {"word": "Hook", "start": 2.6, "end": 3.0},
                {"word": "starts", "start": 3.1, "end": 3.6},
                {"word": "cleanly.", "start": 16.2, "end": 17.0},
            ],
        },
    ]
    s, e = snap_clip_boundaries(2.8, 16.5, segments, min_len=12, max_len=30, total_duration=30.0)
    assert s <= 2.6
    assert e >= 17.0


def test_deduplicate_overlapping_clips():
    bd = ScoreBreakdown(hook=90, emotion=85, novelty=80, shareability=85, completeness=90)
    c1 = ViralClipCandidate(
        start=10.0,
        end=40.0,
        title="Best Hook",
        hook_text="Wait for it",
        virality_score=92,
        score_breakdown=bd,
        reasoning="High retention opening and strong payoff.",
        suggested_hashtags=["#shorts"],
        suggested_caption="Watch this",
    )
    c2 = ViralClipCandidate(
        start=12.0,
        end=42.0,
        title="Overlapping Lower",
        hook_text="Wait for it",
        virality_score=75,
        score_breakdown=bd,
        reasoning="Overlaps heavily with c1.",
        suggested_hashtags=["#shorts"],
        suggested_caption="Watch this",
    )
    ranked = deduplicate_and_rank([c2, c1], target_count=5)
    assert len(ranked) == 1
    assert ranked[0].title == "Best Hook"


def test_generate_ass_subtitles_bold_pop():
    words = [
        {"word": "Stop", "start": 0.0, "end": 0.4},
        {"word": "scrolling", "start": 0.45, "end": 0.9},
        {"word": "now!", "start": 0.95, "end": 1.4},
    ]
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "test.ass"
        generate_ass_subtitles(
            words,
            out,
            1080,
            1920,
            {"preset": "bold_pop", "highlight_color": "#FACC15", "show_emojis": True},
        )
        content = out.read_text(encoding="utf-8")
        assert "Dialogue:" in content
        assert "STOP" in content
