/* ==========================================================================
   MARL Learn — Interactive Multi-View SPA Controller
   Connects HTML5/CSS3 frontend directly to Django REST APIs & MARL Engine.
   ========================================================================== */
(function () {
  "use strict";

  const USER = window.__INITIAL_USER__ || {};
  const CSRF = window.__CSRF_TOKEN__ || "";
  const container = document.getElementById("view-container");
  const topTitle = document.getElementById("topbar-title");
  const topSub = document.getElementById("topbar-sub");

  const VIEW_META = {
    overview: ["Student Overview", "Real-time multi-agent adaptive learning state"],
    learn: ["Adaptive Learning", "Subjects, worked examples, and policy-guided quizzes"],
    pods: ["Peer Collaboration Pods", "Coordinator-matched study groups earning cooperative rewards"],
    marl: ["MARL Agent Lab", "Inspect Q-table values, Bellman transitions, and run training episodes"],
    reports: ["Reports & Rewards", "Mastery analytics, evaluation ledger, and CSV export"],
    tutor: ["Tutor Console", "Classroom fairness index, roster, and weak-area interventions"],
    admin: ["Admin & System", "Database metrics, user roles, and live RL hyperparameters"],
    profile: ["Profile & Settings", "Customize learning style, target mastery, and account details"],
  };

  let currentView = "overview";
  let lastQuizExclude = [];
  let quizTimerStart = 0;
  let currentQuestion = null;
  let quizUsedHint = false;

  // ---- Utilities ----
  function esc(str) {
    return String(str ?? "").replace(/[&<>"']/g, s => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
    }[s]));
  }

  function toast(msg, tone = "default") {
    const host = document.getElementById("toast-container");
    const el = document.createElement("div");
    el.className = `toast ${tone}`;
    el.textContent = msg;
    host.appendChild(el);
    setTimeout(() => { el.style.opacity = "0"; setTimeout(() => el.remove(), 220); }, 3400);
  }

  async function api(url, opts = {}) {
    const headers = Object.assign({ "Content-Type": "application/json" }, opts.headers || {});
    if (opts.method && opts.method.toUpperCase() !== "GET") {
      headers["X-CSRFToken"] = CSRF;
    }
    const resp = await fetch(url, { credentials: "same-origin", ...opts, headers });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) throw new Error(data.error || `Request failed (${resp.status})`);
    return data;
  }

  function trendBadge(trend) {
    if (trend === "rising") return `<span class="badge badge-green">↗ Rising</span>`;
    if (trend === "dropping") return `<span class="badge badge-rose">↘ Needs support</span>`;
    return `<span class="badge badge-slate">→ Steady</span>`;
  }

  function diffBadge(d) {
    if (d === "easy") return `<span class="badge badge-sky">Foundation</span>`;
    if (d === "hard") return `<span class="badge badge-amber">Challenge</span>`;
    return `<span class="badge badge-teal">Applied</span>`;
  }

  function agentBadge(agent) {
    const map = {
      student: ["Student", "badge-slate"],
      tutor: ["Tutor", "badge-teal"],
      evaluator: ["Evaluator", "badge-green"],
      coordinator: ["Coordinator", "badge-sky"],
    };
    const [label, cls] = map[agent] || [agent, "badge-slate"];
    return `<span class="badge ${cls}">${esc(label)}</span>`;
  }

  function qHeatStyle(val) {
    if (val >= 1.2) return "background:#ccfbf1;color:#115e59;";
    if (val >= 0.4) return "background:#e6f4f1;color:#0f766e;";
    if (val > 0) return "background:#f0fdfa;color:#334155;";
    if (val < 0) return "background:#ffe4e6;color:#9f1239;";
    return "background:#f3f4f6;color:#6b7280;";
  }

  // ---- Init Shell ----
  function initShell() {
    document.getElementById("sidebar-avatar").textContent = USER.initials || "ST";
    document.getElementById("sidebar-avatar").style.background = USER.avatar_color || "#0F766E";
    document.getElementById("sidebar-name").textContent = USER.full_name || USER.username;
    document.getElementById("sidebar-role").textContent = USER.role || "student";

    if (USER.role === "tutor" || USER.role === "admin") {
      document.getElementById("nav-tutor").style.display = "flex";
    }
    if (USER.role === "admin") {
      document.getElementById("nav-admin").style.display = "flex";
    }

    document.querySelectorAll(".nav-item[data-view]").forEach(btn => {
      btn.addEventListener("click", () => {
        navigate(btn.dataset.view);
        closeSidebar();
      });
    });

    document.getElementById("mobile-menu-btn").addEventListener("click", () => {
      document.getElementById("sidebar").classList.add("open");
      document.getElementById("sidebar-backdrop").classList.add("open");
    });
    document.getElementById("sidebar-backdrop").addEventListener("click", closeSidebar);
    document.getElementById("btn-quick-quiz").addEventListener("click", () => openQuizModal({}));
    document.getElementById("quiz-close-btn").addEventListener("click", closeQuizModal);
    document.getElementById("quiz-modal").addEventListener("click", (e) => {
      if (e.target.id === "quiz-modal") closeQuizModal();
    });
  }

  function closeSidebar() {
    document.getElementById("sidebar").classList.remove("open");
    document.getElementById("sidebar-backdrop").classList.remove("open");
  }

  async function navigate(view) {
    currentView = view;
    document.querySelectorAll(".nav-item[data-view]").forEach(b => {
      b.classList.toggle("active", b.dataset.view === view);
    });
    const [t, s] = VIEW_META[view] || VIEW_META.overview;
    topTitle.textContent = t;
    topSub.textContent = s;
    container.innerHTML = `<div class="loading-skeleton">Loading ${esc(t)}…</div>`;
    try {
      if (view === "overview") await renderOverview();
      else if (view === "learn") await renderLearn();
      else if (view === "pods") await renderPods();
      else if (view === "marl") await renderMarlLab();
      else if (view === "reports") await renderReports();
      else if (view === "tutor") await renderTutorConsole();
      else if (view === "admin") await renderAdminPanel();
      else if (view === "profile") renderProfile();
    } catch (err) {
      container.innerHTML = `<div class="alert alert-error">${esc(err.message)}</div>`;
    }
  }

  // =========================================================================
  // 1. OVERVIEW DASHBOARD
  // =========================================================================
  async function renderOverview() {
    const d = await api("/api/dashboard/");
    document.getElementById("pill-algo").textContent = d.policy.algorithm;
    document.getElementById("pill-ep").textContent = `Ep ${d.policy.episode}`;

    const rec = d.primary_recommendation;
    const maxProb = Math.max(10, ...rec.q_values.map(q => q.probability));

    container.innerHTML = `
      <section class="hero-banner">
        <div>
          <div class="eyebrow">Level ${d.user.level} · ${d.user.xp_points} XP · ${d.user.streak_days}-day streak</div>
          <h1>Welcome back, ${esc(d.user.first_name)}.</h1>
          <p>
            Your Tutor Agent recommends <strong>${esc(rec.action_label)}</strong> in
            <strong>${esc(rec.subject_title)}</strong> (${rec.current_mastery}% mastery) to maximize your next learning reward.
          </p>
        </div>
        <div class="hero-actions">
          <button class="btn btn-primary" id="hero-start-rec">Start ${esc(rec.action_short)}</button>
          <button class="btn btn-secondary" id="hero-open-lab">Inspect Q-Policy</button>
        </div>
      </section>

      <section class="kpi-grid">
        <div class="kpi-card">
          <div class="kpi-label">Overall Mastery</div>
          <div class="kpi-value">${d.kpis.overall_mastery}%</div>
          <div class="kpi-foot">Target goal: <strong class="mono">${d.user.target_mastery}%</strong></div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Cumulative RL Reward</div>
          <div class="kpi-value">${d.kpis.total_reward >= 0 ? "+" : ""}${d.kpis.total_reward.toFixed(1)}</div>
          <div class="kpi-foot">${d.kpis.evaluations_completed} evaluated sessions</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Accuracy Rate</div>
          <div class="kpi-value">${d.kpis.avg_accuracy}%</div>
          <div class="kpi-foot">Engagement score: <strong class="mono">${d.kpis.avg_engagement}%</strong></div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Peer Pod Synergy</div>
          <div class="kpi-value">${d.kpis.pod_synergy}%</div>
          <div class="kpi-foot">Collaboration index: <strong class="mono">${d.kpis.avg_collaboration}%</strong></div>
        </div>
      </section>

      <section class="grid-2">
        <div class="card">
          <div class="card-header">
            <div>
              <div class="card-title">Session Performance & Reward Trajectory</div>
              <div class="card-sub">Live evaluation history driving Bellman updates</div>
            </div>
            <div class="badge badge-teal mono">α=${d.policy.alpha} · γ=${d.policy.gamma} · ε=${d.policy.epsilon}</div>
          </div>
          <div id="overview-chart"></div>
        </div>

        <div class="card">
          <div class="card-header">
            <div>
              <div class="card-title">Subject Mastery</div>
              <div class="card-sub">Click any subject to launch adaptive practice</div>
            </div>
          </div>
          <div>
            ${d.subjects.map(s => `
              <div class="progress-row" style="cursor:pointer;" data-launch-subj="${esc(s.code)}">
                <div class="progress-top">
                  <div>
                    <strong>${esc(s.title)}</strong>
                    <span class="muted text-xs" style="margin-left:6px;">${esc(s.code)}</span>
                  </div>
                  <div style="display:flex;align-items:center;gap:8px;">
                    ${trendBadge(s.trend)}
                    <strong class="mono">${s.mastery_score}%</strong>
                  </div>
                </div>
                <div class="progress-track">
                  <div class="progress-fill" style="width:${s.mastery_score}%;background:${esc(s.accent_color)};"></div>
                </div>
              </div>
            `).join("")}
          </div>
        </div>
      </section>

      <section class="grid-2">
        <div class="card">
          <div class="card-header">
            <div>
              <div class="card-title">Interpretable Tutor Agent Policy</div>
              <div class="card-sub">Exact Q-value distribution explaining why this next step was chosen</div>
            </div>
            <span class="badge badge-teal mono">${esc(rec.state_key)}</span>
          </div>
          <div class="rec-action-banner">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;">
              <div class="rec-action-title">${esc(rec.action_label)} · ${esc(rec.subject_code)}</div>
              <span class="badge badge-teal">${rec.confidence}% policy confidence</span>
            </div>
            <p class="rec-rationale">${esc(rec.rationale)}</p>
          </div>
          <div>
            ${rec.q_values.map(q => `
              <div class="qbar-row ${q.selected ? "selected" : ""}">
                <div><strong>${esc(q.label)}</strong></div>
                <div class="qbar-track">
                  <div class="qbar-fill" style="width:${Math.max(4, (q.probability / maxProb) * 100)}%;background:${q.selected ? "var(--teal)" : "#94A3B8"};"></div>
                </div>
                <div class="mono text-xs" style="text-align:right;">${q.q_value >= 0 ? "+" : ""}${q.q_value.toFixed(2)}</div>
              </div>
            `).join("")}
          </div>
          <div style="margin-top:16px;padding-top:14px;border-top:1px solid var(--border);">
            <div class="text-xs muted" style="margin-bottom:8px;font-weight:600;">PREPROCESSED FEATURE VECTOR (BLOCK 2)</div>
            <div class="feature-pills">
              <div class="feature-chip"><span>knowledge</span><strong>${rec.features.knowledge_norm}</strong></div>
              <div class="feature-chip"><span>accuracy</span><strong>${rec.features.accuracy_norm}</strong></div>
              <div class="feature-chip"><span>engagement</span><strong>${rec.features.engagement_norm}</strong></div>
              <div class="feature-chip"><span>pace</span><strong>${rec.features.speed_norm}</strong></div>
              <div class="feature-chip"><span>collab</span><strong>${rec.features.collaboration_norm}</strong></div>
              <div class="feature-chip"><span>hint_dep</span><strong>${rec.features.hint_dependency}</strong></div>
            </div>
          </div>
        </div>

        <div class="card">
          <div class="card-header">
            <div>
              <div class="card-title">Live Multi-Agent Feed</div>
              <div class="card-sub">Student · Tutor · Evaluator · Coordinator</div>
            </div>
          </div>
          <div class="agent-feed">
            ${d.agent_feed.map(msg => `
              <div class="feed-item">
                <div class="feed-top">
                  <div style="display:flex;align-items:center;gap:6px;">
                    ${agentBadge(msg.source_agent)}
                    <span class="muted">→</span>
                    <span class="feed-route">${esc(msg.target_agent)}</span>
                  </div>
                  <span class="mono text-xs muted">${esc(msg.subject)} · ${esc(msg.time)}</span>
                </div>
                <div class="feed-body">${esc(msg.summary)}</div>
              </div>
            `).join("")}
          </div>
        </div>
      </section>

      <section class="card">
        <div class="card-header">
          <div>
            <div class="card-title">Milestones & Badges</div>
            <div class="card-sub">Earned through consistent mastery, RL exploration, and peer collaboration</div>
          </div>
        </div>
        <div class="badges-grid">
          ${d.badges.map(b => `
            <div class="badge-tile ${b.earned ? "earned" : ""}">
              <span class="badge badge-${b.earned ? b.tone : "slate"}" style="margin-bottom:8px;">${b.earned ? "Unlocked" : "In Progress"}</span>
              <strong>${esc(b.title)}</strong>
              <span>${esc(b.detail)}</span>
            </div>
          `).join("")}
        </div>
      </section>
    `;

    window.MARLCharts.lineAreaChart(document.getElementById("overview-chart"), d.timeline, {
      valueKey: "score",
      labelKey: "label",
      minVal: 0,
      maxVal: 100,
      unit: "%",
      color: "#0F766E",
      title: "Session score trend",
    });

    document.getElementById("hero-start-rec").addEventListener("click", () => {
      if (rec.action === "trigger_peer_session") navigate("pods");
      else openQuizModal({ subject: rec.subject_code, difficulty: rec.difficulty });
    });
    document.getElementById("hero-open-lab").addEventListener("click", () => navigate("marl"));
    container.querySelectorAll("[data-launch-subj]").forEach(el => {
      el.addEventListener("click", () => openQuizModal({ subject: el.dataset.launchSubj }));
    });
  }

  // =========================================================================
  // 2. ADAPTIVE LEARNING & MODULES
  // =========================================================================
  async function renderLearn() {
    const data = await api("/api/subjects/");
    container.innerHTML = `
      <div class="card" style="margin-bottom:20px;">
        <div class="card-header" style="margin-bottom:0;">
          <div>
            <div class="card-title">Personalized Curriculum Explorer</div>
            <div class="card-sub">Browse worked examples or launch an adaptive quiz tailored by the Tutor Agent's Q-table</div>
          </div>
          <button class="btn btn-primary btn-sm" id="learn-random-quiz">Launch Recommended Quiz</button>
        </div>
      </div>
      ${data.subjects.map(s => `
        <section class="card subject-section">
          <div class="subject-head">
            <div>
              <div style="display:flex;align-items:center;gap:10px;margin-bottom:4px;">
                <span class="badge badge-teal mono">${esc(s.code)}</span>
                <h3 style="font-size:18px;">${esc(s.title)}</h3>
                ${trendBadge(s.trend)}
              </div>
              <p class="muted text-sm">${esc(s.description)}</p>
            </div>
            <div style="display:flex;align-items:center;gap:14px;">
              <div style="text-align:right;">
                <div class="text-xs muted">Mastery</div>
                <strong class="mono" style="font-size:17px;">${s.mastery_score}%</strong>
              </div>
              <button class="btn btn-secondary btn-sm" data-quiz-subj="${esc(s.code)}" data-quiz-diff="${esc(s.recommended_difficulty)}">
                Practice: ${esc(s.recommended_action)}
              </button>
            </div>
          </div>
          <div class="grid-3" style="margin-bottom:0;">
            ${s.modules.map(m => `
              <div class="module-card">
                <div style="display:flex;justify-content:space-between;align-items:center;">
                  ${diffBadge(m.difficulty)}
                  <span class="text-xs muted mono">${m.duration_minutes} min · ${m.question_count} Qs</span>
                </div>
                <h4>${esc(m.title)}</h4>
                <p class="text-sm muted">${esc(m.summary)}</p>
                <div class="concept-list">
                  ${m.key_concepts.map(c => `<span class="concept-tag">${esc(c)}</span>`).join("")}
                </div>
                ${m.worked_example ? `<div class="worked-box"><strong>Worked Example:</strong> ${esc(m.worked_example)}</div>` : ""}
                <button class="btn btn-primary btn-sm" style="margin-top:auto;" data-quiz-mod="${m.id}">Take Module Quiz</button>
              </div>
            `).join("")}
          </div>
        </section>
      `).join("")}
    `;

    document.getElementById("learn-random-quiz").addEventListener("click", () => openQuizModal({}));
    container.querySelectorAll("[data-quiz-subj]").forEach(btn => {
      btn.addEventListener("click", () => openQuizModal({ subject: btn.dataset.quizSubj, difficulty: btn.dataset.quizDiff }));
    });
    container.querySelectorAll("[data-quiz-mod]").forEach(btn => {
      btn.addEventListener("click", () => openQuizModal({ module_id: btn.dataset.quizMod }));
    });
  }

  // =========================================================================
  // 3. PEER COLLABORATION PODS
  // =========================================================================
  async function renderPods() {
    const data = await api("/api/pods/");
    container.innerHTML = `
      <div class="card" style="margin-bottom:20px;">
        <div class="card-header" style="margin-bottom:0;">
          <div>
            <div class="card-title">Multi-Agent Peer Collaboration Pods</div>
            <div class="card-sub">Posting a study insight awards cooperative MARL reward and updates the shared Tutor Q-table</div>
          </div>
          <button class="btn btn-secondary btn-sm" id="btn-rebalance-pods">Run Coordinator Rebalance</button>
        </div>
      </div>
      <div class="grid-even-2">
        ${data.pods.map(pod => `
          <div class="card">
            <div class="card-header">
              <div>
                <div class="eyebrow">${esc(pod.subject_code)} · ${esc(pod.topic_focus)}</div>
                <div class="card-title" style="font-size:17px;">${esc(pod.name)}</div>
              </div>
              <span class="badge badge-green mono">Synergy ${pod.synergy_score}%</span>
            </div>
            <p class="text-sm muted" style="background:var(--sky-soft);color:#075985;padding:9px 12px;border-radius:8px;">
              <strong>Coordinator Agent:</strong> ${esc(pod.coordinator_note)}
            </p>
            <div class="member-chips">
              ${pod.members.map(m => `
                <div class="member-chip">
                  <span class="avatar avatar-sm" style="background:${esc(m.color)};">${esc(m.initials)}</span>
                  <strong>${esc(m.name)}</strong>
                  <span class="badge badge-${m.pod_role === "mentor" ? "teal" : "slate"}">${esc(m.pod_role)}</span>
                </div>
              `).join("")}
            </div>
            <div class="pod-chat" id="pod-chat-${pod.id}">
              ${pod.messages.map(msg => `
                <div class="pod-msg ${msg.is_agent_tip ? "agent-tip" : ""}">
                  <div class="pod-msg-head">
                    <span>${esc(msg.sender_label)}</span>
                    <span class="muted mono">${esc(msg.created_at)}</span>
                  </div>
                  <div class="text-sm">${esc(msg.content)}</div>
                </div>
              `).join("")}
            </div>
            <form class="pod-compose" data-pod-form="${pod.id}">
              <input class="input" type="text" placeholder="Share an explanation, question, or example…" required />
              <button type="submit" class="btn btn-primary btn-sm">Send (+Reward)</button>
            </form>
          </div>
        `).join("")}
      </div>
    `;

    document.getElementById("btn-rebalance-pods").addEventListener("click", async () => {
      const res = await api("/api/pods/rebalance/", { method: "POST", body: "{}" });
      toast(res.note, "teal");
      renderPods();
    });

    container.querySelectorAll("[data-pod-form]").forEach(form => {
      form.addEventListener("submit", async (e) => {
        e.preventDefault();
        const input = form.querySelector("input");
        const content = input.value.trim();
        if (!content) return;
        const podId = form.dataset.podForm;
        const btn = form.querySelector("button");
        btn.disabled = true;
        try {
          const res = await api(`/api/pods/${podId}/message/`, {
            method: "POST",
            body: JSON.stringify({ content }),
          });
          toast(`Shared! +${res.reward.toFixed(2)} cooperative reward (+${res.xp_gained} XP)`, "teal");
          await renderPods();
        } catch (err) {
          toast(err.message, "rose");
          btn.disabled = false;
        }
      });
    });
  }

  // =========================================================================
  // 4. MARL AGENT LAB
  // =========================================================================
  async function renderMarlLab() {
    const d = await api("/api/marl/lab/");
    document.getElementById("pill-algo").textContent = d.config.algorithm;
    document.getElementById("pill-ep").textContent = `Ep ${d.config.current_episode}`;

    container.innerHTML = `
      <section class="kpi-grid">
        <div class="kpi-card">
          <div class="kpi-label">Active Algorithm</div>
          <div class="kpi-value" style="font-size:21px;">${esc(d.config.algorithm)}</div>
          <div class="kpi-foot mono">α=${d.config.alpha} · γ=${d.config.gamma}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Training Episodes</div>
          <div class="kpi-value">${d.config.current_episode}</div>
          <div class="kpi-foot">Exploration ε = <strong class="mono">${d.config.epsilon}</strong></div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Q-Table Cells Stored</div>
          <div class="kpi-value">${d.stats.q_cells}</div>
          <div class="kpi-foot">Persisted in SQL DB</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Transition Ledger</div>
          <div class="kpi-value">${d.stats.total_transitions}</div>
          <div class="kpi-foot">${d.stats.agent_messages} agent messages logged</div>
        </div>
      </section>

      <section class="grid-even-2">
        <div class="card">
          <div class="card-header">
            <div>
              <div class="card-title">Cooperative Multi-Agent Environment</div>
              <div class="card-sub">Live message flow across all four agents (Block 3)</div>
            </div>
          </div>
          ${window.MARLCharts.agentTopologySVG(d.stats)}
          <div style="display:flex;gap:10px;align-items:center;margin-top:16px;flex-wrap:wrap;">
            <select class="input" id="sim-episodes" style="width:150px;">
              <option value="10">10 Episodes</option>
              <option value="20" selected>20 Episodes</option>
              <option value="40">40 Episodes</option>
            </select>
            <select class="input" id="sim-subject" style="width:170px;">
              <option value="">All Subjects</option>
              <option value="ML">ML Only</option>
              <option value="MARL">MARL Only</option>
              <option value="DSA">DSA Only</option>
              <option value="DBMS">DBMS Only</option>
            </select>
            <button class="btn btn-primary" id="btn-run-sim">Run Training Simulation</button>
          </div>
        </div>

        <div class="card">
          <div class="card-header">
            <div>
              <div class="card-title">QMIX Reward Curve</div>
              <div class="card-sub">Recent episode rewards feeding Bellman updates</div>
            </div>
          </div>
          <div id="marl-curve-chart"></div>
        </div>
      </section>

      <section class="card" style="margin-bottom:20px;">
        <div class="card-header">
          <div>
            <div class="card-title">Live Q-Table Heatmap (Tutor Agent Policy)</div>
            <div class="card-sub">Learned expected returns Q(state, action) queried straight from SQL</div>
          </div>
        </div>
        <div class="table-wrap">
          <table class="data-table">
            <thead>
              <tr>
                <th>State Key</th>
                <th>Visits</th>
                ${d.actions_meta.map(a => `<th style="text-align:center;">${esc(a.short)}</th>`).join("")}
                <th>Best Policy</th>
              </tr>
            </thead>
            <tbody>
              ${d.q_matrix.map(row => `
                <tr>
                  <td class="mono text-xs"><strong>${esc(row.state_key)}</strong></td>
                  <td class="mono text-xs muted">${row.visits}</td>
                  ${d.actions_meta.map(a => {
                    const v = row.actions[a.key] ?? 0;
                    return `<td><div class="q-cell" style="${qHeatStyle(v)}">${v >= 0 ? "+" : ""}${v.toFixed(2)}</div></td>`;
                  }).join("")}
                  <td><span class="badge badge-teal">${esc((d.actions_meta.find(x => x.key === row.best_action) || {}).short || row.best_action)}</span></td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>
      </section>

      <section class="card">
        <div class="card-header">
          <div>
            <div class="card-title">Recent RL Transition Ledger (S, A, R, S', Q_tot)</div>
            <div class="card-sub">Auditable temporal-difference updates for interpretability</div>
          </div>
        </div>
        <div class="table-wrap">
          <table class="data-table">
            <thead>
              <tr>
                <th>Ep</th><th>Source</th><th>State</th><th>Action</th><th>Reward</th><th>Q Before → After</th><th>TD Error</th><th>Q_tot</th>
              </tr>
            </thead>
            <tbody>
              ${d.ledger.map(t => `
                <tr>
                  <td class="mono">#${t.episode}</td>
                  <td><span class="badge badge-${t.is_simulation ? "slate" : "teal"}">${esc(t.source)}</span></td>
                  <td class="mono text-xs">${esc(t.state_key)}</td>
                  <td>${esc(t.action)}</td>
                  <td class="mono" style="color:${t.reward >= 0 ? "var(--green)" : "var(--rose)"};font-weight:600;">${t.reward >= 0 ? "+" : ""}${t.reward.toFixed(2)}</td>
                  <td class="mono text-xs">${t.q_before.toFixed(2)} → <strong>${t.q_after.toFixed(2)}</strong></td>
                  <td class="mono text-xs">${t.td_error >= 0 ? "+" : ""}${t.td_error.toFixed(2)}</td>
                  <td class="mono text-xs">${t.q_total_mix.toFixed(2)}</td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>
      </section>
    `;

    window.MARLCharts.lineAreaChart(document.getElementById("marl-curve-chart"), d.curve, {
      valueKey: "reward",
      labelKey: "episode",
      decimals: 1,
      color: "#0369A1",
      title: "RL Reward Curve",
    });

    document.getElementById("btn-run-sim").addEventListener("click", async (e) => {
      const btn = e.currentTarget;
      btn.disabled = true;
      btn.textContent = "Training agents…";
      try {
        const res = await api("/api/marl/simulate/", {
          method: "POST",
          body: JSON.stringify({
            episodes: parseInt(document.getElementById("sim-episodes").value, 10),
            subject_code: document.getElementById("sim-subject").value,
          }),
        });
        toast(`Completed ${res.episodes_run} episodes · Avg reward ${res.avg_reward >= 0 ? "+" : ""}${res.avg_reward}`, "teal");
        await renderMarlLab();
      } catch (err) {
        toast(err.message, "rose");
        btn.disabled = false;
        btn.textContent = "Run Training Simulation";
      }
    });
  }

  // =========================================================================
  // 5. REPORTS & REWARDS
  // =========================================================================
  async function renderReports() {
    const d = await api("/api/reports/");
    container.innerHTML = `
      <div class="card" style="margin-bottom:20px;">
        <div class="card-header">
          <div>
            <div class="card-title">Subject Analytics Summary</div>
            <div class="card-sub">Full performance, pacing, accuracy, and collaboration metrics</div>
          </div>
          <a href="/api/reports/export/" class="btn btn-primary btn-sm">Download CSV Report</a>
        </div>
        <div class="table-wrap">
          <table class="data-table">
            <thead>
              <tr><th>Subject</th><th>Mastery</th><th>Accuracy</th><th>Engagement</th><th>Collaboration</th><th>Attempts</th><th>Avg Pace</th><th>Trend</th></tr>
            </thead>
            <tbody>
              ${d.mastery_summary.map(m => `
                <tr>
                  <td><strong>${esc(m.title)}</strong> <span class="muted text-xs mono">${esc(m.code)}</span></td>
                  <td class="mono"><strong>${m.mastery}%</strong></td>
                  <td class="mono">${m.accuracy}%</td>
                  <td class="mono">${m.engagement}%</td>
                  <td class="mono">${m.collaboration}%</td>
                  <td class="mono">${m.correct}/${m.attempts}</td>
                  <td class="mono">${m.avg_seconds}s</td>
                  <td>${trendBadge(m.trend)}</td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <div>
            <div class="card-title">Evaluator Agent Feedback History</div>
            <div class="card-sub">Every recorded score, reward signal, and next recommended action</div>
          </div>
        </div>
        <div class="table-wrap">
          <table class="data-table">
            <thead>
              <tr><th>Date</th><th>Subject</th><th>Module</th><th>Score</th><th>Reward</th><th>Next Action</th><th>Feedback</th></tr>
            </thead>
            <tbody>
              ${d.evaluations.map(e => `
                <tr>
                  <td class="mono text-xs muted">${esc(e.date)}</td>
                  <td><span class="badge badge-slate mono">${esc(e.subject)}</span></td>
                  <td><strong>${esc(e.module)}</strong></td>
                  <td class="mono">${e.score_pct}%</td>
                  <td class="mono" style="color:${e.reward >= 0 ? "var(--green)" : "var(--rose)"};font-weight:600;">${e.reward >= 0 ? "+" : ""}${e.reward.toFixed(2)}</td>
                  <td><span class="badge badge-teal">${esc(e.recommended_action)}</span></td>
                  <td class="text-sm muted" style="max-width:300px;">${esc(e.feedback)}</td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>
      </div>
    `;
  }

  // =========================================================================
  // 6. TUTOR CONSOLE
  // =========================================================================
  async function renderTutorConsole() {
    const d = await api("/api/tutor/overview/");
    container.innerHTML = `
      <section class="kpi-grid">
        <div class="kpi-card"><div class="kpi-label">Class Average Mastery</div><div class="kpi-value">${d.class_avg_mastery}%</div><div class="kpi-foot">${d.student_count} active learners</div></div>
        <div class="kpi-card"><div class="kpi-label">Fairness Index</div><div class="kpi-value">${d.fairness_index}%</div><div class="kpi-foot">Coordinator dispersion score</div></div>
        <div class="kpi-card"><div class="kpi-label">Active Alerts</div><div class="kpi-value">${d.alert_count}</div><div class="kpi-foot">Learners below 55% in a subject</div></div>
        <div class="kpi-card"><div class="kpi-label">Tracked Subjects</div><div class="kpi-value">${d.subject_stats.length}</div><div class="kpi-foot">Curriculum coverage</div></div>
      </section>

      <div class="grid-2">
        <div class="card">
          <div class="card-header"><div><div class="card-title">Student Roster & Policy Status</div><div class="card-sub">Live learner progress across all subjects</div></div></div>
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr><th>Student</th><th>Avg Mastery</th><th>Engagement</th><th>Weakest</th><th>XP</th><th>Status</th></tr></thead>
              <tbody>
                ${d.roster.map(s => `
                  <tr>
                    <td><div style="display:flex;align-items:center;gap:9px;"><span class="avatar avatar-sm" style="background:${esc(s.color)};">${esc(s.initials)}</span><strong>${esc(s.name)}</strong></div></td>
                    <td class="mono"><strong>${s.avg_mastery}%</strong></td>
                    <td class="mono">${s.avg_engagement}%</td>
                    <td class="mono text-xs">${esc(s.weakest_subject)} (${s.weakest_score}%)</td>
                    <td class="mono">${s.xp_points}</td>
                    <td><span class="badge badge-${s.status === "Thriving" ? "green" : (s.status === "Needs Support" ? "rose" : "teal")}">${esc(s.status)}</span></td>
                  </tr>
                `).join("")}
              </tbody>
            </table>
          </div>
        </div>

        <div class="card">
          <div class="card-header"><div><div class="card-title">Intervention Alerts</div><div class="card-sub">Evaluator-flagged weak areas</div></div></div>
          ${d.alerts.length ? d.alerts.map(a => `
            <div class="feed-item" style="margin-bottom:10px;background:#fff1f2;border-color:#fecdd3;">
              <div class="feed-top"><strong>${esc(a.student)}</strong><span class="badge badge-rose mono">${esc(a.subject)} · ${a.mastery}%</span></div>
              <div class="feed-body">Suggested intervention: <strong>${esc(a.suggested_action)}</strong></div>
            </div>
          `).join("") : `<div class="muted text-sm">All students are currently above threshold.</div>`}
        </div>
      </div>

      <div class="card">
        <div class="card-header"><div><div class="card-title">Subject Cohort Averages</div></div></div>
        <div class="grid-even-2" style="margin-bottom:0;">
          ${d.subject_stats.map(s => `
            <div class="progress-row">
              <div class="progress-top"><strong>${esc(s.title)} (${esc(s.code)})</strong><span class="mono text-xs">M ${s.avg_mastery}% · E ${s.avg_engagement}% · C ${s.avg_collaboration}%</span></div>
              <div class="progress-track"><div class="progress-fill" style="width:${s.avg_mastery}%;background:var(--teal);"></div></div>
            </div>
          `).join("")}
        </div>
      </div>
    `;
  }

  // =========================================================================
  // 7. ADMIN MONITORING & HYPERPARAMETERS
  // =========================================================================
  async function renderAdminPanel() {
    const d = await api("/api/admin/overview/");
    container.innerHTML = `
      <section class="kpi-grid">
        <div class="kpi-card"><div class="kpi-label">Database Engine</div><div class="kpi-value" style="font-size:22px;">${esc(d.system.database_engine)}</div><div class="kpi-foot">${d.system.total_interactions} interaction logs</div></div>
        <div class="kpi-card"><div class="kpi-label">Total Users</div><div class="kpi-value">${d.system.total_users}</div><div class="kpi-foot">${d.system.pod_count} peer pods active</div></div>
        <div class="kpi-card"><div class="kpi-label">Curriculum Items</div><div class="kpi-value">${d.system.total_modules}</div><div class="kpi-foot">${d.system.total_questions} adaptive quiz questions</div></div>
        <div class="kpi-card"><div class="kpi-label">Q-Table / Ledger</div><div class="kpi-value">${d.system.q_table_entries}</div><div class="kpi-foot">${d.system.total_transitions} recorded transitions</div></div>
      </section>

      <div class="grid-2">
        <div class="card">
          <div class="card-header"><div><div class="card-title">User & Role Management</div><div class="card-sub">Role-based access control across students, tutors, and admins</div></div></div>
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr><th>User</th><th>Email</th><th>Role</th><th>XP</th><th>Status</th></tr></thead>
              <tbody>
                ${d.users.map(u => `
                  <tr>
                    <td><strong>${esc(u.full_name)}</strong> <span class="muted text-xs mono">@${esc(u.username)}</span></td>
                    <td class="text-xs muted">${esc(u.email)}</td>
                    <td>
                      <select class="input" style="padding:4px 8px;width:110px;font-size:12px;" data-role-user="${u.id}">
                        <option value="student" ${u.role === "student" ? "selected" : ""}>student</option>
                        <option value="tutor" ${u.role === "tutor" ? "selected" : ""}>tutor</option>
                        <option value="admin" ${u.role === "admin" ? "selected" : ""}>admin</option>
                      </select>
                    </td>
                    <td class="mono">${u.xp_points}</td>
                    <td><span class="badge badge-${u.is_active ? "green" : "rose"}">${u.is_active ? "Active" : "Paused"}</span></td>
                  </tr>
                `).join("")}
              </tbody>
            </table>
          </div>
        </div>

        <div class="card">
          <div class="card-header"><div><div class="card-title">Live MARL Hyperparameters</div><div class="card-sub">Changes take effect immediately on the next quiz or simulation</div></div></div>
          <form id="admin-config-form">
            <div class="form-row">
              <label for="cfg-algo">Active Algorithm</label>
              <select id="cfg-algo">
                ${["QMIX-MARL", "IQL-Q", "MADDPG-Lite", "MAPPO-Coop"].map(a => `<option value="${a}" ${d.config.active_algorithm === a ? "selected" : ""}>${a}</option>`).join("")}
              </select>
            </div>
            <div class="form-grid-2">
              <div class="form-row"><label for="cfg-alpha">Learning Rate (α)</label><input id="cfg-alpha" type="number" step="0.01" min="0.01" max="0.95" value="${d.config.learning_rate_alpha}" /></div>
              <div class="form-row"><label for="cfg-gamma">Discount Factor (γ)</label><input id="cfg-gamma" type="number" step="0.01" min="0.1" max="0.99" value="${d.config.discount_factor_gamma}" /></div>
            </div>
            <div class="form-grid-2">
              <div class="form-row"><label for="cfg-eps">Exploration (ε)</label><input id="cfg-eps" type="number" step="0.01" min="0.01" max="0.90" value="${d.config.exploration_epsilon}" /></div>
              <div class="form-row"><label for="cfg-collab">Collab Bonus</label><input id="cfg-collab" type="number" step="0.05" min="0" max="2.5" value="${d.config.collab_bonus}" /></div>
            </div>
            <div class="form-row"><label for="cfg-fair">Coordinator Fairness Weight</label><input id="cfg-fair" type="number" step="0.05" min="0" max="1" value="${d.config.fairness_weight}" /></div>
            <button type="submit" class="btn btn-primary btn-full">Save Hyperparameters</button>
          </form>
        </div>
      </div>
    `;

    document.getElementById("admin-config-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await api("/api/admin/config/", {
          method: "POST",
          body: JSON.stringify({
            active_algorithm: document.getElementById("cfg-algo").value,
            learning_rate_alpha: parseFloat(document.getElementById("cfg-alpha").value),
            discount_factor_gamma: parseFloat(document.getElementById("cfg-gamma").value),
            exploration_epsilon: parseFloat(document.getElementById("cfg-eps").value),
            collab_bonus: parseFloat(document.getElementById("cfg-collab").value),
            fairness_weight: parseFloat(document.getElementById("cfg-fair").value),
          }),
        });
        toast("MARL hyperparameters updated live!", "teal");
      } catch (err) { toast(err.message, "rose"); }
    });

    container.querySelectorAll("[data-role-user]").forEach(sel => {
      sel.addEventListener("change", async () => {
        try {
          await api(`/api/admin/users/${sel.dataset.roleUser}/role/`, {
            method: "POST",
            body: JSON.stringify({ role: sel.value }),
          });
          toast(`Updated role to ${sel.value}`, "teal");
        } catch (err) { toast(err.message, "rose"); }
      });
    });
  }

  // =========================================================================
  // 8. PROFILE & SETTINGS
  // =========================================================================
  function renderProfile() {
    container.innerHTML = `
      <div class="card" style="max-width:680px;">
        <div class="card-header">
          <div>
            <div class="card-title">Learner Profile & Preferences</div>
            <div class="card-sub">Used by the Student Agent to personalize recommendations</div>
          </div>
          <span class="badge badge-teal">${esc(USER.role)}</span>
        </div>
        <form id="profile-form">
          <div class="form-grid-2">
            <div class="form-row"><label for="prof-name">Full Name</label><input id="prof-name" type="text" value="${esc(USER.full_name)}" /></div>
            <div class="form-row"><label for="prof-target">Target Mastery (%)</label><input id="prof-target" type="number" min="50" max="100" value="${USER.target_mastery || 85}" /></div>
          </div>
          <div class="form-grid-2">
            <div class="form-row"><label for="prof-dept">Department</label><input id="prof-dept" type="text" value="${esc(USER.department || "")}" /></div>
            <div class="form-row"><label for="prof-sem">Semester</label><input id="prof-sem" type="text" value="${esc(USER.semester || "")}" /></div>
          </div>
          <div class="form-row">
            <label for="prof-style">Learning Style</label>
            <select id="prof-style">
              <option value="practice" ${USER.learning_style === "practice" ? "selected" : ""}>Hands-on Practice</option>
              <option value="visual" ${USER.learning_style === "visual" ? "selected" : ""}>Visual & Worked Examples</option>
              <option value="collaborative" ${USER.learning_style === "collaborative" ? "selected" : ""}>Peer Collaborative</option>
              <option value="theoretical" ${USER.learning_style === "theoretical" ? "selected" : ""}>Conceptual & Theoretical</option>
            </select>
          </div>
          <div class="form-row"><label for="prof-bio">Bio</label><textarea id="prof-bio" rows="3">${esc(USER.bio || "")}</textarea></div>
          <button type="submit" class="btn btn-primary">Save Profile</button>
        </form>
      </div>
    `;
    document.getElementById("profile-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        const res = await api("/api/profile/", {
          method: "POST",
          body: JSON.stringify({
            full_name: document.getElementById("prof-name").value,
            target_mastery: parseInt(document.getElementById("prof-target").value, 10),
            department: document.getElementById("prof-dept").value,
            semester: document.getElementById("prof-sem").value,
            learning_style: document.getElementById("prof-style").value,
            bio: document.getElementById("prof-bio").value,
          }),
        });
        Object.assign(USER, res.user);
        document.getElementById("sidebar-name").textContent = USER.full_name;
        document.getElementById("sidebar-avatar").textContent = USER.initials;
        toast("Profile saved!", "teal");
      } catch (err) { toast(err.message, "rose"); }
    });
  }

  // =========================================================================
  // ADAPTIVE QUIZ MODAL (Live MARL Step!)
  // =========================================================================
  async function openQuizModal(params) {
    const modal = document.getElementById("quiz-modal");
    const body = document.getElementById("quiz-body");
    modal.hidden = false;
    body.innerHTML = `<div class="loading-skeleton">Selecting optimal question via Tutor Agent…</div>`;

    const qs = new URLSearchParams();
    if (params.subject) qs.set("subject", params.subject);
    if (params.difficulty) qs.set("difficulty", params.difficulty);
    if (params.module_id) qs.set("module_id", params.module_id);
    if (lastQuizExclude.length) qs.set("exclude", lastQuizExclude.slice(-6).join(","));

    try {
      const data = await api(`/api/quiz/next/?${qs.toString()}`);
      currentQuestion = data.question;
      lastQuizExclude.push(currentQuestion.id);
      quizUsedHint = false;
      quizTimerStart = performance.now();

      document.getElementById("quiz-subject-tag").textContent = `${currentQuestion.subject_code} · ${currentQuestion.difficulty.toUpperCase()} · +${currentQuestion.points} XP`;
      document.getElementById("quiz-modal-title").textContent = currentQuestion.module_title;

      body.innerHTML = `
        <div class="quiz-prompt">${esc(currentQuestion.prompt)}</div>
        <div class="quiz-options" id="quiz-options">
          ${currentQuestion.options.map((opt, idx) => `
            <button type="button" class="quiz-opt" data-opt-idx="${idx}">
              <span class="opt-letter">${String.fromCharCode(65 + idx)}</span>
              <span>${esc(opt)}</span>
            </button>
          `).join("")}
        </div>
        <div id="hint-slot"></div>
        <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;">
          <button type="button" class="btn btn-ghost btn-sm" id="btn-show-hint">Need a Hint?</button>
          <span class="text-xs muted mono">Evaluator tracks accuracy & pacing</span>
        </div>
        <div id="quiz-feedback-slot"></div>
      `;

      document.getElementById("btn-show-hint").addEventListener("click", () => {
        quizUsedHint = true;
        document.getElementById("hint-slot").innerHTML = `
          <div class="worked-box" style="margin-bottom:12px;">
            <strong>Tutor Hint (−0.35 reward penalty):</strong> ${esc(currentQuestion.hint_text || currentQuestion.worked_example)}
          </div>
        `;
        document.getElementById("btn-show-hint").disabled = true;
      });

      body.querySelectorAll(".quiz-opt").forEach(btn => {
        btn.addEventListener("click", () => submitQuizAnswer(parseInt(btn.dataset.optIdx, 10)));
      });
    } catch (err) {
      body.innerHTML = `<div class="alert alert-error">${esc(err.message)}</div>`;
    }
  }

  async function submitQuizAnswer(selectedIndex) {
    const body = document.getElementById("quiz-body");
    const elapsed = (performance.now() - quizTimerStart) / 1000;
    const buttons = body.querySelectorAll(".quiz-opt");
    buttons.forEach(b => (b.disabled = true));

    try {
      const res = await api("/api/quiz/submit/", {
        method: "POST",
        body: JSON.stringify({
          question_id: currentQuestion.id,
          selected_index: selectedIndex,
          response_time_seconds: elapsed,
          used_hint: quizUsedHint,
        }),
      });

      buttons.forEach((b, i) => {
        if (i === res.correct_index) b.classList.add("correct");
        else if (i === selectedIndex && !res.is_correct) b.classList.add("wrong");
      });

      document.getElementById("pill-ep").textContent = `Ep ${res.episode_number}`;
      const slot = document.getElementById("quiz-feedback-slot");
      slot.innerHTML = `
        <div class="quiz-result-box ${res.is_correct ? "correct" : "wrong"}">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;margin-bottom:6px;">
            <strong>${res.is_correct ? "Correct! Great reasoning." : "Not quite — let's review."}</strong>
            <span class="badge badge-${res.reward >= 0 ? "green" : "rose"} mono">R = ${res.reward >= 0 ? "+" : ""}${res.reward.toFixed(2)}</span>
          </div>
          <p class="text-sm" style="color:var(--ink-2);">${esc(res.explanation)}</p>
          <div class="reward-grid">
            <div class="reward-stat"><span>Mastery Change</span><strong>${res.mastery_before}% → ${res.mastery_after}%</strong></div>
            <div class="reward-stat"><span>Q-Value Update</span><strong>${res.q_before.toFixed(2)} → ${res.q_after.toFixed(2)}</strong></div>
            <div class="reward-stat"><span>XP Earned</span><strong>+${res.xp_gained} XP</strong></div>
          </div>
          <div class="text-xs muted" style="margin-top:10px;">
            <strong>Next Tutor Action:</strong> ${esc(res.next_recommendation.action_label)} (${res.next_recommendation.confidence}% confidence) · QMIX Q_tot = ${res.q_total_mix.toFixed(3)}
          </div>
          <div style="display:flex;gap:10px;margin-top:14px;">
            <button class="btn btn-primary btn-sm" id="btn-next-q">Next Adaptive Question</button>
            <button class="btn btn-secondary btn-sm" id="btn-finish-q">Done & Refresh Dashboard</button>
          </div>
        </div>
      `;

      document.getElementById("btn-next-q").addEventListener("click", () => {
        openQuizModal({ subject: currentQuestion.subject_code, difficulty: res.next_recommendation.difficulty });
      });
      document.getElementById("btn-finish-q").addEventListener("click", () => {
        closeQuizModal();
        navigate(currentView);
      });
      toast(`MARL updated! Reward ${res.reward >= 0 ? "+" : ""}${res.reward.toFixed(2)}`, res.is_correct ? "teal" : "default");
    } catch (err) {
      toast(err.message, "rose");
      buttons.forEach(b => (b.disabled = false));
    }
  }

  function closeQuizModal() {
    document.getElementById("quiz-modal").hidden = true;
    currentQuestion = null;
  }

  initShell();
  navigate("overview");
})();
