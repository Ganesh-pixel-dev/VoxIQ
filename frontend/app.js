const $ = (id) => document.getElementById(id);

function h(tag, attrs = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === false || v == null) continue;
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat(Infinity)) {
    if (kid == null || kid === false) continue;
    el.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
  }
  return el;
}

const state = {
  jd: "", questionsJd: null, question: null, attempts: [], status: null,
  recorder: null, stream: null, timer: null, pick: null, suggestions: {},
};
const STATUS_LABEL = { met: "Within range", close: "Close", miss: "Outside range", skipped: "Not checked" };
const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)");

function show(el) {
  el.scrollIntoView({ behavior: reduceMotion.matches ? "auto" : "smooth", block: "start" });
}

function clock(s) {
  return `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
}

async function api(path, opts) {
  let res;
  try {
    res = await fetch(path, opts);
  } catch {
    throw new Error("Cannot reach the VoxIQ server. Check that the window running it is still open.");
  }
  if (!res.ok) {
    let detail = `The server answered with an error (${res.status}).`;
    try { const j = await res.json(); if (typeof j.detail === "string") detail = j.detail; } catch { /* keep default */ }
    throw new Error(detail);
  }
  return res.json();
}

function say(el, text, kind) {
  el.textContent = text || "";
  el.hidden = !text;
  if (kind != null) el.className = "notice " + kind;
}

function practiceError(text) {
  say($("p-msg"), text, "error");
}

/* models in use */
async function loadStatus() {
  try {
    const s = await api("/api/status");
    state.status = s;
    const llm = s.llm.up
      ? (s.llm.model_ready ? h("span", {}, `Questions: ${s.llm.model}.`) : h("span", { class: "off" }, `Run "ollama pull ${s.llm.model}" for written questions.`))
      : h("span", { class: "off" }, "Ollama is off, so questions come from templates.");
    $("status").replaceChildren(`Speech: ${s.whisper.model}. `, llm);
    $("limits").textContent = `Recordings can be ${s.limits.min_seconds} seconds to ${clock(s.limits.max_seconds)} minutes long.`;
    $("timer-max").textContent = `of ${clock(s.limits.max_seconds)}`;
  } catch {
    $("status").replaceChildren(h("span", { class: "off" }, "The VoxIQ server is not reachable."));
  }
}

/* step 1 and 2: questions */
$("setup-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const file = $("resume").files[0];
  const msg = $("setup-msg");
  msg.classList.remove("error");
  if (!file) { msg.textContent = "Choose your résumé first, or use the standard questions."; return; }
  const fd = new FormData();
  fd.append("resume", file);
  fd.append("job_description", $("jd").value);
  $("make-q").disabled = true;
  msg.textContent = "Reading your résumé and writing questions. This takes a few seconds per project.";
  try {
    renderQuestions(await api("/api/questions", { method: "POST", body: fd }));
    msg.textContent = "";
  } catch (e) {
    msg.textContent = e.message;
    msg.classList.add("error");
  } finally {
    $("make-q").disabled = false;
  }
});

$("hr-only").addEventListener("click", async () => {
  const btn = $("hr-only");
  btn.disabled = true;
  try {
    const r = await api("/api/hr-questions");
    renderQuestions({ source: "standard", note: "", questions: [], hr: r.questions });
  } catch (e) {
    $("setup-msg").textContent = e.message;
  } finally {
    btn.disabled = false;
  }
});

// Answers are always checked against the job description as it is now. If it changed after the
// questions were written, say so: the questions themselves were built from the old text.
$("jd").addEventListener("input", () => {
  state.jd = $("jd").value;
  if (state.questionsJd != null && state.jd.trim() !== state.questionsJd.trim()) {
    $("setup-msg").textContent = "Job description changed. New answers are checked against this text. Write the questions again to update them too.";
  } else if (state.questionsJd != null) {
    $("setup-msg").textContent = "";
  }
});

$("custom-form").addEventListener("submit", (ev) => {
  ev.preventDefault();
  const t = $("custom-q").value.trim();
  if (t) choose({ question: t, source_text: "", kind: "custom", origin: "yours" });
});

function originText(q) {
  if (q.origin === "llm") return `Written by ${state.status?.llm.model || "the local model"}`;
  if (q.origin === "template") return "Built from a template";
  return null;
}

function questionRow(q) {
  const origin = originText(q);
  const from = q.source_text ? ["résumé line ", q.source_line, ": ", h("q", {}, q.source_text)]
    : q.kind === "jd" ? "a requirement in the job description" : null;
  const meta = [origin, from && (origin ? ", from " : "From "), from].filter(Boolean);
  return h("div", { class: "q" },
    h("button", { class: "q-pick", type: "button", "data-q": q.question, onclick: () => choose(q) }, q.question),
    meta.length ? h("p", { class: "q-src" }, meta) : null);
}

function renderQuestions(data) {
  const box = $("q-list");
  box.replaceChildren();
  const groups = [
    ["From your résumé", data.questions.filter((q) => q.kind === "resume")],
    ["From the job description", data.questions.filter((q) => q.kind === "jd")],
    ["Common HR questions", data.hr],
  ];
  for (const [title, qs] of groups) {
    if (qs.length) box.append(h("div", { class: "q-group" }, h("h3", {}, title), qs.map(questionRow)));
  }
  const note = $("q-note");
  if (data.source === "template") {
    say(note, `The language model was not available (${data.note}), so the résumé questions are built from templates using your project names and skills.`, "warn");
  } else if (data.source === "llm" && data.note) {
    say(note, `${data.model} wrote some of the résumé questions, then stopped (${data.note}). The rest are built from templates. Each question says which.`, "warn");
  } else if (data.source === "llm") {
    say(note, `${data.model}, a small model on this computer, wrote the résumé questions. Skip any that miss the point.`, "");
  } else say(note, "");
  state.jd = $("jd").value;
  state.questionsJd = state.jd;
  $("setup-msg").textContent = "";
  $("questions").hidden = false;
  expandQuestions(true);
  show($("questions"));
}

// After a question is picked, the list folds away so feedback is not buried under it on a phone.
function expandQuestions(open) {
  $("q-body").hidden = !open;
  const btn = $("q-change");
  btn.hidden = open || !state.question;
  btn.setAttribute("aria-expanded", String(open));
}

$("q-change").addEventListener("click", () => {
  expandQuestions(true);
  $("q-list").querySelector(".q-pick")?.focus();
});

/* step 3: practise */
async function choose(q) {
  if (state.recorder?.state === "recording") {
    // the recording belongs to the question on screen; switching now would file it under the new one
    practiceError("Stop the current recording before picking another question.");
    show($("practice"));
    return;
  }
  state.question = q;
  state.pick = null;
  for (const b of document.querySelectorAll(".q-pick")) b.setAttribute("aria-current", String(b.dataset.q === q.question));
  $("p-question").textContent = q.question;
  $("p-source").textContent = q.source_text ? `From résumé line ${q.source_line}: ${q.source_text}` : "";
  $("practice").hidden = false;
  practiceError("");
  $("busy").hidden = true;
  expandQuestions(false);
  try {
    await refreshAttempts();
  } catch (e) {
    practiceError(`Earlier attempts could not be loaded: ${e.message}`);
  }
  show($("practice"));
}

async function refreshAttempts() {
  const r = await api("/api/attempts?question=" + encodeURIComponent(state.question.question));
  state.attempts = r.attempts;
  await renderReview();
}

function stopTracks() {
  state.stream?.getTracks().forEach((t) => t.stop());
  clearInterval(state.timer);
  $("level").style.width = "0";
  $("time-left").textContent = "";
  $("file").disabled = false;
}

function limits() {
  return { min: state.status?.limits.min_seconds || 5, max: state.status?.limits.max_seconds || 300 };
}

async function startRecording() {
  practiceError("");
  if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
    practiceError("This browser cannot record from a microphone here (it needs https or localhost). Upload a recording instead.");
    return;
  }
  try {
    state.stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch (e) {
    const why = e.name === "NotAllowedError" ? "Microphone permission was denied. Allow it in the address bar, or upload a recording instead."
      : e.name === "NotFoundError" ? "No microphone was found. Plug one in, or upload a recording instead."
      : `The microphone could not be opened (${e.name}). Upload a recording instead.`;
    practiceError(why);
    return;
  }
  const mime = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4"].find((m) => MediaRecorder.isTypeSupported(m)) || "";
  const chunks = [];
  const rec = new MediaRecorder(state.stream, mime ? { mimeType: mime } : {});
  state.recorder = rec;
  rec.ondataavailable = (e) => e.data.size && chunks.push(e.data);
  const question = state.question;
  const { min, max } = limits();
  let t0 = 0;
  rec.onstop = () => {
    stopTracks();
    document.body.classList.remove("recording");
    $("rec").textContent = "Start recording";
    const seconds = (Date.now() - t0) / 1000;
    if (seconds < min) {
      $("timer").textContent = "0:00";
      practiceError(`That recording was ${seconds.toFixed(1)} seconds. Answers need at least ${min} seconds, so it was not sent.`);
      return;
    }
    const type = rec.mimeType || "audio/webm";
    send(new Blob(chunks, { type }), "answer." + (type.includes("mp4") ? "m4a" : "webm"), question);
  };
  // level meter
  try {
    const ctx = new AudioContext();
    const an = ctx.createAnalyser();
    ctx.createMediaStreamSource(state.stream).connect(an);
    const buf = new Uint8Array(an.fftSize);
    const tick = () => {
      if (rec.state !== "recording") { ctx.close(); return; }
      an.getByteTimeDomainData(buf);
      let peak = 0;
      for (const v of buf) peak = Math.max(peak, Math.abs(v - 128));
      $("level").style.width = Math.min(100, peak / 64 * 100) + "%";
      requestAnimationFrame(tick);
    };
    tick();
  } catch { /* the meter is optional */ }
  rec.start();
  t0 = Date.now();
  document.body.classList.add("recording");
  $("rec").textContent = "Stop and get feedback";
  $("file").disabled = true;
  state.timer = setInterval(() => {
    const s = Math.floor((Date.now() - t0) / 1000);
    $("timer").textContent = clock(s);
    const left = max - s;
    $("time-left").textContent = left <= 30 && left > 0 ? `${left} seconds left. Recording stops by itself at ${clock(max)}.` : "";
    if (s >= max) rec.stop();
  }, 250);
}

$("rec").addEventListener("click", () => {
  if (state.recorder?.state === "recording") state.recorder.stop();
  else startRecording();
});

// Reads the length of an uploaded file so a clip that is too short or too long is caught before upload.
// Some files report no length until fully decoded; those go to the server, which checks again.
function audioSeconds(file) {
  return new Promise((resolve) => {
    const url = URL.createObjectURL(file);
    const a = new Audio();
    const done = (v) => { URL.revokeObjectURL(url); resolve(v); };
    a.preload = "metadata";
    a.onloadedmetadata = () => done(Number.isFinite(a.duration) ? a.duration : null);
    a.onerror = () => done(null);
    a.src = url;
  });
}

$("file").addEventListener("change", async (ev) => {
  const f = ev.target.files[0];
  ev.target.value = "";
  if (!f) return;
  if (state.recorder?.state === "recording") {
    practiceError("Stop the current recording before uploading a file.");
    return;
  }
  const seconds = await audioSeconds(f);
  const { min, max } = limits();
  if (seconds != null && (seconds < min || seconds > max)) {
    practiceError(`That file is ${seconds.toFixed(1)} seconds long. Recordings need to be ${min} seconds to ${clock(max)} minutes.`);
    return;
  }
  send(f, f.name);
});

async function send(blob, name, question = state.question) {
  if (!question) return;
  const fd = new FormData();
  fd.append("audio", blob, name);
  fd.append("question", question.question);
  fd.append("job_description", $("jd").value);
  $("busy").hidden = false;
  $("rec").disabled = true;
  $("file").disabled = true;
  practiceError("");
  try {
    const a = await api("/api/analyze", { method: "POST", body: fd });
    if (state.question === question) {
      state.pick = null;
      await refreshAttempts();
      show($("review"));
    }
    return a;
  } catch (e) {
    practiceError(e.message);
  } finally {
    $("busy").hidden = true;
    $("rec").disabled = false;
    $("file").disabled = false;
    $("timer").textContent = "0:00";
  }
}

/* review */
function playFrom(attemptId, start, end) {
  const p = $("player");
  const src = `/api/attempts/${attemptId}/audio`;
  if (!p.src.endsWith(src)) p.src = src;
  const go = () => {
    p.currentTime = Math.max(0, start - 0.6);
    p.play().catch(() => {});
    p.ontimeupdate = () => { if (p.currentTime > end + 0.7) { p.pause(); p.ontimeupdate = null; } };
  };
  p.readyState >= 1 ? go() : p.addEventListener("loadedmetadata", go, { once: true });
}

function transcriptView(attempt) {
  const words = attempt.result.words;
  const out = [];
  for (let i = 0; i < words.length; i++) {
    if (words[i].f) {
      let j = i;
      while (j + 1 < words.length && words[j + 1].f) j++;
      const text = words.slice(i, j + 1).map((w) => w.t).join(" ");
      const [from, to] = [words[i].s, words[j].e];
      out.push(h("button", {
        class: "fill", type: "button", title: "Play this part",
        "aria-label": `Filler: ${text}. Play from ${from} seconds`,
        onclick: () => playFrom(attempt.id, from, to),
      }, text), " ");
      i = j;
    } else out.push(words[i].t, " ");
  }
  return h("p", { class: "sheet" }, out);
}

const LEGEND = () => h("p", { class: "legend" },
  "Words ringed in ", h("span", { class: "ring" }, "red"), " are counted as fillers. Select one to hear it. ",
  "The transcript comes from Whisper, so it can differ from what you said and sometimes leaves out an \"um\".");

function checkEvidence(c) {
  const ev = c.evidence;
  if (c.key === "fillers") {
    if (!ev.items.length) return null;
    return h("ul", { class: "ev" }, ev.items.map((i) => h("li", {}, h("span", { class: "at" }, `${i.start}s`), h("strong", {}, i.label), ` in "${i.context}"`)));
  }
  if (c.key === "star") {
    return h("div", {}, Object.entries(ev.parts).map(([name, p]) =>
      h("div", { class: "parts-row" },
        h("div", {}, h("strong", {}, name), " ", h("span", { class: p.present ? "found" : "missing" }, p.present ? "found" : "missing")),
        h("div", {}, p.sentences.length
          ? p.sentences.map((s) => h("div", {}, `"${s.text}" `, h("span", { class: "cue" }, `(matched "${s.cue}")`)))
          : h("span", { class: "cue" }, p.explain)))));
  }
  if (c.key === "jd" && ev.has_jd) {
    return h("div", {},
      ev.mentioned.map((m) => h("div", { class: "parts-row" }, h("span", { class: "found" }, m.skill), h("span", {}, `"${m.sentence}"`))),
      ev.missing.length ? h("p", {}, h("span", { class: "missing" }, "Not mentioned: "), ev.missing.map((m) => m.skill).join(", ")) : null);
  }
  return null;
}

function checklist(attempt) {
  return h("ul", { class: "checks" }, attempt.result.checks.map((c) => {
    const ev = checkEvidence(c);
    return h("li", { class: "check" },
      h("div", { class: "check-head" },
        h("span", { class: "mark " + c.status, "aria-hidden": "true" }),
        h("div", {}, h("h3", {}, c.title), h("span", { class: "status " + c.status }, STATUS_LABEL[c.status])),
        h("span", { class: "value" }, c.value == null ? "" : `${c.value} ${c.unit}`)),
      h("p", { class: "reason" }, c.reason),
      h("details", {}, h("summary", {}, "How this is checked"), h("p", {}, c.threshold), ev));
  }));
}

const CHANGE = { better: "Better", worse: "Worse", same: "No change" };

function compareView(a, b, cmp) {
  const idx = (x) => state.attempts.findIndex((t) => t.id === x.id) + 1;
  const same = cmp.rows.length - cmp.better - cmp.worse;
  const verdict = cmp.better === 0 && cmp.worse === 0 ? "Nothing measurable changed."
    : `${cmp.better} improved, ${cmp.worse} got worse, ${same} stayed the same.`;
  return h("section", { class: "card compare", "aria-labelledby": "cmp-h" },
    h("h2", { id: "cmp-h" }, `Attempt ${idx(a)} and attempt ${idx(b)}`),
    h("p", { class: "verdict" }, verdict),
    state.attempts.length > 2 ? h("div", { class: "pick" }, "Compare", select("from", a), "with", select("to", b)) : null,
    h("table", { class: "cmp" },
      h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Measure"), h("th", { scope: "col" }, `Attempt ${idx(a)}`), h("th", { scope: "col" }, `Attempt ${idx(b)}`), h("th", { scope: "col" }, "Change"))),
      h("tbody", {}, cmp.rows.map((r) => h("tr", {},
        h("th", { scope: "row" }, r.label), h("td", { class: "num" }, r.before ?? "-"),
        h("td", { class: "num" }, r.after ?? "-"), h("td", { class: "change " + r.verdict }, CHANGE[r.verdict]))))),
    cmp.notes.length ? h("ul", { class: "notes" }, cmp.notes.map((n) => h("li", {}, n))) : null,
    h("div", { class: "two" },
      h("div", {}, h("h3", {}, `Attempt ${idx(a)}`), transcriptView(a)),
      h("div", {}, h("h3", {}, `Attempt ${idx(b)}`), transcriptView(b))),
    LEGEND());
}

function select(which, current) {
  return h("select", { "aria-label": `Compare ${which} attempt`, onchange: (e) => { state.pick = { ...state.pick, [which]: Number(e.target.value) }; renderReview(); } },
    state.attempts.map((t, i) => h("option", { value: t.id, selected: t.id === current.id }, `Attempt ${i + 1}`)));
}

function suggestionView(r) {
  return h("div", { class: "suggest" },
    h("p", { class: "hint" }, `Weakest spot: ${r.weakest}`),
    h("blockquote", {}, r.suggestion),
    h("p", { class: "hint" }, r.label),
    r.follow_up ? h("p", {}, h("strong", {}, "A follow-up an interviewer might ask: "), r.follow_up) : null);
}

async function renderReview() {
  const root = $("r-body");
  const list = state.attempts;
  if (!list.length) { $("review").hidden = true; root.replaceChildren(); return; }
  $("review").hidden = false;
  const latest = list[list.length - 1];
  const pick = state.pick || {};
  let a = list.find((t) => t.id === pick.from) || list[list.length - 2];
  let b = list.find((t) => t.id === pick.to) || latest;
  if (a && b && a.id >= b.id) { a = list[list.length - 2]; b = latest; }
  const nodes = [];
  if (a) {
    try {
      const r = await api(`/api/compare?a=${a.id}&b=${b.id}`);
      nodes.push(compareView(a, b, r.compare));
    } catch (e) { nodes.push(h("div", { class: "notice error" }, e.message)); }
  }
  nodes.push(h("div", { class: "card" },
    h("h2", {}, `Feedback on attempt ${list.indexOf(b) + 1}`),
    h("p", { class: "hint" }, `${b.result.duration} seconds. Each line shows what was measured, the range used, and the parts of your answer it is based on.`),
    checklist(b)));
  if (!a) nodes.push(h("div", { class: "card" }, h("h2", {}, "What you said"), transcriptView(b), LEGEND()));
  const saved = state.suggestions[b.id];
  nodes.push(h("div", { class: "card", id: "suggest-box" },
    h("h2", {}, "Suggested rewrite"),
    h("p", { class: "hint" }, "The model on this computer rewrites your weakest part using only what you said. Use it as a draft and put it in your own words."),
    saved ? suggestionView(saved) : h("button", { class: "btn", type: "button", id: "suggest-btn", onclick: () => suggest(b) }, "Suggest a rewrite")));
  nodes.push(h("div", { class: "next-row" },
    h("button", { class: "btn primary", type: "button", onclick: () => { show($("practice")); $("rec").focus(); } }, "Record another attempt"),
    h("button", { class: "btn", type: "button", onclick: () => { expandQuestions(true); show($("questions")); } }, "Pick another question"),
    h("button", { class: "btn", type: "button", onclick: () => removeAttempt(b) }, `Delete attempt ${list.indexOf(b) + 1}`)));
  root.replaceChildren(...nodes);
}

async function suggest(attempt) {
  const box = $("suggest-box");
  const btn = $("suggest-btn");
  box.querySelector(".notice")?.remove();
  btn.disabled = true;
  btn.textContent = "Writing a rewrite";
  try {
    const r = await api(`/api/attempts/${attempt.id}/suggest`, { method: "POST" });
    state.suggestions[attempt.id] = r;
    btn.replaceWith(suggestionView(r));
  } catch (e) {
    box.append(h("div", { class: "notice error" }, e.message));
    btn.disabled = false;
    btn.textContent = "Ask for a rewrite again";
  }
}

async function removeAttempt(attempt) {
  if (!confirm("Delete this attempt and its recording?")) return;
  try {
    await api(`/api/attempts/${attempt.id}`, { method: "DELETE" });
    delete state.suggestions[attempt.id];
    state.pick = null;
    await refreshAttempts();
  } catch (e) {
    $("r-body").prepend(h("div", { class: "notice error", role: "alert" }, `The attempt was not deleted: ${e.message}`));
  }
}

loadStatus();
