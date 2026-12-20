# Deploying MockMate (Render free tier)

MockMate deploys as **one web service**: the same container serves the
website and the API, over HTTPS (which the microphone requires). Total
cost: ₹0. Only two things need you personally — a Render account and
pasting your Groq key into Render. The key never goes in git or chat.

## Before you start

- The latest MockMate code must be pushed to GitHub (`main` branch),
  including `Dockerfile` and `render.yaml` in the repo root.
- Have your Groq API key ready (the same one in your laptop `.env`).

## Steps (about 5 minutes, one sitting)

1. Go to [render.com](https://render.com) and sign up / log in
   (GitHub login is easiest).
2. Click **New +** (top right) → **Blueprint**.
3. Connect your GitHub account if asked, then select the **MockMate**
   repository. Render reads `render.yaml` automatically.
4. Render shows one service named **mockmate** on the **Free** plan.
   It prompts for environment variables marked `sync: false`:
   - **GROQ_API_KEY** — paste your Groq key here. This is the only
     secret, and it lives only in Render.
   - **CORS_ORIGINS** — leave blank. The website and API share one
     domain, so no CORS setting is needed.
5. Click **Apply** / **Deploy Blueprint**. The first build takes a few
   minutes (it installs Python dependencies, including numpy).
6. When the service shows **Live**, open its URL
   (`https://mockmate-xxxx.onrender.com` — the exact name is shown in
   the dashboard). You should see the black MockMate page.
7. Verify properly, like a user:
   - No error message appears under the round picker (a connection
     problem would show there in plain words).
   - Pick a mode, answer one question out loud, and confirm you get a
     transcript, scores, and a follow-up. This proves HTTPS microphone,
     transcription, and the LLM judge all work in production.
   - Try Project deep-dive with a GitHub link, and the Resume round
     with pasted text.
8. Send the live URL back so the README demo line can be updated.

## Environment variables

| Variable | Required | Notes |
|---|---|---|
| `GROQ_API_KEY` | Yes | Whisper transcription + LLM judge/follow-ups |
| `MOCK_AI` | Set to `0` | `1` would serve sample data |
| `GROQ_LLM_MODEL` | Optional | Defaults to `openai/gpt-oss-20b` |
| `MOCKMATE_DB_PATH` | Set in blueprint | `/tmp/mockmate.db` on free tier |
| `CORS_ORIGINS` | Leave blank | Only for a separately hosted frontend |
| `MAX_AUDIO_MB` | Optional | Upload cap, default 15 |
| `SESSION_RATE_LIMIT_PER_HOUR` | Optional | Per-IP cap, default 120 |

Render injects `PORT` automatically; the container binds to it. Do not
set `PORT` yourself.

## Free-tier caveats (honest list)

- **Sleep:** the free service spins down after ~15 minutes without
  traffic. The next visitor waits roughly a minute while it wakes.
  The site explains this in its status messages.
- **Ephemeral disk:** free services have no persistent disk. The
  SQLite database lives in `/tmp`, so session history resets on
  restart, spin-down, or redeploy. Interviews work fully; long-term
  history does not persist yet. To fix later: attach a Render
  persistent disk (paid) and point `MOCKMATE_DB_PATH` at it, or move
  to a hosted Postgres — the DB layer is one small module.
- **Shared free limits:** Groq's free plan rate-limits transcription
  and chat calls. Heavy simultaneous use will hit friendly
  "wait a minute" messages rather than crashes.
- **One instance:** fine for demos and portfolio traffic.

## Updating the live site

Push to `main` on GitHub. Render auto-deploys (`autoDeploy: true`),
runs the health check at `/health`, and swaps traffic when healthy.
GitHub Actions CI runs the full test suite on every push.
