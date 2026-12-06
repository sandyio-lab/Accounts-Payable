import { addInvoiceVendor, submitDecision } from "./api.js";
import { escapeHtml } from "./utils.js";

const container = document.getElementById("decision-actions");
let currentCase = null;
let pendingAction = null;

function render(message = "", isError = false) {
  if (!container || !currentCase) return;
  const { invoice, decision } = currentCase;

  if (decision?.status !== "flagged") {
    container.style.display = "none";
    return;
  }

  container.style.display = "block";
  const banner = message
    ? `<div class="${isError ? "banner--error" : "empty-doc-note"}" style="margin-bottom:12px;">${escapeHtml(message)}</div>`
    : "";
  const vendorAction = !invoice.vendor_id && invoice.vendor_name
    ? `
      <div>
        <button id="btn-add-vendor" class="btn" type="button">Add vendor to master</button>
        <p style="color:var(--text-secondary); font-size:0.8125rem; margin:6px 0 0;">
          This does not approve the invoice or remove its existing flags.
        </p>
        <div id="vendor-confirm-bar" style="display:none; padding:12px; margin-top:10px; border-radius:var(--radius-sm); background:var(--bg-subtle); align-items:center; justify-content:space-between; gap:12px; flex-wrap:wrap;">
          <span id="vendor-confirm-text" style="font-size:0.875rem; font-weight:600;"></span>
          <div style="display:flex; gap:8px;">
            <button id="btn-confirm-vendor" class="btn btn--primary" type="button">Confirm add</button>
            <button id="btn-cancel-vendor" class="btn" type="button">Cancel</button>
          </div>
        </div>
      </div>
    `
    : "";

  container.innerHTML = `
    <h2 style="margin:0 0 12px; font-size:1rem;">Human Review Decision</h2>
    ${banner}
    <div style="display:grid; gap:12px; max-width:520px;">
      <div>
        <label for="reviewer-name" style="display:block; font-size:0.8125rem; font-weight:600; margin-bottom:4px;">
          Reviewer Name <span style="color:var(--mismatch-fg);">*</span>
        </label>
        <input id="reviewer-name" class="input-control" style="width:100%;" placeholder="e.g. Darren Antony" />
      </div>
      <div>
        <label for="reviewer-comment" style="display:block; font-size:0.8125rem; font-weight:600; margin-bottom:4px;">
          Comment (optional)
        </label>
        <textarea id="reviewer-comment" class="input-control" style="width:100%; min-height:72px;" placeholder="Add reason or note..."></textarea>
      </div>
      <div id="decision-buttons" style="display:flex; gap:10px; flex-wrap:wrap;">
        <button id="btn-approve" class="btn btn--primary" type="button">Approve Invoice</button>
        <button id="btn-reject" class="btn" style="color:var(--st-rejected-fg); border-color:var(--st-rejected-fg);" type="button">Reject Invoice</button>
      </div>
      ${vendorAction}
      <div id="confirm-bar" style="display:none; padding:12px; border-radius:var(--radius-sm); background:var(--bg-subtle); align-items:center; justify-content:space-between; gap:12px; flex-wrap:wrap;">
        <span id="confirm-text" style="font-size:0.875rem; font-weight:600;"></span>
        <div style="display:flex; gap:8px;">
          <button id="btn-confirm" class="btn btn--primary" type="button">Confirm</button>
          <button id="btn-cancel" class="btn" type="button">Cancel</button>
        </div>
      </div>
    </div>
  `;

  const nameInput = container.querySelector("#reviewer-name");
  const commentInput = container.querySelector("#reviewer-comment");
  const confirmBar = container.querySelector("#confirm-bar");
  const confirmText = container.querySelector("#confirm-text");
  const buttonsBar = container.querySelector("#decision-buttons");
  const vendorButton = container.querySelector("#btn-add-vendor");
  const vendorConfirmBar = container.querySelector("#vendor-confirm-bar");
  const vendorConfirmText = container.querySelector("#vendor-confirm-text");

  function askConfirm(action) {
    const reviewer = nameInput.value.trim();
    if (!reviewer) {
      render("Please enter your reviewer name before deciding.", true);
      container.querySelector("#reviewer-name")?.focus();
      return;
    }
    pendingAction = action;
    buttonsBar.style.display = "none";
    confirmBar.style.display = "flex";
    confirmText.textContent = `Confirm: ${action === "approved" ? "Approve" : "Reject"} ${invoice.invoice_number || invoice.invoice_id} as ${reviewer}?`;
  }

  container.querySelector("#btn-approve").addEventListener("click", () => askConfirm("approved"));
  container.querySelector("#btn-reject").addEventListener("click", () => askConfirm("rejected"));
  container.querySelector("#btn-cancel").addEventListener("click", () => {
    pendingAction = null;
    confirmBar.style.display = "none";
    buttonsBar.style.display = "flex";
  });

  vendorButton?.addEventListener("click", () => {
    const reviewer = nameInput.value.trim();
    if (!reviewer) {
      render("Please enter your reviewer name before adding a vendor.", true);
      container.querySelector("#reviewer-name")?.focus();
      return;
    }
    vendorButton.style.display = "none";
    vendorConfirmBar.style.display = "flex";
    vendorConfirmText.textContent =
      `Add "${invoice.vendor_name}" to the vendor master? This will not approve this invoice.`;
  });

  container.querySelector("#btn-cancel-vendor")?.addEventListener("click", () => {
    vendorConfirmBar.style.display = "none";
    vendorButton.style.display = "inline-flex";
  });

  container.querySelector("#btn-confirm-vendor")?.addEventListener("click", async () => {
    const btn = container.querySelector("#btn-confirm-vendor");
    btn.disabled = true;
    btn.textContent = "Adding...";
    try {
      const result = await addInvoiceVendor(invoice.invoice_id, nameInput.value.trim());
      document.dispatchEvent(new CustomEvent("case:vendor-added", { detail: result }));
      render(
        result.created
          ? `${result.vendor_name} was added to the vendor master. This invoice remains flagged.`
          : `${result.vendor_name} was linked from the vendor master. This invoice remains flagged.`
      );
    } catch (err) {
      render(`Could not add vendor: ${err.message}`, true);
    }
  });

  container.querySelector("#btn-confirm").addEventListener("click", async () => {
    const btn = container.querySelector("#btn-confirm");
    btn.disabled = true;
    btn.textContent = "Saving...";
    try {
      await submitDecision(invoice.invoice_id, {
        action: pendingAction,
        reviewer: nameInput.value.trim(),
        comment: commentInput.value.trim()
      });
      window.location.reload();
    } catch (err) {
      if (err.status === 409) {
        alert("Someone else already decided on this invoice. Refreshing to show the latest status.");
        window.location.reload();
        return;
      }
      render(`Could not save decision: ${err.message}`, true);
    }
  });
}

document.addEventListener("case:loaded", (e) => {
  currentCase = e.detail;
  render();
});
