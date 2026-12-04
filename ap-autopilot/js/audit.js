import { escapeHtml, formatDateTime } from "./utils.js";

const container = document.getElementById("audit-timeline");

const OUTCOME_BADGE = {
  ok: "badge--auto_approved",
  warning: "badge--flagged",
  fail: "badge--rejected"
};

function renderAudit(data) {
  if (!container) return;
  const { decision, audit = [] } = data;

  const sorted = [...audit].sort(
    (a, b) => new Date(a.timestamp).getTime() - new Date(b.timestamp).getTime()
  );

  const who = decision?.reviewer
    ? `${decision.reviewer} (${decision.decided_by || "human"})`
    : decision?.decided_by || "system";

  const why = decision?.comment
    ? decision.comment
    : decision?.reasons?.length
      ? decision.reasons.map((r) => r.detail || r.code).join("; ")
      : "Passed all automated checks";

  const rows = sorted.length
    ? sorted
        .map((entry) => {
          const cls = OUTCOME_BADGE[entry.outcome] || "badge--processing";
          return `
            <li class="audit-item">
              <div class="audit-item__header">
                <strong style="text-transform:uppercase; font-size:0.75rem; letter-spacing:0.04em;">${escapeHtml(entry.step)}</strong>
                <span class="badge ${cls}">${escapeHtml(entry.outcome)}</span>
                <span style="color:var(--text-secondary); font-size:0.8125rem; margin-left:auto;">
                  ${escapeHtml(formatDateTime(entry.timestamp))}
                </span>
              </div>
              <div style="font-size:0.875rem; margin-top:4px;">${escapeHtml(entry.detail)}</div>
            </li>
          `;
        })
        .join("")
    : `<p style="color:var(--text-secondary); margin:0;">No audit entries recorded yet.</p>`;

  container.innerHTML = `
    <h2 style="margin:0 0 12px; font-size:1rem;">Audit Trail</h2>
    <div class="empty-doc-note" style="margin-bottom:14px;">
      <strong>Decision:</strong> ${escapeHtml(decision?.status || "processing")} ·
      <strong>Decided by:</strong> ${escapeHtml(who)} ·
      <strong>Why:</strong> ${escapeHtml(why)}
    </div>
    <ol class="audit-list">${rows}</ol>
  `;
}

document.addEventListener("case:loaded", (e) => renderAudit(e.detail));