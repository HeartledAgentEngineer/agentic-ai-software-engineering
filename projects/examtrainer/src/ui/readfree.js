const preference = "examtrainer.readfree.voice";
const speedPreference = "examtrainer.readfree.speed";
let current;
let lastQuestion;
let message = "";

export function readSpeed(value) {
  const speed = Number.parseFloat(value);
  return Number.isFinite(speed) ? Math.min(2, Math.max(0.6, speed)) : 1;
}

function savedSpeed() {
  try { return readSpeed(localStorage.getItem(speedPreference)); } catch { return 1; }
}

// defaultPlaybackRate gilt auch für den nächsten Abschnitt, playbackRate sofort.
function applySpeed(audio, speed) {
  audio.defaultPlaybackRate = audio.playbackRate = speed;
}

export function chunks(text, limit = 750) {
  const parts = [];
  let rest = text.replace(/https?:\/\/\S+/g, "").trim();
  while (rest.length > limit) {
    const prefix = rest.slice(0, limit);
    let at = Math.max(prefix.lastIndexOf(". "), prefix.lastIndexOf("? "), prefix.lastIndexOf("\n")) + 1;
    if (at < limit / 2) at = prefix.lastIndexOf(" ");
    if (at < 1) at = limit;
    parts.push(rest.slice(0, at).trim());
    rest = rest.slice(at).trim();
  }
  if (rest) parts.push(rest);
  return parts;
}

// Wie readFREE/kern.py:wort_bereich. Die Anbieter liefern keine Wortzeiten.
export function wordTimeline(text) {
  let total = 0;
  return Array.from(text.matchAll(/\S+/gu), ([word]) => {
    total += [...word].length + 1 + (/[.!?]$/.test(word) ? 4 : /[,;:]$/.test(word) ? 2 : 0);
    return {word, end: total};
  });
}

export function wordIndex(words, fraction) {
  if (!words.length) return -1;
  const target = Math.max(0, Math.min(1, fraction || 0)) * words.at(-1).end;
  return words.findIndex(item => item.end >= target);
}

// Fügt Textteile zu Wörtern zusammen: über Inline-Grenzen (<mark>, <strong>) hinweg, nie über Blöcke.
export function wordSpans(pieces) {
  const words = [];
  let open;
  pieces.forEach(({text, block}, i) => {
    for (const m of text.matchAll(/\S+/gu)) {
      const end = m.index + m[0].length;
      if (open && m.index === 0 && open.block === block) Object.assign(open, {word:open.word + m[0], to:i, end});
      else words.push(open = {word:m[0], block, from:i, start:m.index, to:i, end});
    }
    if (/\s$/.test(text)) open = undefined;
  });
  return words;
}

function sourceNodes(root, mode, button) {
  if (mode === "task") return [...root.querySelectorAll(".question-stem,.question-ask,.option-body > span:first-child")];
  if (mode === "solution") return [root.querySelector("#resolution-panel")];
  return [button?.nextElementSibling];
}

function sourceWords(root, mode, button) {
  const skip = mode === "solution"
    ? "button,figure,summary,a,details:not(#default-erklaerung-details)"
    : "figure,summary,button:not(.option-item),details:not([open])";
  const result = [];
  let previous;
  for (const el of sourceNodes(root, mode, button)) {
    if (!el) continue;
    if (mode === "task" && el.innerText.trim() === previous) continue;
    previous = el.innerText.trim();
    const pieces = [];
    const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
    for (let n = walker.nextNode(); n; n = walker.nextNode()) {
      if (n.nodeType === 1) {
        if (n.tagName === "BR") pieces.push({text:" "});
        continue;
      }
      let block = n.parentElement;
      if (block.closest(skip)) { pieces.push({text:" "}); continue; }
      while (block !== el && getComputedStyle(block).display === "inline") block = block.parentElement;
      pieces.push({text:n.data, block, node:n});
    }
    for (const {word, from, start, to, end} of wordSpans(pieces)) {
      if (/^https?:\/\//i.test(word)) continue;
      const range = document.createRange();
      range.setStart(pieces[from].node, start);
      range.setEnd(pieces[to].node, end);
      result.push({word, range});
    }
  }
  return result;
}

function sourceRanges(root, job) {
  const button = root.querySelectorAll(`[data-read="${job.mode}"]`)[job.ordinal];
  if (!button || job.mode === "draft" || !globalThis.CSS?.highlights) return [];
  return sourceWords(root, job.mode, button);
}

function prepareReading(root, job) {
  const ranges = sourceRanges(root, job);
  let cursor = 0;
  for (const part of job.timelines) {
    for (const item of part) {
      item.range = undefined;
      for (let j = cursor; j < Math.min(cursor + 6, ranges.length); j++) {
        if (ranges[j].word === item.word) {
          item.range = ranges[j].range;
          cursor = j + 1;
          break;
        }
      }
    }
  }
  job.controls = root.querySelector(".reading-controls");
  showPart(job);
}

function showPart(job) {
  globalThis.CSS?.highlights?.delete("readfree-word");
  job.index = -1;
  follow(job);
}

function follow(job) {
  if (current !== job) return;
  const words = job.timelines[job.part];
  const index = wordIndex(words, job.audio.currentTime / job.audio.duration);
  if (index < 0 || job.index === index) return;
  job.index = index;
  const range = words[index].range;
  globalThis.CSS?.highlights?.delete("readfree-word");
  if (range && range.startContainer.isConnected) {
    CSS.highlights.set("readfree-word", new Highlight(range));
    const rect = range.getBoundingClientRect();
    const top = Math.max(0, document.querySelector("header")?.getBoundingClientRect().bottom || 0);
    const bottom = job.controls?.getBoundingClientRect().top || window.innerHeight;
    if (rect.height && (rect.top < top || rect.bottom > bottom - 8))
      window.scrollBy({top:rect.top - top - (bottom - top) * 0.25, behavior:"instant"});
  }
}

function status(text) {
  message = text;
  document.querySelectorAll("[data-read-status]").forEach(el => { el.textContent = text; });
  document.querySelectorAll("[data-read-stop]").forEach(el => { el.hidden = !current; });
  document.querySelectorAll("[data-read-speed-box]").forEach(el => { el.hidden = !current; });
  document.querySelectorAll("[data-read-pause]").forEach(el => {
    el.hidden = !current?.audio.src;
    el.textContent = current?.audio.paused ? "Fortsetzen" : "Pause";
  });
}

function stop(text = "") {
  const job = current;
  current = null;
  if (job) {
    clearInterval(job.timer);
    globalThis.CSS?.highlights?.delete("readfree-word");
    job.controller.abort();
    job.audio.pause();
    job.audio.removeAttribute("src");
    if (job.url) URL.revokeObjectURL(job.url);
  }
  status(text);
}

async function start(text, voice, label, root, mode, ordinal) {
  stop();
  const parts = chunks(text);
  if (!parts.length) return status("Kein Text zum Vorlesen.");
  const job = current = { controller: new AbortController(), audio: new Audio() };
  Object.assign(job, { mode, ordinal, part:0, timelines:parts.map(wordTimeline) });
  applySpeed(job.audio, savedSpeed());
  prepareReading(root, job);
  job.timer = setInterval(() => { if (!job.audio.paused) follow(job); }, 60);
  const signal = job.controller.signal;
  try {
    for (const [i, part] of parts.entries()) {
      status(label + " · Lade " + (i + 1) + "/" + parts.length);
      const response = await fetch("/api/vorlesen", { method:"POST", signal,
        headers:{"Content-Type":"application/json"}, body:JSON.stringify({voice, text:part}) });
      if (!response.ok) throw new Error();
      const blob = await response.blob();
      if (current !== job) return;
      job.url = URL.createObjectURL(blob);
      job.audio.src = job.url;
      job.part = i;
      showPart(job);
      await new Promise((resolve, reject) => {
        const cancel = () => reject(new Error());
        signal.addEventListener("abort", cancel, {once:true});
        job.audio.onended = () => { signal.removeEventListener("abort", cancel); resolve(); };
        job.audio.onerror = cancel;
        job.audio.onplay = () => status(label + " · " + (i + 1) + "/" + parts.length);
        job.audio.onpause = () => { if (current === job) status(message); };
        job.audio.play().catch(() => {
          if (current === job) status("Zum Abspielen auf Fortsetzen tippen.");
        });
      });
      URL.revokeObjectURL(job.url);
      job.url = "";
      job.audio.removeAttribute("src");
    }
    if (current === job) stop();
  } catch {
    if (current === job) stop("readFREE nicht verfügbar. Verbindung und Stimme prüfen.");
  }
}

export function mountReader(root) {
  const bar = root.querySelector?.("[data-reader]");
  const key = bar?.dataset.reader;
  if (key !== lastQuestion) {
    if (current) stop();
    message = "";
    lastQuestion = key;
  }
  if (!bar) return;
  if (current) prepareReading(root, current);
  const select = bar.querySelector("select");
  try { select.value = localStorage.getItem(preference) || "klaus"; } catch {}
  if (!select.value) select.value = "klaus";
  select.onchange = () => {
    stop();
    try { localStorage.setItem(preference, select.value); } catch {}
  };
  const slider = bar.querySelector("[data-read-speed]");
  const showSpeed = speed => {
    bar.querySelector("[data-read-speed-value]").textContent = speed.toLocaleString("de-DE", {minimumFractionDigits:1}) + "×";
  };
  slider.value = savedSpeed();
  showSpeed(savedSpeed());
  slider.oninput = () => {
    const speed = readSpeed(slider.value);
    showSpeed(speed);
    if (current) applySpeed(current.audio, speed);
    try { localStorage.setItem(speedPreference, speed); } catch {}
  };
  root.querySelectorAll("[data-read]").forEach(button => {
    button.onclick = () => {
      const mode = button.dataset.read;
      let text;
      if (mode === "task") {
        text = [...root.querySelectorAll(".question-stem,.question-ask,.option-body > span:first-child")]
          .map(el => el.innerText.trim()).filter((v,i,a) => v && v !== a[i-1]).join("\n");
      } else if (mode === "draft") {
        text = root.querySelector("#input-loesungsweg").value;
      } else if (mode === "solution") {
        text = sourceWords(root, mode, button).map(item => item.word).join(" ");
      } else {
        text = button.nextElementSibling.innerText;
      }
      const ordinal = [...root.querySelectorAll(`[data-read="${mode}"]`)].indexOf(button);
      start(text, select.value, button.textContent.trim(), root, mode, ordinal);
    };
  });
  root.querySelectorAll("[data-read-stop]").forEach(b => { b.onclick = () => stop(); });
  root.querySelectorAll("[data-read-pause]").forEach(b => { b.onclick = () => {
    const audio = current?.audio;
    if (audio?.paused) audio.play().catch(() => stop("Wiedergabe blockiert."));
    else audio?.pause();
  }; });
  root.querySelectorAll('[data-action="toggle-voice"]').forEach(b => b.addEventListener("click", () => stop()));
  status(message);
}
