// frontend/main.js
const API_BASE = "http://localhost:8000";

let lastResult = null;

function el(id) {
  return document.getElementById(id);
}

function showMsg(placeId, txt) {
  el(placeId).textContent = txt;
}

function renderSummary(summary) {
  if (!summary) return;
  el(
    "summary"
  ).textContent = `Total: ${summary.total_invoices} — Valid: ${summary.valid_invoices} — Invalid: ${summary.invalid_invoices}`;
}

function renderInvoices(results) {
  const tbody = document.querySelector("#invoicesTable tbody");
  tbody.innerHTML = "";
  const showInvalidOnly = el("showInvalidOnly").checked;
  results.forEach((r) => {
    if (showInvalidOnly && r.is_valid) return;
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>${r.invoice_id || ""}</td>
      <td>${r.invoice_number || ""}</td>
      <td>${r.invoice_date || ""}</td>
      <td>${r.seller_name || ""}</td>
      <td>${r.buyer_name || ""}</td>
      <td>${r.net_total != null ? r.net_total : ""}</td>
      <td>${r.tax_amount != null ? r.tax_amount : ""}</td>
      <td>${r.gross_total != null ? r.gross_total : ""}</td>
      <td class="${r.is_valid ? "status-valid" : "status-invalid"}">${
      r.is_valid ? "VALID" : "INVALID"
    }</td>
      <td>${r.errors && r.errors.length ? r.errors.join("; ") : ""}</td>
    `;
    tr.addEventListener("click", () => showDetails(r));
    tbody.appendChild(tr);
  });
}

function showDetails(inv) {
  el("details").classList.remove("hidden");
  el("details").innerHTML = `<h3>Details — ${inv.invoice_id}</h3>
    <div class="card details"><pre>${JSON.stringify(inv, null, 2)}</pre></div>
    <div class="row"><button onclick="closeDetails()">Close</button></div>`;
}

function closeDetails() {
  el("details").classList.add("hidden");
  el("details").innerHTML = "";
}

// Replace existing uploadAndValidate with this improved version
// --- Add near top of file (state to hold staged File objects)
let stagedFiles = []; // array of File objects

// Helper to render staged files in the UI
function renderSelectedFiles() {
  const listEl = el("selectedFilesList");
  if (!stagedFiles || stagedFiles.length === 0) {
    listEl.textContent = "No files selected";
    return;
  }
  // show names and a small remove button per file
  listEl.innerHTML = stagedFiles
    .map(
      (f, i) =>
        `<div style="margin:4px 0">
       <strong>${f.name}</strong>
       <button data-idx="${i}" class="secondary" style="margin-left:8px;padding:2px 6px;font-size:12px">Remove</button>
     </div>`
    )
    .join("");
  // wire remove buttons (delegate)
  listEl.querySelectorAll("button[data-idx]").forEach((b) => {
    b.onclick = (ev) => {
      const idx = Number(ev.currentTarget.getAttribute("data-idx"));
      stagedFiles.splice(idx, 1);
      renderSelectedFiles();
    };
  });
}

// Clear staged files
function clearSelectedFiles() {
  stagedFiles = [];
  // also clear file input value so same file can be re-selected
  el("pdfFiles").value = "";
  renderSelectedFiles();
  showMsg("uploadStatus", "Selection cleared.");
}

// Modified uploadAndValidate: uses stagedFiles (not the raw input)
async function uploadAndValidate(_filesFromInput) {
  // Instead of replacing stagedFiles, we only append new files from the input when user chooses them.
  // The actual upload will always use stagedFiles.
  if (!stagedFiles || stagedFiles.length === 0) {
    return showMsg("uploadStatus", "No files to upload. Choose files first.");
  }

  const fd = new FormData();
  for (const f of stagedFiles) fd.append("files", f);

  const uploadBtn = el("uploadBtn");
  uploadBtn.disabled = true;
  const downloadBtn = el("downloadJsonBtn");
  downloadBtn.disabled = true;

  showMsg("uploadStatus", "Uploading...");

  try {
    const res = await fetch(`${API_BASE}/extract-and-validate-pdfs`, {
      method: "POST",
      body: fd,
    });
    if (!res.ok) {
      const text = await res.text();
      throw new Error(`Server error ${res.status}: ${text || res.statusText}`);
    }
    const data = await res.json();
    lastResult = data;
    if (data && data.extracted && data.extracted.length > 0) {
      downloadBtn.disabled = false;
    }
    renderSummary(data.validation.summary);
    renderInvoices(
      data.validation.results.map((r, i) =>
        Object.assign({}, data.extracted[i] || {}, r)
      )
    );
    showMsg("uploadStatus", "Done.");
    // keep stagedFiles so user can re-upload or download JSON
  } catch (err) {
    console.error(err);
    showMsg("uploadStatus", "Error: " + (err.message || err));
  } finally {
    uploadBtn.disabled = false;
  }
}

// New handler: when user chooses files via file input, append them to stagedFiles
function handleInputFilesChosen(ev) {
  const files = Array.from(ev.target.files || []);
  // append only new names (prevent duplicates by name+size)
  for (const f of files) {
    const exists = stagedFiles.some(
      (s) => s.name === f.name && s.size === f.size
    );
    if (!exists) stagedFiles.push(f);
  }
  // reset input so selecting same file again will trigger change event
  ev.target.value = "";
  renderSelectedFiles();
}

// --- Wiring: replace DOMContentLoaded block with this wiring
document.addEventListener("DOMContentLoaded", () => {
  // file input append behavior
  el("pdfFiles").addEventListener("change", handleInputFilesChosen);

  // upload uses stagedFiles (we ignore the input.files directly)
  el("uploadBtn").addEventListener("click", () => uploadAndValidate());

  el("downloadJsonBtn").addEventListener("click", downloadJSON);
  el("clearSelectionBtn").addEventListener("click", clearSelectedFiles);

  el("validateJsonBtn").addEventListener("click", () =>
    validateJson(el("jsonPayload").value)
  );
  el("clearPayloadBtn").addEventListener("click", () => {
    el("jsonPayload").value = "";
    el("jsonStatus").textContent = "";
  });

  el("showInvalidOnly").addEventListener("change", () => {
    if (lastResult)
      renderInvoices(
        lastResult.results || lastResult.validation?.results || []
      );
  });
  el("refreshBtn").addEventListener("click", () => {
    if (!lastResult) return;
    const results = lastResult.results || lastResult.validation?.results;
    if (results) {
      renderSummary(lastResult.summary || lastResult.validation?.summary);
      renderInvoices(
        results.map((r, i) =>
          Object.assign({}, lastResult.extracted?.[i] || {}, r)
        )
      );
    }
  });

  // initial render state
  renderSelectedFiles();
});

// Add a small download helper (safe)
function downloadJSON() {
  if (!lastResult || !lastResult.extracted)
    return showMsg("uploadStatus", "No extracted data to download.");
  const payload = JSON.stringify(lastResult.extracted, null, 2);
  const b = new Blob([payload], { type: "application/json" });
  const url = URL.createObjectURL(b);
  const a = document.createElement("a");
  a.href = url;
  a.download = "extracted.json";
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
  showMsg("uploadStatus", "Downloaded extracted.json");
}

// Replace the DOMContentLoaded wiring with this (keeps all existing handlers)
document.addEventListener("DOMContentLoaded", () => {
  el("uploadBtn").addEventListener("click", () =>
    uploadAndValidate(el("pdfFiles").files)
  );
  el("validateJsonBtn").addEventListener("click", () =>
    validateJson(el("jsonPayload").value)
  );
  el("clearPayloadBtn").addEventListener("click", () => {
    el("jsonPayload").value = "";
    el("jsonStatus").textContent = "";
  });

  // wire download button (safe: may be disabled by default)
  el("downloadJsonBtn").addEventListener("click", downloadJSON);

  el("showInvalidOnly").addEventListener("change", () => {
    if (lastResult)
      renderInvoices(
        lastResult.results || lastResult.validation?.results || []
      );
  });
  el("refreshBtn").addEventListener("click", () => {
    if (!lastResult) return;
    const results = lastResult.results || lastResult.validation?.results;
    if (results) {
      renderSummary(lastResult.summary || lastResult.validation?.summary);
      renderInvoices(
        results.map((r, i) =>
          Object.assign({}, lastResult.extracted?.[i] || {}, r)
        )
      );
    }
  });
});

async function validateJson(payloadText) {
  if (!payloadText) return showMsg("jsonStatus", "Paste JSON first.");
  let payload;
  try {
    payload = JSON.parse(payloadText);
    if (!Array.isArray(payload)) {
      return showMsg(
        "jsonStatus",
        "Payload must be a JSON array of invoice objects."
      );
    }
  } catch (e) {
    return showMsg("jsonStatus", "Invalid JSON.");
  }

  showMsg("jsonStatus", "Validating...");
  try {
    const res = await fetch(`${API_BASE}/validate-json`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const txt = await res.text();
      throw new Error(`Server error ${res.status}: ${txt || res.statusText}`);
    }
    const data = await res.json();

    // Store both payload and validation results in lastResult for UI refresh
    lastResult = {
      source: "validate-json",
      payload: payload, // original invoice objects supplied by user
      summary: data.summary,
      results: data.results,
    };

    // Merge payload invoice fields with validation results (match by index or invoice_id)
    // If validation results include invoice_id, attempt to match by invoice_id first.
    const merged = data.results.map((vr, i) => {
      // attempt to find matching payload object
      let base = null;
      if (vr && vr.invoice_id) {
        base = payload.find(
          (p) =>
            (p.invoice_id && p.invoice_id === vr.invoice_id) ||
            (p.source_filename && p.source_filename === vr.invoice_id)
        );
      }
      if (!base) base = payload[i] || {};
      return Object.assign({}, base, vr);
    });

    // Render summary and invoices using the merged array
    renderSummary(data.summary);
    renderInvoices(merged);

    showMsg("jsonStatus", "Done.");
  } catch (err) {
    console.error(err);
    showMsg("jsonStatus", "Error: " + (err.message || err));
  }
}

// wire up UI
document.addEventListener("DOMContentLoaded", () => {
  el("uploadBtn").addEventListener("click", () =>
    uploadAndValidate(el("pdfFiles").files)
  );
  el("validateJsonBtn").addEventListener("click", () =>
    validateJson(el("jsonPayload").value)
  );
  el("clearPayloadBtn").addEventListener("click", () => {
    el("jsonPayload").value = "";
    el("jsonStatus").textContent = "";
  });
  el("showInvalidOnly").addEventListener("change", () => {
    if (lastResult)
      renderInvoices(
        lastResult.results || lastResult.validation?.results || []
      );
  });
  el("refreshBtn").addEventListener("click", () => {
    if (!lastResult) return;
    const results = lastResult.results || lastResult.validation?.results;
    if (results) {
      renderSummary(lastResult.summary || lastResult.validation?.summary);
      renderInvoices(
        results.map((r, i) =>
          Object.assign({}, lastResult.extracted?.[i] || {}, r)
        )
      );
    }
  });
});
