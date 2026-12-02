/* Nobeth Analytics CRM - Shared Core, API Client, Security & Modals */
(function () {
  "use strict";

  const CRM = {};
  window.CRM = CRM;

  function getCookie(name) {
    const prefix = name + "=";
    const parts = document.cookie ? document.cookie.split(";") : [];
    for (let i = 0; i < parts.length; i++) {
      const item = parts[i].trim();
      if (item.startsWith(prefix)) {
        return decodeURIComponent(item.slice(prefix.length));
      }
    }
    return "";
  }

  CRM.getCsrfToken = function () {
    const cookieVal = getCookie("nobeth_crm_csrf");
    if (cookieVal) return cookieVal;
    const meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.getAttribute("content") || "" : "";
  };

  CRM.setCsrfToken = function (token) {
    const meta = document.querySelector('meta[name="csrf-token"]');
    if (meta && token) meta.setAttribute("content", token);
  };

  CRM.uuid = function () {
    if (window.crypto && typeof window.crypto.randomUUID === "function") {
      return window.crypto.randomUUID();
    }
    return "id-" + Date.now() + "-" + Math.random().toString(16).slice(2);
  };

  CRM.el = function (tag, attrs, children) {
    const node = document.createElement(tag);
    if (attrs) {
      Object.keys(attrs).forEach(function (k) {
        const val = attrs[k];
        if (val === null || val === undefined) return;
        if (k === "className") {
          node.className = val;
        } else if (k === "text") {
          node.textContent = String(val);
        } else if (k === "dataset") {
          Object.keys(val).forEach(function (dk) {
            node.dataset[dk] = val[dk];
          });
        } else if (k.startsWith("on") && typeof val === "function") {
          node.addEventListener(k.slice(2).toLowerCase(), val);
        } else {
          node.setAttribute(k, String(val));
        }
      });
    }
    if (children !== undefined && children !== null) {
      const arr = Array.isArray(children) ? children : [children];
      arr.forEach(function (c) {
        if (c === null || c === undefined) return;
        if (typeof c === "string" || typeof c === "number") {
          node.appendChild(document.createTextNode(String(c)));
        } else {
          node.appendChild(c);
        }
      });
    }
    return node;
  };

  CRM.toast = function (message, type) {
    const container = document.getElementById("toastContainer");
    if (!container) return;
    while (container.children.length >= 2) {
      container.firstElementChild.remove();
    }
    function dismissToast(el) {
      if (!el || !el.parentNode || el.dataset.dismissing === "1") return;
      el.dataset.dismissing = "1";
      el.classList.add("toast-leaving");
      setTimeout(function () {
        if (el.parentNode) el.remove();
      }, 190);
    }
    const toast = CRM.el("div", { className: "toast " + (type || "success") }, [
      CRM.el("span", { text: message }),
      CRM.el("button", {
        type: "button",
        style: "background:none;border:none;color:#fff;cursor:pointer;font-weight:700;",
        "aria-label": "Dismiss notification",
        text: "✕",
        onClick: function () {
          dismissToast(toast);
        },
      }),
    ]);
    container.appendChild(toast);
    setTimeout(function () {
      dismissToast(toast);
    }, 4500);
  };

  CRM.api = async function (url, options) {
    const opts = options ? Object.assign({}, options) : {};
    const method = (opts.method || "GET").toUpperCase();
    const headers = Object.assign({}, opts.headers || {});

    if (method !== "GET" && method !== "HEAD") {
      headers["X-CSRF-Token"] = CRM.getCsrfToken();
    }
    if (opts.body && typeof opts.body === "object" && !(opts.body instanceof FormData)) {
      headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(opts.body);
    }

    let resp;
    try {
      resp = await fetch(url, Object.assign({}, opts, { method: method, headers: headers, credentials: "same-origin" }));
    } catch (_err) {
      throw new Error("Unable to reach server. Please check your connection and try again.");
    }

    if (resp.status === 401) {
      window.location.href = "/login?next=" + encodeURIComponent(window.location.pathname + window.location.search);
      throw new Error("Your session expired. Redirecting to login...");
    }

    if (opts.rawResponse) {
      if (!resp.ok) {
        let msg = "Request failed (" + resp.status + ").";
        try {
          const errData = await resp.json();
          if (errData && errData.message) msg = errData.message;
        } catch (_e) {}
        throw new Error(msg);
      }
      return resp;
    }

    let data = null;
    const ctype = resp.headers.get("content-type") || "";
    if (ctype.includes("application/json")) {
      data = await resp.json();
    }

    if (!resp.ok) {
      let msg = (data && data.message) || "Request failed (" + resp.status + ").";
      if (data && Array.isArray(data.errors) && data.errors.length > 0 && !data.message) {
        msg = data.errors[0].message;
      }
      const err = new Error(msg);
      err.status = resp.status;
      err.payload = data;
      throw err;
    }
    return data;
  };

  CRM.withButtonLock = async function (btn, loadingText, fn) {
    if (!btn || btn.disabled) return;
    const origText = btn.textContent;
    btn.disabled = true;
    if (loadingText) btn.textContent = loadingText;
    try {
      return await fn();
    } finally {
      btn.disabled = false;
      btn.textContent = origText;
    }
  };

  CRM.statusBadge = function (status) {
    const map = {
      New: "badge-new",
      Contacted: "badge-contacted",
      Interested: "badge-interested",
      Enrolled: "badge-enrolled",
      Lost: "badge-lost",
    };
    return CRM.el("span", { className: "badge " + (map[status] || "badge-neutral"), text: status });
  };

  CRM.lmsBadge = function (status) {
    const map = {
      "Ready for Handoff": "badge-today",
      "Not Prepared": "badge-neutral",
      Exported: "badge-interested",
      Pending: "badge-new",
      Synced: "badge-enrolled",
      "Manually Transferred": "badge-enrolled",
      Failed: "badge-lost",
    };
    return CRM.el("span", { className: "badge " + (map[status] || "badge-neutral"), text: status });
  };

  CRM.isDemoMode = function () {
    return document.body && document.body.getAttribute("data-demo-mode") === "true";
  };

  let lastFocusedTrigger = null;
  const modalCloseTimers = new WeakMap();

  function prefersReducedMotion() {
    return window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  }

  CRM.openModal = function (id) {
    const modal = document.getElementById(id);
    if (!modal) return;
    const prevTimer = modalCloseTimers.get(modal);
    if (prevTimer) {
      clearTimeout(prevTimer);
      modalCloseTimers.delete(modal);
    }
    if (document.activeElement && document.activeElement !== document.body) {
      lastFocusedTrigger = document.activeElement;
    }
    modal.classList.remove("closing", "hidden");
    document.body.classList.add("modal-open");
    // Force reflow so Firefox & Chrome run the opacity/transform transition consistently
    void modal.offsetWidth;
    window.requestAnimationFrame(function () {
      modal.classList.add("is-open");
    });
    const firstInput = modal.querySelector("input:not([type=hidden]), select, textarea");
    if (firstInput) setTimeout(function () { firstInput.focus(); }, 60);
  };

  CRM.closeModal = function (id) {
    const modal = document.getElementById(id);
    if (!modal || modal.classList.contains("hidden") || modal.classList.contains("closing")) return;

    const finishClose = function () {
      modal.classList.remove("closing", "is-open");
      modal.classList.add("hidden");
      const anyOpen = document.querySelector(".modal-backdrop:not(.hidden)");
      if (!anyOpen) {
        document.body.classList.remove("modal-open");
        if (lastFocusedTrigger && typeof lastFocusedTrigger.focus === "function") {
          lastFocusedTrigger.focus();
          lastFocusedTrigger = null;
        }
      }
    };

    if (prefersReducedMotion()) {
      finishClose();
      return;
    }

    modal.classList.remove("is-open");
    modal.classList.add("closing");
    const timer = setTimeout(function () {
      modalCloseTimers.delete(modal);
      finishClose();
    }, 190);
    modalCloseTimers.set(modal, timer);
  };

  CRM.showAlert = function (elId, message, type) {
    const box = document.getElementById(elId);
    if (!box) return;
    box.className = "form-alert " + (type || "error");
    box.textContent = message;
    box.classList.remove("hidden");
  };

  CRM.hideAlert = function (elId) {
    const box = document.getElementById(elId);
    if (box) {
      box.classList.add("hidden");
      box.textContent = "";
    }
  };

  CRM.refreshSidebarBadge = async function () {
    const badge = document.getElementById("sidebarFollowupsBadge");
    if (!badge) return;
    try {
      const summary = await CRM.api("/api/dashboard/summary");
      const due = Number(summary.followups_due || 0);
      badge.textContent = String(due);
      badge.classList.toggle("hidden", due === 0);
    } catch (_e) {}
  };

  CRM.emitDataChanged = function (detail) {
    CRM.refreshSidebarBadge();
    window.dispatchEvent(new CustomEvent("crm:data-changed", { detail: detail || {} }));
  };

  CRM.confirmDialog = function (title, message, okLabel, okClass) {
    return new Promise(function (resolve) {
      const modal = document.getElementById("confirmDialogModal");
      document.getElementById("confirmDialogTitle").textContent = title;
      document.getElementById("confirmDialogMessage").textContent = message;
      const okBtn = document.getElementById("confirmDialogOk");
      okBtn.textContent = okLabel || "Confirm";
      okBtn.className = "btn " + (okClass || "btn-primary");

      let settled = false;
      function cleanup() {
        okBtn.removeEventListener("click", onOk);
        modal.querySelectorAll("[data-close-modal='confirmDialogModal']").forEach(function (b) {
          b.removeEventListener("click", onCancel);
        });
        CRM.closeModal("confirmDialogModal");
      }
      function onOk() {
        if (settled) return;
        settled = true;
        cleanup();
        resolve(true);
      }
      function onCancel() {
        if (settled) return;
        settled = true;
        cleanup();
        resolve(false);
      }
      okBtn.addEventListener("click", onOk);
      modal.querySelectorAll("[data-close-modal='confirmDialogModal']").forEach(function (b) {
        b.addEventListener("click", onCancel);
      });
      CRM.openModal("confirmDialogModal");
    });
  };

  /* Shared Lead Modals */
  CRM.openAddLeadModal = function () {
    CRM.hideAlert("leadFormAlert");
    document.getElementById("leadForm").reset();
    document.getElementById("leadFormId").value = "";
    document.getElementById("leadFormTitle").textContent = "Add New Lead";
    document.getElementById("leadFormSubmit").textContent = "Save Lead";
    document.getElementById("leadStatusGroup").classList.remove("hidden");
    document.getElementById("leadInitialNoteGroup").classList.remove("hidden");
    CRM.openModal("leadFormModal");
  };

  CRM.openEditLeadModal = async function (leadOrId) {
    CRM.hideAlert("leadFormAlert");
    let lead = leadOrId;
    if (typeof leadOrId === "number" || typeof leadOrId === "string") {
      lead = await CRM.api("/api/leads/" + leadOrId);
    }
    document.getElementById("leadFormId").value = String(lead.id);
    document.getElementById("leadFormTitle").textContent = "Edit Lead — " + lead.full_name;
    document.getElementById("leadFormSubmit").textContent = "Save Changes";
    document.getElementById("leadFullName").value = lead.full_name || "";
    document.getElementById("leadPhone").value = lead.phone || "";
    document.getElementById("leadEmail").value = lead.email || "";
    document.getElementById("leadCourse").value = String(lead.course_id || "");
    document.getElementById("leadSource").value = lead.source || "Website";
    document.getElementById("leadPreferredTime").value = lead.preferred_contact_time || "";
    document.getElementById("leadSourceDetails").value = lead.source_details || "";
    document.getElementById("leadMessage").value = lead.message || "";
    document.getElementById("leadStatusGroup").classList.add("hidden");
    document.getElementById("leadInitialNoteGroup").classList.add("hidden");
    CRM.openModal("leadFormModal");
  };

  CRM.openCallModal = function (lead) {
    CRM.hideAlert("callFormAlert");
    document.getElementById("callForm").reset();
    document.getElementById("callLeadId").value = String(lead.id);
    document.getElementById("callIdempotencyKey").value = CRM.uuid();
    document.getElementById("callLeadNameDisplay").textContent = lead.full_name;
    document.getElementById("callPhoneDisplay").textContent = lead.phone;
    const telLink = document.getElementById("callTelAnchor");
    if (CRM.isDemoMode()) {
      telLink.removeAttribute("href");
      telLink.textContent = "Calling disabled in Demo Mode";
      telLink.classList.remove("hidden");
      telLink.setAttribute("aria-disabled", "true");
      telLink.style.pointerEvents = "none";
      telLink.style.opacity = "0.6";
    } else if (lead.phone_normalized) {
      telLink.href = "tel:" + lead.phone_normalized;
      telLink.textContent = "Open Phone App (tel:)";
      telLink.removeAttribute("aria-disabled");
      telLink.style.pointerEvents = "";
      telLink.style.opacity = "";
      telLink.classList.remove("hidden");
    } else {
      telLink.href = "#";
      telLink.classList.add("hidden");
    }
    // Set default local datetime-local in browser input
    const now = new Date();
    const pad = function (n) { return String(n).padStart(2, "0"); };
    document.getElementById("callDateTime").value =
      now.getFullYear() + "-" + pad(now.getMonth() + 1) + "-" + pad(now.getDate()) + "T" + pad(now.getHours()) + ":" + pad(now.getMinutes());
    document.getElementById("callNextFollowupTime").value = "10:30";
    CRM.openModal("callModal");
  };

  CRM.openNoteModal = function (leadId) {
    CRM.hideAlert("noteFormAlert");
    document.getElementById("noteForm").reset();
    document.getElementById("noteLeadId").value = String(leadId);
    document.getElementById("noteActivityId").value = "";
    document.getElementById("noteIdempotencyKey").value = CRM.uuid();
    document.getElementById("noteModalTitle").textContent = "Add Note";
    document.getElementById("noteEditReasonGroup").classList.add("hidden");
    CRM.openModal("noteModal");
  };

  CRM.openEditNoteModal = function (activity) {
    CRM.hideAlert("noteFormAlert");
    document.getElementById("noteForm").reset();
    document.getElementById("noteLeadId").value = String(activity.lead_id);
    document.getElementById("noteActivityId").value = String(activity.id);
    document.getElementById("noteIdempotencyKey").value = "";
    document.getElementById("noteModalTitle").textContent = "Edit Note";
    document.getElementById("noteBody").value = activity.body || "";
    document.getElementById("noteEditReasonGroup").classList.remove("hidden");
    CRM.openModal("noteModal");
  };

  CRM.openFollowupModal = async function (leadId) {
    CRM.hideAlert("followupFormAlert");
    document.getElementById("followupForm").reset();
    document.getElementById("followupId").value = "";
    document.getElementById("followupModalTitle").textContent = "Schedule Follow-up";
    document.getElementById("followupTime").value = "10:30";
    const tomorrow = new Date(Date.now() + 86400000);
    document.getElementById("followupDate").value = tomorrow.toISOString().slice(0, 10);

    const selectGroup = document.getElementById("followupLeadSelectGroup");
    const selectEl = document.getElementById("followupLeadSelect");
    if (leadId) {
      document.getElementById("followupLeadId").value = String(leadId);
      selectGroup.classList.add("hidden");
    } else {
      document.getElementById("followupLeadId").value = "";
      selectGroup.classList.remove("hidden");
      selectEl.innerHTML = "";
      selectEl.appendChild(CRM.el("option", { value: "", text: "Select active lead..." }));
      const res = await CRM.api("/api/leads?archived=active&page=1&page_size=100");
      (res.items || []).forEach(function (item) {
        if (item.status !== "Enrolled" && item.status !== "Lost") {
          selectEl.appendChild(
            CRM.el("option", { value: String(item.id), text: item.full_name + " (" + item.course_title + ")" })
          );
        }
      });
    }
    CRM.openModal("followupModal");
  };

  CRM.openRescheduleFollowupModal = function (fu) {
    CRM.hideAlert("followupFormAlert");
    document.getElementById("followupForm").reset();
    document.getElementById("followupId").value = String(fu.id);
    document.getElementById("followupLeadId").value = String(fu.lead_id);
    document.getElementById("followupLeadSelectGroup").classList.add("hidden");
    document.getElementById("followupModalTitle").textContent = "Reschedule Follow-up";
    document.getElementById("followupTitle").value = fu.title || "";
    document.getElementById("followupDate").value = fu.due_date_local || "";
    document.getElementById("followupTime").value = fu.due_time_local || "10:30";
    document.getElementById("followupNotes").value = fu.notes || "";
    CRM.openModal("followupModal");
  };

  CRM.openCancelFollowupModal = function (followupId) {
    CRM.hideAlert("cancelFollowupAlert");
    document.getElementById("cancelFollowupForm").reset();
    document.getElementById("cancelFollowupId").value = String(followupId);
    CRM.openModal("cancelFollowupModal");
  };

  CRM.openStatusModal = function (lead) {
    CRM.hideAlert("statusFormAlert");
    document.getElementById("statusForm").reset();
    document.getElementById("statusLeadId").value = String(lead.id);
    const sel = document.getElementById("statusSelect");
    sel.value = lead.status === "Enrolled" ? "Interested" : lead.status;
    document.getElementById("statusReason").value = lead.lost_reason || "";
    document.getElementById("statusReasonReq").classList.toggle("hidden", sel.value !== "Lost");
    CRM.openModal("statusModal");
  };

  CRM.openConvertModal = function (lead) {
    CRM.hideAlert("convertFormAlert");
    document.getElementById("convertForm").reset();
    document.getElementById("convertLeadId").value = String(lead.id);
    document.getElementById("convertLeadNameDisplay").textContent = lead.full_name;
    document.getElementById("convertCourse").value = String(lead.course_id || "");
    document.getElementById("convertEmail").value = lead.email || "";
    document.getElementById("convertAdmissionDate").value = new Date().toISOString().slice(0, 10);
    CRM.openModal("convertModal");
  };

  CRM.archiveOrRestoreLead = async function (lead) {
    if (lead.is_archived) {
      const ok = await CRM.confirmDialog(
        "Restore Lead",
        "Restore " + lead.full_name + " back to active leads?",
        "Restore Lead",
        "btn-primary"
      );
      if (!ok) return;
      await CRM.api("/api/leads/" + lead.id + "/restore", { method: "POST" });
      CRM.toast("Lead restored.");
      CRM.emitDataChanged({ type: "lead", leadId: lead.id });
    } else {
      const ok = await CRM.confirmDialog(
        "Archive Lead",
        "Archive " + lead.full_name + "? Historical activity and any admission records will be preserved.",
        "Archive Lead",
        "btn-danger"
      );
      if (!ok) return;
      await CRM.api("/api/leads/" + lead.id + "/archive", {
        method: "POST",
        body: { reason: "Archived by staff" },
      });
      CRM.toast("Lead archived.");
      CRM.emitDataChanged({ type: "lead", leadId: lead.id });
    }
  };

  /* Global Shell & Modal Bindings */
  window.addEventListener("pageshow", function () {
    document.body.classList.remove("nav-leaving");
  });

  document.addEventListener("DOMContentLoaded", function () {
    // Smooth progressive page exit transition on internal navigation (Firefox bfcache-safe)
    document.addEventListener("click", function (e) {
      if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      const anchor = e.target.closest("a[href]");
      if (!anchor) return;
      if (anchor.hasAttribute("download") || anchor.getAttribute("target") === "_blank") return;
      const href = anchor.getAttribute("href") || "";
      if (!href || href.startsWith("#") || href.startsWith("tel:") || href.startsWith("mailto:") || href.startsWith("javascript:")) return;
      let targetUrl;
      try {
        targetUrl = new URL(anchor.href, window.location.href);
      } catch (_err) {
        return;
      }
      if (targetUrl.origin !== window.location.origin) return;
      if (targetUrl.pathname + targetUrl.search === window.location.pathname + window.location.search && targetUrl.hash) return;
      if (prefersReducedMotion()) return;

      e.preventDefault();
      document.body.classList.add("nav-leaving");
      setTimeout(function () {
        window.location.href = targetUrl.href;
      }, 105);
    });

    // Sidebar mobile drawer
    const sidebar = document.getElementById("sidebar");
    const backdrop = document.getElementById("sidebarBackdrop");
    const mobileBtn = document.getElementById("mobileMenuBtn");
    function closeMobileNav() {
      if (sidebar) sidebar.classList.remove("open");
      if (backdrop) backdrop.classList.remove("open");
    }
    if (mobileBtn) {
      mobileBtn.addEventListener("click", function () {
        sidebar.classList.toggle("open");
        backdrop.classList.toggle("open");
      });
    }
    if (backdrop) backdrop.addEventListener("click", closeMobileNav);

    // Account dropdown
    const accountBtn = document.getElementById("accountMenuBtn");
    const accountDropdown = document.getElementById("accountDropdown");
    if (accountBtn && accountDropdown) {
      accountBtn.addEventListener("click", function (e) {
        e.stopPropagation();
        const open = !accountDropdown.classList.contains("hidden");
        accountDropdown.classList.toggle("hidden", open);
        accountBtn.setAttribute("aria-expanded", String(!open));
      });
      document.addEventListener("click", function (e) {
        if (!accountDropdown.contains(e.target) && e.target !== accountBtn) {
          accountDropdown.classList.add("hidden");
          accountBtn.setAttribute("aria-expanded", "false");
        }
      });
    }

    // Logout
    const logoutBtn = document.getElementById("logoutBtn");
    if (logoutBtn) {
      logoutBtn.addEventListener("click", async function () {
        try {
          await CRM.api("/api/auth/logout", { method: "POST" });
        } catch (_e) {}
        window.location.href = "/login";
      });
    }

    // Open Add Lead buttons
    document.querySelectorAll("[data-open-add-lead]").forEach(function (btn) {
      btn.addEventListener("click", CRM.openAddLeadModal);
    });

    // Modal close buttons & backdrop click
    document.querySelectorAll("[data-close-modal]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        CRM.closeModal(btn.getAttribute("data-close-modal"));
      });
    });
    document.querySelectorAll(".modal-backdrop").forEach(function (backdropEl) {
      backdropEl.addEventListener("click", function (e) {
        if (e.target === backdropEl) CRM.closeModal(backdropEl.id);
      });
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape") {
        document.querySelectorAll(".modal-backdrop:not(.hidden)").forEach(function (m) {
          CRM.closeModal(m.id);
        });
      }
    });

    // Lead Form Submit (Create / Edit)
    const leadForm = document.getElementById("leadForm");
    if (leadForm) {
      leadForm.addEventListener("submit", async function (e) {
        e.preventDefault();
        CRM.hideAlert("leadFormAlert");
        const id = document.getElementById("leadFormId").value;
        const payload = {
          full_name: document.getElementById("leadFullName").value.trim(),
          phone: document.getElementById("leadPhone").value.trim(),
          email: document.getElementById("leadEmail").value.trim() || null,
          course_id: Number(document.getElementById("leadCourse").value),
          source: document.getElementById("leadSource").value,
          preferred_contact_time: document.getElementById("leadPreferredTime").value.trim() || null,
          source_details: document.getElementById("leadSourceDetails").value.trim() || null,
          message: document.getElementById("leadMessage").value.trim() || null,
        };
        if (!payload.full_name || !payload.phone || !payload.course_id) {
          CRM.showAlert("leadFormAlert", "Please fill in Full Name, Phone Number, and Course Interest.");
          return;
        }
        const submitBtn = document.getElementById("leadFormSubmit");
        await CRM.withButtonLock(submitBtn, "Saving...", async function () {
          try {
            let saved;
            if (id) {
              saved = await CRM.api("/api/leads/" + id, { method: "PATCH", body: payload });
              CRM.toast("Lead updated.");
            } else {
              payload.status = document.getElementById("leadInitialStatus").value;
              const initNote = document.getElementById("leadInitialNote").value.trim();
              if (initNote) payload.initial_note = initNote;
              saved = await CRM.api("/api/leads", { method: "POST", body: payload });
              CRM.toast(saved.potential_duplicate_of_id ? "Lead saved (potential duplicate flagged)." : "Lead added.");
            }
            CRM.closeModal("leadFormModal");
            CRM.emitDataChanged({ type: "lead", leadId: saved.id });
          } catch (err) {
            CRM.showAlert("leadFormAlert", err.message);
          }
        });
      });
    }

    // Call Form Submit
    const callForm = document.getElementById("callForm");
    if (callForm) {
      callForm.addEventListener("submit", async function (e) {
        e.preventDefault();
        CRM.hideAlert("callFormAlert");
        const leadId = document.getElementById("callLeadId").value;
        const payload = {
          outcome: document.getElementById("callOutcome").value,
          called_at: document.getElementById("callDateTime").value || null,
          notes: document.getElementById("callNotes").value.trim() || null,
          next_followup_date: document.getElementById("callNextFollowupDate").value || null,
          next_followup_time: document.getElementById("callNextFollowupTime").value || "10:30",
          idempotency_key: document.getElementById("callIdempotencyKey").value || null,
        };
        const submitBtn = document.getElementById("callFormSubmit");
        await CRM.withButtonLock(submitBtn, "Saving...", async function () {
          try {
            await CRM.api("/api/leads/" + leadId + "/calls", { method: "POST", body: payload });
            CRM.closeModal("callModal");
            CRM.toast("Call outcome logged.");
            CRM.emitDataChanged({ type: "call", leadId: Number(leadId) });
          } catch (err) {
            CRM.showAlert("callFormAlert", err.message);
          }
        });
      });
    }

    // Note Form Submit
    const noteForm = document.getElementById("noteForm");
    if (noteForm) {
      noteForm.addEventListener("submit", async function (e) {
        e.preventDefault();
        CRM.hideAlert("noteFormAlert");
        const leadId = document.getElementById("noteLeadId").value;
        const activityId = document.getElementById("noteActivityId").value;
        const body = document.getElementById("noteBody").value.trim();
        if (!body) {
          CRM.showAlert("noteFormAlert", "Note content cannot be empty.");
          return;
        }
        const submitBtn = document.getElementById("noteFormSubmit");
        await CRM.withButtonLock(submitBtn, "Saving...", async function () {
          try {
            if (activityId) {
              await CRM.api("/api/activities/" + activityId, {
                method: "PATCH",
                body: {
                  body: body,
                  edit_reason: document.getElementById("noteEditReason").value.trim() || null,
                },
              });
              CRM.toast("Note updated.");
            } else {
              await CRM.api("/api/leads/" + leadId + "/notes", {
                method: "POST",
                body: {
                  body: body,
                  idempotency_key: document.getElementById("noteIdempotencyKey").value || null,
                },
              });
              CRM.toast("Note saved.");
            }
            CRM.closeModal("noteModal");
            CRM.emitDataChanged({ type: "note", leadId: Number(leadId) });
          } catch (err) {
            CRM.showAlert("noteFormAlert", err.message);
          }
        });
      });
    }

    // Follow-up Form Submit
    const fuForm = document.getElementById("followupForm");
    if (fuForm) {
      fuForm.addEventListener("submit", async function (e) {
        e.preventDefault();
        CRM.hideAlert("followupFormAlert");
        const fuId = document.getElementById("followupId").value;
        const leadId = document.getElementById("followupLeadId").value || document.getElementById("followupLeadSelect").value;
        const title = document.getElementById("followupTitle").value.trim();
        const dueDate = document.getElementById("followupDate").value;
        const dueTime = document.getElementById("followupTime").value;
        const notes = document.getElementById("followupNotes").value.trim() || null;

        if (!leadId || !title || !dueDate || !dueTime) {
          CRM.showAlert("followupFormAlert", "Please select a lead, purpose, due date, and time.");
          return;
        }
        const submitBtn = document.getElementById("followupFormSubmit");
        await CRM.withButtonLock(submitBtn, "Saving...", async function () {
          try {
            if (fuId) {
              await CRM.api("/api/follow-ups/" + fuId, {
                method: "PATCH",
                body: { title: title, due_date: dueDate, due_time: dueTime, notes: notes },
              });
              CRM.toast("Follow-up rescheduled.");
            } else {
              await CRM.api("/api/follow-ups", {
                method: "POST",
                body: { lead_id: Number(leadId), title: title, due_date: dueDate, due_time: dueTime, notes: notes },
              });
              CRM.toast("Follow-up scheduled.");
            }
            CRM.closeModal("followupModal");
            CRM.emitDataChanged({ type: "followup", leadId: Number(leadId) });
          } catch (err) {
            CRM.showAlert("followupFormAlert", err.message);
          }
        });
      });
    }

    // Cancel Follow-up Form Submit
    const cancelFuForm = document.getElementById("cancelFollowupForm");
    if (cancelFuForm) {
      cancelFuForm.addEventListener("submit", async function (e) {
        e.preventDefault();
        CRM.hideAlert("cancelFollowupAlert");
        const fuId = document.getElementById("cancelFollowupId").value;
        const reason = document.getElementById("cancelFollowupReason").value.trim();
        if (reason.length < 2) {
          CRM.showAlert("cancelFollowupAlert", "Please provide a cancellation reason.");
          return;
        }
        const submitBtn = document.getElementById("cancelFollowupSubmit");
        await CRM.withButtonLock(submitBtn, "Cancelling...", async function () {
          try {
            await CRM.api("/api/follow-ups/" + fuId + "/cancel", {
              method: "POST",
              body: { reason: reason },
            });
            CRM.closeModal("cancelFollowupModal");
            CRM.toast("Follow-up cancelled.");
            CRM.emitDataChanged({ type: "followup" });
          } catch (err) {
            CRM.showAlert("cancelFollowupAlert", err.message);
          }
        });
      });
    }

    // Status Change Form
    const statusSelect = document.getElementById("statusSelect");
    if (statusSelect) {
      statusSelect.addEventListener("change", function () {
        document.getElementById("statusReasonReq").classList.toggle("hidden", statusSelect.value !== "Lost");
      });
    }
    const statusForm = document.getElementById("statusForm");
    if (statusForm) {
      statusForm.addEventListener("submit", async function (e) {
        e.preventDefault();
        CRM.hideAlert("statusFormAlert");
        const leadId = document.getElementById("statusLeadId").value;
        const statusVal = document.getElementById("statusSelect").value;
        const reasonVal = document.getElementById("statusReason").value.trim() || null;
        if (statusVal === "Lost" && (!reasonVal || reasonVal.length < 2)) {
          CRM.showAlert("statusFormAlert", "A reason is required when marking a lead as Lost.");
          return;
        }
        const submitBtn = document.getElementById("statusFormSubmit");
        await CRM.withButtonLock(submitBtn, "Updating...", async function () {
          try {
            await CRM.api("/api/leads/" + leadId + "/status", {
              method: "POST",
              body: { status: statusVal, reason: reasonVal },
            });
            CRM.closeModal("statusModal");
            CRM.toast("Lead status updated to " + statusVal + ".");
            CRM.emitDataChanged({ type: "lead", leadId: Number(leadId) });
          } catch (err) {
            CRM.showAlert("statusFormAlert", err.message);
          }
        });
      });
    }

    // Convert to Admission Form
    const convertForm = document.getElementById("convertForm");
    if (convertForm) {
      convertForm.addEventListener("submit", async function (e) {
        e.preventDefault();
        CRM.hideAlert("convertFormAlert");
        const leadId = document.getElementById("convertLeadId").value;
        const payload = {
          course_id: Number(document.getElementById("convertCourse").value),
          admission_date: document.getElementById("convertAdmissionDate").value || null,
          email: document.getElementById("convertEmail").value.trim() || null,
          notes: document.getElementById("convertNotes").value.trim() || null,
        };
        const submitBtn = document.getElementById("convertFormSubmit");
        await CRM.withButtonLock(submitBtn, "Converting...", async function () {
          try {
            const adm = await CRM.api("/api/leads/" + leadId + "/convert", {
              method: "POST",
              body: payload,
            });
            CRM.closeModal("convertModal");
            CRM.toast("Admission confirmed (" + adm.admission_code + ").");
            CRM.emitDataChanged({ type: "admission", leadId: Number(leadId) });
          } catch (err) {
            CRM.showAlert("convertFormAlert", err.message);
          }
        });
      });
    }
  });
})();

