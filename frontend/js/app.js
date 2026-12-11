/* ==========================================================================
   AIIN ("ARTIFICAL INTELLIGENCEI In") — Desktop Web Application Controller
   ========================================================================== */

(() => {
  "use strict";

  const state = {
    view: "ingest", // ingest | workspace | share
    module: "overview", // overview | chat | writer | history | studio
    histTab: "timeline",
    selectedDocType: "Official Letter",
    pendingFiles: [],
    status: null,
    history: null,
    lastCitations: [],
    studioProjects: [],
    activeStudioId: null,
    activeSlideIdx: 0,
    isPlayingAvatar: false,
    avatarTimer: null,
    bubbleLoaded: false,
  };

  const $ = (id) => document.getElementById(id);
  const esc = (str) =>
    String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");

  function toast(message, isError = false) {
    const stack = $("toastStack");
    const el = document.createElement("div");
    el.className = "toast" + (isError ? " error" : "");
    el.textContent = message;
    stack.appendChild(el);
    setTimeout(() => {
      el.style.opacity = "0";
      el.style.transition = "opacity 0.25s ease";
      setTimeout(() => el.remove(), 260);
    }, 3400);
  }

  async function api(url, options = {}) {
    const resp = await fetch(url, options);
    const contentType = resp.headers.get("content-type") || "";
    const data = contentType.includes("application/json")
      ? await resp.json()
      : await resp.text();
    if (!resp.ok) {
      const msg =
        (data && data.detail && (data.detail.message || data.detail)) ||
        (typeof data === "string" ? data : "Request failed");
      const err = new Error(typeof msg === "string" ? msg : JSON.stringify(msg));
      err.status = resp.status;
      err.payload = data;
      throw err;
    }
    return data;
  }

  function hasCap(feature) {
    return Boolean(
      state.status &&
        state.status.license &&
        Array.isArray(state.status.license.capabilities) &&
        state.status.license.capabilities.includes(feature)
    );
  }

  function formatBytes(bytes) {
    if (!bytes) return "0 B";
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  }

  function formatTimestamp(iso) {
    if (!iso) return "";
    try {
      const d = new Date(iso);
      return d.toLocaleString([], {
        month: "short",
        day: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
      });
    } catch {
      return iso;
    }
  }

  function formatAnswerHtml(text) {
    let html = esc(text);
    // Bold **text**
    html = html.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
    // Clickable [Source: filename, Page X] tags
    html = html.replace(
      /\[Source:\s*([^,\]]+),\s*Page\s*(\d+)\]/g,
      (_, fname, page) =>
        `<button type="button" class="citation-tag" data-cite-file="${esc(fname.trim())}" data-cite-page="${esc(page)}">[Source: ${esc(fname.trim())}, Page ${esc(page)}]</button>`
    );
    // Bullet lines & breaks
    html = html.replace(/^- (.+)$/gm, '<div style="padding-left:14px;text-indent:-10px;margin:3px 0;">&bull; $1</div>');
    html = html.replace(/\n/g, "<br />");
    return html;
  }

  // =========================================================================
  // VIEW & MODULE NAVIGATION
  // =========================================================================
  function switchView(view) {
    state.view = view;
    $("viewIngest").classList.toggle("hidden", view !== "ingest");
    $("viewWorkspace").classList.toggle("hidden", view !== "workspace");
    $("viewShare").classList.toggle("hidden", view !== "share");

    document.querySelectorAll(".nav-tab").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.view === view);
    });

    if (view === "workspace") {
      renderWorkspace();
    } else if (view === "share") {
      renderShareView();
    }
  }

  function switchModule(mod) {
    stopAvatarPlayback();
    state.module = mod;

    ["overview", "chat", "writer", "history", "studio"].forEach((m) => {
      const el = $("module" + m.charAt(0).toUpperCase() + m.slice(1));
      if (el) el.classList.toggle("hidden", m !== mod);
    });

    document.querySelectorAll(".module-pill").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.module === mod);
    });

    if (mod === "writer") {
      renderWriterAccess();
      if (hasCap("writer")) loadSavedDrafts();
    } else if (mod === "history") {
      renderHistoryAccess();
      if (hasCap("history")) loadHistory();
    } else if (mod === "studio") {
      renderStudioAccess();
      if (hasCap("studio")) loadStudioProjects();
    } else if (mod === "chat") {
      loadChatHistory();
    }
  }

  // =========================================================================
  // SYSTEM STATUS REFRESH
  // =========================================================================
  async function refreshStatus() {
    try {
      const data = await api("/api/status");
      state.status = data;
      state.studioProjects = data.studio_projects || [];

      // Header Engine Pill
      $("engineStatusLabel").textContent = `${data.engine.bound_host} · ${data.engine.label}`;

      // Header Doc Badge & Metrics
      const stats = data.stats || {};
      $("badgeDocCount").textContent = stats.documents || 0;
      $("metricDocs").textContent = stats.documents || 0;
      $("metricChunks").textContent = stats.chroma_chunks ?? stats.chunks ?? 0;
      $("metricDiffs").textContent = stats.diffs || 0;
      $("metricAssets").textContent = (stats.generated_docs || 0) + (stats.studio_projects || 0);

      // Jump-to-workspace button, reset button & archive table on Ingest screen
      const docs = data.documents || [];
      $("btnJumpWorkspace").style.display = docs.length > 0 ? "inline-flex" : "none";
      if ($("btnResetWorkspace")) $("btnResetWorkspace").classList.toggle("hidden", docs.length === 0);
      $("indexedDocsCard").classList.toggle("hidden", docs.length === 0);
      $("ingestDocsTbody").innerHTML = docs
        .map(
          (d) => `
          <tr>
            <td><strong>${esc(d.filename)}</strong><div style="font-size:11.5px;color:var(--muted);">${esc(d.summary_preview.slice(0, 110))}</div></td>
            <td><span class="format-chip">${esc(d.file_type)}</span></td>
            <td class="mono">v${d.version}</td>
            <td class="tabular">${d.page_count}p / ${d.chunk_count}c</td>
            <td class="mono" style="font-size:11.5px;color:var(--muted);">${esc(d.sha256_hash.slice(0, 12))}</td>
            <td style="text-align:right;white-space:nowrap;">
              <a href="/api/documents/${d.id}/download" class="btn btn-sm" style="margin-right:4px;">Download</a>
              <button type="button" class="btn btn-danger btn-sm" data-delete-doc="${d.id}" data-delete-name="${esc(d.filename)}">Delete</button>
            </td>
          </tr>`
        )
        .join("");

      // Populate document dropdowns across Chat, Writer, Studio
      const docOptions = docs
        .map((d) => `<option value="${esc(d.filename)}">${esc(d.filename)} (v${d.version})</option>`)
        .join("");
      $("chatDocFilter").innerHTML = `<option value="">All Indexed Documents (${docs.length})</option>` + docOptions;
      $("writerRefDoc").innerHTML = `<option value="">All Archive Files (${docs.length})</option>` + docOptions;
      $("studioDocSelect").innerHTML = docs.length
        ? docOptions
        : `<option value="">Ingest an SOP or policy document first</option>`;

      renderLicenseUI();
      renderStarterChips(data.starter_prompts || []);
      renderWorkspaceCards();
      renderShareView();
    } catch (err) {
      toast(`Failed to load status: ${err.message}`, true);
    }
  }

  // =========================================================================
  // LICENSE UI & ED25519 MODAL
  // =========================================================================
  function renderLicenseUI() {
    const lic = state.status?.license;
    if (!lic) return;

    const eff = lic.effective_tier || "FREE";
    const labelText = lic.demo_unlock_all ? `DEMO: ALL (${eff})` : eff;
    $("headerLicenseLabel").textContent = labelText;
    $("modalEffectiveTier").textContent = lic.demo_unlock_all ? "PREMIUM (Demo Unlock Active)" : eff;

    const badgeClass =
      eff === "PREMIUM" ? "tier-tag premium" : eff === "STANDARD" ? "tier-tag standard" : "tier-tag free";
    $("modalTierBadge").className = badgeClass;
    $("modalTierBadge").textContent = eff;
    $("demoUnlockToggle").checked = Boolean(lic.demo_unlock_all);
    $("modalPubKey").textContent = (lic.public_key_b64 || "").slice(0, 22) + "...";

    if (lic.key_valid && lic.key_payload) {
      $("modalKeyMeta").textContent = `Verified Ed25519 Key · ${lic.key_payload.org} (${lic.key_payload.license_id}) · Expires ${lic.key_payload.expires_at.slice(0, 10)}`;
    } else if (lic.key_error) {
      $("modalKeyMeta").textContent = `Key error: ${lic.key_error}`;
    } else {
      $("modalKeyMeta").textContent = lic.demo_unlock_all
        ? "Demo Unlock All Tiers is enabled locally."
        : "No .key file installed — running on FREE tier.";
    }

    $("tierBoxFree").classList.toggle("active", true);
    $("tierBoxStandard").classList.toggle("active", hasCap("writer"));
    $("tierBoxPremium").classList.toggle("active", hasCap("studio"));

    renderWriterAccess();
    renderHistoryAccess();
    renderStudioAccess();
  }

  function openLicenseModal() {
    renderLicenseUI();
    $("licenseFeedback").textContent = "";
    $("licenseModal").classList.remove("hidden");
  }

  function closeLicenseModal() {
    $("licenseModal").classList.add("hidden");
  }

  // =========================================================================
  // STEP A: DRAG & DROP INGESTION + CRIMSON PROGRESS BAR -> AUTO STEP B
  // =========================================================================
  function renderQueue() {
    const hasFiles = state.pendingFiles.length > 0;
    $("ingestQueue").classList.toggle("hidden", !hasFiles);
    $("btnTrainAIIN").disabled = !hasFiles;
    $("queueCount").textContent = state.pendingFiles.length;
    $("queueList").innerHTML = state.pendingFiles
      .map(
        (f, i) => `
        <div class="queue-item">
          <div>
            <strong style="color:var(--obsidian);">${esc(f.name)}</strong>
            <span style="font-size:11.5px;color:var(--muted);margin-left:8px;">${formatBytes(f.size)}</span>
          </div>
          <button type="button" class="btn btn-ghost btn-sm" data-remove-q="${i}">Remove</button>
        </div>`
      )
      .join("");
  }

  function addFilesToQueue(fileList) {
    const allowed = [".pdf", ".docx", ".txt", ".md", ".csv"];
    for (const f of fileList) {
      const ext = "." + (f.name.split(".").pop() || "").toLowerCase();
      if (!allowed.includes(ext)) {
        toast(`Skipped unsupported file: ${f.name}`, true);
        continue;
      }
      if (!state.pendingFiles.some((x) => x.name === f.name && x.size === f.size)) {
        state.pendingFiles.push(f);
      }
    }
    renderQueue();
  }

  function setProgress(pct, label, activeStep) {
    $("progressPanel").classList.remove("hidden");
    $("progressFill").style.width = `${pct}%`;
    $("progressPercent").textContent = `${pct}%`;
    $("progressStageText").textContent = label;

    for (let i = 1; i <= 4; i++) {
      const el = $(`pStep${i}`);
      el.classList.remove("active", "done");
      if (i < activeStep) el.classList.add("done");
      else if (i === activeStep) el.classList.add("active");
    }
  }

  async function deleteDocumentById(docId, filename) {
    if (!confirm(`Permanently delete "${filename}" from SQLite, ChromaDB vectors, and disk?`)) return;
    try {
      const res = await api(`/api/documents/${docId}`, { method: "DELETE" });
      toast(`Deleted "${res.filename}" (${res.removed_chunks} chunks purged).`);
      await refreshStatus();
      if (state.module === "history" && hasCap("history")) await loadHistory();
    } catch (err) {
      toast(`Delete failed: ${err.message}`, true);
    }
  }

  async function resetEntireWorkspace() {
    if (!confirm("Permanently clear ALL uploaded documents, vectors, diffs, drafts, and chat history in AIIN Workspace?")) return;
    try {
      await api("/api/reset-workspace", { method: "POST" });
      toast("Workspace cleared. Ready for your custom documents.");
      $("chatMessages").innerHTML = `<div class="chat-msg assistant"><div class="chat-msg-role">AIIN Local Intelligence</div><div>Your vault is clean. Upload your own custom documents to begin.</div></div>`;
      await refreshStatus();
      switchView("ingest");
    } catch (err) {
      toast(`Reset failed: ${err.message}`, true);
    }
  }

  async function runIngestionPipeline() {
    $("btnTrainAIIN").disabled = true;

    setProgress(18, "Parsing document pages (PDF / DOCX / TXT / CSV)...", 1);
    const t1 = setTimeout(
      () => setProgress(48, "Hashing files & recording SQLite version diffs...", 2),
      350
    );
    const t2 = setTimeout(
      () => setProgress(76, "Chunking & indexing offline vectors into ChromaDB...", 3),
      750
    );

    try {
      const fd = new FormData();
      for (const f of state.pendingFiles) {
        fd.append("files", f);
      }
      const result = await api("/api/ingest", { method: "POST", body: fd });

      clearTimeout(t1);
      clearTimeout(t2);
      setProgress(92, "Generating 6 role-specific starter prompt chips...", 4);
      await new Promise((r) => setTimeout(r, 260));
      setProgress(100, "Training complete — launching 4-Card Workspace...", 5);
      for (let i = 1; i <= 4; i++) $(`pStep${i}`).classList.add("done");

      state.pendingFiles = [];
      renderQueue();
      await refreshStatus();

      const diffCount = (result.processed || []).filter((p) => p.action === "updated").length;
      toast(
        `Indexed ${result.processed.length} file(s)` +
          (diffCount > 0 ? ` (${diffCount} policy update diff logged!)` : " — Workspace ready.")
      );

      setTimeout(() => {
        $("progressPanel").classList.add("hidden");
        switchView("workspace");
        switchModule("overview");
      }, 550);
    } catch (err) {
      clearTimeout(t1);
      clearTimeout(t2);
      $("progressPanel").classList.add("hidden");
      toast(`Ingestion failed: ${err.message}`, true);
    } finally {
      $("btnTrainAIIN").disabled = state.pendingFiles.length === 0;
    }
  }

  // =========================================================================
  // STEP B: STARTER CHIPS & 4-CARD OVERVIEW
  // =========================================================================
  function renderStarterChips(prompts) {
    const grid = $("starterChipsGrid");
    if (!prompts.length) {
      grid.innerHTML = `<div style="grid-column:1/-1;font-size:13px;color:var(--muted);">No starter prompts yet. Upload office files on Step A or load the sample corporate archive.</div>`;
      return;
    }
    grid.innerHTML = prompts
      .map(
        (p) => `
        <button type="button" class="prompt-chip" data-starter-prompt="${esc(p.prompt)}">
          <span class="prompt-chip-role">${esc(p.role_label)}</span>
          <span class="prompt-chip-title">${esc(p.title)}</span>
          <span class="prompt-chip-file">${esc(p.source_file)}</span>
        </button>`
      )
      .join("");
  }

  function renderWorkspaceCards() {
    const stats = state.status?.stats || {};
    const share = state.status?.share || {};
    $("card1Docs").textContent = stats.documents || 0;
    $("card1LanUrl").textContent = share.onboard_url || "/onboard";
    $("card2Drafts").textContent = stats.generated_docs || 0;
    $("card3Diffs").textContent = stats.diffs || 0;
    $("card4Projects").textContent = stats.studio_projects || 0;

    $("card2AccessText").textContent = hasCap("writer") ? "Unlocked" : "Locked (STANDARD)";
    $("card3AccessText").textContent = hasCap("history") ? "Unlocked" : "Locked (STANDARD)";
    $("card4AccessText").textContent = hasCap("studio") ? "Unlocked" : "Locked (PREMIUM)";
  }

  function renderWorkspace() {
    renderWorkspaceCards();
    if (state.module === "writer" && hasCap("writer")) loadSavedDrafts();
    if (state.module === "history" && hasCap("history")) loadHistory();
    if (state.module === "studio" && hasCap("studio")) loadStudioProjects();
  }

  // =========================================================================
  // MODULE 01: ONBOARDING & BASIC CHAT
  // =========================================================================
  function appendChatBubble(role, text, citations = [], engineUsed = "") {
    const box = $("chatMessages");
    const msg = document.createElement("div");
    msg.className = `chat-msg ${role}`;
    const roleLabel =
      role === "user"
        ? "You"
        : `AIIN Local Intelligence${engineUsed ? ` · ${engineUsed}` : ""}`;
    msg.innerHTML = `
      <div class="chat-msg-role">${esc(roleLabel)}</div>
      <div>${role === "user" ? esc(text) : formatAnswerHtml(text)}</div>
    `;
    box.appendChild(msg);
    box.scrollTop = box.scrollHeight;

    if (citations && citations.length) {
      state.lastCitations = citations;
      renderEvidenceList(citations);
    }
  }

  function renderEvidenceList(citations, highlightFile = "", highlightPage = "") {
    const container = $("evidenceList");
    if (!citations.length) {
      container.innerHTML = `<div style="font-size:12.5px;color:var(--muted);">No citations for this message.</div>`;
      return;
    }
    container.innerHTML = citations
      .map((c) => {
        const isMatch =
          highlightFile &&
          c.filename === highlightFile &&
          String(c.page_number) === String(highlightPage);
        return `
          <div class="evidence-item ${isMatch ? "highlighted" : ""}">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;margin-bottom:6px;">
              <span class="citation-tag" style="margin:0;">${esc(c.citation)}</span>
              <span class="mono" style="font-size:11px;color:var(--muted);">Score ${Number(c.score || 0).toFixed(2)}</span>
            </div>
            <div style="color:var(--slate);line-height:1.5;">${esc(c.excerpt || c.text)}</div>
          </div>`;
      })
      .join("");
  }

  async function sendChatMessage(promptText) {
    const text = (promptText ?? $("chatInput").value).trim();
    if (!text) return;
    $("chatInput").value = "";
    $("btnSendChat").disabled = true;

    appendChatBubble("user", text);

    try {
      const res = await api("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          message: text,
          channel: "workspace",
          filename_filter: $("chatDocFilter").value || null,
        }),
      });
      appendChatBubble("assistant", res.answer, res.citations, res.engine_used);
    } catch (err) {
      appendChatBubble("assistant", `Error: ${err.message}`);
    } finally {
      $("btnSendChat").disabled = false;
      $("chatInput").focus();
    }
  }

  async function loadChatHistory() {
    try {
      const data = await api("/api/chat/history?channel=workspace&limit=25");
      if (data.messages && data.messages.length > 0) {
        $("chatMessages").innerHTML = "";
        data.messages.forEach((m) =>
          appendChatBubble(m.role, m.message, m.citations || [], m.engine_used || "")
        );
      }
    } catch {
      // keep default welcome bubble
    }
  }

  function showLanShare() {
    const url = state.status?.share?.onboard_url || `${window.location.origin}/onboard`;
    $("lanUrlReadout").textContent = url;
    $("lanShareBanner").classList.remove("hidden");
    navigator.clipboard?.writeText(url).catch(() => {});
    toast(`Local LAN Onboarding link ready: ${url}`);
  }

  // =========================================================================
  // MODULE 02: WRITING & DOCUMENTATION ASSISTANT (STANDARD)
  // =========================================================================
  function renderWriterAccess() {
    const ok = hasCap("writer");
    $("writerLocked").classList.toggle("hidden", ok);
    $("writerUnlocked").classList.toggle("hidden", !ok);
  }

  function updateWordCount() {
    const words = ($("writerOutput").value || "").trim().split(/\s+/).filter(Boolean).length;
    $("writerWordCount").textContent = `${words} words`;
  }

  async function loadSavedDrafts() {
    try {
      const data = await api("/api/generated-docs");
      const list = data.generated_docs || [];
      $("writerSavedCount").textContent = `${list.length} saved`;
      $("writerSavedList").innerHTML = list.length
        ? list
            .map(
              (g) => `
            <button type="button" class="queue-item" style="cursor:pointer;text-align:left;width:100%;" data-load-draft="${g.id}">
              <div>
                <span class="tier-tag free" style="margin-right:6px;">${esc(g.doc_type)}</span>
                <strong style="color:var(--obsidian);">${esc(g.title)}</strong>
              </div>
              <span style="font-size:11px;color:var(--muted);">${formatTimestamp(g.created_at)}</span>
            </button>`
            )
            .join("")
        : `<div style="font-size:12.5px;color:var(--muted);">No drafts saved yet.</div>`;

      $("writerSavedList").querySelectorAll("[data-load-draft]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const found = list.find((x) => String(x.id) === btn.dataset.loadDraft);
          if (found) {
            $("writerOutput").value = found.content;
            $("writerEditorHeading").textContent = `${found.doc_type}: ${found.title}`;
            updateWordCount();
            renderWriterCitations(found.citations || []);
          }
        });
      });
    } catch {
      // locked or empty
    }
  }

  function renderWriterCitations(citations) {
    if (!citations.length) {
      $("writerCitationsStrip").textContent = "No archive citations attached.";
      return;
    }
    const tags = [...new Set(citations.map((c) => c.citation))];
    $("writerCitationsStrip").innerHTML =
      `<strong style="color:var(--obsidian);margin-right:6px;">Grounded Citations:</strong>` +
      tags.map((t) => `<span class="citation-tag">${esc(t)}</span>`).join(" ");
  }

  // =========================================================================
  // MODULE 03: HISTORY & DOCUMENT TRACKER (STANDARD)
  // =========================================================================
  function renderHistoryAccess() {
    const ok = hasCap("history");
    $("historyLocked").classList.toggle("hidden", ok);
    $("historyUnlocked").classList.toggle("hidden", !ok);
  }

  async function loadHistory() {
    if (!hasCap("history")) return;
    const q = encodeURIComponent($("historySearch").value || "");
    const cat = encodeURIComponent($("historyCategory").value || "all");
    try {
      const data = await api(`/api/history?q=${q}&category=${cat}`);
      state.history = data;
      renderHistoryTabs();
    } catch (err) {
      toast(`History error: ${err.message}`, true);
    }
  }

  function formatUnifiedDiff(diffText) {
    return esc(diffText || "")
      .split("\n")
      .map((line) => {
        if (line.startsWith("+") && !line.startsWith("+++"))
          return `<span class="diff-line-add">${line}</span>`;
        if (line.startsWith("-") && !line.startsWith("---"))
          return `<span class="diff-line-del">${line}</span>`;
        if (line.startsWith("@@") || line.startsWith("---") || line.startsWith("+++"))
          return `<span class="diff-line-hunk">${line}</span>`;
        return `<span>${line}</span>\n`;
      })
      .join("");
  }

  function renderHistoryTabs() {
    const h = state.history;
    if (!h) return;

    // 1. Timeline
    $("histTabTimeline").innerHTML = h.timeline.length
      ? h.timeline
          .map(
            (ev) => `
          <div class="timeline-row">
            <div class="mono" style="font-size:11.5px;color:var(--muted);">${formatTimestamp(ev.created_at)}</div>
            <div><span class="tier-tag ${ev.category === "Policy Update" ? "premium" : "free"}">${esc(ev.category)}</span></div>
            <div>
              <strong style="color:var(--obsidian);font-size:13.5px;">${esc(ev.title)}</strong>
              <div style="font-size:12.5px;color:var(--slate);margin-top:2px;">${esc(ev.details)}</div>
            </div>
          </div>`
          )
          .join("")
      : `<div class="card-alabaster card-pad" style="text-align:center;color:var(--muted);">No audit events match this filter yet.</div>`;

    // 2. Versioned Files
    $("histTabDocuments").innerHTML = h.documents.length
      ? `
        <table class="swiss-table">
          <thead>
            <tr>
              <th>Filename</th>
              <th>Type</th>
              <th>Ver.</th>
              <th>Pages / Chunks</th>
              <th>SHA-256 Hash</th>
              <th>Updated</th>
              <th>Action</th>
            </tr>
          </thead>
          <tbody>
            ${h.documents
              .map(
                (d) => `
              <tr>
                <td><strong>${esc(d.filename)}</strong></td>
                <td><span class="format-chip">${esc(d.file_type)}</span></td>
                <td class="mono">v${d.version}</td>
                <td class="tabular">${d.page_count}p / ${d.chunk_count}c</td>
                <td class="mono" style="font-size:11.5px;color:var(--muted);">${esc(d.sha256_hash.slice(0, 16))}</td>
                <td style="font-size:12px;color:var(--muted);">${formatTimestamp(d.updated_at)}</td>
                <td style="white-space:nowrap;">
                  <a href="/api/documents/${d.id}/download" class="btn btn-sm" style="margin-right:4px;">Download</a>
                  <button type="button" class="btn btn-danger btn-sm" data-delete-doc="${d.id}" data-delete-name="${esc(d.filename)}">Delete</button>
                </td>
              </tr>`
              )
              .join("")}
          </tbody>
        </table>`
      : `<div style="padding:28px;text-align:center;color:var(--muted);">No documents tracked yet.</div>`;

    // 3. Policy Update Diffs
    $("histTabDiffs").innerHTML = h.diffs.length
      ? h.diffs
          .map(
            (df) => `
          <div class="diff-box">
            <div class="diff-header">
              <span>${esc(df.filename)} · v${df.old_version} &rarr; v${df.new_version}</span>
              <span class="mono" style="font-size:12px;">
                <span style="color:#065F46;">+${df.added_lines}</span> /
                <span style="color:#DC2626;">-${df.removed_lines}</span> · ${formatTimestamp(df.created_at)}
              </span>
            </div>
            <pre class="diff-pre">${formatUnifiedDiff(df.diff_text)}</pre>
          </div>`
          )
          .join("")
      : `<div class="card-alabaster card-pad" style="text-align:center;color:var(--muted);">No policy update diffs recorded yet. Re-upload an edited version of any existing document on Step A to automatically generate a unified diff.</div>`;

    // 4. AI-Generated Archive
    $("histTabDrafts").innerHTML = h.generated_docs.length
      ? h.generated_docs
          .map(
            (g) => `
          <div class="card card-pad" style="margin-bottom:12px;">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;margin-bottom:8px;">
              <div>
                <span class="tier-tag standard" style="margin-right:8px;">${esc(g.doc_type)}</span>
                <strong style="color:var(--obsidian);font-size:14.5px;">${esc(g.title)}</strong>
              </div>
              <span style="font-size:12px;color:var(--muted);">${formatTimestamp(g.created_at)}</span>
            </div>
            <pre class="script-pre" style="max-height:190px;border:1px solid var(--border-hairline);border-radius:4px;">${esc(g.content)}</pre>
          </div>`
          )
          .join("")
      : `<div class="card-alabaster card-pad" style="text-align:center;color:var(--muted);">No AI-generated corporate drafts archived yet.</div>`;
  }

  function switchHistTab(tab) {
    state.histTab = tab;
    document.querySelectorAll(".subtab-btn").forEach((b) =>
      b.classList.toggle("active", b.dataset.histTab === tab)
    );
    $("histTabTimeline").classList.toggle("hidden", tab !== "timeline");
    $("histTabDocuments").classList.toggle("hidden", tab !== "documents");
    $("histTabDiffs").classList.toggle("hidden", tab !== "diffs");
    $("histTabDrafts").classList.toggle("hidden", tab !== "drafts");
  }

  // =========================================================================
  // MODULE 04: VISUAL & VIDEO BOT STUDIO (PREMIUM)
  // =========================================================================
  function renderStudioAccess() {
    const ok = hasCap("studio");
    $("studioLocked").classList.toggle("hidden", ok);
    $("studioUnlocked").classList.toggle("hidden", !ok);
  }

  async function loadStudioProjects() {
    if (!hasCap("studio")) return;
    try {
      const data = await api("/api/studio/projects");
      state.studioProjects = data.projects || [];
      renderStudioProjectPills();
      if (state.studioProjects.length > 0) {
        const chosen =
          state.studioProjects.find((p) => p.id === state.activeStudioId) ||
          state.studioProjects[0];
        selectStudioProject(chosen.id);
      } else {
        $("studioEmpty").classList.remove("hidden");
        $("studioWorkspace").classList.add("hidden");
        $("studioPublishWrap").classList.add("hidden");
      }
    } catch {
      // locked
    }
  }

  function renderStudioProjectPills() {
    const wrap = $("studioProjectPills");
    wrap.innerHTML = state.studioProjects
      .map(
        (p) => `
        <button type="button" class="btn btn-sm ${p.id === state.activeStudioId ? "btn-obsidian" : ""}" data-studio-proj="${p.id}">
          ${esc(p.title)} (${p.slide_count} slides)
        </button>`
      )
      .join("");
  }

  function getActiveStudioProject() {
    return state.studioProjects.find((p) => p.id === state.activeStudioId) || null;
  }

  function selectStudioProject(projId) {
    stopAvatarPlayback();
    state.activeStudioId = projId;
    state.activeSlideIdx = 0;
    renderStudioProjectPills();

    const proj = getActiveStudioProject();
    if (!proj) return;

    $("studioEmpty").classList.add("hidden");
    $("studioWorkspace").classList.remove("hidden");
    $("studioPublishWrap").classList.remove("hidden");
    $("studioPublishToggle").checked = Boolean(proj.published_to_portal);
    $("voiceoverScriptPre").textContent = proj.voiceover_script || "";
    $("avatarPersonaLabel").textContent = proj.avatar_config?.persona || "AIIN Executive Trainer";

    renderActiveSlide();
  }

  function renderActiveSlide() {
    const proj = getActiveStudioProject();
    if (!proj || !proj.slides || !proj.slides.length) return;
    const idx = Math.max(0, Math.min(state.activeSlideIdx, proj.slides.length - 1));
    state.activeSlideIdx = idx;
    const slide = proj.slides[idx];

    $("slideBadge").textContent = slide.badge || `SLIDE ${idx + 1}`;
    $("slideTitle").textContent = slide.title || "";
    $("slideBullets").innerHTML = (slide.bullets || [])
      .map((b) => `<li>${formatAnswerHtml(b)}</li>`)
      .join("");
    $("slideCallout").textContent = slide.callout || "";
    $("slideCounter").textContent = `Slide ${idx + 1} / ${proj.slides.length}`;
    $("avatarGestureLabel").textContent = String(slide.avatar_gesture || "PRESENT").toUpperCase();
    $("avatarCaptionText").textContent = slide.voiceover || "";

    $("slideThumbs").innerHTML = proj.slides
      .map(
        (s, i) => `
        <button type="button" class="slide-thumb ${i === idx ? "active" : ""}" data-slide-idx="${i}">
          <div style="font-size:10px;font-weight:800;color:var(--crimson);">${esc(s.badge || `SLIDE ${i + 1}`)}</div>
          <div style="font-weight:700;color:var(--obsidian);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${esc(s.title)}</div>
        </button>`
      )
      .join("");
  }

  function stopAvatarPlayback() {
    state.isPlayingAvatar = false;
    if (state.avatarTimer) {
      clearTimeout(state.avatarTimer);
      state.avatarTimer = null;
    }
    if ("speechSynthesis" in window) {
      try {
        window.speechSynthesis.cancel();
      } catch {}
    }
    const wrap = $("avatarWrap");
    if (wrap) wrap.classList.remove("speaking");
    const mouth = $("avatarMouth");
    if (mouth) mouth.setAttribute("height", "3");
  }

  function playAvatarFromCurrentSlide() {
    const proj = getActiveStudioProject();
    if (!proj || !proj.slides || !proj.slides.length) return;
    stopAvatarPlayback();
    state.isPlayingAvatar = true;

    const speakSlide = (idx) => {
      if (!state.isPlayingAvatar || idx >= proj.slides.length) {
        stopAvatarPlayback();
        return;
      }
      state.activeSlideIdx = idx;
      renderActiveSlide();

      const slide = proj.slides[idx];
      $("avatarWrap").classList.add("speaking");
      $("avatarMouth").setAttribute("height", "6");

      const advance = () => {
        if (!state.isPlayingAvatar) return;
        if (idx + 1 < proj.slides.length) {
          state.avatarTimer = setTimeout(() => speakSlide(idx + 1), 650);
        } else {
          stopAvatarPlayback();
          toast("Avatar training walkthrough completed.");
        }
      };

      if ("speechSynthesis" in window && slide.voiceover) {
        try {
          const utter = new SpeechSynthesisUtterance(slide.voiceover);
          utter.rate = 1.02;
          utter.onend = advance;
          utter.onerror = () => {
            state.avatarTimer = setTimeout(advance, 4500);
          };
          window.speechSynthesis.speak(utter);
          return;
        } catch {}
      }
      state.avatarTimer = setTimeout(advance, 4500);
    };

    speakSlide(state.activeSlideIdx);
  }

  // =========================================================================
  // WEB & MEDIA SHARE TAB
  // =========================================================================
  function renderShareView() {
    const share = state.status?.share;
    if (!share) return;

    $("sharePortalUrl").value = share.portal_url;
    $("shareOnboardUrl").value = share.onboard_url;

    const originHost = share.public_base || window.location.origin;
    if ($("livePublicBaseInput")) {
      $("livePublicBaseInput").value = share.configured_public_url || "";
      $("livePublicBaseInput").placeholder = `${originHost} (leave blank to auto-detect)`;
    }
    const scriptCode = `<script src="${originHost}/embed.js" data-aiin-server="${originHost}" defer></script>`;
    const iframeCode = `<iframe src="${originHost}/embed" title="AIIN Local Assistant" style="width:400px;height:580px;border:1px solid #E5E7EB;border-radius:10px;"></iframe>`;
    $("embedScriptSnippet").textContent = scriptCode;
    $("embedIframeSnippet").textContent = iframeCode;

    // Publish controls for docs
    const docs = state.status?.documents || [];
    $("shareDocsList").innerHTML = docs.length
      ? docs
          .map(
            (d) => `
          <div class="queue-item">
            <div>
              <strong style="color:var(--obsidian);">${esc(d.filename)}</strong>
              <span style="font-size:11.5px;color:var(--muted);margin-left:6px;">v${d.version} · ${esc(d.file_type)}</span>
            </div>
            <label class="toggle-switch">
              <input type="checkbox" data-pub-doc="${d.id}" ${d.published_to_portal ? "checked" : ""} />
              <span style="font-size:12px;">Portal</span>
            </label>
          </div>`
          )
          .join("")
      : `<div style="font-size:12.5px;color:var(--muted);">Ingest documents first to publish them to /portal.</div>`;

    const guides = state.status?.studio_projects || [];
    $("shareGuidesList").innerHTML = guides.length
      ? guides
          .map(
            (g) => `
          <div class="queue-item">
            <div>
              <strong style="color:var(--obsidian);">${esc(g.title)}</strong>
              <span style="font-size:11.5px;color:var(--muted);margin-left:6px;">${g.slide_count} slides</span>
            </div>
            <label class="toggle-switch">
              <input type="checkbox" data-pub-guide="${g.id}" ${g.published_to_portal ? "checked" : ""} />
              <span style="font-size:12px;">Portal</span>
            </label>
          </div>`
          )
          .join("")
      : `<div style="font-size:12.5px;color:var(--muted);">Create a Visual SOP deck in Module 04 (Studio) to share visual guides on /portal.</div>`;
  }

  // =========================================================================
  // EVENT WIRING
  // =========================================================================
  function bindEvents() {
    // Primary Nav Tabs
    document.querySelectorAll(".nav-tab").forEach((btn) => {
      btn.addEventListener("click", () => switchView(btn.dataset.view));
    });

    $("btnJumpWorkspace").addEventListener("click", () => switchView("workspace"));
    $("btnEnterWorkspaceFromTable").addEventListener("click", () => switchView("workspace"));
    $("btnAddMoreData").addEventListener("click", () => switchView("ingest"));

    // Module Pills & Overview Cards
    document.querySelectorAll(".module-pill").forEach((btn) => {
      btn.addEventListener("click", () => switchModule(btn.dataset.module));
    });
    document.querySelectorAll("[data-open-module]").forEach((btn) => {
      btn.addEventListener("click", () => switchModule(btn.dataset.openModule));
    });
    $("btnQuickShareLan").addEventListener("click", () => {
      switchModule("chat");
      showLanShare();
    });

    // Drag & Drop Ingestion
    const dz = $("dropzone");
    const fi = $("fileInput");
    dz.addEventListener("click", () => fi.click());
    dz.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") fi.click();
    });
    dz.addEventListener("dragover", (e) => {
      e.preventDefault();
      dz.classList.add("dragover");
    });
    dz.addEventListener("dragleave", () => dz.classList.remove("dragover"));
    dz.addEventListener("drop", (e) => {
      e.preventDefault();
      dz.classList.remove("dragover");
      if (e.dataTransfer?.files?.length) addFilesToQueue(e.dataTransfer.files);
    });
    fi.addEventListener("change", () => {
      if (fi.files?.length) addFilesToQueue(fi.files);
      fi.value = "";
    });

    $("queueList").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-remove-q]");
      if (btn) {
        state.pendingFiles.splice(Number(btn.dataset.removeQ), 1);
        renderQueue();
      }
    });
    $("btnClearQueue").addEventListener("click", () => {
      state.pendingFiles = [];
      renderQueue();
    });
    $("btnTrainAIIN").addEventListener("click", () => runIngestionPipeline());
    if ($("btnResetWorkspace")) $("btnResetWorkspace").addEventListener("click", resetEntireWorkspace);
    if ($("btnResetFromTable")) $("btnResetFromTable").addEventListener("click", resetEntireWorkspace);
    document.body.addEventListener("click", (e) => {
      const delBtn = e.target.closest("[data-delete-doc]");
      if (delBtn) {
        deleteDocumentById(delBtn.dataset.deleteDoc, delBtn.dataset.deleteName);
      }
    });

    // Starter Prompt Chips -> jump straight to Chat & answer
    $("starterChipsGrid").addEventListener("click", (e) => {
      const chip = e.target.closest("[data-starter-prompt]");
      if (!chip) return;
      switchModule("chat");
      sendChatMessage(chip.dataset.starterPrompt);
    });

    // Chat form & Citation evidence clicks
    $("chatForm").addEventListener("submit", (e) => {
      e.preventDefault();
      sendChatMessage();
    });
    $("chatMessages").addEventListener("click", (e) => {
      const tag = e.target.closest("[data-cite-file]");
      if (tag) {
        renderEvidenceList(state.lastCitations, tag.dataset.citeFile, tag.dataset.citePage);
      }
    });
    $("btnShareLan").addEventListener("click", showLanShare);
    $("btnCopyLanUrl").addEventListener("click", () => {
      const url = $("lanUrlReadout").textContent;
      navigator.clipboard?.writeText(url);
      toast("LAN Onboarding link copied.");
    });

    // Writing & Documentation Assistant
    $("docTypeGrid").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-doctype]");
      if (!btn) return;
      state.selectedDocType = btn.dataset.doctype;
      $("docTypeGrid")
        .querySelectorAll(".doc-type-btn")
        .forEach((b) => b.classList.toggle("active", b === btn));
    });

    $("writerForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      $("btnDraftDoc").disabled = true;
      $("btnDraftDoc").textContent = "Drafting from Local Archive...";
      try {
        const res = await api("/api/write", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            doc_type: state.selectedDocType,
            title: $("writerTitle").value.trim(),
            recipient: $("writerRecipient").value.trim(),
            tone: $("writerTone").value,
            reference_filename: $("writerRefDoc").value || null,
            instructions: $("writerInstructions").value.trim(),
          }),
        });
        $("writerOutput").value = res.content;
        $("writerEditorHeading").textContent = `${res.doc_type}: ${res.title}`;
        updateWordCount();
        renderWriterCitations(res.citations || []);
        toast(`${res.doc_type} drafted and archived in SQLite.`);
        await refreshStatus();
        await loadSavedDrafts();
      } catch (err) {
        toast(err.message, true);
      } finally {
        $("btnDraftDoc").disabled = false;
        $("btnDraftDoc").textContent = "Draft Document with Citations";
      }
    });

    $("writerOutput").addEventListener("input", updateWordCount);
    $("btnCopyDraft").addEventListener("click", () => {
      navigator.clipboard?.writeText($("writerOutput").value);
      toast("Draft copied to clipboard.");
    });
    $("btnDownloadDraft").addEventListener("click", () => {
      const content = $("writerOutput").value;
      if (!content.trim()) return toast("Draft canvas is empty.", true);
      const blob = new Blob([content], { type: "text/plain;charset=utf-8" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = `${($("writerTitle").value || "aiin_draft").replace(/[^a-z0-9]+/gi, "_")}.txt`;
      a.click();
    });
    $("btnPrintDraft").addEventListener("click", () => {
      const content = $("writerOutput").value;
      if (!content.trim()) return toast("Draft canvas is empty.", true);
      const win = window.open("", "_blank");
      win.document.write(
        `<pre style="font-family:Inter,Arial,sans-serif;white-space:pre-wrap;padding:36px;line-height:1.65;color:#111827;">${esc(content)}</pre>`
      );
      win.document.close();
      win.print();
    });

    // History & Document Tracker
    document.querySelectorAll(".subtab-btn").forEach((btn) => {
      btn.addEventListener("click", () => switchHistTab(btn.dataset.histTab));
    });
    $("historySearch").addEventListener("input", () => loadHistory());
    $("historyCategory").addEventListener("change", () => loadHistory());
    $("btnRefreshHistory").addEventListener("click", () => loadHistory());

    // Visual & Video Bot Studio
    $("studioForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      const filename = $("studioDocSelect").value;
      if (!filename) return toast("Upload a document first.", true);
      $("btnGenerateStudio").disabled = true;
      $("btnGenerateStudio").textContent = "Building Visual Deck...";
      try {
        const proj = await api("/api/studio/generate", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            filename,
            avatar_persona: $("studioPersona").value,
            audience: $("studioAudience").value.trim() || "All Staff",
          }),
        });
        toast(`Created "${proj.title}" (${proj.slide_count} slides).`);
        await refreshStatus();
        state.activeStudioId = proj.id;
        await loadStudioProjects();
      } catch (err) {
        toast(err.message, true);
      } finally {
        $("btnGenerateStudio").disabled = false;
        $("btnGenerateStudio").textContent = "Generate Visual Deck & Bot";
      }
    });

    $("studioProjectPills").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-studio-proj]");
      if (btn) selectStudioProject(Number(btn.dataset.studioProj));
    });
    $("slideThumbs").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-slide-idx]");
      if (btn) {
        stopAvatarPlayback();
        state.activeSlideIdx = Number(btn.dataset.slideIdx);
        renderActiveSlide();
      }
    });
    $("btnSlidePrev").addEventListener("click", () => {
      stopAvatarPlayback();
      if (state.activeSlideIdx > 0) {
        state.activeSlideIdx--;
        renderActiveSlide();
      }
    });
    $("btnSlideNext").addEventListener("click", () => {
      stopAvatarPlayback();
      const proj = getActiveStudioProject();
      if (proj && state.activeSlideIdx < proj.slides.length - 1) {
        state.activeSlideIdx++;
        renderActiveSlide();
      }
    });
    $("btnAvatarPlay").addEventListener("click", playAvatarFromCurrentSlide);
    $("btnAvatarStop").addEventListener("click", stopAvatarPlayback);
    $("btnCopyScript").addEventListener("click", () => {
      navigator.clipboard?.writeText($("voiceoverScriptPre").textContent);
      toast("Voiceover script copied.");
    });
    $("btnDownloadScript").addEventListener("click", () => {
      const text = $("voiceoverScriptPre").textContent;
      if (!text) return;
      const blob = new Blob([text], { type: "text/plain;charset=utf-8" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = "aiin_voiceover_script.txt";
      a.click();
    });
    $("btnPrintDeck").addEventListener("click", () => {
      const proj = getActiveStudioProject();
      if (!proj) return;
      const win = window.open("", "_blank");
      const html = proj.slides
        .map(
          (s) => `
          <div style="border:1px solid #E5E7EB;border-top:4px solid #DC2626;padding:28px;margin-bottom:24px;page-break-after:always;font-family:Inter,Arial,sans-serif;">
            <div style="color:#DC2626;font-size:11px;font-weight:800;letter-spacing:0.12em;">${esc(s.badge)}</div>
            <h2 style="color:#111827;margin:8px 0 14px;">${esc(s.title)}</h2>
            <ul>${(s.bullets || []).map((b) => `<li style="margin:6px 0;">${esc(b)}</li>`).join("")}</ul>
            <div style="margin-top:16px;padding:10px;background:#F9FAFB;border-left:3px solid #DC2626;font-size:12px;">${esc(s.callout)}</div>
          </div>`
        )
        .join("");
      win.document.write(`<html><title>${esc(proj.title)}</title><body>${html}</body></html>`);
      win.document.close();
      win.print();
    });
    $("studioPublishToggle").addEventListener("change", async () => {
      const proj = getActiveStudioProject();
      if (!proj) return;
      await api(`/api/studio/projects/${proj.id}/publish`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ published: $("studioPublishToggle").checked }),
      });
      toast("Updated Portal publishing visibility.");
      refreshStatus();
    });

    // Portable .brain Export & Import
    $("btnExportBrain").addEventListener("click", () => {
      toast("Bundling ChromaDB + SQLite + SKILL.md into portable .brain zip...");
      window.location.href = "/api/export-brain";
    });
    $("btnImportBrain").addEventListener("click", () => $("inputImportBrain").click());
    $("inputImportBrain").addEventListener("change", async () => {
      const file = $("inputImportBrain").files?.[0];
      if (!file) return;
      const fd = new FormData();
      fd.append("file", file);
      toast(`Importing ${file.name}...`);
      try {
        const res = await api("/api/import-brain", { method: "POST", body: fd });
        toast(`Restored .brain archive (${res.stats.documents} documents).`);
        await refreshStatus();
        switchView("workspace");
        switchModule("overview");
      } catch (err) {
        toast(`Import failed: ${err.message}`, true);
      } finally {
        $("inputImportBrain").value = "";
      }
    });

    // License Modal Triggers
    $("btnOpenLicense").addEventListener("click", openLicenseModal);
    $("btnCloseLicense").addEventListener("click", closeLicenseModal);
    $("licenseModal").addEventListener("click", (e) => {
      if (e.target === $("licenseModal")) closeLicenseModal();
    });
    document.querySelectorAll("[data-trigger-license]").forEach((btn) => {
      btn.addEventListener("click", openLicenseModal);
    });

    $("demoUnlockToggle").addEventListener("change", async () => {
      try {
        await api("/api/license/demo-toggle", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ enabled: $("demoUnlockToggle").checked }),
        });
        await refreshStatus();
        toast(
          $("demoUnlockToggle").checked
            ? "Demo Unlock enabled: All AIIN tiers unlocked!"
            : "Demo Unlock disabled."
        );
      } catch (err) {
        toast(err.message, true);
      }
    });

    if ($("btnActivatePolarKey")) {
      $("btnActivatePolarKey").addEventListener("click", async () => {
        const keyVal = ($("inputPolarLicenseKey").value || "").trim();
        if (!keyVal) {
          $("polarKeyFeedback").innerHTML = `<span style="color:var(--crimson);">Paste your AIIN-STD or AIIN-PRO license key first.</span>`;
          return;
        }
        $("btnActivatePolarKey").disabled = true;
        $("btnActivatePolarKey").textContent = "Verifying...";
        $("polarKeyFeedback").innerHTML = `<span style="color:var(--slate);">Verifying license key with Polar.sh...</span>`;
        try {
          const res = await api("/api/license/activate-polar", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ key: keyVal }),
          });
          $("polarKeyFeedback").innerHTML = `<span style="color:#065F46;font-weight:700;">Activated ${esc(res.tier)} tier (${esc(res.display_key)}) and saved offline key locally!</span>`;
          $("inputPolarLicenseKey").value = "";
          await refreshStatus();
          toast(`Activated ${res.tier} plan via Polar.sh!`);
        } catch (err) {
          $("polarKeyFeedback").innerHTML = `<span style="color:var(--crimson);font-weight:600;">${esc(err.message)}</span>`;
        } finally {
          $("btnActivatePolarKey").disabled = false;
          $("btnActivatePolarKey").textContent = "Activate Key";
        }
      });
    }

    $("btnUploadLicenseKey").addEventListener("click", async () => {
      const file = $("inputLicenseKey").files?.[0];
      if (!file) {
        $("licenseFeedback").innerHTML = `<span style="color:var(--crimson);">Select a .key file first.</span>`;
        return;
      }
      const fd = new FormData();
      fd.append("file", file);
      try {
        const res = await api("/api/license/upload", { method: "POST", body: fd });
        $("licenseFeedback").innerHTML = `<span style="color:#065F46;font-weight:700;">Verified Ed25519 signature! Activated ${esc(res.verified.tier)} tier for ${esc(res.verified.payload.org)}.</span>`;
        await refreshStatus();
        toast(`Activated ${res.verified.tier} license offline.`);
      } catch (err) {
        $("licenseFeedback").innerHTML = `<span style="color:var(--crimson);font-weight:600;">${esc(err.message)}</span>`;
      }
    });

    document.querySelectorAll("[data-gen-key]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const tier = btn.dataset.genKey;
        const resp = await fetch("/api/license/generate-sample", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ tier, organization: "Acme Corporate HQ" }),
        });
        const blob = await resp.blob();
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = `aiin_${tier.toLowerCase()}_license.key`;
        a.click();
        toast(`Downloaded signed Ed25519 ${tier} .key file.`);
      });
    });

    // Share Tab Events
    if ($("btnSavePublicUrl")) {
      $("btnSavePublicUrl").addEventListener("click", async () => {
        try {
          const val = $("livePublicBaseInput").value.trim();
          await api("/api/public-url", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ public_url: val }),
          });
          await refreshStatus();
          toast(val ? `Public live URL set to ${val}` : "Reset to automatic URL detection.");
        } catch (err) {
          toast(err.message, true);
        }
      });
    }
    $("btnCopyPortalUrl").addEventListener("click", () => {
      navigator.clipboard?.writeText($("sharePortalUrl").value);
      toast("Portal LAN URL copied.");
    });
    $("btnCopyOnboardUrl").addEventListener("click", () => {
      navigator.clipboard?.writeText($("shareOnboardUrl").value);
      toast("Onboarding LAN URL copied.");
    });
    $("btnCopyScriptSnippet").addEventListener("click", () => {
      navigator.clipboard?.writeText($("embedScriptSnippet").textContent);
      toast("1-line embed <script> snippet copied.");
    });
    $("btnCopyIframeSnippet").addEventListener("click", () => {
      navigator.clipboard?.writeText($("embedIframeSnippet").textContent);
      toast("Iframe embed snippet copied.");
    });
    $("btnTestFloatingBubble").addEventListener("click", () => {
      if (state.bubbleLoaded) {
        toast("Floating AIIN Crimson Bubble is already active in the bottom-right corner.");
        return;
      }
      const s = document.createElement("script");
      s.src = "/embed.js";
      s.dataset.aiinServer = window.location.origin;
      document.body.appendChild(s);
      state.bubbleLoaded = true;
      toast("Mounted floating AIIN Crimson Chat & Media Bubble (bottom-right)!");
    });

    $("shareDocsList").addEventListener("change", async (e) => {
      const cb = e.target.closest("[data-pub-doc]");
      if (!cb) return;
      await api(`/api/documents/${cb.dataset.pubDoc}/publish`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ published: cb.checked }),
      });
      toast("Updated document portal visibility.");
      refreshStatus();
    });

    $("shareGuidesList").addEventListener("change", async (e) => {
      const cb = e.target.closest("[data-pub-guide]");
      if (!cb) return;
      await api(`/api/studio/projects/${cb.dataset.pubGuide}/publish`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ published: cb.checked }),
      });
      toast("Updated visual guide portal visibility.");
      refreshStatus();
    });
  }

  // Boot
  document.addEventListener("DOMContentLoaded", async () => {
    bindEvents();
    await refreshStatus();
  });
})();
