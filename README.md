# ClipForge — AI Long-to-Short Viral Video Repurposing Studio

ClipForge converts long-form videos (YouTube, Vimeo, Twitch VODs, X/Twitter, Instagram, TikTok, Facebook, direct `.mp4` URLs, or local file uploads up to 2 GB) into ranked, vertical-ready viral clips with AI hook scoring, face-tracked 9:16 reframing, and burned-in animated word-by-word captions.

---

## 1. Architecture & Folder Structure

```text
D:\clip\
├── docker-compose.yml              # postgres, redis, minio, api, worker-io/ai/render, beat, web
├── .env.example                    # every environment variable documented
├── README.md
├── apps/
│   └── web/                        # Next.js 15 App Router + TS + Tailwind + Auth.js v5 + Zustand + React Query
│       ├── Dockerfile
│       ├── package.json
│       └── src/
│           ├── app/
│           │   ├── page.tsx                # Landing (URL + upload, metadata preview, options, ToS, demo, FAQ)
│           │   ├── login/page.tsx          # Email/Password + Google OAuth
│           │   ├── dashboard/page.tsx      # Projects grid, usage stats, Batch Mode (up to 10 URLs)
│           │   ├── projects/[id]/page.tsx  # Live SSE stepper + ranked ClipCards + transcript view
│           │   ├── share/[token]/page.tsx  # Public shareable preview link
│           │   ├── clips/[id]/edit/page.tsx# Timeline trim, click-words-to-trim, live caption editor, merge/split
│           │   ├── pricing/page.tsx        # Free vs Pro plans (Stripe Checkout)
│           │   ├── settings/page.tsx       # Billing portal, HMAC webhooks, email notifications
│           │   ├── dmca/page.tsx           # Terms & DMCA/Takedown notice form
│           │   └── api/auth/[...nextauth]/ # Auth.js endpoints
│           ├── components/                 # Navbar, Footer, ViralityRing, ProgressStepper, OptionsPanel, ClipCard
│           ├── lib/                        # API client, Zod types, Auth.js config
│           └── store/                      # Zustand options store
└── services/
    └── backend/                    # FastAPI + Celery (4 queues) + SQLAlchemy + Alembic
        ├── Dockerfile
        ├── Dockerfile.gpu          # CUDA worker option for faster-whisper
        ├── pyproject.toml
        ├── alembic/                # PostgreSQL migrations
        ├── tests/                  # Unit tests (SSRF, cache, snapping, deduplication, ASS captions)
        └── app/
            ├── main.py             # FastAPI app, CORS, Sentry, /health
            ├── core/               # config, db, security (SSRF/JWT), storage (S3/MinIO), events (Pub/Sub), rate_limit
            ├── models/             # User, Project, Transcript, Clip, Job, TranscriptCache, DmcaNotice, AnalyticsEvent
            ├── schemas/            # Pydantic API & strict LLM JSON schemas
            ├── prompts/            # Viral clip detection & copy regeneration prompts
            ├── api/routes/         # auth, projects (+ SSE), clips, billing/usage/dmca
            ├── services/           # metadata (yt-dlp), transcription, scene_audio, llm, reframing, captions, ffmpeg_builder, notifications
            └── workers/            # Celery app & pipeline (download, transcribe, analyze, render, finalize, cleanup)
```

---

## 2. Local Development Setup (Docker Compose)

1. **Copy environment variables**
   ```bash
   cp .env.example .env
   ```
   Fill in `AUTH_SECRET`, `INTERNAL_JWT_SECRET`, and at least one LLM key (`OPENAI_API_KEY` or `ANTHROPIC_API_KEY`).
   *(If no LLM key is set, ClipForge automatically falls back to a deterministic audio-peak heuristic so local end-to-end testing still works.)*

2. **Start all services**
   ```bash
   docker compose up --build
   ```
   With an NVIDIA GPU for `faster-whisper`:
   ```bash
   docker compose --profile gpu up --build
   ```

3. **Open the apps**
   - Web UI: `http://localhost:3000`
   - FastAPI Docs: `http://localhost:8000/docs`
   - MinIO Console: `http://localhost:9001` (`minioadmin` / `minioadmin`)

4. **Run backend unit tests**
   ```bash
   cd services/backend
   pip install pytest
   pytest
   ```

---

## 3. Exact LLM Prompt & JSON Schema

Implemented in `services/backend/app/prompts/clip_detection.py` and validated via Pydantic in `services/backend/app/schemas/llm.py`.

**System Prompt:**
> You are an elite short-form video producer and viral content strategist (YouTube Shorts, TikTok, Instagram Reels). Your job is to analyze a timestamped transcript chunk (along with scene-change timestamps and audio energy/laughter/applause peaks) and identify self-contained, high-retention video clips...

**Required Output Schema (`ClipDetectionResponse`):**
```json
{
  "clips": [
    {
      "start": 142.4,
      "end": 186.9,
      "title": "Why 90% of Startups Fail Pricing",
      "hook_text": "Never charge $9/month — here is why",
      "virality_score": 91,
      "score_breakdown": {
        "hook": 94,
        "emotion": 85,
        "novelty": 92,
        "shareability": 90,
        "completeness": 89
      },
      "reasoning": "Opens with a contrarian financial claim in the first 2 seconds and resolves with a concrete pricing formula.",
      "suggested_hashtags": ["#startups", "#saas", "#pricing", "#founders", "#shorts"],
      "suggested_caption": "Most founders underprice by 10x. Do you agree?"
    }
  ]
}
```

---

## 4. Exact FFmpeg Command Templates

Implemented in `services/backend/app/services/ffmpeg_builder.py` (with MediaPipe face-tracking in `reframing.py` and `.ass` generation in `captions.py`).

### A. 9:16 Face-Tracked Crop + Animated ASS Captions + Hook + Progress Bar + -14 LUFS
```bash
ffmpeg -y -ss 142.400 -t 44.500 -i source.mp4 \
  -filter_complex "\
[0:v]crop=608:1080:'if(lt(t,4.5),(656+(712-656)*(t-0.0)/4.50),712)':0,scale=1080:1920,setsar=1[v_base];\
[v_base]ass='captions.ass'[v_cap];\
[v_cap]drawtext=text='Never charge \$9/month':fontsize=45:fontcolor=white:box=1:boxcolor=black@0.72:boxborderw=18:x=(w-text_w)/2:y=230:enable='between(t,0,3.0)'[v_hook];\
[v_hook]drawbox=x=0:y=ih-12:w='iw*t/44.500':h=12:color=#8B5CF6@0.92:t=fill[v_out];\
[0:a]loudnorm=I=-14:TP=-1.5:LRA=11[a_out]" \
  -map "[v_out]" -map "[a_out]" \
  -c:v libx264 -preset medium -crf 20 -pix_fmt yuv420p \
  -c:a aac -b:a 192k -ar 48000 -movflags +faststart clip.mp4
```

### B. Blurred-Background Letterbox (9:16) + Auto-Ducked Background Music
```bash
ffmpeg -y -ss 142.400 -t 44.500 -i source.mp4 -i bg_music.wav \
  -filter_complex "\
[0:v]split=2[bg][fg];\
[bg]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=24:6[bg_blur];\
[fg]scale=1080:1920:force_original_aspect_ratio=decrease[fg_scaled];\
[bg_blur][fg_scaled]overlay=(W-w)/2:(H-h)/2[v_base];\
[v_base]ass='captions.ass'[v_out];\
[0:a]loudnorm=I=-14:TP=-1.5:LRA=11[voice];\
[1:a]volume=0.35[music];\
[music][voice]sidechaincompress=threshold=0.02:ratio=6:attack=50:release=300[ducked];\
[voice][ducked]amix=inputs=2:duration=first:dropout_transition=2[a_out]" \
  -map "[v_out]" -map "[a_out]" \
  -c:v libx264 -preset medium -crf 20 -pix_fmt yuv420p \
  -c:a aac -b:a 192k -ar 48000 -movflags +faststart clip.mp4
```

---

## 5. Production Deployment

- **Frontend (`apps/web`) -> Vercel**:
  - Set Root Directory to `apps/web`.
  - Configure `NEXT_PUBLIC_APP_URL`, `NEXT_PUBLIC_API_URL`, `INTERNAL_API_URL`, `AUTH_SECRET`, `NEXTAUTH_URL`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`.
- **Database, Redis, Storage**:
  - Managed PostgreSQL (Neon / Supabase / RDS), Redis (Upstash / Elasticache), and Cloudflare R2 / AWS S3 (`S3_ENDPOINT_URL`, `S3_PUBLIC_ENDPOINT_URL`, `S3_USE_SSL=true`).
- **Backend API & Workers (`services/backend`) -> Fly.io / Railway / RunPod**:
  - Deploy `api` service (`alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000`).
  - Deploy `worker-io`, `worker-render`, `beat`, and `worker-ai` (use `Dockerfile.gpu` on a CUDA instance for fast `large-v3` Whisper transcription).
- **Stripe Webhooks**:
  - Point Stripe webhook endpoint to `https://<api-domain>/api/stripe/webhook` for `checkout.session.completed`, `customer.subscription.deleted`, and `customer.subscription.paused`.

---

## 6. Known Limitations & Next Steps

1. **Speaker Diarization**: Local `faster-whisper` uses pause-based speaker turn heuristics unless `STT_PROVIDER=deepgram` (which includes native Nova-2 diarization) or `pyannote.audio` is added with `HF_TOKEN`.
2. **Direct Publishing (YouTube Shorts / TikTok)**: Currently surfaced as a "Coming Soon" UI badge; requires OAuth app verification and platform upload API scopes.
3. **Multipart S3 Uploads**: Single presigned `PUT` supports files up to 2 GB cleanly on modern browsers/R2/S3; very slow connections would benefit from S3 multipart upload chunking with resume support.
4. **Live Browser Video Preview vs Burned Render**: The Clip Editor renders a live HTML caption overlay synced to playback; clicking **Save & Re-Render MP4** burns final `.ass` captions, face-tracking crops, and audio normalization into the downloadable MP4.
5. **Next Steps**: Add Playwright E2E tests, S3 multipart upload helper, YouTube Data API v3 / TikTok Content Posting API integrations, and multi-language subtitle translation.
