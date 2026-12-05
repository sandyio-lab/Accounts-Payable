const cfg = window.APP_CONFIG || {};

// Change this single line to your deployed Render/Vercel backend URL when deploying
export const API_BASE = (cfg.API_BASE ?? "https://accounts-payable-autopilot.vercel.app").replace(/\/+$/, "");
export const PAGE_SIZE = cfg.PAGE_SIZE ?? 10;
export const POLL_INTERVAL_MS = cfg.POLL_INTERVAL_MS ?? 3000;
export const REQUEST_TIMEOUT_MS = cfg.REQUEST_TIMEOUT_MS ?? 15000;

export const DEMO_MODE =
  cfg.DEMO_MODE === true || new URLSearchParams(window.location.search).get("demo") === "1";

export const ENDPOINTS = {
  invoices: "/api/invoices",
  invoice: (id) => `/api/invoices/${encodeURIComponent(id)}`,
  upload: "/api/invoices",
  decision: (id) => `/api/invoices/${encodeURIComponent(id)}/decision`,
  metrics: "/api/metrics"
};
