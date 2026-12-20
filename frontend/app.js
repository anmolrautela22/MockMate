// MockMate frontend: mode picker -> (add your project) -> 5 questions
// with follow-ups -> report.
// Same origin in production (one service serves site + API). Locally the
// frontend is often served on :5173 with the backend on :8000.
const API = window.location.port === "5173"
  ? "http://localhost:8000"
  : window.location.origin;
let sessionId = null;
let modeLabel = "";
let currentPrompt = null; // {kind, question_number, total_questions, question}
let pendingNext = null;   // prompt to show after the user reads feedback
let pendingDone = false;
let selectedProject = null; // project/resume context for the session
let lastAnswerId = null;    // answer the Retry button re-attempts
let retryTargetId = null;   // set while recording a retry
let recorder = null;
let chunks = [];
let startedAt = 0;

const $ = (id) => document.getElementById(id);
const SCORE_LABELS = {
  structure: "Structure",
  technical_depth: "Technical depth",
  clarity: "Clarity",
  examples: "Examples",
};

function speak(text) {
  speechSynthesis.cancel();
  speechSynthesis.speak(new SpeechSynthesisUtterance(text));
}

async function checkBackend() {
  try {
    const data = await (await fetch(`${API}/health`)).json();
    $("status").textContent = data.mock_ai
      ? "Backend connected (mock mode — sample transcript and scores)."
      : "Backend connected.";
    return data.mock_ai;
  } catch {
    $("status").textContent = "Backend not reachable right now. Wait a moment — a sleeping free server can take up to a minute to wake — then refresh.";
    return false;
  }
}

async function loadModes() {
  try {
    const data = await (await fetch(`${API}/api/modes`)).json();
    $("modes").innerHTML = "";
    for (const mode of data.modes) {
      const btn = document.createElement("button");
      btn.className = "mode-btn";
      btn.innerHTML = `<strong></strong><span></span>`;
      btn.querySelector("strong").textContent = mode.label;
      btn.querySelector("span").textContent = mode.description;
      btn.addEventListener("click", () =>
        mode.id === "project" ? showProjectPanel()
        : mode.id === "resume" ? showResumePanel()
        : startSession(mode.id));
      $("modes").appendChild(btn);
    }
  } catch {
    $("status").textContent = "Could not load the interview modes. Wait a moment and refresh — a sleeping free server can take up to a minute to wake.";
  }
}

// ---------- Add your project (Project deep-dive) ----------

function showProjectPanel() {
  selectedProject = null;
  $("picker-box").hidden = true;
  $("report-box").hidden = true;
  $("project-box").hidden = false;
  $("project-summary").hidden = true;
  $("project-status").textContent = "";
}

function showProjectSummary(project) {
  selectedProject = project;
  $("project-summary").hidden = false;
  $("project-name").textContent = project.name;
  $("project-description").textContent =
    project.description || "No description found — the questions will use your README.";
  const meta = [
    project.full_name,
    project.language || project.tech_stack,
    (project.topics || []).join(", "),
    project.mock ? "mock mode sample" : "",
  ].filter(Boolean).join(" · ");
  $("project-meta").textContent = meta;
  $("start-project-btn").textContent =
    `Start interview about ${project.name} →`;
  $("project-status").textContent = "Looks right? Start when you're ready.";
}

async function fetchProject() {
  const url = $("github-url").value.trim();
  if (!url) {
    $("project-status").textContent = "Paste your GitHub repo link first.";
    return;
  }
  $("fetch-project-btn").disabled = true;
  $("project-status").textContent = "Fetching your project from GitHub…";
  try {
    const res = await fetch(`${API}/api/project/github`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Could not fetch that project.");
    showProjectSummary(data.project);
  } catch (err) {
    $("project-summary").hidden = true;
    $("project-status").textContent = err.message;
  } finally {
    $("fetch-project-btn").disabled = false;
  }
}

async function useManualProject() {
  $("manual-project-btn").disabled = true;
  $("project-status").textContent = "Saving your project…";
  try {
    const res = await fetch(`${API}/api/project/manual`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name: $("manual-name").value,
        description: $("manual-description").value,
        tech_stack: $("manual-tech").value,
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Could not save that project.");
    showProjectSummary(data.project);
  } catch (err) {
    $("project-status").textContent = err.message;
  } finally {
    $("manual-project-btn").disabled = false;
  }
}

$("fetch-project-btn").addEventListener("click", fetchProject);
$("github-url").addEventListener("keydown", (e) => {
  if (e.key === "Enter") fetchProject();
});
$("manual-project-btn").addEventListener("click", useManualProject);
$("start-project-btn").addEventListener("click", () =>
  startSession("project", selectedProject));
$("skip-project-btn").addEventListener("click", () => startSession("project"));
$("back-btn").addEventListener("click", () => {
  $("project-box").hidden = true;
  $("picker-box").hidden = false;
});


// ---------- Resume round ----------

function showResumePanel() {
  selectedProject = null;
  $("picker-box").hidden = true;
  $("report-box").hidden = true;
  $("resume-box").hidden = false;
  $("resume-summary").hidden = true;
  $("resume-status").textContent = "";
}

async function analyseResume() {
  const text = $("resume-text").value.trim();
  if (!text) {
    $("resume-status").textContent = "Paste your resume text first.";
    return;
  }
  $("analyse-resume-btn").disabled = true;
  $("resume-status").textContent = "Reading your resume";
  $("resume-status").classList.add("thinking");
  try {
    const res = await fetch(`${API}/api/resume`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Could not read that resume.");
    selectedProject = data.resume;
    $("resume-summary").hidden = false;
    $("resume-name").textContent = "Here's what MockMate found";
    $("resume-description").textContent = data.resume.description || "";
    const meta = [
      (data.resume.projects || []).length
        ? `Projects: ${data.resume.projects.join(" · ")}` : "",
      (data.resume.skills || []).length
        ? `Skills: ${data.resume.skills.join(", ")}` : "",
      data.resume.mock ? "mock mode sample" : "",
    ].filter(Boolean).join("\n");
    $("resume-meta").textContent = meta;
    $("resume-status").textContent = "Looks right? Start your resume round.";
  } catch (err) {
    $("resume-summary").hidden = true;
    $("resume-status").textContent = err.message === "Failed to fetch"
      ? "Could not reach the server. Wait a few seconds and try again."
      : err.message;
  } finally {
    $("resume-status").classList.remove("thinking");
    $("analyse-resume-btn").disabled = false;
  }
}

$("analyse-resume-btn").addEventListener("click", analyseResume);
$("start-resume-btn").addEventListener("click", () =>
  startSession("resume", selectedProject));
$("skip-resume-btn").addEventListener("click", () => startSession("resume"));
$("resume-back-btn").addEventListener("click", () => {
  $("resume-box").hidden = true;
  $("picker-box").hidden = false;
});

async function startSession(mode, project = null) {
  $("status").textContent = "Starting your interview…";
  $("status").classList.add("thinking");
  $("project-status").textContent = project
    ? `Preparing questions about ${project.name}…`
    : "Starting your interview…";
  $("project-status").classList.add("thinking");
  $("resume-status").textContent = project
    ? "Preparing questions from your resume…"
    : "Starting your interview…";
  $("resume-status").classList.add("thinking");
  try {
    const res = await fetch(`${API}/api/sessions`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(project ? { mode, project } : { mode }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Could not start session");
    sessionId = data.session_id;
    modeLabel = data.project
      ? `${data.mode_label} · ${data.project.name}`
      : data.mode_label;
    $("picker-box").hidden = true;
    $("project-box").hidden = true;
    $("resume-box").hidden = true;
    $("report-box").hidden = true;
    $("interview-box").hidden = false;
    showPrompt(data.prompt);
  } catch (err) {
    const message = err.message === "Failed to fetch"
      ? "Could not reach the server. It may be waking up — wait a few seconds and try again."
      : err.message;
    $("status").textContent = message;
    $("project-status").textContent = message;
    $("resume-status").textContent = message;
  } finally {
    $("status").classList.remove("thinking");
    $("project-status").classList.remove("thinking");
    $("resume-status").classList.remove("thinking");
  }
}

function showPrompt(prompt) {
  currentPrompt = prompt;
  $("feedback-box").hidden = true;
  $("record-btn").hidden = false;
  $("speak-btn").hidden = false;
  $("progress-label").textContent =
    `Question ${prompt.question_number} of ${prompt.total_questions}`;
  $("progress-bar").style.width =
    `${((prompt.question_number - 1) / prompt.total_questions) * 100}%`;
  $("kind-label").textContent =
    prompt.kind === "followup" ? `${modeLabel} · follow-up` : modeLabel;
  $("question").textContent = prompt.question;
  $("interview-status").textContent = "Listen, then answer out loud like a real interview.";
  speak(prompt.question);
}

$("speak-btn").addEventListener("click", () => {
  if (currentPrompt) speak(currentPrompt.question);
});

// Decode the browser's own recording to 16 kHz mono WAV so the backend can
// measure pause/pitch/volume indicators without an ffmpeg dependency.
// Returns null on any failure; the answer still uploads without it.
async function blobToWav16k(blob) {
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    const decoded = await ctx.decodeAudioData(await blob.arrayBuffer());
    const frames = Math.ceil(decoded.duration * 16000);
    const offline = new OfflineAudioContext(1, frames, 16000);
    const source = offline.createBufferSource();
    source.buffer = decoded;
    source.connect(offline.destination);
    source.start();
    const rendered = await offline.startRendering();
    ctx.close();
    return encodeWav(rendered.getChannelData(0), 16000);
  } catch {
    return null;
  }
}

function encodeWav(samples, sampleRate) {
  const buffer = new ArrayBuffer(44 + samples.length * 2);
  const view = new DataView(buffer);
  const writeText = (offset, text) => {
    for (let i = 0; i < text.length; i++) view.setUint8(offset + i, text.charCodeAt(i));
  };
  writeText(0, "RIFF");
  view.setUint32(4, 36 + samples.length * 2, true);
  writeText(8, "WAVEfmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true); // PCM
  view.setUint16(22, 1, true); // mono
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  writeText(36, "data");
  view.setUint32(40, samples.length * 2, true);
  for (let i = 0; i < samples.length; i++) {
    const clamped = Math.max(-1, Math.min(1, samples[i]));
    view.setInt16(44 + i * 2, clamped * 32767, true);
  }
  return new Blob([buffer], { type: "audio/wav" });
}

$("record-btn").addEventListener("click", async () => {
  if (recorder && recorder.state === "recording") {
    recorder.stop();
    return;
  }
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    $("interview-status").textContent =
      "This browser cannot record audio here. Microphones need a secure (https) page — try Chrome on the live site.";
    return;
  }
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch (err) {
    $("interview-status").textContent = err && err.name === "NotFoundError"
      ? "No microphone was found. Connect one, then try again."
      : "Microphone permission was blocked. Allow microphone access for this site in your browser settings, then try again.";
    return;
  }
  recorder = new MediaRecorder(stream);
  chunks = [];
  recorder.ondataavailable = (e) => chunks.push(e.data);
  recorder.onstop = async () => {
    stream.getTracks().forEach((t) => t.stop());
    $("record-btn").textContent = "🎙️ Start answering";
    const duration = (Date.now() - startedAt) / 1000;
    if (duration < 1.5) {
      $("interview-status").textContent =
        "That was too short to score. Record again and speak a full sentence or two.";
      return;
    }
    $("record-btn").disabled = true;
    $("interview-status").textContent = "Your interviewer is listening back and scoring";
    $("interview-status").classList.add("thinking");
    const recording = new Blob(chunks, { type: "audio/webm" });
    const form = new FormData();
    form.append("audio", recording, "answer.webm");
    form.append("duration_seconds", duration);
    const wav = await blobToWav16k(recording);
    if (wav) form.append("audio_wav", wav, "answer.wav");
    const endpoint = retryTargetId
      ? `${API}/api/sessions/${sessionId}/retry/${retryTargetId}`
      : `${API}/api/sessions/${sessionId}/answer`;
    try {
      const res = await fetch(endpoint, {
        method: "POST",
        body: form,
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Something went wrong");
      showFeedback(data, Boolean(retryTargetId));
      retryTargetId = null;
    } catch (err) {
      $("interview-status").textContent = err.message === "Failed to fetch"
        ? "Connection lost while scoring. Your session is saved — check your internet and record that answer again."
        : err.message;
      $("record-btn").hidden = false;
    } finally {
      $("interview-status").classList.remove("thinking");
      $("record-btn").disabled = false;
    }
  };
  recorder.start();
  startedAt = Date.now();
  $("record-btn").textContent = "⏹️ Stop and get feedback";
  $("interview-status").textContent = "Recording… speak naturally.";
});

function scoreLines(scores) {
  return Object.entries(SCORE_LABELS)
    .map(([key, label]) => `<li>${label}: ${scores[key]}/5</li>`)
    .join("");
}

function metricLines(m) {
  const lines = [
    `Speaking speed: ${m.words_per_minute} words/min (comfortable: 130–150)`,
    `Filler words: ${m.filler_count} (${m.fillers_per_minute}/min)`,
    `Answer length: ${m.duration_seconds}s · ${m.word_count} words`,
  ];
  if (m.audio && m.audio.summary_lines) lines.push(...m.audio.summary_lines);
  return lines.map((line) => `<li>${line}</li>`).join("");
}

function attemptSummary(a) {
  const scores = Object.entries(SCORE_LABELS)
    .map(([key, label]) => `${label} ${a.scores[key]}/5`)
    .join(" · ");
  const audio = a.metrics.audio
    ? ` · ${a.metrics.audio.pause_count} long pauses · ${a.metrics.audio.pitch_label}`
    : "";
  return `${scores} · ${a.metrics.words_per_minute} wpm · ` +
    `${a.metrics.filler_count} fillers${audio}`;
}

function showComparison(comparison) {
  const box = $("comparison");
  box.innerHTML = "";
  for (const a of comparison.attempts) {
    const div = document.createElement("div");
    div.className = "attempt";
    const title = document.createElement("h4");
    title.textContent = `Attempt ${a.attempt}`;
    const summary = document.createElement("p");
    summary.textContent = attemptSummary(a);
    const transcript = document.createElement("p");
    transcript.className = "report-transcript";
    transcript.textContent = a.transcript;
    div.append(title, summary, transcript);
    box.appendChild(div);
  }
  $("comparison-box").hidden = false;
}

function showFeedback(data, isRetry = false) {
  if (!isRetry) {
    pendingNext = data.next_prompt;
    pendingDone = data.done;
  }
  lastAnswerId = data.answer_id;
  $("record-btn").hidden = true;
  $("speak-btn").hidden = true;
  $("feedback-box").hidden = false;
  $("transcript").textContent = data.transcript;
  $("scores").innerHTML = scoreLines(data.scores);
  $("strength").textContent = `Strength: ${data.strength}`;
  $("improvement").textContent = `Improve: ${data.improvement}`;
  $("metrics").innerHTML =
    `<li><strong>Delivery indicators</strong> (pace, fillers, pauses, pitch — not a confidence score)</li>` +
    metricLines(data.metrics);
  if (isRetry && data.comparison) {
    showComparison(data.comparison);
  } else {
    $("comparison-box").hidden = true;
  }
  $("retry-btn").textContent = isRetry
    ? "↻ Retry again"
    : "↻ Retry this question";
  $("continue-btn").textContent = pendingDone
    ? "See my report →"
    : pendingNext && pendingNext.kind === "followup"
      ? "Answer the follow-up →"
      : "Next question →";
  $("interview-status").textContent =
    `Feedback ready in ${data.latency_seconds}s. Read it, then continue.`;
}

$("retry-btn").addEventListener("click", () => {
  if (!lastAnswerId) return;
  retryTargetId = lastAnswerId;
  $("feedback-box").hidden = true;
  $("record-btn").hidden = false;
  $("speak-btn").hidden = false;
  $("interview-status").textContent =
    "Same question again. Use the feedback: fix one thing, then record.";
  if (currentPrompt) speak(currentPrompt.question);
});

$("continue-btn").addEventListener("click", () => {
  if (pendingDone) {
    loadReport();
  } else {
    showPrompt(pendingNext);
  }
});

async function loadReport() {
  const data = await (await fetch(`${API}/api/sessions/${sessionId}/report`)).json();
  $("interview-box").hidden = true;
  $("report-box").hidden = false;
  $("report-title").textContent = data.project
    ? `Your report — ${data.mode_label} · ${data.project.name}`
    : `Your report — ${data.mode_label}`;
  const avg = data.averages;
  $("report-averages").textContent =
    `Average scores: ` +
    Object.entries(SCORE_LABELS)
      .map(([key, label]) => `${label} ${avg.scores[key]}/5`)
      .join(" · ") +
    `. Delivery indicators: ${avg.words_per_minute} words/min, ` +
    `${avg.fillers_per_minute} fillers/min` +
    (avg.pause_count != null ? `, ${avg.pause_count} long pauses per answer.` : ".");

  const box = $("report-answers");
  box.innerHTML = "";
  for (const a of data.answers) {
    const div = document.createElement("div");
    div.className = "report-answer";
    const title = document.createElement("h3");
    title.textContent =
      `Q${a.question_number}${a.kind === "followup" ? " follow-up" : ""}` +
      `${a.attempt > 1 ? ` · attempt ${a.attempt} (retry)` : ""}: ${a.question}`;
    const transcript = document.createElement("p");
    transcript.className = "report-transcript";
    transcript.textContent = a.transcript;
    const scores = document.createElement("p");
    scores.textContent = attemptSummary(a);
    const strength = document.createElement("p");
    strength.textContent = `Strength: ${a.strength}`;
    const improvement = document.createElement("p");
    improvement.textContent = `Improve: ${a.improvement}`;
    div.append(title, transcript, scores, strength, improvement);
    box.appendChild(div);
  }
}

$("restart-btn").addEventListener("click", () => {
  speechSynthesis.cancel();
  sessionId = null;
  selectedProject = null;
  $("report-box").hidden = true;
  $("interview-box").hidden = true;
  $("project-box").hidden = true;
  $("history-box").hidden = true;
  $("picker-box").hidden = false;
  checkBackend();
});

// ---------- History & progress ----------

function progressChart(sessions) {
  const points = sessions
    .map((s) => s.averages.overall_score)
    .filter((v) => v != null);
  if (points.length < 2) {
    return "<p class=\"sub\">Finish two sessions and your progress chart appears here.</p>";
  }
  const width = 600, height = 180, pad = 28;
  const x = (i) => pad + (i * (width - 2 * pad)) / (points.length - 1);
  const y = (v) => height - pad - ((v - 1) / 4) * (height - 2 * pad); // scores 1-5
  const line = points.map((v, i) => `${x(i)},${y(v)}`).join(" ");
  const dots = points
    .map((v, i) => `<circle cx="${x(i)}" cy="${y(v)}" r="4" fill="#f2f2f2"/>` +
      `<text x="${x(i)}" y="${y(v) - 10}" fill="#a8a8a8" font-size="12" ` +
      `text-anchor="middle">${v}</text>`)
    .join("");
  return `<svg viewBox="0 0 ${width} ${height}" class="chart" role="img" ` +
    `aria-label="Average score per session">` +
    `<line x1="${pad}" y1="${y(1)}" x2="${width - pad}" y2="${y(1)}" stroke="#2c2c2c"/>` +
    `<line x1="${pad}" y1="${y(5)}" x2="${width - pad}" y2="${y(5)}" stroke="#2c2c2c"/>` +
    `<text x="2" y="${y(5) + 4}" fill="#8b8b8b" font-size="11">5</text>` +
    `<text x="2" y="${y(1) + 4}" fill="#8b8b8b" font-size="11">1</text>` +
    `<polyline points="${line}" fill="none" stroke="#f2f2f2" stroke-width="2"/>` +
    `${dots}</svg>`;
}

async function loadHistory() {
  $("picker-box").hidden = true;
  $("report-box").hidden = true;
  $("project-box").hidden = true;
  $("resume-box").hidden = true;
  $("interview-box").hidden = true;
  $("history-box").hidden = false;
  $("progress-chart").innerHTML = "<p class=\"sub\">Loading…</p>";
  $("history-list").innerHTML = "";
  try {
    const [progress, history] = await Promise.all([
      (await fetch(`${API}/api/progress`)).json(),
      (await fetch(`${API}/api/history`)).json(),
    ]);
    $("progress-chart").innerHTML = progressChart(progress.sessions);
    const list = $("history-list");
    if (!history.sessions.length) {
      list.innerHTML = "<p class=\"sub\">No sessions yet. Your first interview will appear here.</p>";
      return;
    }
    for (const s of history.sessions) {
      const div = document.createElement("div");
      div.className = "report-answer";
      const title = document.createElement("h3");
      const when = new Date(s.created_at).toLocaleString();
      title.textContent =
        `${s.mode_label}${s.project ? " · " + s.project.name : ""} — ${when}` +
        (s.status !== "completed" ? " (unfinished)" : "");
      const avg = s.averages;
      const detail = document.createElement("p");
      detail.textContent = avg.overall_score == null
        ? "No answers yet."
        : `Average ${avg.overall_score}/5 · ` +
          Object.entries(SCORE_LABELS)
            .map(([key, label]) => `${label} ${avg.scores[key]}`)
            .join(" · ") +
          ` · ${avg.words_per_minute} wpm · ${avg.fillers_per_minute} fillers/min` +
          (avg.pause_count != null ? ` · ${avg.pause_count} long pauses/answer` : "") +
          ` · ${s.answers_count} answers (${s.attempts_count} attempts)`;
      div.append(title, detail);
      list.appendChild(div);
    }
  } catch {
    $("progress-chart").innerHTML =
      "<p class=\"sub\">Could not load history right now. Wait a moment and try again.</p>";
  }
}

$("history-btn").addEventListener("click", loadHistory);
$("report-history-btn").addEventListener("click", loadHistory);
$("history-back-btn").addEventListener("click", () => {
  $("history-box").hidden = true;
  $("picker-box").hidden = false;
  checkBackend();
});

checkBackend();
loadModes();
