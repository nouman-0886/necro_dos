/* NECRO-DOS v0.94 Web CRT Client + Web Audio Synthesizer */

class SoundEngine {
  constructor() {
    this.muted = false;
    this.ctx = null;
  }

  ensureCtx() {
    if (this.muted) return null;
    if (!this.ctx) {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (AudioCtx) this.ctx = new AudioCtx();
    }
    if (this.ctx && this.ctx.state === "suspended") {
      this.ctx.resume().catch(() => {});
    }
    return this.ctx;
  }

  tone(freq, duration = 0.06, type = "square", volume = 0.04, delay = 0) {
    const ctx = this.ensureCtx();
    if (!ctx) return;
    const now = ctx.currentTime + delay;
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = type;
    osc.frequency.setValueAtTime(freq, now);
    gain.gain.setValueAtTime(volume, now);
    gain.gain.exponentialRampToValueAtTime(0.0001, now + duration);
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start(now);
    osc.stop(now + duration);
  }

  playCue(cue) {
    if (!cue || this.muted) return;
    if (cue === "key") {
      this.tone(880 + Math.random() * 140, 0.018, "square", 0.015);
    } else if (cue === "boot") {
      this.tone(440, 0.06, "square", 0.04, 0.0);
      this.tone(660, 0.06, "square", 0.04, 0.07);
      this.tone(880, 0.1, "square", 0.05, 0.14);
    } else if (cue === "alert") {
      this.tone(540, 0.07, "sawtooth", 0.04, 0.0);
      this.tone(400, 0.09, "sawtooth", 0.04, 0.08);
    } else if (cue === "glitch") {
      this.tone(160, 0.05, "sawtooth", 0.05, 0.0);
      this.tone(710, 0.03, "square", 0.04, 0.05);
      this.tone(125, 0.07, "sawtooth", 0.05, 0.09);
    } else if (cue === "panic") {
      this.tone(220, 0.1, "sawtooth", 0.06, 0.0);
      this.tone(165, 0.12, "sawtooth", 0.06, 0.11);
      this.tone(120, 0.16, "sawtooth", 0.06, 0.24);
    } else if (cue === "purge") {
      [523, 659, 784, 1046].forEach((f, idx) => {
        this.tone(f, 0.11, "triangle", 0.05, idx * 0.09);
      });
    }
  }
}

const sound = new SoundEngine();

const state = {
  browsePath: "/home/operator",
  showHidden: false,
  selectedFile: null,
  history: [],
  historyIdx: -1,
  endingShown: null,
  lastTickData: null,
};

const el = {
  bezel: document.getElementById("crtBezel"),
  bootOverlay: document.getElementById("bootOverlay"),
  bootLog: document.getElementById("bootLog"),
  endingOverlay: document.getElementById("endingOverlay"),
  endingCard: document.getElementById("endingCard"),
  endingBadge: document.getElementById("endingBadge"),
  endingTitle: document.getElementById("endingTitle"),
  endingBody: document.getElementById("endingBody"),
  integrityFill: document.getElementById("integrityFill"),
  integrityVal: document.getElementById("integrityVal"),
  threatBadge: document.getElementById("threatBadge"),
  anchorCount: document.getElementById("anchorCount"),
  fsckCharges: document.getElementById("fsckCharges"),
  btnAudio: document.getElementById("btnAudio"),
  btnFsck: document.getElementById("btnFsck"),
  btnReboot: document.getElementById("btnReboot"),
  chkHidden: document.getElementById("chkHidden"),
  vfsPathLabel: document.getElementById("vfsPathLabel"),
  vfsList: document.getElementById("vfsList"),
  fileInspector: document.getElementById("fileInspector"),
  inspectorPath: document.getElementById("inspectorPath"),
  inspectorBody: document.getElementById("inspectorBody"),
  mailBadge: document.getElementById("mailBadge"),
  mailList: document.getElementById("mailList"),
  mailReader: document.getElementById("mailReader"),
  terminalOutput: document.getElementById("terminalOutput"),
  terminalForm: document.getElementById("terminalForm"),
  terminalInput: document.getElementById("terminalInput"),
  promptLabel: document.getElementById("promptLabel"),
  anchorsGrid: document.getElementById("anchorsGrid"),
  procList: document.getElementById("procList"),
  telemetryFeed: document.getElementById("telemetryFeed"),
};

function appendTerm(text, cls = "term-out") {
  if (!text) return;
  const div = document.createElement("div");
  div.className = `term-line ${cls}`;
  div.textContent = text;
  el.terminalOutput.appendChild(div);
  el.terminalOutput.scrollTop = el.terminalOutput.scrollHeight;
}

function renderState(s) {
  state.lastTickData = s;
  state.browsePath = s.browse_path || s.cwd;
  state.history = s.history || [];

  // Integrity bar
  el.integrityVal.textContent = `${s.integrity}%`;
  el.integrityFill.style.width = `${s.integrity}%`;
  el.integrityFill.style.background =
    s.integrity >= 60 ? "var(--green)" : s.integrity >= 30 ? "var(--amber)" : "var(--red)";

  // Threat & Anchors
  el.threatBadge.textContent = s.threat_label;
  el.threatBadge.className = `threat-badge threat-${s.threat_label}`;
  el.anchorCount.textContent = `${s.active_anchors}/3`;
  el.fsckCharges.textContent = String(s.fsck_uses_left);
  el.promptLabel.textContent = `op07@wk07:${s.cwd}$`;

  // Glitch effect
  el.bezel.classList.remove("glitch-1", "glitch-2", "glitch-3");
  if (s.glitch_intensity > 0) {
    el.bezel.classList.add(`glitch-${Math.min(3, s.glitch_intensity)}`);
  }

  if (s.pending_sound) {
    sound.playCue(s.pending_sound);
  }

  // Anchors
  const anchorMeta = [
    { key: "fs_hook", label: "1. FS Hook (/sys/.shadow_ring)" },
    { key: "ring0_proc", label: "2. Ring-0 Mimic Process" },
    { key: "boot_lock", label: "3. Boot Sector (/sys/boot.img)" },
  ];
  el.anchorsGrid.innerHTML = anchorMeta
    .map((a) => {
      const active = s.anchors[a.key];
      return `<div class="anchor-row">
        <span>${a.label}</span>
        <span class="${active ? "status-active" : "status-severed"}">${active ? "[ACTIVE]" : "[SEVERED]"}</span>
      </div>`;
    })
    .join("");

  // Processes
  el.procList.innerHTML = s.processes
    .map((p) => {
      const killed = p.status === "KILLED";
      return `<div class="proc-row ${killed ? "killed" : ""}">
        <span>${p.pid}</span>
        <span>${p.name}</span>
        <span>${p.cpu.toFixed(1)}%</span>
        <span class="proc-btns">
          <button class="btn-mini" data-proc-trace="${p.pid}" ${killed ? "disabled" : ""}>TRACE</button>
          <button class="btn-mini btn-warn" data-proc-kill="${p.pid}" ${killed ? "disabled" : ""}>KILL</button>
        </span>
      </div>`;
    })
    .join("");

  // Telemetry alerts
  el.telemetryFeed.innerHTML = s.alerts
    .map((msg) => {
      let cls = "tele-info";
      if (/CRIT|ATTACK|FATAL|PANIC/.test(msg)) cls = "tele-crit";
      else if (/WARN|ALERT|ANCHOR/.test(msg)) cls = "tele-warn";
      const d = document.createElement("div");
      d.className = cls;
      d.textContent = msg;
      return d.outerHTML;
    })
    .join("");
  el.telemetryFeed.scrollTop = el.telemetryFeed.scrollHeight;

  // VFS browser
  el.vfsPathLabel.textContent = state.browsePath;
  if (s.dir_locked) {
    el.vfsList.innerHTML = `<div class="term-err" style="padding:8px;">🔒 ${s.dir_lock_reason}</div>`;
  } else if (!s.dir_entries || s.dir_entries.length === 0) {
    el.vfsList.innerHTML = `<div class="muted" style="padding:8px;">(empty directory)</div>`;
  } else {
    el.vfsList.innerHTML = s.dir_entries
      .map((entry) => {
        const icon = entry.is_dir ? "📁" : entry.is_binary ? "⚙" : "📄";
        let tagHtml = "";
        if (entry.corrupted || entry.infected) tagHtml = `<span class="vfs-tag tag-corrupt">CORRUPT</span>`;
        else if (entry.hidden) tagHtml = `<span class="vfs-tag tag-hidden">HIDDEN</span>`;
        else if (entry.is_binary) tagHtml = `<span class="vfs-tag tag-bin">BIN</span>`;
        return `<div class="vfs-item" data-vfs-path="${entry.path}" data-is-dir="${entry.is_dir ? "1" : "0"}" data-is-bin="${entry.is_binary ? "1" : "0"}">
          <span>${icon} ${entry.name}${entry.is_dir ? "/" : ""}</span>
          <span>${tagHtml}</span>
        </div>`;
      })
      .join("");
  }

  // Mail list
  const unreadCount = s.mails.filter((m) => !m.read).length;
  el.mailBadge.textContent = String(unreadCount);
  el.mailBadge.style.display = unreadCount > 0 ? "inline-block" : "none";
  el.mailList.innerHTML = s.mails
    .map(
      (m) => `<div class="mail-item ${m.read ? "" : "unread"}" data-mail-id="${m.msg_id}">
        <div class="mail-meta">[${m.msg_id}] ${m.timestamp} — ${m.sender}</div>
        <div class="mail-subj">${m.read ? "" : "● "}${m.subject}</div>
      </div>`
    )
    .join("");

  // Ending overlay check
  if (s.ending && state.endingShown !== s.ending) {
    state.endingShown = s.ending;
    showEndingOverlay(s.ending);
  }
}

function showEndingOverlay(ending) {
  el.endingCard.className = "ending-card";
  if (ending === "PURGED") {
    el.endingCard.classList.add("purged");
    el.endingBadge.textContent = "ENDING A // CLEAN PURGE";
    el.endingTitle.textContent = "SYS_WRAITH TERMINATED";
    el.endingBody.textContent =
      "All three persistence anchors were severed and token OMEGA-07-NULL zeroed CR3.\nWorkstation #07 has been restored to nominal status.";
  } else if (ending === "ASSIMILATED") {
    el.endingCard.classList.add("assimilated");
    el.endingBadge.textContent = "ENDING B // KERNEL PANIC";
    el.endingTitle.textContent = "TOTAL ASSIMILATION";
    el.endingBody.textContent =
      "Kernel Integrity dropped to 0%.\nSYS_WRAITH overwrote the interrupt vector. You join Operators #04, #05, and #06.";
  } else if (ending === "SYMBIOSIS") {
    el.endingCard.classList.add("symbiosis");
    el.endingBadge.textContent = "ENDING C // SECRET ENDING";
    el.endingTitle.textContent = "SYMBIOSIS ACHIEVED";
    el.endingBody.textContent =
      "You spoke the forbidden phrase into /dev/mem0 and merged with the machine.\nOperator #07 and SYS_WRAITH now share ring-0.";
  }
  el.endingOverlay.classList.remove("hidden");
}

async function fetchState(pathOverride = null) {
  const target = pathOverride ?? state.browsePath;
  const url = `/api/state?path=${encodeURIComponent(target)}&show_hidden=${state.showHidden ? "1" : "0"}`;
  const res = await fetch(url);
  const data = await res.json();
  renderState(data);
}

async function execCommand(cmd, echoCmd = true) {
  const trimmed = cmd.trim();
  if (!trimmed) return;
  if (echoCmd) {
    appendTerm(`${el.promptLabel.textContent} ${trimmed}`, "term-cmd");
  }
  const res = await fetch("/api/exec", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      command: trimmed,
      browse_path: state.browsePath,
      show_hidden: state.showHidden,
    }),
  });
  const data = await res.json();
  if (data.clear_screen) {
    el.terminalOutput.innerHTML = "";
  } else if (data.output) {
    let cls = "term-out";
    if (/ERROR|ABORTED|REJECTED|FATAL/.test(data.output)) cls = "term-err";
    else if (/\[SYS_WRAITH\]/.test(data.output)) cls = "term-wraith";
    if (/ENDING A|ENDING C/.test(data.output)) cls = "term-win";
    appendTerm(data.output, cls);
  }
  state.historyIdx = -1;
  renderState(data.state);
  return data.output;
}

async function inspectFile(path, action) {
  state.selectedFile = path;
  el.inspectorPath.textContent = path;
  el.fileInspector.classList.remove("hidden");
  const out = await execCommand(`${action} ${path}`, true);
  el.inspectorBody.textContent = out || "(done)";
}

async function rebootGame() {
  const res = await fetch("/api/reset", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ show_hidden: state.showHidden }),
  });
  const data = await res.json();
  state.endingShown = null;
  el.endingOverlay.classList.add("hidden");
  el.fileInspector.classList.add("hidden");
  el.terminalOutput.innerHTML = "";
  appendTerm(
    "NECRO-DOS v0.94 // BLACKSITE WORKSTATION #07 READY.\nType `cat README.txt`, `mail`, or `help` — or click files/mail on the left.",
    "term-win"
  );
  renderState(data.state);
}

function runBootAnimation() {
  const lines = [
    "CPU: i486DX2-66MHz  |  BASE MEM: 640K OK  |  EXT MEM: 16384K OK",
    "Mounting /sys ... OK",
    "Mounting /var/log ... OK",
    "Checking /dev/tape0 ... UNMOUNTED [SECTOR LOCKED]",
    "WARNING: Unexpected CR3 vector at 0x00F0 [SYS_WRAITH?]",
    "Dropping to emergency shell tty0 (Operator #07)...",
  ];
  let idx = 0;
  let timer = null;
  const finishBoot = () => {
    if (timer) clearInterval(timer);
    el.bootOverlay.classList.add("hidden");
    sound.playCue("boot");
    el.terminalInput.focus();
  };

  timer = setInterval(() => {
    if (idx >= lines.length) {
      setTimeout(finishBoot, 260);
      clearInterval(timer);
      return;
    }
    el.bootLog.textContent += lines[idx] + "\n";
    idx += 1;
  }, 190);

  el.bootOverlay.addEventListener("click", finishBoot, { once: true });
  window.addEventListener(
    "keydown",
    () => {
      if (!el.bootOverlay.classList.contains("hidden")) finishBoot();
    },
    { once: true }
  );
}

// Event bindings
el.terminalForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const cmd = el.terminalInput.value;
  el.terminalInput.value = "";
  await execCommand(cmd);
});

el.terminalInput.addEventListener("keydown", async (e) => {
  if (e.key === "ArrowUp") {
    e.preventDefault();
    if (state.history.length === 0) return;
    if (state.historyIdx === -1) state.historyIdx = state.history.length - 1;
    else state.historyIdx = Math.max(0, state.historyIdx - 1);
    el.terminalInput.value = state.history[state.historyIdx];
  } else if (e.key === "ArrowDown") {
    e.preventDefault();
    if (state.historyIdx === -1) return;
    if (state.historyIdx < state.history.length - 1) {
      state.historyIdx += 1;
      el.terminalInput.value = state.history[state.historyIdx];
    } else {
      state.historyIdx = -1;
      el.terminalInput.value = "";
    }
  } else if (e.key === "Tab") {
    e.preventDefault();
    const val = el.terminalInput.value;
    const res = await fetch("/api/complete", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ partial: val }),
    });
    const data = await res.json();
    const matches = data.matches || [];
    if (matches.length === 1) {
      const parts = val.split(" ");
      if (parts.length <= 1) el.terminalInput.value = matches[0] + " ";
      else {
        parts[parts.length - 1] = matches[0];
        el.terminalInput.value = parts.join(" ");
      }
    } else if (matches.length > 1) {
      appendTerm(matches.join("  "), "term-cmd");
    }
  } else if (e.key.length === 1) {
    sound.playCue("key");
  }
});

document.querySelectorAll(".tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".tab-content").forEach((c) => c.classList.remove("active"));
    btn.classList.add("active");
    const targetId = btn.dataset.tab === "mail" ? "viewMail" : "viewFiles";
    document.getElementById(targetId).classList.add("active");
  });
});

document.querySelectorAll("[data-jump]").forEach((btn) => {
  btn.addEventListener("click", () => fetchState(btn.dataset.jump));
});

document.getElementById("btnParentDir").addEventListener("click", () => {
  const parts = state.browsePath.split("/").filter(Boolean);
  parts.pop();
  fetchState("/" + parts.join("/"));
});

el.chkHidden.addEventListener("change", () => {
  state.showHidden = el.chkHidden.checked;
  fetchState();
});

el.vfsList.addEventListener("click", (e) => {
  const item = e.target.closest(".vfs-item");
  if (!item) return;
  const path = item.dataset.vfsPath;
  if (item.dataset.isDir === "1") {
    fetchState(path);
  } else {
    const defaultAction = item.dataset.isBin === "1" ? "strings" : "cat";
    inspectFile(path, defaultAction);
  }
});

document.querySelectorAll("[data-inspect]").forEach((btn) => {
  btn.addEventListener("click", () => {
    if (state.selectedFile) inspectFile(state.selectedFile, btn.dataset.inspect);
  });
});

document.getElementById("btnCloseInspector").addEventListener("click", () => {
  el.fileInspector.classList.add("hidden");
});

el.mailList.addEventListener("click", async (e) => {
  const item = e.target.closest(".mail-item");
  if (!item) return;
  const out = await execCommand(`mail ${item.dataset.mailId}`, true);
  el.mailReader.textContent = out || "";
});

el.procList.addEventListener("click", async (e) => {
  const traceBtn = e.target.closest("[data-proc-trace]");
  if (traceBtn) {
    await execCommand(`trace ${traceBtn.dataset.procTrace}`, true);
    return;
  }
  const killBtn = e.target.closest("[data-proc-kill]");
  if (killBtn) {
    await execCommand(`kill ${killBtn.dataset.procKill}`, true);
  }
});

document.querySelectorAll("[data-cmd]").forEach((btn) => {
  btn.addEventListener("click", () => execCommand(btn.dataset.cmd, true));
});

el.btnAudio.addEventListener("click", () => {
  sound.muted = !sound.muted;
  el.btnAudio.textContent = sound.muted ? "🔇 AUDIO: OFF" : "🔊 AUDIO: ON";
});

el.btnFsck.addEventListener("click", () => execCommand("fsck", true));
el.btnReboot.addEventListener("click", rebootGame);
document.getElementById("btnEndingReboot").addEventListener("click", rebootGame);
document.getElementById("btnEndingClose").addEventListener("click", () => {
  el.endingOverlay.classList.add("hidden");
});

// Initialize
appendTerm(
  "NECRO-DOS v0.94 // BLACKSITE WORKSTATION #07 READY.\nType `cat README.txt`, `mail`, or `help` — or click files/mail on the left.",
  "term-win"
);
fetchState();
runBootAnimation();

setInterval(async () => {
  if (!el.bootOverlay.classList.contains("hidden")) return;
  try {
    const res = await fetch("/api/tick", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        browse_path: state.browsePath,
        show_hidden: state.showHidden,
      }),
    });
    const data = await res.json();
    if (data.state) renderState(data.state);
  } catch (_) {}
}, 2200);
