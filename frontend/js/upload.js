import { getInvoice, uploadInvoice } from "./api.js";
import { POLL_INTERVAL_MS } from "./config.js";
import { escapeHtml, statusClass } from "./utils.js";

const dropzone = document.getElementById("dropzone");
const fileInput = document.getElementById("file-input");
const browseBtn = document.getElementById("browse-btn");
const listEl = document.getElementById("upload-list");

function handleFiles(files) {
  Array.from(files).forEach(processFile);
}

async function processFile(file) {
  const card = document.createElement("div");
  card.className = "card";
  card.innerHTML = `
    <div style="display:flex; justify-content:space-between; align-items:center; gap:12px; flex-wrap:wrap;">
      <strong>${escapeHtml(file.name)}</strong>
      <span class="status-slot"><span class="badge badge--processing">uploading</span></span>
    </div>
    <div class="progress-track" style="margin-top:10px;">
      <div class="progress-bar" style="width:0%;"></div>
    </div>
    <div class="meta-slot" style="margin-top:8px; font-size:0.875rem; color:var(--text-secondary);"></div>
  `;
  listEl.prepend(card);

  const bar = card.querySelector(".progress-bar");
  const statusSlot = card.querySelector(".status-slot");
  const metaSlot = card.querySelector(".meta-slot");

  try {
    const res = await uploadInvoice(file, (pct) => {
      bar.style.width = `${pct}%`;
    });
    bar.style.width = "100%";

    const id = res.invoice_id || res.invoice?.invoice_id;
    const status = statusClass(res.status || res.decision?.status || "processing");
    const link = id ? `<a href="detail.html?id=${encodeURIComponent(id)}">View ${escapeHtml(id)} →</a>` : "";

    statusSlot.innerHTML = `<span class="badge badge--${status}">${escapeHtml(status)}</span>`;

   if (res.duplicate_upload && !res.retried) {
      metaSlot.innerHTML = `<strong>Already processed:</strong> this file was previously uploaded. ${link}`;
      return;
    }

    metaSlot.innerHTML = `Uploaded successfully. ${link}`;

    if (id && status === "processing") {
      pollStatus(id, statusSlot, metaSlot, link);
    }
  } catch (err) {
    statusSlot.innerHTML = `<span class="badge badge--rejected">failed</span>`;
    metaSlot.innerHTML = `<span style="color:var(--mismatch-fg);">${escapeHtml(err.message)}</span>`;
  }
}

async function pollStatus(id, statusSlot, metaSlot, link) {
  try {
    const data = await getInvoice(id);
    const status = statusClass(data.decision?.status || "processing");
    statusSlot.innerHTML = `<span class="badge badge--${status}">${escapeHtml(status)}</span>`;
    if (status === "processing") {
      setTimeout(() => pollStatus(id, statusSlot, metaSlot, link), POLL_INTERVAL_MS);
    } else {
      metaSlot.innerHTML = `Processing complete. ${link}`;
    }
  } catch {
    setTimeout(() => pollStatus(id, statusSlot, metaSlot, link), POLL_INTERVAL_MS * 2);
  }
}

browseBtn?.addEventListener("click", () => fileInput.click());
fileInput?.addEventListener("change", () => {
  handleFiles(fileInput.files);
  fileInput.value = "";
});

dropzone?.addEventListener("dragover", (e) => {
  e.preventDefault();
  dropzone.classList.add("is-dragover");
});
dropzone?.addEventListener("dragleave", () => dropzone.classList.remove("is-dragover"));
dropzone?.addEventListener("drop", (e) => {
  e.preventDefault();
  dropzone.classList.remove("is-dragover");
  handleFiles(e.dataTransfer.files);
});