export const REASON_LABELS = {
  QTY_MISMATCH: "Quantity mismatch",
  PRICE_MISMATCH: "Price mismatch",
  DUPLICATE_INVOICE: "Possible duplicate",
  UNKNOWN_VENDOR: "Unknown vendor",
  BANK_CHANGE: "Bank account changed",
  UNUSUAL_AMOUNT: "Unusual amount",
  UNREADABLE: "Unreadable file"
};

const KNOWN_STATUSES = new Set([
  "processing",
  "auto_approved",
  "flagged",
  "approved",
  "rejected",
  "paid_simulated"
]);

export function escapeHtml(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

// Only allow known status values into a CSS class name.
export function statusClass(status) {
  return KNOWN_STATUSES.has(status) ? status : "processing";
}

export function formatCurrency(amount, currency = "INR") {
  if (amount === null || amount === undefined || amount === "" || Number.isNaN(Number(amount))) {
    return "—";
  }
  try {
    return new Intl.NumberFormat("en-IN", {
      style: "currency",
      currency: currency || "INR",
      maximumFractionDigits: 2
    }).format(Number(amount));
  } catch {
    return String(amount);
  }
}

export function formatRisk(score) {
  if (score === null || score === undefined || Number.isNaN(Number(score))) return "—";
  return `${Math.round(Number(score) * 100)}%`;
}

export function formatDateTime(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return String(iso);
  return d.toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" });
}

export function formatPercent(val) {
  if (val === null || val === undefined || val === "" || Number.isNaN(Number(val))) return "—";
  const n = Number(val);
  return `${(n <= 1 ? n * 100 : n).toFixed(1)}%`;
}

export function debounce(fn, ms = 250) {
  let t;
  return (...args) => {
    clearTimeout(t);
    t = setTimeout(() => fn(...args), ms);
  };
}

export function renderReasonChips(reasons) {
  if (!Array.isArray(reasons) || !reasons.length) {
    return `<span style="color:var(--text-secondary);">None</span>`;
  }
  return reasons
    .map((r) => {
      const label = REASON_LABELS[r.code] || r.code || "Flag";
      const sev = r.severity === "high" ? "chip--high" : "";
      return `<span class="chip ${sev}">${escapeHtml(label)}</span>`;
    })
    .join("");
}
