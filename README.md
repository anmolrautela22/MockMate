# MockMate

**A voice mock-interview coach that interviews you out loud.**

Most interview prep happens silently — reading questions, typing answers.
Real interviews are spoken. MockMate closes that gap: it asks you interview
questions in a real voice, listens to your spoken answer, asks a follow-up
based on what you actually said, and then tells you honestly how the answer
landed — both what you said and how you said it.

> Live demo: deployment in progress. This README will carry the link as soon
> as MockMate is hosted.

## What using MockMate feels like

1. **Pick your round.** Project deep-dive, HR, or DSA explanation — the three
   rounds that decide most software and AI/ML internship interviews.
2. **Hear the question.** MockMate speaks it aloud, like an interviewer
   across the table. No reading, no typing.
3. **Answer out loud.** You speak your answer the way you would in the real
   room, hesitations and all.
4. **Get a real follow-up.** MockMate listens to your transcript and asks
   the natural next question an interviewer would ask — probing the claim
   you just made, not reading from a script.
5. **See your feedback.** Every answer is scored and explained before you
   move on, so each question teaches you something.
6. **Finish with a report.** Five questions, five follow-ups, and a full
   session report you can compare against your next attempt.

## The three modes

- **Project deep-dive** — defend your work. What problem does it solve, why
  that design, what broke, how you debugged it, what the numbers mean.
- **HR round** — tell me about yourself, strengths and weaknesses, conflict,
  failure, why this company. The answers everyone underprepares.
- **DSA explanation** — not just solving the problem, but explaining your
  approach, complexity, and trade-offs out loud, the way interviewers
  actually judge you.

Each mode draws from a rotating question bank, so repeat sessions don't feel
identical.

## How you're scored

Every answer gets a rubric score from 1 to 5 on four things interviewers
genuinely weigh:

- **Structure** — did the answer have a clear beginning, middle, and end?
- **Technical depth** — did you explain mechanisms, or just name tools?
- **Clarity** — could a listener follow you without effort?
- **Examples** — did you ground claims in real specifics and numbers?

Alongside the scores you get **one strength** to keep and **one improvement**
to fix — specific, not generic praise.

MockMate also reports **delivery indicators**: your speaking speed in words
per minute and your filler-word count ("um", "like", "basically"). These are
labelled indicators, deliberately. MockMate does not claim to measure your
"confidence" — no honest tool can read that from a microphone. It measures
what can be measured, and leaves the judging to the rubric.

## Session report

At the end of a session you get the complete picture: every question and
follow-up, your full transcripts, per-answer scores, and session averages.
Sessions are stored, so progress over time is visible — the same question
answered better next week is the whole point.

## Built on a zero-cost stack

MockMate is designed to cost ₹0 to build, run, and demo:

| Piece | Choice |
|---|---|
| Speech-to-text | Groq Whisper (free plan) |
| Follow-ups and scoring | Groq free chat model, structured rubric output |
| Question voice | Browser speech synthesis |
| Backend | FastAPI |
| Storage | SQLite |
| Frontend | Vanilla HTML/CSS/JS, clean black interface |

One API key powers both transcription and the interviewer brain. Scoring
uses a fixed rubric with structured output and defensive parsing, so a
malformed model reply degrades to labelled fallback feedback instead of
breaking your session.

## Roadmap

- ✅ Voice loop: spoken question, spoken answer, transcript, delivery numbers
- ✅ Interview engine: 3 modes, follow-ups, rubric scoring, session report
- 🔜 Public deployment with a live demo link
- 🔜 Pause and pitch analysis, retry-the-same-question, progress history
- 🔜 Resume-based questions, so MockMate interviews you on *your* resume

---

Built by Anmol Rautela, third-year Electrical Engineering at NIT Silchar,
as an ML + DevOps portfolio project — and because he needed the practice
himself.
