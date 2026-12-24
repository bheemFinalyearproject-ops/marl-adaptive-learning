/* Pure SVG chart renderers — crisp on all DPIs, zero external CDN dependencies */
window.MARLCharts = (function () {
  function esc(str) {
    return String(str ?? "").replace(/[&<>"']/g, s => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
    }[s]));
  }

  function lineAreaChart(container, points, opts = {}) {
    if (!container) return;
    const width = opts.width || 620;
    const height = opts.height || 220;
    const padL = 42, padR = 16, padT = 16, padB = 30;
    const innerW = width - padL - padR;
    const innerH = height - padT - padB;
    const color = opts.color || "#0F766E";
    const key = opts.valueKey || "score";
    const labelKey = opts.labelKey || "label";
    const unit = opts.unit || "";

    if (!points || !points.length) {
      container.innerHTML = `<div class="muted text-sm" style="padding:40px 0;text-align:center;">No session data yet — complete an adaptive quiz to plot your trajectory.</div>`;
      return;
    }

    const vals = points.map(p => Number(p[key] ?? 0));
    let minV = opts.minVal !== undefined ? opts.minVal : Math.min(...vals);
    let maxV = opts.maxVal !== undefined ? opts.maxVal : Math.max(...vals);
    if (maxV - minV < 1) { maxV += 1; minV = Math.max(0, minV - 1); }

    const xOf = (i) => padL + (points.length === 1 ? innerW / 2 : (i / (points.length - 1)) * innerW);
    const yOf = (v) => padT + innerH - ((v - minV) / (maxV - minV)) * innerH;

    const coords = points.map((p, i) => [xOf(i), yOf(Number(p[key] ?? 0)), p]);
    const linePath = coords.map((c, i) => `${i === 0 ? "M" : "L"}${c[0].toFixed(1)},${c[1].toFixed(1)}`).join(" ");
    const areaPath = `${linePath} L${coords[coords.length - 1][0].toFixed(1)},${(padT + innerH).toFixed(1)} L${coords[0][0].toFixed(1)},${(padT + innerH).toFixed(1)} Z`;

    const gridLines = [0, 0.25, 0.5, 0.75, 1].map(t => {
      const y = padT + innerH * (1 - t);
      const val = minV + (maxV - minV) * t;
      return `
        <line x1="${padL}" y1="${y.toFixed(1)}" x2="${width - padR}" y2="${y.toFixed(1)}" stroke="#E5E7EB" stroke-width="1"/>
        <text x="${padL - 8}" y="${(y + 4).toFixed(1)}" text-anchor="end" font-family="JetBrains Mono, monospace" font-size="10.5" fill="#6B7280">${val.toFixed(opts.decimals ?? 0)}${unit}</text>
      `;
    }).join("");

    const step = Math.max(1, Math.ceil(points.length / 7));
    const xLabels = coords.map((c, i) => {
      const isLast = i === coords.length - 1;
      if (!isLast && (i % step !== 0 || (coords.length - 1 - i) < Math.max(2, step * 0.65))) return "";
      return `<text x="${c[0].toFixed(1)}" y="${height - 8}" text-anchor="middle" font-family="Inter, sans-serif" font-size="10.5" fill="#6B7280">${esc(c[2][labelKey])}</text>`;
    }).join("");

    const dots = coords.map(c => `
      <circle cx="${c[0].toFixed(1)}" cy="${c[1].toFixed(1)}" r="4" fill="#FFFFFF" stroke="${color}" stroke-width="2.2">
        <title>${esc(c[2][labelKey])}: ${Number(c[2][key]).toFixed(opts.decimals ?? 1)}${unit}</title>
      </circle>
    `).join("");

    const gid = `grad_${Math.random().toString(36).slice(2, 8)}`;
    container.innerHTML = `
      <svg viewBox="0 0 ${width} ${height}" width="100%" style="display:block;overflow:visible;" role="img" aria-label="${esc(opts.title || 'Trend chart')}">
        <defs>
          <linearGradient id="${gid}" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="${color}" stop-opacity="0.18"/>
            <stop offset="100%" stop-color="${color}" stop-opacity="0.01"/>
          </linearGradient>
        </defs>
        ${gridLines}
        <path d="${areaPath}" fill="url(#${gid})"/>
        <path d="${linePath}" fill="none" stroke="${color}" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round"/>
        ${dots}
        ${xLabels}
      </svg>
    `;
  }

  function agentTopologySVG(stats) {
    return `
      <svg viewBox="0 0 540 210" width="100%" style="display:block;" role="img" aria-label="Multi-Agent Environment Communication Graph">
        <defs>
          <marker id="topoArrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 1 L 10 5 L 0 9 z" fill="#0F766E" opacity="0.7"/>
          </marker>
        </defs>
        <rect x="8" y="8" width="524" height="194" rx="14" fill="#F9FAFB" stroke="#E5E7EB"/>
        <!-- Edges -->
        <line x1="150" y1="62" x2="235" y2="62" stroke="#0F766E" stroke-opacity="0.55" stroke-width="2" marker-end="url(#topoArrow)"/>
        <line x1="365" y1="62" x2="405" y2="122" stroke="#0F766E" stroke-opacity="0.55" stroke-width="2" marker-end="url(#topoArrow)"/>
        <line x1="325" y1="150" x2="155" y2="150" stroke="#0369A1" stroke-opacity="0.55" stroke-width="2" marker-end="url(#topoArrow)"/>
        <line x1="88" y1="122" x2="88" y2="90" stroke="#0369A1" stroke-opacity="0.55" stroke-width="2" marker-end="url(#topoArrow)"/>
        <line x1="150" y1="78" x2="328" y2="132" stroke="#64748B" stroke-opacity="0.35" stroke-dasharray="4 4" stroke-width="1.5"/>

        <text x="192" y="54" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="10" fill="#475569">state sₜ</text>
        <text x="415" y="96" font-family="JetBrains Mono, monospace" font-size="10" fill="#0F766E">reward rₜ</text>
        <text x="240" y="168" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="10" fill="#0369A1">Q_tot & fairness</text>
        <text x="78" y="108" text-anchor="end" font-family="JetBrains Mono, monospace" font-size="10" fill="#0369A1">adapt</text>

        <!-- Student Agent -->
        <rect x="26" y="34" width="124" height="56" rx="11" fill="#FFFFFF" stroke="#CBD5E1"/>
        <text x="88" y="58" text-anchor="middle" font-family="Plus Jakarta Sans, sans-serif" font-size="12.5" font-weight="700" fill="#111827">Student Agent</text>
        <text x="88" y="75" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="10.5" fill="#64748B">${stats.interactions ?? 0} logs</text>

        <!-- Evaluator Agent -->
        <rect x="242" y="34" width="136" height="56" rx="11" fill="#E6F4F1" stroke="#99D6CE"/>
        <text x="310" y="58" text-anchor="middle" font-family="Plus Jakarta Sans, sans-serif" font-size="12.5" font-weight="700" fill="#0F766E">Evaluator Agent</text>
        <text x="310" y="75" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="10.5" fill="#115E59">${stats.total_transitions ?? 0} rewards</text>

        <!-- Tutor Agent -->
        <rect x="330" y="122" width="170" height="56" rx="11" fill="#FFFFFF" stroke="#CBD5E1"/>
        <text x="415" y="146" text-anchor="middle" font-family="Plus Jakarta Sans, sans-serif" font-size="12.5" font-weight="700" fill="#111827">Tutor Agent (Q-Policy)</text>
        <text x="415" y="163" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="10.5" fill="#64748B">${stats.q_cells ?? 0} Q-table cells</text>

        <!-- Coordinator Agent -->
        <rect x="26" y="122" width="130" height="56" rx="11" fill="#E0F2FE" stroke="#BAE6FD"/>
        <text x="91" y="146" text-anchor="middle" font-family="Plus Jakarta Sans, sans-serif" font-size="12.5" font-weight="700" fill="#0369A1">Coordinator</text>
        <text x="91" y="163" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="10.5" fill="#075985">${stats.agent_messages ?? 0} messages</text>
      </svg>
    `;
  }

  return { lineAreaChart, agentTopologySVG };
})();
