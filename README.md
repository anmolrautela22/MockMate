# MockMate

A voice mock-interview coach. It asks interview questions out loud, listens to
your spoken answer, transcribes it, and reports on both what you said and how
you said it (speaking speed, filler words, pauses). Built by Anmol as an
ML + DevOps portfolio project.

## Free-tier stack (zero cost to build and demo)

| Piece | Choice | Why |
|---|---|---|
| Speech-to-text | Groq Whisper free plan | Generous free limits, very fast |
| STT fallback | faster-whisper locally | Open source, runs on your own GPU/CPU, no bill |
| LLM judge / follow-ups | Gemini Flash free tier | Free within rate limits |
| LLM fallback | Groq free text models | Swap via provider interface |
| Text-to-speech | Browser `speechSynthesis` | Built into the browser, free |
| Backend hosting | Render free web service | Free; sleeps after 15 min idle, ~1 min wake |
| Frontend hosting | Any static host (Render/Vercel/Netlify free) | Plain HTML/CSS/JS for Phase 1 |
| Database | SQLite (MVP) | Free, zero setup |

API keys live only in environment variables (see `.env.example`). Never commit
real keys.

## Phase 1 (current): voice loop prototype

Hear a question → record your answer → get transcript + basic delivery metrics
(words per minute, filler-word count).

### Run locally

Backend on Windows (PowerShell, from the project root):

```powershell
Copy-Item .env.example .env   # then fill in GROQ_API_KEY in .env
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000 --env-file ..\.env
```

The `--env-file ..\.env` part matters: without it the backend never reads
your Groq key from `.env`.

Backend on Linux/macOS:

```bash
cp .env.example .env   # then fill in GROQ_API_KEY
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000 --env-file ../.env
```

No API key yet? Run in mock mode to test the full loop with a sample
transcript. Windows PowerShell:

```powershell
$env:MOCK_AI = "1"
uvicorn app.main:app --reload --port 8000
```

Linux/macOS:

```bash
MOCK_AI=1 uvicorn app.main:app --reload --port 8000
```

Frontend: in a second terminal from the project root, serve the folder so
the microphone works on `localhost`:

```powershell
python -m http.server 5173 --directory frontend
```

Then open http://localhost:5173 in your browser.

### Tests

```bash
cd backend
python -m pytest -q
```

## Roadmap

- Phase 2: interview engine — 3 modes, 5 questions, LLM follow-ups.
- Phase 3: rubric content scoring, full delivery analysis, report + retry,
  progress history.
- Phase 4: Docker, CI, deployment, latency metrics, README polish.
- Phase 5: resume-based questions, streaming transcription, ToneSense signal.

Full plan: `mock-interview-coach-build-plan.md` in the internships goal files.
