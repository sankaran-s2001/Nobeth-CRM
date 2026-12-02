/* Nobeth Analytics CRM - Leads List & Lead Detail Page Controller */
(function () {
  "use strict";

  /* --------------------------------------------------------------
   * LEADS LIST PAGE
   * -------------------------------------------------------------- */
  function initLeadsListPage() {
    const tbody = document.getElementById("leadsTableBody");
    if (!tbody) return;

    const state = {
      page: 1,
      pageSize: 20,
      status: "",
      search: "",
      courseId: "",
      source: "",
      followupState: "",
      archived: "active",
      dateFrom: "",
      dateTo: "",
    };

    async function fetchLeads() {
      const errBanner = document.getElementById("leadsErrorBanner");
      const emptyEl = document.getElementById("leadsEmptyState");
      const pagEl = document.getElementById("leadsPagination");
      errBanner.classList.add("hidden");

      const params = new URLSearchParams({
        page: String(state.page),
        page_size: String(state.pageSize),
        archived: state.archived,
      });
      if (state.status) params.set("status", state.status);
      if (state.search) params.set("search", state.search);
      if (state.courseId) params.set("course_id", state.courseId);
      if (state.source) params.set("source", state.source);
      if (state.followupState) params.set("followup_state", state.followupState);
      if (state.dateFrom) params.set("date_from", state.dateFrom);
      if (state.dateTo) params.set("date_to", state.dateTo);

      try {
        const res = await CRM.api("/api/leads?" + params.toString());
        const items = res.items || [];
        const pag = res.pagination;
        tbody.innerHTML = "";

        if (items.length === 0) {
          emptyEl.classList.remove("hidden");
          pagEl.classList.add("hidden");
          return;
        }
        emptyEl.classList.add("hidden");

        items.forEach(function (lead) {
          const tr = CRM.el("tr", { className: "clickable" });
          tr.addEventListener("click", function (e) {
            if (e.target.closest("a, button")) return;
            window.location.href = "/leads/" + lead.id;
          });

          const nameCell = CRM.el("td", null, [
            CRM.el("a", {
              href: "/leads/" + lead.id,
              style: "font-weight:600;color:var(--text-primary);",
              text: lead.full_name,
            }),
            lead.email
              ? CRM.el("div", { className: "text-muted", style: "font-size:12px;", text: lead.email })
              : null,
            lead.is_archived
              ? CRM.el("span", { className: "badge badge-neutral", style: "margin-top:4px;font-size:11px;", text: "Archived" })
              : null,
            lead.potential_duplicate_of_id && lead.duplicate_resolution_status === "unresolved"
              ? CRM.el("span", { className: "badge badge-today", style: "margin-left:5px;font-size:11px;", text: "Potential Duplicate" })
              : null,
          ]);

          const fuCell = lead.next_followup_display
            ? CRM.el("span", {
                className: lead.next_followup_overdue ? "text-danger" : "",
                style: "font-weight:500;",
                text: lead.next_followup_display + (lead.next_followup_overdue ? " (Overdue)" : ""),
              })
            : CRM.el("span", { className: "text-muted", text: "—" });

          const actionsCell = CRM.el("td", null, [
            CRM.el("div", { style: "display:flex;gap:6px;flex-wrap:wrap;" }, [
              CRM.el("a", { href: "/leads/" + lead.id, className: "btn btn-outline btn-sm", text: "Open" }),
              !lead.is_archived
                ? CRM.el("button", {
                    type: "button",
                    className: "btn btn-outline btn-sm",
                    text: "Call",
                    onClick: function () { CRM.openCallModal(lead); },
                  })
                : null,
              !lead.is_archived && lead.status !== "Enrolled" && lead.status !== "Lost"
                ? CRM.el("button", {
                    type: "button",
                    className: "btn btn-soft btn-sm",
                    text: "Follow-up",
                    onClick: function () { CRM.openFollowupModal(lead.id); },
                  })
                : null,
            ]),
          ]);

          tr.appendChild(nameCell);
          tr.appendChild(CRM.el("td", { text: lead.phone }));
          tr.appendChild(CRM.el("td", null, CRM.el("span", { className: "badge badge-course", text: lead.course_title })));
          tr.appendChild(CRM.el("td", { text: lead.source }));
          tr.appendChild(CRM.el("td", null, CRM.statusBadge(lead.status)));
          tr.appendChild(CRM.el("td", null, fuCell));
          tr.appendChild(CRM.el("td", { className: "text-muted", style: "font-size:12.5px;", text: lead.created_at_display }));
          tr.appendChild(actionsCell);
          tbody.appendChild(tr);
        });

        pagEl.classList.remove("hidden");
        document.getElementById("leadsPageInfo").textContent =
          "Showing page " + pag.page + " of " + pag.total_pages + " (" + pag.total + " total)";
        document.getElementById("leadsPrevPage").disabled = pag.page <= 1;
        document.getElementById("leadsNextPage").disabled = pag.page >= pag.total_pages;
      } catch (err) {
        errBanner.textContent = err.message;
        errBanner.classList.remove("hidden");
      }
    }

    document.querySelectorAll("#leadsStatusPills .filter-pill").forEach(function (pill) {
      pill.addEventListener("click", function () {
        document.querySelectorAll("#leadsStatusPills .filter-pill").forEach(function (p) {
          p.classList.remove("active");
        });
        pill.classList.add("active");
        state.status = pill.getAttribute("data-status") || "";
        state.page = 1;
        fetchLeads();
      });
    });

    let searchTimer = null;
    document.getElementById("leadsSearch").addEventListener("input", function (e) {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(function () {
        state.search = e.target.value.trim();
        state.page = 1;
        fetchLeads();
      }, 220);
    });

    document.getElementById("leadsCourseFilter").addEventListener("change", function (e) {
      state.courseId = e.target.value;
      state.page = 1;
      fetchLeads();
    });
    document.getElementById("leadsSourceFilter").addEventListener("change", function (e) {
      state.source = e.target.value;
      state.page = 1;
      fetchLeads();
    });
    document.getElementById("leadsFollowupFilter").addEventListener("change", function (e) {
      state.followupState = e.target.value;
      state.page = 1;
      fetchLeads();
    });
    document.getElementById("leadsArchivedFilter").addEventListener("change", function (e) {
      state.archived = e.target.value;
      state.page = 1;
      fetchLeads();
    });
    document.getElementById("leadsDateFrom").addEventListener("change", function (e) {
      state.dateFrom = e.target.value;
      state.page = 1;
      fetchLeads();
    });
    document.getElementById("leadsDateTo").addEventListener("change", function (e) {
      state.dateTo = e.target.value;
      state.page = 1;
      fetchLeads();
    });

    document.getElementById("leadsClearFilters").addEventListener("click", function () {
      state.status = "";
      state.search = "";
      state.courseId = "";
      state.source = "";
      state.followupState = "";
      state.archived = "active";
      state.dateFrom = "";
      state.dateTo = "";
      state.page = 1;

      document.querySelectorAll("#leadsStatusPills .filter-pill").forEach(function (p) {
        p.classList.toggle("active", (p.getAttribute("data-status") || "") === "");
      });
      document.getElementById("leadsSearch").value = "";
      document.getElementById("leadsCourseFilter").value = "";
      document.getElementById("leadsSourceFilter").value = "";
      document.getElementById("leadsFollowupFilter").value = "";
      document.getElementById("leadsArchivedFilter").value = "active";
      document.getElementById("leadsDateFrom").value = "";
      document.getElementById("leadsDateTo").value = "";
      fetchLeads();
    });

    document.getElementById("leadsPrevPage").addEventListener("click", function () {
      if (state.page > 1) {
        state.page -= 1;
        fetchLeads();
      }
    });
    document.getElementById("leadsNextPage").addEventListener("click", function () {
      state.page += 1;
      fetchLeads();
    });

    window.addEventListener("crm:data-changed", fetchLeads);
    fetchLeads();
  }

  /* --------------------------------------------------------------
   * LEAD DETAIL PAGE
   * -------------------------------------------------------------- */
  function initLeadDetailPage() {
    const root = document.getElementById("leadDetailRoot");
    if (!root) return;

    const leadId = Number(root.getAttribute("data-lead-id"));
    let currentLead = null;
    let timelineMode = "all"; // all | notes | calls

    function renderLeadInfo(lead) {
      document.getElementById("pageHeaderTitle").textContent = lead.full_name;
      document.getElementById("pageHeaderSubtitle").textContent = lead.course_title + " · " + lead.status;

      const statusBadge = document.getElementById("detailStatusBadge");
      statusBadge.replaceWith(CRM.statusBadge(lead.status));
      const replaced = root.querySelector(".card-header .badge");
      if (replaced) replaced.id = "detailStatusBadge";

      const kv = document.getElementById("detailInfoKv");
      kv.innerHTML = "";
      const phoneNode = CRM.isDemoMode()
        ? CRM.el("span", { text: lead.phone + " (Demo)" })
        : CRM.el("a", { href: "tel:" + lead.phone_normalized, text: lead.phone });
      const rows = [
        ["Phone", phoneNode],
        ["Email", lead.email || "—"],
        ["Course Interest", CRM.el("span", { className: "badge badge-course", text: lead.course_title })],
        ["Source", lead.source + (lead.source_details ? " (" + lead.source_details + ")" : "")],
        ["Preferred Contact Time", lead.preferred_contact_time || "—"],
        ["Enquiry Message", lead.message || "—"],
        ["Consent Recorded", lead.consent_given ? "Yes (" + (lead.consent_at_display || "Recorded") + ")" : "No"],
        ["Created", lead.created_at_display],
        ["Last Updated", lead.updated_at_display],
      ];
      if (lead.status === "Lost" && lead.lost_reason) {
        rows.splice(4, 0, ["Lost Reason", lead.lost_reason]);
      }
      if (lead.admission_code) {
        rows.push([
          "Admission Record",
          CRM.el("a", {
            href: "/admissions",
            className: "badge badge-enrolled",
            text: lead.admission_code + " (" + (lead.lms_handoff_status || "Ready") + ")",
          }),
        ]);
      }
      rows.forEach(function (pair) {
        const valNode = typeof pair[1] === "string" ? CRM.el("span", { className: "kv-val", text: pair[1] }) : CRM.el("span", { className: "kv-val" }, pair[1]);
        kv.appendChild(
          CRM.el("div", { className: "kv-row" }, [
            CRM.el("span", { className: "kv-key", text: pair[0] }),
            valNode,
          ])
        );
      });

      // Duplicate alert
      const dupBox = document.getElementById("detailDuplicateAlert");
      if (lead.duplicate_match && lead.duplicate_resolution_status === "unresolved") {
        dupBox.innerHTML = "";
        dupBox.appendChild(
          CRM.el("div", {
            text:
              "Potential duplicate match found: Lead #" +
              lead.duplicate_match.id +
              " — " +
              lead.duplicate_match.full_name +
              " (" +
              lead.duplicate_match.phone +
              ", " +
              lead.duplicate_match.course_title +
              ", Status: " +
              lead.duplicate_match.status +
              "). Choose how to handle this enquiry:",
          })
        );
        const btnGroup = CRM.el("div", { className: "mt-2", style: "display:flex;gap:8px;flex-wrap:wrap;" }, [
          CRM.el("a", { href: "/leads/" + lead.duplicate_match.id, className: "btn btn-outline btn-sm", text: "View Existing Lead" }),
          CRM.el("button", {
            type: "button",
            className: "btn btn-outline btn-sm",
            text: "Keep as Separate Lead",
            onClick: async function () {
              await CRM.api("/api/leads/" + lead.id + "/resolve-duplicate", {
                method: "POST",
                body: { decision: "keep_separate" },
              });
              CRM.toast("Marked as separate person.");
              refreshAll();
            },
          }),
          !lead.admission_id
            ? CRM.el("button", {
                type: "button",
                className: "btn btn-primary btn-sm",
                text: "Associate with Existing Lead",
                onClick: async function () {
                  const ok = await CRM.confirmDialog(
                    "Associate with Existing Lead",
                    "Link this enquiry to Lead #" + lead.duplicate_match.id + " (" + lead.duplicate_match.full_name + ") and archive this duplicate entry?",
                    "Associate Lead",
                    "btn-primary"
                  );
                  if (!ok) return;
                  const target = await CRM.api("/api/leads/" + lead.id + "/resolve-duplicate", {
                    method: "POST",
                    body: { decision: "associate_existing" },
                  });
                  CRM.toast("Associated with existing lead.");
                  window.location.href = "/leads/" + target.id;
                },
              })
            : null,
        ]);
        dupBox.appendChild(btnGroup);
        dupBox.classList.remove("hidden");
      } else {
        dupBox.classList.add("hidden");
      }

      // Archived banner
      const archBox = document.getElementById("detailArchivedAlert");
      if (lead.is_archived) {
        archBox.textContent = "This lead is archived (" + (lead.archived_reason || "Archived") + "). Restore it to make edits or schedule follow-ups.";
        archBox.classList.remove("hidden");
      } else {
        archBox.classList.add("hidden");
      }

      // Action bar states
      const isDisabled = lead.is_archived;
      document.getElementById("detailCallBtn").disabled = isDisabled;
      document.getElementById("detailNoteBtn").disabled = isDisabled;
      document.getElementById("detailEditBtn").disabled = isDisabled;
      document.getElementById("detailStatusBtn").disabled = isDisabled || lead.status === "Enrolled";
      document.getElementById("detailFollowupBtn").disabled =
        isDisabled || lead.status === "Enrolled" || lead.status === "Lost";
      document.getElementById("detailScheduleFuBtn").disabled =
        isDisabled || lead.status === "Enrolled" || lead.status === "Lost";
      document.getElementById("detailConvertBtn").classList.toggle(
        "hidden",
        isDisabled || lead.status === "Enrolled" || lead.status === "Lost"
      );

      const archBtn = document.getElementById("detailArchiveBtn");
      archBtn.textContent = lead.is_archived ? "Restore Lead" : "Archive";
      archBtn.className = lead.is_archived ? "btn btn-primary btn-sm" : "btn btn-danger-outline btn-sm";
    }

    function renderFollowups(followups) {
      const container = document.getElementById("detailFollowupsList");
      container.innerHTML = "";
      if (!followups || followups.length === 0) {
        container.appendChild(CRM.el("p", { className: "text-muted", style: "font-size:13px;", text: "No follow-ups recorded for this lead." }));
        return;
      }

      followups.forEach(function (fu) {
        const badgeCls =
          fu.bucket === "overdue"
            ? "badge-overdue"
            : fu.bucket === "due_today"
            ? "badge-today"
            : fu.bucket === "completed"
            ? "badge-completed"
            : fu.bucket === "cancelled"
            ? "badge-neutral"
            : "badge-upcoming";
        const badgeLabel = fu.bucket === "overdue" ? "Overdue" : fu.bucket === "due_today" ? "Due Today" : fu.status;

        const actions = fu.status === "Pending"
          ? CRM.el("div", { className: "mt-2", style: "display:flex;gap:6px;flex-wrap:wrap;" }, [
              CRM.el("button", {
                type: "button",
                className: "btn btn-success btn-sm",
                text: "Complete",
                onClick: async function () {
                  await CRM.api("/api/follow-ups/" + fu.id + "/complete", { method: "POST" });
                  CRM.toast("Follow-up completed.");
                  CRM.emitDataChanged({ type: "followup", leadId: leadId });
                },
              }),
              CRM.el("button", {
                type: "button",
                className: "btn btn-outline btn-sm",
                text: "Reschedule",
                onClick: function () { CRM.openRescheduleFollowupModal(fu); },
              }),
              CRM.el("button", {
                type: "button",
                className: "btn btn-danger-outline btn-sm",
                text: "Cancel",
                onClick: function () { CRM.openCancelFollowupModal(fu.id); },
              }),
            ])
          : null;

        container.appendChild(
          CRM.el("div", { className: "note-item" }, [
            CRM.el("div", { style: "display:flex;justify-content:space-between;gap:8px;align-items:center;" }, [
              CRM.el("strong", { style: "font-size:13.5px;", text: fu.title }),
              CRM.el("span", { className: "badge " + badgeCls, text: badgeLabel }),
            ]),
            CRM.el("div", { className: "text-secondary mt-1", style: "font-size:12.5px;", text: "Due: " + fu.due_at_display }),
            fu.notes ? CRM.el("div", { className: "text-muted mt-1", style: "font-size:12.5px;", text: fu.notes }) : null,
            fu.cancellation_reason
              ? CRM.el("div", { className: "text-muted mt-1", style: "font-size:12px;", text: "Closed reason: " + fu.cancellation_reason })
              : null,
            actions,
          ])
        );
      });
    }

    function renderTimeline(activities) {
      const container = document.getElementById("detailTimelineBody");
      container.innerHTML = "";
      let list = activities || [];
      if (timelineMode === "notes") {
        list = list.filter(function (a) { return a.activity_type === "note_added"; });
      } else if (timelineMode === "calls") {
        list = list.filter(function (a) { return a.activity_type === "call_logged"; });
      }

      if (list.length === 0) {
        container.appendChild(CRM.el("p", { className: "text-muted", style: "font-size:13px;", text: "No matching entries in this view." }));
        return;
      }

      list.forEach(function (act) {
        const canEditNote = act.activity_type === "note_added" && currentLead && !currentLead.is_archived;
        container.appendChild(
          CRM.el("div", { className: "activity-item" }, [
            CRM.el("div", { style: "display:flex;justify-content:space-between;gap:8px;align-items:flex-start;" }, [
              CRM.el("div", { className: "activity-summary", text: act.summary }),
              canEditNote
                ? CRM.el("button", {
                    type: "button",
                    className: "btn btn-outline btn-sm",
                    style: "height:24px;padding:0 8px;font-size:11.5px;",
                    text: "Edit Note",
                    onClick: function () { CRM.openEditNoteModal(act); },
                  })
                : null,
            ]),
            act.body ? CRM.el("div", { className: "activity-sub", text: act.body }) : null,
            CRM.el("div", {
              className: "activity-time",
              text:
                act.created_at_display +
                (act.staff_name ? " · " + act.staff_name : "") +
                (act.edited_at_display ? " · Edited " + act.edited_at_display : ""),
            }),
          ])
        );
      });
    }

    async function refreshAll() {
      const order = document.getElementById("detailActivityOrder").value || "desc";
      try {
        const [lead, activities, fuRes] = await Promise.all([
          CRM.api("/api/leads/" + leadId),
          CRM.api("/api/leads/" + leadId + "/activities?order=" + order + "&limit=150"),
          CRM.api("/api/follow-ups?lead_id=" + leadId + "&include_archived=true"),
        ]);
        currentLead = lead;
        renderLeadInfo(lead);
        renderFollowups(fuRes.items || []);
        renderTimeline(activities);
      } catch (err) {
        CRM.toast(err.message, "error");
      }
    }

    document.getElementById("detailCallBtn").addEventListener("click", function () {
      if (currentLead) CRM.openCallModal(currentLead);
    });
    document.getElementById("detailNoteBtn").addEventListener("click", function () {
      CRM.openNoteModal(leadId);
    });
    document.getElementById("detailFollowupBtn").addEventListener("click", function () {
      CRM.openFollowupModal(leadId);
    });
    document.getElementById("detailScheduleFuBtn").addEventListener("click", function () {
      CRM.openFollowupModal(leadId);
    });
    document.getElementById("detailStatusBtn").addEventListener("click", function () {
      if (currentLead) CRM.openStatusModal(currentLead);
    });
    document.getElementById("detailEditBtn").addEventListener("click", function () {
      if (currentLead) CRM.openEditLeadModal(currentLead);
    });
    document.getElementById("detailConvertBtn").addEventListener("click", function () {
      if (currentLead) CRM.openConvertModal(currentLead);
    });
    document.getElementById("detailArchiveBtn").addEventListener("click", function () {
      if (currentLead) CRM.archiveOrRestoreLead(currentLead);
    });

    const tabAll = document.getElementById("detailTabAll");
    const tabNotes = document.getElementById("detailTabNotes");
    const tabCalls = document.getElementById("detailTabCalls");
    function setTab(mode) {
      timelineMode = mode;
      tabAll.classList.toggle("active", mode === "all");
      tabNotes.classList.toggle("active", mode === "notes");
      tabCalls.classList.toggle("active", mode === "calls");
      refreshAll();
    }
    tabAll.addEventListener("click", function () { setTab("all"); });
    tabNotes.addEventListener("click", function () { setTab("notes"); });
    tabCalls.addEventListener("click", function () { setTab("calls"); });
    document.getElementById("detailActivityOrder").addEventListener("change", refreshAll);

    window.addEventListener("crm:data-changed", refreshAll);
    refreshAll();
  }

  document.addEventListener("DOMContentLoaded", function () {
    initLeadsListPage();
    initLeadDetailPage();
  });
})();

