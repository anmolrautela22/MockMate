# MockMate

**Interview and resume prep, out loud.** A voice mock-interview coach,
a resume scorer, and a job-description matcher in one free site.

Most interview prep happens silently — reading questions, typing answers.
Real interviews are spoken. MockMate closes that gap: it asks you interview
questions in a real voice, listens to your spoken answer, asks a follow-up
based on what you actually said, and then tells you honestly how the answer
landed — both what you said and how you said it. Around that coach sit the
tools that get you into the room: a resume scorer that shows its working,
and a JD matcher that tells you whether your resume speaks the job's
language — then lets you practise an interview for that exact role.

> **Live demo: [mockmate-hrm7.onrender.com](https://mockmate-hrm7.onrender.com)**
> Free tier, so the first visit after a quiet spell takes about a minute to wake.

## The tools

- **Mock Interview** — all seven voice rounds (your project, your resume,
  HR, DSA, company styles) plus JD practice, with follow-ups, rubric
  scoring, retries, and a progress chart.
- **Resume Scorer** — upload your resume PDF (drag and drop, or paste the
  text) and get a score out of 100 you can
  audit: measurable checks (quantified bullets, action verbs, sections,
  contact details, length, weak filler phrases) plus reviewer judgement on
  impact, clarity, relevance, and structure. Fixes come in priority order,
  and your weakest bullets are rewritten — with `[X]` placeholders where a
  number is missing, because inventing your metrics would be lying.
- **JD Match** — upload your resume PDF, paste a job description, and see
  which required skills
  your resume already proves, which are missing, and where to add them
  truthfully. It is keyword coverage, labelled as such — not a hiring
  prediction, and never an invitation to stuff skills you can't defend.
  One click turns the JD into a practice interview for that role.
- **Question Bank** — 166 questions: DSA by topic (arrays, hashing, trees,
  graphs, DP, and more), CS fundamentals (OOP, DBMS, OS, networks), ML/AI
  basics, and every interview round. Filter by category and difficulty
  (Easy/Medium/Hard), search, and practise any single question out loud;
  it opens your session.
- **History** — interview sessions, resume scores, and JD matches in one
  place, so "am I improving?" has numbers, not feelings.

## What using MockMate feels like

1. **Pick your round.** Project deep-dive, Resume round, HR, DSA
   explanation, or a company style — big-tech DSA, startup, or
   service-company HR.
2. **Add your material.** Upload your resume PDF for the scorer, JD match,
   or resume round — MockMate shows you the text it read before scoring.
   In Project deep-dive, paste your project's GitHub
   link — or describe it yourself if the repo is private or doesn't exist
   yet. MockMate reads it and interviews you about *that* project: its
   problem, its design, its hardest bug, its numbers. Not generic questions,
   and not somebody else's projects.
3. **Hear the question.** MockMate speaks it aloud, like an interviewer
   across the table. No reading, no typing.
4. **Answer out loud.** You speak your answer the way you would in the real
   room, hesitations and all.
5. **Get a real follow-up.** MockMate listens to your transcript and asks
   the natural next question an interviewer would ask — probing the claim
   you just made, not reading from a script.
6. **See your feedback.** Every answer is scored and explained before you
   move on, so each question teaches you something.
7. **Retry on the spot.** Didn't like that answer? Retry the same question
   immediately and see both attempts compared side by side — scores, pace,
   fillers, pauses. Fixing one thing and hearing the difference is where
   improvement actually happens.
8. **Finish with a report.** Five questions, five follow-ups, and a full
   session report you can compare against your next attempt.
9. **Watch yourself improve.** Your history and progress chart show your
   average score across sessions, so "am I getting better?" has a number,
   not a feeling.

## The rounds

- **Project deep-dive** — add your own project by GitHub link or description,
  then defend it. What problem does it solve, why that design, what broke,
  how you debugged it, what the numbers mean. Questions are generated from
  your project's actual README and tech, and follow-ups probe your answers
  against it.
- **Resume round** — paste your resume text. MockMate extracts your
  projects and skills and interviews you on your own claims: defend the
  strongest project, prove the numbers, explain the hardest problem.
- **HR round** — tell me about yourself, strengths and weaknesses, conflict,
  failure, why this company. The answers everyone underprepares.
- **DSA explanation** — not just solving the problem, but explaining your
  approach, complexity, and trade-offs out loud, the way interviewers
  actually judge you.
- **Company styles** — big-tech DSA (clarify, optimise, prove complexity),
  startup (product sense, ownership, shipping with little), and
  service-company HR (background, relocation, teamwork, commitment).

Bank-based rounds rotate their questions so repeat sessions don't feel
identical. Project and Resume questions are generated fresh from what
you add each time.

## How you're scored

Every answer gets a rubric score from 1 to 5 on four things interviewers
genuinely weigh:

- **Structure** — did the answer have a clear beginning, middle, and end?
- **Technical depth** — did you explain mechanisms, or just name tools?
- **Clarity** — could a listener follow you without effort?
- **Examples** — did you ground claims in real specifics and numbers?

Alongside the scores you get **one strength** to keep and **one improvement**
to fix — specific, not generic praise.

MockMate also reports **delivery indicators**, measured from your actual
voice: speaking speed in words per minute, filler-word count ("um", "like",
"basically"), long pauses and how much of the answer was silence, pitch
variation (mostly flat vs expressive), and volume steadiness. These are
labelled indicators, deliberately. MockMate does not claim to measure your
"confidence" — no honest tool can read that from a microphone. It measures
what can be measured, and leaves the judging to the rubric.

And the judge itself is checked: a set of golden answers — strong, mid, and
weak, across all three modes — is scored against expected ranges, so rubric
scores stay calibrated instead of drifting with model changes.

## Session report, retries, and progress

At the end of a session you get the complete picture: every question and
follow-up, your full transcripts, per-answer scores, delivery indicators,
and session averages. Any answer can be retried — during the session or
from the report — and attempts are compared side by side, with averages
counting your latest attempt.

Every session is stored. The history view lists your past sessions, and the
progress chart plots your average score over time: the same question
answered better next week is the whole point.

## Built on a zero-cost stack

MockMate is designed to cost ₹0 to build, run, and demo:

| Piece | Choice |
|---|---|
| Speech-to-text | Groq Whisper (free plan) |
| Follow-ups and scoring | Groq free chat model, structured rubric output |
| Question voice | Browser speech synthesis |
| Backend | FastAPI |
| PDF reading | pypdf (pure Python) |
| Storage | SQLite |
| Frontend | Vanilla HTML/CSS/JS, clean black interface, no build step |

One API key powers both transcription and the interviewer brain. Scoring
uses a fixed rubric with structured output and defensive parsing, so a
malformed model reply degrades to labelled fallback feedback instead of
breaking your session. The whole product ships as a single container —
website and API together — with CI running the full test suite on every
push, per-stage latency tracking, upload limits, and graceful,
plain-language handling of blocked microphones, empty recordings, and
free-tier rate limits.

## Roadmap

- ✅ Voice loop: spoken question, spoken answer, transcript, delivery numbers
- ✅ Interview engine: 3 modes, follow-ups, rubric scoring, session report
- ✅ Add your project: GitHub link or manual description, questions grounded
  in your actual work
- ✅ Deeper analysis: pause/pitch/volume indicators, retry with attempt
  comparison, history and progress chart, golden-answer judge checks
- ✅ Hardened and deploy-ready: single-container deployment, CI, latency
  metrics, error handling, security limits
- ✅ Resume round and company-style modes (big-tech DSA, startup,
  service-company HR)
- ✅ Platform v2: home + navigation, Resume Scorer (heuristics + reviewer
  judgement, prioritised fixes, bullet rewrites), JD Match with
  practise-for-this-role, browsable/searchable question bank, unified
  history
- ✅ Platform v2.1: PDF resume upload (drag and drop) for the scorer, JD
  match, and resume round, with extracted-text preview; all 7 rounds plus
  JD practice on one picker; question bank expanded to 166 questions
  across DSA topics, CS fundamentals, ML/AI, and the rounds, with
  category/difficulty filters
- ✅ Public deployment: live on Render free tier
- 🔜 Streaming transcription for lower latency
- 🔜 Accounts and shareable reports
- 🔜 Emotion signal from ToneSense, the author's speech-emotion model

---

Built by Anmol Rautela, third-year Electrical Engineering at NIT Silchar,
as an ML + DevOps portfolio project — and because he needed the practice
himself.
