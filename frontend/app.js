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
    if ($("status").textContent.startsWith("Could not reach the server")) {
      $("status").textContent = "";
    }
    return data.mock_ai;
  } catch {
    $("status").textContent = "Could not reach the server. It may be waking up — wait a moment, then refresh.";
    return false;
  }
}

async function loadModes() {
  try {
    const res = await fetch(`${API}/api/modes`);
    if (!res.ok) throw new Error("modes failed");
    const data = await res.json();
    $("modes").innerHTML = "";
    for (const mode of data.modes) {
      const btn = document.createElement("button");
      btn.className = "mode-btn";
      btn.type = "button";
      btn.innerHTML = `<strong></strong><span class="mode-desc"></span>` +
        `<span class="mode-meta"></span>`;
      btn.querySelector("strong").textContent = mode.label;
      btn.querySelector(".mode-desc").textContent = mode.description;
      btn.querySelector(".mode-meta").textContent =
        `${mode.questions_per_session || 5} questions + follow-ups`;
      btn.addEventListener("click", () =>
        mode.id === "project" ? showProjectPanel()
        : mode.id === "resume" ? showResumePanel()
        : mode.id === "jd" ? (window.location.hash = "#jd")
        : startSession(mode.id));
      $("modes").appendChild(btn);
    }
    if (!data.modes.length) throw new Error("no modes");
  } catch {
    $("modes").innerHTML = "";
    const box = document.createElement("div");
    box.className = "empty-state";
    box.textContent = "The rounds could not load — the server may still be waking up. ";
    const retry = document.createElement("button");
    retry.type = "button";
    retry.textContent = "Try again";
    retry.addEventListener("click", loadModes);
    box.appendChild(retry);
    $("modes").appendChild(box);
    $("status").textContent = "Could not load the interview rounds yet.";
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

async function startSession(mode, project = null, question = null) {
  showView("interview");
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
      body: JSON.stringify({
        mode,
        ...(project ? { project } : {}),
        ...(question ? { question } : {}),
      }),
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
    window.scrollTo({ top: 0, behavior: "smooth" });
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
    $("record-btn").textContent = "Start answering";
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
  $("record-btn").textContent = "Stop and get feedback";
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
  $("resume-box").hidden = true;
  $("picker-box").hidden = false;
  showView("interview");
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
  showView("history");
  $("progress-chart").innerHTML = "<p class=\"sub\">Loading…</p>";
  $("history-list").innerHTML = "";
  try {
    const [progress, history] = await Promise.all([
      (await fetch(`${API}/api/progress`)).json(),
      (await fetch(`${API}/api/history`)).json(),
    ]);
    $("progress-chart").innerHTML = progressChart(progress.sessions);
    renderToolHistory(history.tool_runs || []);
    const list = $("history-list");
    if (!history.sessions.length) {
      list.innerHTML = "<div class=\"empty-state\">No sessions yet. Your first interview will appear here.</div>";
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

function renderToolHistory(runs) {
  const box = $("tool-history-list");
  box.innerHTML = "";
  if (!runs.length) {
    box.innerHTML = "<div class=\"empty-state\">No resume scores or JD matches yet. " +
      "Score your resume and the trend starts here.</div>";
    return;
  }
  for (const run of runs) {
    const div = document.createElement("div");
    div.className = "report-answer";
    const title = document.createElement("h3");
    const when = new Date(run.created_at).toLocaleString();
    title.textContent = run.kind === "resume_score"
      ? `Resume score ${run.score}/100 — ${run.label} · ${when}`
      : `JD match ${run.score}% — ${run.label} · ${when}`;
    div.appendChild(title);
    box.appendChild(div);
  }
}

checkBackend();
loadModes();

// ---------- Platform: hash routing between tools ----------

const VIEWS = ["home", "interview", "scorer", "jd", "questions", "history"];
let questionsLoaded = false;

function showView(name) {
  if (!VIEWS.includes(name)) name = "home";
  for (const view of VIEWS) {
    $(`view-${view}`).hidden = view !== name;
  }
  document.querySelectorAll("[data-nav]").forEach((link) => {
    link.classList.toggle("active", link.dataset.nav === name);
    if (link.dataset.nav === name) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  });
}

function route() {
  const name = (window.location.hash || "#home").slice(1);
  showView(name);
  if (name === "interview" && !$("picker-box").hidden) loadModes();
  if (name === "history") loadHistory();
  if (name === "questions" && !questionsLoaded) loadQuestionBank();
  window.scrollTo({ top: 0 });
}
window.addEventListener("hashchange", route);

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text != null) node.textContent = text;
  return node;
}

function barRow(label, points, max, status, detail) {
  const row = el("div", "bar-row");
  const head = el("div", "bar-head");
  head.append(el("span", null, label),
              el("span", "bar-points", `${points} / ${max}`));
  const track = el("div", "bar-track");
  const fill = el("div", `bar-fill ${status || ""}`);
  track.appendChild(fill);
  row.append(head, track);
  if (detail) row.appendChild(el("p", "bar-detail", detail));
  requestAnimationFrame(() => {
    fill.style.width = `${Math.max(0, Math.min(100, (points / max) * 100))}%`;
  });
  return row;
}

function scoreRing(score) {
  const radius = 62;
  const circumference = 2 * Math.PI * radius;
  const wrap = el("div", "score-ring");
  wrap.innerHTML =
    `<svg width="148" height="148" viewBox="0 0 148 148" role="img" ` +
    `aria-label="Resume score ${score} out of 100">` +
    `<circle class="ring-track" cx="74" cy="74" r="${radius}"/>` +
    `<circle class="ring-value" cx="74" cy="74" r="${radius}" ` +
    `stroke-dasharray="${circumference}" stroke-dashoffset="${circumference}"/>` +
    `</svg>`;
  const centre = el("div", "ring-centre");
  centre.append(el("span", "ring-number", String(score)),
                el("span", "ring-of", "out of 100"));
  wrap.appendChild(centre);
  requestAnimationFrame(() => {
    wrap.querySelector(".ring-value").style.strokeDashoffset =
      String(circumference * (1 - score / 100));
  });
  return wrap;
}

// ---------- PDF / file dropzones ----------

function wireDropzone(zoneId, inputId, nameId, onFile) {
  const zone = $(zoneId), input = $(inputId), nameEl = $(nameId);
  const show = (file) => {
    nameEl.hidden = false;
    nameEl.textContent = `${file.name} · ${(file.size / 1024).toFixed(0)} KB — ready`;
  };
  const handle = (file) => { if (file) { show(file); onFile(file); } };
  zone.addEventListener("click", () => input.click());
  zone.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") { e.preventDefault(); input.click(); }
  });
  input.addEventListener("change", () => handle(input.files[0]));
  for (const eventName of ["dragenter", "dragover"]) {
    zone.addEventListener(eventName, (e) => {
      e.preventDefault(); zone.classList.add("dragging");
    });
  }
  for (const eventName of ["dragleave", "drop"]) {
    zone.addEventListener(eventName, (e) => {
      e.preventDefault(); zone.classList.remove("dragging");
    });
  }
  zone.addEventListener("drop", (e) => handle(e.dataTransfer.files[0]));
  return { clear() { input.value = ""; nameEl.hidden = true; } };
}

function extractedPreview(extracted) {
  const box = el("div", "extracted-preview");
  box.appendChild(el("h3", null,
    `Read from ${extracted.filename} — ${extracted.pages} page` +
    `${extracted.pages === 1 ? "" : "s"}, ${extracted.word_count} words`));
  extracted.preview.forEach((line) => box.appendChild(el("p", null, line)));
  box.appendChild(el("p", "caveat", "…and the rest of the resume below it."));
  return box;
}

// ---------- Resume Scorer ----------

const REVIEW_LABELS = {
  impact: "Impact", clarity: "Clarity",
  relevance: "Relevance", structure: "Structure",
};

let scorerPdfFile = null;
wireDropzone("scorer-dropzone", "scorer-file", "scorer-file-name", (file) => {
  if (file.name.toLowerCase().endsWith(".pdf")) {
    scorerPdfFile = file;
    $("scorer-status").textContent =
      `PDF ready: ${file.name}. Hit "Score my resume".`;
    return;
  }
  scorerPdfFile = null;
  const reader = new FileReader();
  reader.onload = () => {
    $("scorer-text").value = String(reader.result || "");
    $("scorer-status").textContent = `Loaded ${file.name}. Ready to score.`;
  };
  reader.onerror = () => {
    $("scorer-status").textContent =
      "Could not read that file. Upload a PDF or paste your resume text.";
  };
  reader.readAsText(file);
});
$("scorer-text").addEventListener("input", () => { scorerPdfFile = null; });

async function scoreResume() {
  const text = $("scorer-text").value.trim();
  if (!scorerPdfFile && !text) {
    $("scorer-status").textContent =
      "Drop your resume PDF above — or paste the text — then score it.";
    return;
  }
  $("score-resume-btn").disabled = true;
  $("scorer-status").textContent = scorerPdfFile
    ? "Reading your PDF and scoring it" : "Scoring your resume";
  $("scorer-status").classList.add("thinking");
  try {
    let res;
    if (scorerPdfFile) {
      const form = new FormData();
      form.append("file", scorerPdfFile);
      form.append("target_role", $("scorer-role").value.trim());
      res = await fetch(`${API}/api/resume-score/pdf`,
                        { method: "POST", body: form });
    } else {
      res = await fetch(`${API}/api/resume-score`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          text, target_role: $("scorer-role").value.trim(),
        }),
      });
    }
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Could not score that resume.");
    renderResumeScore(data);
    $("scorer-status").textContent =
      `Scored in ${data.latency_seconds}s and saved to your history.`;
  } catch (err) {
    $("scorer-status").textContent = err.message === "Failed to fetch"
      ? "Could not reach the server. It may be waking up — wait a few seconds and try again."
      : err.message;
  } finally {
    $("scorer-status").classList.remove("thinking");
    $("score-resume-btn").disabled = false;
  }
}
$("score-resume-btn").addEventListener("click", scoreResume);

function renderResumeScore(data) {
  const box = $("scorer-result");
  box.innerHTML = "";
  box.hidden = false;
  if (data.extracted) box.appendChild(extractedPreview(data.extracted));
  if (data.extracted_text) $("scorer-text").value = data.extracted_text;

  const head = el("div", "result-head");
  head.appendChild(scoreRing(data.overall_score));
  const summary = el("div", "result-summary");
  summary.append(el("h3", null, data.label), el("p", null, data.basis));
  const split = el("div", "split-line");
  split.appendChild(el("span", "split-chip",
    `Measurable checks: ${data.heuristic_score}/100`));
  split.appendChild(el("span", "split-chip", data.llm_score == null
    ? "Reviewer judgement: unavailable this time"
    : `Reviewer judgement: ${data.llm_score}/100`));
  summary.appendChild(split);
  head.appendChild(summary);
  box.appendChild(head);

  const breakdown = el("div", "breakdown");
  breakdown.appendChild(el("h3", null, "Measurable checks"));
  for (const c of data.components) {
    breakdown.appendChild(barRow(c.label, c.points, c.max, c.status, c.detail));
  }
  box.appendChild(breakdown);

  if (data.review) {
    const review = el("div", "result-section");
    review.appendChild(el("h3", null, "Reviewer judgement"));
    for (const [key, label] of Object.entries(REVIEW_LABELS)) {
      const value = data.review.scores[key];
      review.appendChild(barRow(label, value, 10,
        value >= 8 ? "good" : value >= 5 ? "ok" : "weak"));
    }
    if (data.review.strengths.length) {
      review.appendChild(el("h3", null, "What's already working"));
      const list = el("ul", "strength-list");
      data.review.strengths.forEach((s) => list.appendChild(el("li", null, s)));
      review.appendChild(list);
    }
    if (data.review.fixes.length) {
      review.appendChild(el("h3", null, "Fix these first"));
      const list = el("ol", "fix-list");
      data.review.fixes.forEach((f) => list.appendChild(el("li", null, f)));
      review.appendChild(list);
    }
    if (data.review.rewrites.length) {
      review.appendChild(el("h3", null, "Your bullets, rewritten"));
      for (const rewrite of data.review.rewrites) {
        const card = el("div", "rewrite");
        card.append(el("p", "before", rewrite.before),
                    el("p", "after", rewrite.after));
        review.appendChild(card);
      }
      review.appendChild(el("p", "caveat",
        "[X] marks a number only you know — fill it in truthfully, never invent one."));
    }
    box.appendChild(review);
  }

  if (data.mock_ai) {
    box.appendChild(el("p", "mock-note",
      "Mock mode: the measurable checks are real, the reviewer feedback is a labelled sample."));
  }
  box.scrollIntoView({ behavior: "smooth", block: "start" });
}

// ---------- Resume round PDF upload ----------

wireDropzone("resume-dropzone", "resume-file", "resume-file-name",
  async (file) => {
    $("resume-status").textContent = "Reading your PDF";
    $("resume-status").classList.add("thinking");
    try {
      const form = new FormData();
      form.append("file", file);
      const res = await fetch(`${API}/api/resume/pdf`,
                              { method: "POST", body: form });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Could not read that PDF.");
      if (data.extracted_text) $("resume-text").value = data.extracted_text;
      selectedProject = data.resume;
      $("resume-summary").hidden = false;
      $("resume-name").textContent = "Here's what MockMate found";
      $("resume-description").textContent = data.resume.description || "";
      $("resume-meta").textContent = [
        data.extracted
          ? `Read ${data.extracted.word_count} words from ${data.extracted.filename}`
          : "",
        (data.resume.projects || []).length
          ? `Projects: ${data.resume.projects.join(" · ")}` : "",
        (data.resume.skills || []).length
          ? `Skills: ${data.resume.skills.join(", ")}` : "",
      ].filter(Boolean).join("\n");
      $("resume-status").textContent = "Looks right? Start your resume round.";
    } catch (err) {
      $("resume-summary").hidden = true;
      $("resume-status").textContent = err.message === "Failed to fetch"
        ? "Could not reach the server. Wait a few seconds and try again."
        : err.message;
    } finally {
      $("resume-status").classList.remove("thinking");
    }
  });

// ---------- JD Match ----------

let lastJdContext = null;
let jdPdfFile = null;
wireDropzone("jd-dropzone", "jd-file", "jd-file-name", (file) => {
  if (file.name.toLowerCase().endsWith(".pdf")) {
    jdPdfFile = file;
    $("jd-status").textContent = `PDF ready: ${file.name}. Now paste the JD.`;
    return;
  }
  jdPdfFile = null;
  const reader = new FileReader();
  reader.onload = () => {
    $("jd-resume-text").value = String(reader.result || "");
    $("jd-status").textContent = `Loaded ${file.name}. Now paste the JD.`;
  };
  reader.readAsText(file);
});
$("jd-resume-text").addEventListener("input", () => { jdPdfFile = null; });

async function checkJdMatch() {
  const resumeText = $("jd-resume-text").value.trim();
  const jdText = $("jd-text").value.trim();
  if ((!jdPdfFile && !resumeText) || !jdText) {
    $("jd-status").textContent =
      "Add your resume (PDF or pasted) and paste the job description first.";
    return;
  }
  $("jd-match-btn").disabled = true;
  $("jd-status").textContent = "Matching your resume against the job";
  $("jd-status").classList.add("thinking");
  try {
    let res;
    if (jdPdfFile) {
      const form = new FormData();
      form.append("file", jdPdfFile);
      form.append("jd_text", jdText);
      form.append("role_label", $("jd-role").value.trim());
      res = await fetch(`${API}/api/jd-match/pdf`,
                        { method: "POST", body: form });
    } else {
      res = await fetch(`${API}/api/jd-match`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          resume_text: resumeText, jd_text: jdText,
          role_label: $("jd-role").value.trim(),
        }),
      });
    }
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Could not check that match.");
    if (data.extracted_text) $("jd-resume-text").value = data.extracted_text;
    lastJdContext = {
      name: $("jd-role").value.trim() || "Target role",
      description: `Candidate resume excerpt: ${(data.extracted_text || resumeText).slice(0, 1200)}`,
      tech_stack: data.matched.join(", "),
      readme_excerpt: jdText.slice(0, 5000),
      source: "jd",
      skills: data.matched,
      projects: [],
    };
    renderJdMatch(data);
    $("jd-status").textContent =
      `Matched in ${data.latency_seconds}s and saved to your history.`;
  } catch (err) {
    $("jd-status").textContent = err.message === "Failed to fetch"
      ? "Could not reach the server. It may be waking up — wait a few seconds and try again."
      : err.message;
  } finally {
    $("jd-status").classList.remove("thinking");
    $("jd-match-btn").disabled = false;
  }
}
$("jd-match-btn").addEventListener("click", checkJdMatch);

function chipRow(title, items, className, emptyText) {
  const section = el("div", "result-section");
  section.appendChild(el("h3", null, title));
  if (!items.length) {
    section.appendChild(el("p", "caveat", emptyText));
    return section;
  }
  const row = el("div", "chip-row");
  items.forEach((item) => row.appendChild(el("span", `chip ${className}`, item)));
  section.appendChild(row);
  return section;
}

function renderJdMatch(data) {
  const box = $("jd-result");
  box.innerHTML = "";
  box.hidden = false;
  if (data.extracted) box.appendChild(extractedPreview(data.extracted));

  const head = el("div", "result-head");
  const meter = el("div", "match-meter");
  meter.append(el("div", "match-percent", `${data.match_percent}%`),
               el("p", "label",
                 `${data.matched.length} of ${data.jd_keywords.length} required skills proven on your resume`));
  const track = el("div", "match-track");
  const fill = el("div", "match-fill");
  track.appendChild(fill);
  meter.appendChild(track);
  meter.appendChild(el("p", "caveat", data.caveat));
  head.appendChild(meter);
  box.appendChild(head);
  requestAnimationFrame(() => { fill.style.width = `${data.match_percent}%`; });

  box.appendChild(chipRow("Already on your resume", data.matched, "matched",
    "None of the JD's skills appear on your resume yet — start with the missing list below."));
  box.appendChild(chipRow("Missing from your resume", data.missing, "missing",
    "Nothing missing — your resume covers every skill this JD names."));

  if (data.suggestions.length) {
    const section = el("div", "result-section");
    section.appendChild(el("h3", null, "Close the gap, truthfully"));
    const list = el("ol", "fix-list");
    data.suggestions.forEach((s) => list.appendChild(el("li", null, s)));
    section.appendChild(list);
    box.appendChild(section);
  }

  const practice = el("div", "result-section");
  practice.appendChild(el("h3", null, "Now practise for this role"));
  practice.appendChild(el("p", "caveat",
    "A five-question voice round seeded with this job description: fit, your matched skills, and how you'd close the gaps."));
  const btn = el("button", "btn-primary btn-large",
    "Practise for this JD →");
  btn.type = "button";
  btn.addEventListener("click", () => {
    window.location.hash = "#interview";
    startSession("jd", lastJdContext);
  });
  practice.appendChild(btn);
  box.appendChild(practice);

  if (data.mock_ai) {
    box.appendChild(el("p", "mock-note",
      "Mock mode: keyword matching is real; interview questions will be labelled samples."));
  }
  box.scrollIntoView({ behavior: "smooth", block: "start" });
}

// ---------- Question bank ----------

let bankData = null;
const bankFilters = { group: "All", category: "All", difficulty: "All", q: "" };

async function loadQuestionBank() {
  $("questions-status").textContent = "Loading questions…";
  try {
    const res = await fetch(`${API}/api/questions`);
    if (!res.ok) throw new Error("bank failed");
    bankData = await res.json();
    questionsLoaded = true;
    renderBankFilters();
    renderQuestionBank();
  } catch {
    $("questions-status").textContent =
      "Could not load the question bank. Wait a moment and refresh.";
  }
}

function filterChips(containerId, values, key, onChange) {
  const box = $(containerId);
  box.innerHTML = "";
  for (const value of values) {
    const chip = el("button", "filter-chip" +
      (bankFilters[key] === value ? " active" : ""), value);
    chip.type = "button";
    chip.addEventListener("click", () => {
      bankFilters[key] = value;
      if (onChange) onChange();
      renderBankFilters();
      renderQuestionBank();
    });
    box.appendChild(chip);
  }
}

function renderBankFilters() {
  if (!bankData) return;
  filterChips("bank-group-filters", ["All", ...bankData.groups], "group",
              () => { bankFilters.category = "All"; });
  filterChips("bank-difficulty-filters",
              ["All", ...bankData.difficulties], "difficulty");
  const cats = bankData.categories
    .filter((c) => bankFilters.group === "All" || c.group === bankFilters.group)
    .map((c) => c.label);
  filterChips("bank-category-filters", ["All", ...cats], "category");
}

function renderQuestionBank() {
  const box = $("question-bank");
  box.innerHTML = "";
  if (!bankData) return;
  const needle = bankFilters.q.toLowerCase();
  let shown = 0;
  let lastGroup = null;
  for (const category of bankData.categories) {
    if (bankFilters.group !== "All" && category.group !== bankFilters.group) continue;
    if (bankFilters.category !== "All" && category.label !== bankFilters.category) continue;
    const questions = category.questions.filter((item) =>
      (bankFilters.difficulty === "All" ||
       item.difficulty === bankFilters.difficulty) &&
      (!needle || item.text.toLowerCase().includes(needle)));
    if (!questions.length) continue;
    if (category.group !== lastGroup) {
      box.appendChild(el("p", "bank-group-label", category.group));
      lastGroup = category.group;
    }
    const section = el("div", "bank-category");
    section.append(el("h3", null,
      `${category.label} (${questions.length})`),
      el("p", "label", category.description));
    for (const item of questions) {
      shown += 1;
      const row = el("div", "bank-question");
      const main = el("div", "bank-question-main");
      main.appendChild(el("p", null, item.text));
      main.appendChild(el("span",
        `difficulty difficulty-${item.difficulty.toLowerCase()}`,
        item.difficulty));
      row.appendChild(main);
      const btn = el("button", null, "Practise this");
      btn.type = "button";
      btn.addEventListener("click", () => {
        window.location.hash = "#interview";
        startSession(category.mode, null, item.text);
      });
      row.appendChild(btn);
      section.appendChild(row);
    }
    box.appendChild(section);
  }
  $("questions-status").textContent = shown
    ? `${shown} of ${bankData.total} questions shown.`
    : "No questions match those filters. Try clearing the search or picking All.";
  if (!shown) {
    box.appendChild(el("div", "empty-state",
      "Nothing matches. Try a shorter search — \"hash\", \"deadlock\", \"overfitting\"."));
  }
}

let searchTimer = null;
$("question-search").addEventListener("input", (event) => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => {
    bankFilters.q = event.target.value.trim();
    if (bankData) renderQuestionBank();
    else loadQuestionBank();
  }, 200);
});

route();
