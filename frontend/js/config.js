// Runtime configuration. Override before the page's module script runs, e.g.
//   <script>window.APP_CONFIG = { API_BASE: "https://ap.example.com" };</script>
// Leave API_BASE empty to call the same origin the page is served from.
const cfg = window.APP_CONFIG || {};

export const API_BASE = (cfg.API_BASE ?? "").replace(/\/+$/, "");
export const PAGE_SIZE = cfg.PAGE_SIZE ?? 10;
export const POLL_INTERVAL_MS = cfg.POLL_INTERVAL_MS ?? 3000;
export const REQUEST_TIMEOUT_MS = cfg.REQUEST_TIMEOUT_MS ?? 15000;

// Demo mode serves ./data/sample_case.json instead of calling the backend.
// It is OFF by default (real mode) and only enabled explicitly with ?demo=1.
export const DEMO_MODE =
  cfg.DEMO_MODE === true || new URLSearchParams(window.location.search).get("demo") === "1";

export const ENDPOINTS = {
  invoices: "/api/invoices",
  invoice: (id) => `/api/invoices/${encodeURIComponent(id)}`,
  metrics: "/api/metrics"
};
