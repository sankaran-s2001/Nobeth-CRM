/* Nobeth Analytics CRM - Dashboard Page Controller */
(function () {
  "use strict";

  const state = {
    page: 1,
    pageSize: 6,
    search: "",
    status: "",
    courseId: "",
    followupState: "",
    selectedLeadId: null,
    selectedLead: null,
    activeTab: "notes",
    openRowMenu: null,
  };

  function closeRowMenu() {
    if (state.openRowMenu) {
      state.openRowMenu.remove();
      state.openRowMenu = null;
    }
  }

  async function loadSummary() {
    try {
      const data = await CRM.api("/api/dashboard/summary");
      document.getElementById("kpiTotalLeads").textContent = String(data.total_leads);
      document.getElementById("kpiFollowupsDue").textContent = String(data.followups_due);
      document.getElementById("kpiEnrolled").textContent = String(data.enrolled);
      document.getElementById("kpiConversionRate").textContent = String(Math.round(data.conversion_rate)) + "%";
      if (data.greeting) {
        document.getElementById("pageHeaderTitle").textContent = data.greeting;
      }
    } catch (err) {
      CRM.toast(err.message, "error");
    }
  }

  async function selectLead(leadId) {
    if (!leadId) {
      state.selectedLeadId = null;
      state.selectedLead = null;
      document.getElementById("dashProfileContent").classList.add("hidden");
      document.getElementById("dashProfileEmpty").classList.remove("hidden");
      return;
    }
    state.selectedLeadId = leadId;
    document.querySelectorAll("#dashLeadsBody tr").forEach(function (tr) {
      tr.classList.toggle("selected", Number(tr.dataset.leadId) === leadId);
    });

    try {
      const [lead, activities] = await Promise.all([
        CRM.api("/api/leads/" + leadId),
        CRM.api("/api/leads/" + leadId + "/activities?order=desc&limit=50"),
      ]);
      state.selectedLead = lead;
      renderProfilePanel(lead, activities);
    } catch (err) {
      CRM.toast(err.message, "error");
    }
  }

  function renderProfilePanel(lead, activities) {
    document.getElementById("dashProfileEmpty").classList.add("hidden");
    document.getElementById("dashProfileContent").classList.remove("hidden");

    const initial = (lead.full_name || "?").trim().charAt(0).toUpperCase();
    document.getElementById("profAvatar").textContent = initial;
    document.getElementById("profName").textContent = lead.full_name;
    document.getElementById("profPhone").textContent = lead.phone;
    document.getElementById("profEmail").textContent = lead.email || "No email provided";

    document.getElementById("profCourseBadge").textContent = lead.course_title;
    const statusWrap = document.getElementById("profStatusBadge");
    statusWrap.replaceWith(CRM.statusBadge(lead.status));
    const newStatusEl = document.querySelector(".profile-meta-row:nth-child(2) .badge");
    if (newStatusEl) newStatusEl.id = "profStatusBadge";

    const nextFuEl = document.getElementById("profNextFollowup");
    if (lead.next_followup_display) {
      nextFuEl.textContent = lead.next_followup_display + (lead.next_followup_overdue ? " (Overdue)" : "");
      nextFuEl.className = lead.next_followup_overdue ? "text-danger" : "";
    } else {
      nextFuEl.textContent = "—";
      nextFuEl.className = "text-muted";
    }

    document.getElementById("profFullDetailsLink").href = "/leads/" + lead.id;
    document.getElementById("profConvertBtn").classList.toggle(
      "hidden",
      lead.status === "Enrolled" || lead.status === "Lost" || lead.is_archived
    );
    document.getElementById("profSetFollowupBtn").disabled =
      lead.status === "Enrolled" || lead.status === "Lost" || lead.is_archived;

    // Potential duplicate notice
    const dupBanner = document.getElementById("profDuplicateBanner");
    if (lead.duplicate_match && lead.duplicate_resolution_status === "unresolved") {
      dupBanner.innerHTML = "";
      dupBanner.appendChild(
        CRM.el("div", {
          text:
            "Potential duplicate of " +
            lead.duplicate_match.full_name +
            " (" +
            lead.duplicate_match.course_title +
            " · " +
            lead.duplicate_match.status +
            ").",
        })
      );
      dupBanner.appendChild(
        CRM.el("div", { className: "mt-2", style: "display:flex;gap:8px;flex-wrap:wrap;" }, [
          CRM.el("a", { href: "/leads/" + lead.id, className: "btn btn-outline btn-sm", text: "Review Duplicate" }),
        ])
      );
      dupBanner.classList.remove("hidden");
    } else {
      dupBanner.classList.add("hidden");
    }

    renderNotesAndActivity(activities);
  }

  function renderNotesAndActivity(activities) {
    const notesPanel = document.getElementById("tabNotesPanel");
    const actPanel = document.getElementById("tabActivityPanel");
    notesPanel.innerHTML = "";
    actPanel.innerHTML = "";

    const notes = activities.filter(function (a) {
      return a.activity_type === "note_added";
    });
    if (notes.length === 0) {
      notesPanel.appendChild(
        CRM.el("div", { className: "text-muted", style: "padding:14px 4px;font-size:13px;", text: "No notes recorded yet. Click Add Note below to document your interaction." })
      );
    } else {
      notes.forEach(function (n) {
        const metaRight = CRM.el("div", { style: "display:flex;align-items:center;gap:8px;" }, [
          n.edited_at_display ? CRM.el("span", { text: "Edited" }) : null,
          CRM.el("button", {
            type: "button",
            className: "btn btn-outline btn-sm",
            style: "height:24px;padding:0 8px;font-size:11.5px;",
            text: "Edit",
            onClick: function () {
              CRM.openEditNoteModal(n);
            },
          }),
        ]);
        notesPanel.appendChild(
          CRM.el("div", { className: "note-item" }, [
            CRM.el("div", { className: "note-body", text: n.body || "" }),
            CRM.el("div", { className: "note-meta" }, [
              CRM.el("span", { text: n.created_at_display }),
              metaRight,
            ]),
          ])
        );
      });
    }

    if (activities.length === 0) {
      actPanel.appendChild(
        CRM.el("div", { className: "text-muted", style: "padding:14px 4px;font-size:13px;", text: "No activity recorded yet." })
      );
    } else {
      activities.forEach(function (act) {
        actPanel.appendChild(
          CRM.el("div", { className: "activity-item" }, [
            CRM.el("div", { className: "activity-summary", text: act.summary }),
            act.body ? CRM.el("div", { className: "activity-sub", text: act.body }) : null,
            CRM.el("div", {
              className: "activity-time",
              text: act.created_at_display + (act.staff_name ? " · " + act.staff_name : ""),
            }),
          ])
        );
      });
    }
  }

  async function loadRecentLeads() {
    closeRowMenu();
    const tbody = document.getElementById("dashLeadsBody");
    const emptyState = document.getElementById("dashEmptyState");
    const tableWrap = document.getElementById("dashTableWrap");
    const pagEl = document.getElementById("dashPagination");

    const params = new URLSearchParams({
      page: String(state.page),
      page_size: String(state.pageSize),
    });
    if (state.search) params.set("search", state.search);
    if (state.status) params.set("status", state.status);
    if (state.courseId) params.set("course_id", state.courseId);
    if (state.followupState) params.set("followup_state", state.followupState);

    try {
      const data = await CRM.api("/api/dashboard/recent-leads?" + params.toString());
      const items = data.items || [];
      const pag = data.pagination;

      tbody.innerHTML = "";
      if (items.length === 0) {
        tableWrap.classList.add("hidden");
        pagEl.classList.add("hidden");
        emptyState.classList.remove("hidden");
        await selectLead(null);
        return;
      }

      tableWrap.classList.remove("hidden");
      emptyState.classList.add("hidden");

      items.forEach(function (lead) {
        const isSelected = state.selectedLeadId === lead.id;
        const tr = CRM.el("tr", {
          className: "clickable" + (isSelected ? " selected" : ""),
          dataset: { leadId: String(lead.id) },
        });
        tr.addEventListener("click", function (e) {
          if (e.target.closest(".action-menu-wrap")) return;
          selectLead(lead.id);
        });

        const fuText = lead.next_followup_display || "—";
        const fuNode = lead.next_followup_display
          ? CRM.el("span", {
              className: lead.next_followup_overdue ? "text-danger" : "",
              style: "display:inline-flex;align-items:center;gap:5px;",
              text: fuText,
            })
          : CRM.el("span", { className: "text-muted", text: "—" });

        const menuWrap = CRM.el("div", { className: "action-menu-wrap" });
        const menuBtn = CRM.el("button", {
          type: "button",
          className: "icon-btn",
          style: "width:30px;height:30px;border:none;background:transparent;",
          "aria-label": "Actions for " + lead.full_name,
          text: "•••",
          onClick: function (ev) {
            ev.stopPropagation();
            const alreadyOpen = state.openRowMenu && state.openRowMenu.parentNode === menuWrap;
            closeRowMenu();
            if (alreadyOpen) return;
            const pop = CRM.el("div", { className: "action-popover" }, [
              CRM.el("a", { href: "/leads/" + lead.id, className: "dropdown-item", text: "View Full Details" }),
              CRM.el("button", {
                type: "button",
                className: "dropdown-item",
                text: "Edit Lead",
                onClick: function () { closeRowMenu(); CRM.openEditLeadModal(lead.id); },
              }),
              CRM.el("button", {
                type: "button",
                className: "dropdown-item",
                text: "Call & Log Outcome",
                onClick: function () { closeRowMenu(); CRM.openCallModal(lead); },
              }),
              lead.status !== "Enrolled" && lead.status !== "Lost"
                ? CRM.el("button", {
                    type: "button",
                    className: "dropdown-item",
                    text: "Convert to Admission",
                    onClick: function () { closeRowMenu(); CRM.openConvertModal(lead); },
                  })
                : null,
              CRM.el("button", {
                type: "button",
                className: "dropdown-item danger",
                text: "Archive Lead",
                onClick: function () { closeRowMenu(); CRM.archiveOrRestoreLead(lead); },
              }),
            ]);
            menuWrap.appendChild(pop);
            state.openRowMenu = pop;
          },
        });
        menuWrap.appendChild(menuBtn);

        tr.appendChild(CRM.el("td", null, CRM.el("span", { className: "row-check" })));
        tr.appendChild(
          CRM.el("td", { style: "font-weight:600;" }, [
            CRM.el("span", { text: lead.full_name }),
            lead.potential_duplicate_of_id && lead.duplicate_resolution_status === "unresolved"
              ? CRM.el("span", { className: "badge badge-today", style: "margin-left:6px;font-size:10.5px;", text: "Duplicate?" })
              : null,
          ])
        );
        tr.appendChild(CRM.el("td", { text: lead.course_title }));
        tr.appendChild(CRM.el("td", null, CRM.statusBadge(lead.status)));
        tr.appendChild(CRM.el("td", null, fuNode));
        tr.appendChild(CRM.el("td", null, menuWrap));
        tbody.appendChild(tr);
      });

      if (pag.total > pag.page_size || pag.page > 1) {
        pagEl.classList.remove("hidden");
        document.getElementById("dashPageInfo").textContent =
          "Page " + pag.page + " of " + pag.total_pages + " (" + pag.total + " leads)";
        document.getElementById("dashPrevPage").disabled = pag.page <= 1;
        document.getElementById("dashNextPage").disabled = pag.page >= pag.total_pages;
      } else {
        pagEl.classList.add("hidden");
      }

      const stillVisible = items.some(function (i) { return i.id === state.selectedLeadId; });
      await selectLead(stillVisible ? state.selectedLeadId : items[0].id);
    } catch (err) {
      tbody.innerHTML = "";
      tbody.appendChild(
        CRM.el("tr", null, CRM.el("td", { colspan: "6", className: "text-danger", text: err.message }))
      );
    }
  }

  document.addEventListener("DOMContentLoaded", function () {
    document.addEventListener("click", closeRowMenu);

    let searchTimer = null;
    document.getElementById("dashSearchInput").addEventListener("input", function (e) {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(function () {
        state.search = e.target.value.trim();
        state.page = 1;
        loadRecentLeads();
      }, 220);
    });

    const filterBtn = document.getElementById("dashFilterToggleBtn");
    const filterBar = document.getElementById("dashFilterBar");
    filterBtn.addEventListener("click", function () {
      const hidden = filterBar.classList.toggle("hidden");
      filterBtn.classList.toggle("active", !hidden);
      filterBtn.setAttribute("aria-expanded", String(!hidden));
    });

    document.getElementById("dashFilterStatus").addEventListener("change", function (e) {
      state.status = e.target.value;
      state.page = 1;
      loadRecentLeads();
    });
    document.getElementById("dashFilterCourse").addEventListener("change", function (e) {
      state.courseId = e.target.value;
      state.page = 1;
      loadRecentLeads();
    });
    document.getElementById("dashFilterFollowup").addEventListener("change", function (e) {
      state.followupState = e.target.value;
      state.page = 1;
      loadRecentLeads();
    });
    document.getElementById("dashClearFiltersBtn").addEventListener("click", function () {
      state.search = "";
      state.status = "";
      state.courseId = "";
      state.followupState = "";
      state.page = 1;
      document.getElementById("dashSearchInput").value = "";
      document.getElementById("dashFilterStatus").value = "";
      document.getElementById("dashFilterCourse").value = "";
      document.getElementById("dashFilterFollowup").value = "";
      loadRecentLeads();
    });

    document.getElementById("dashPrevPage").addEventListener("click", function () {
      if (state.page > 1) {
        state.page -= 1;
        loadRecentLeads();
      }
    });
    document.getElementById("dashNextPage").addEventListener("click", function () {
      state.page += 1;
      loadRecentLeads();
    });

    // Tabs
    const tabNotesBtn = document.getElementById("tabNotesBtn");
    const tabActivityBtn = document.getElementById("tabActivityBtn");
    const tabNotesPanel = document.getElementById("tabNotesPanel");
    const tabActivityPanel = document.getElementById("tabActivityPanel");
    tabNotesBtn.addEventListener("click", function () {
      tabNotesBtn.classList.add("active");
      tabActivityBtn.classList.remove("active");
      tabNotesPanel.classList.remove("hidden");
      tabActivityPanel.classList.add("hidden");
    });
    tabActivityBtn.addEventListener("click", function () {
      tabActivityBtn.classList.add("active");
      tabNotesBtn.classList.remove("active");
      tabActivityPanel.classList.remove("hidden");
      tabNotesPanel.classList.add("hidden");
    });

    // Profile panel kebab menu & actions
    const profMoreBtn = document.getElementById("profMoreBtn");
    const profMoreMenu = document.getElementById("profMoreMenu");
    profMoreBtn.addEventListener("click", function (e) {
      e.stopPropagation();
      profMoreMenu.classList.toggle("hidden");
    });
    document.addEventListener("click", function (e) {
      if (!profMoreMenu.contains(e.target) && e.target !== profMoreBtn) {
        profMoreMenu.classList.add("hidden");
      }
    });

    document.getElementById("profEditBtn").addEventListener("click", function () {
      profMoreMenu.classList.add("hidden");
      if (state.selectedLead) CRM.openEditLeadModal(state.selectedLead);
    });
    document.getElementById("profStatusBtn").addEventListener("click", function () {
      profMoreMenu.classList.add("hidden");
      if (state.selectedLead) CRM.openStatusModal(state.selectedLead);
    });
    document.getElementById("profConvertBtn").addEventListener("click", function () {
      profMoreMenu.classList.add("hidden");
      if (state.selectedLead) CRM.openConvertModal(state.selectedLead);
    });
    document.getElementById("profArchiveBtn").addEventListener("click", function () {
      profMoreMenu.classList.add("hidden");
      if (state.selectedLead) CRM.archiveOrRestoreLead(state.selectedLead);
    });

    document.getElementById("profCallBtn").addEventListener("click", function () {
      if (state.selectedLead) CRM.openCallModal(state.selectedLead);
    });
    document.getElementById("profAddNoteBtn").addEventListener("click", function () {
      if (state.selectedLead) CRM.openNoteModal(state.selectedLead.id);
    });
    document.getElementById("profSetFollowupBtn").addEventListener("click", function () {
      if (state.selectedLead) CRM.openFollowupModal(state.selectedLead.id);
    });

    window.addEventListener("crm:data-changed", function (ev) {
      loadSummary();
      if (ev.detail && ev.detail.leadId && !state.selectedLeadId) {
        state.selectedLeadId = ev.detail.leadId;
      }
      loadRecentLeads();
    });

    loadSummary();
    loadRecentLeads();
  });
})();

