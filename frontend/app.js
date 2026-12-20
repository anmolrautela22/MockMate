const API = "http://localhost:8000";
let questionIndex = 0;
let currentQuestion = "";
let recorder = null;
let chunks = [];
let startedAt = 0;

const $ = (id) => document.getElementById(id);

async function loadQuestion() {
  const res = await fetch(`${API}/api/question?index=${questionIndex}`);
  const data = await res.json();
  currentQuestion = data.question;
  $("question").textContent = currentQuestion;
}

async function checkBackend() {
  try {
    const res = await fetch(`${API}/health`);
    const data = await res.json();
    $("status").textContent = data.mock_ai
      ? "Backend connected (mock mode — sample transcript)."
      : "Backend connected.";
  } catch {
    $("status").textContent = "Backend not reachable. Start it on port 8000 first.";
  }
}

$("speak-btn").addEventListener("click", () => {
  speechSynthesis.cancel();
  speechSynthesis.speak(new SpeechSynthesisUtterance(currentQuestion));
});

$("next-btn").addEventListener("click", () => {
  questionIndex += 1;
  loadQuestion();
});

$("record-btn").addEventListener("click", async () => {
  if (recorder && recorder.state === "recording") {
    recorder.stop();
    return;
  }
  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  recorder = new MediaRecorder(stream);
  chunks = [];
  recorder.ondataavailable = (e) => chunks.push(e.data);
  recorder.onstop = async () => {
    stream.getTracks().forEach((t) => t.stop());
    $("record-btn").textContent = "🎙️ Start answering";
    $("status").textContent = "Transcribing…";
    const duration = (Date.now() - startedAt) / 1000;
    const form = new FormData();
    form.append("audio", new Blob(chunks, { type: "audio/webm" }), "answer.webm");
    form.append("duration_seconds", duration);
    try {
      const res = await fetch(`${API}/api/transcribe`, { method: "POST", body: form });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Transcription failed");
      $("result-box").hidden = false;
      $("transcript").textContent = data.transcript;
      const m = data.metrics;
      $("metrics").innerHTML = [
        `Words: ${m.word_count}`,
        `Speaking speed: ${m.words_per_minute} words/min (comfortable: 130–150)`,
        `Filler words: ${m.filler_count} (${m.fillers_per_minute}/min)`,
        `Answer length: ${m.duration_seconds}s · feedback latency: ${data.latency_seconds}s`,
      ].map((line) => `<li>${line}</li>`).join("");
      $("status").textContent = "Done. Retry the same question and beat your numbers.";
    } catch (err) {
      $("status").textContent = `Error: ${err.message}`;
    }
  };
  recorder.start();
  startedAt = Date.now();
  $("record-btn").textContent = "⏹️ Stop and get feedback";
  $("status").textContent = "Recording… speak naturally.";
});

checkBackend();
loadQuestion();
