/* Nobeth Analytics CRM - Admissions & LMS Handoff Controller */
(function () {
  "use strict";

  document.addEventListener("DOMContentLoaded", function () {
    const tbody = document.getElementById("admissionsTableBody");
    if (!tbody) return;

    const state = {
      page: 1,
      pageSize: 20,
      search: "",
      courseId: "",
      lmsStatus: "",
    };

    async function downloadLmsExport(admissionId, fmt, btn) {
      await CRM.withButtonLock(btn, "Exporting...", async function () {
        try {
          const resp = await CRM.api(
            "/api/admissions/" + admissionId + "/lms-export?format=" + encodeURIComponent(fmt),
            { method: "POST", rawResponse: true }
          );
          const blob = await resp.blob();
          const disp = resp.headers.get("content-disposition") || "";
          const match = /filename="([^"]+)"/.exec(disp);
          const filename = match ? match[1] : "lms_handoff." + fmt;
          const url = URL.createObjectURL(blob);
          const a = document.createElement("a");
          a.href = url;
          a.download = filename;
          document.body.appendChild(a);
          a.click();
          a.remove();
          URL.revokeObjectURL(url);
          CRM.toast("Exported " + filename);
          loadAdmissions();
        } catch (err) {
          CRM.toast(err.message, "error");
        }
      });
    }

    function openLogsModal(adm) {
      const body = document.getElementById("lmsLogsBody");
      body.innerHTML = "";
      document.getElementById("lmsLogsTitle").textContent = "LMS Handoff History — " + adm.admission_code;

      if (adm.lms_last_error) {
        body.appendChild(CRM.el("div", { className: "form-alert error", text: "Latest Error: " + adm.lms_last_error }));
      }
      const logs = adm.handoff_logs || [];
      if (logs.length === 0) {
        body.appendChild(CRM.el("p", { className: "text-muted", text: "No handoff attempts recorded yet." }));
      } else {
        logs.forEach(function (l) {
          body.appendChild(
            CRM.el("div", { className: "activity-item" }, [
              CRM.el("div", { className: "activity-summary", text: l.action + " -> " + l.status_after }),
              l.lms_student_ref
                ? CRM.el("div", { className: "activity-sub", text: "LMS Student Ref: " + l.lms_student_ref })
                : null,
              l.error_message
                ? CRM.el("div", { className: "activity-sub text-danger", text: l.error_message })
                : null,
              CRM.el("div", { className: "activity-time", text: l.created_at_display }),
            ])
          );
        });
      }
      CRM.openModal("lmsLogsModal");
    }

    function openManualConfirmModal(adm) {
      CRM.hideAlert("lmsConfirmAlert");
      document.getElementById("lmsConfirmForm").reset();
      document.getElementById("lmsConfirmAdmissionId").value = String(adm.id);
      document.getElementById("lmsConfirmStudentName").textContent = adm.student_name;
      document.getElementById("lmsStudentRefInput").value = adm.lms_student_id || "";
      document.getElementById("lmsEnrollmentRefInput").value = adm.lms_enrollment_id || "";
      CRM.openModal("lmsConfirmModal");
    }

    async function loadAdmissions() {
      const errBanner = document.getElementById("admErrorBanner");
      const emptyEl = document.getElementById("admissionsEmptyState");
      const pagEl = document.getElementById("admissionsPagination");
      errBanner.classList.add("hidden");

      const params = new URLSearchParams({
        page: String(state.page),
        page_size: String(state.pageSize),
      });
      if (state.search) params.set("search", state.search);
      if (state.courseId) params.set("course_id", state.courseId);
      if (state.lmsStatus) params.set("lms_status", state.lmsStatus);

      try {
        const res = await CRM.api("/api/admissions?" + params.toString());
        const items = res.items || [];
        const pag = res.pagination;
        const lmsEnabled = Boolean(res.lms_api_enabled);

        tbody.innerHTML = "";
        if (items.length === 0) {
          emptyEl.classList.remove("hidden");
          pagEl.classList.add("hidden");
          return;
        }
        emptyEl.classList.add("hidden");

        items.forEach(function (adm) {
          const tr = CRM.el("tr");
          const actions = CRM.el("div", { className: "admissions-actions" }, [
            CRM.el("button", {
              type: "button",
              className: "btn btn-outline btn-sm",
              text: "Export CSV",
              onClick: function (ev) { downloadLmsExport(adm.id, "csv", ev.currentTarget); },
            }),
            CRM.el("button", {
              type: "button",
              className: "btn btn-outline btn-sm",
              text: "Export JSON",
              onClick: function (ev) { downloadLmsExport(adm.id, "json", ev.currentTarget); },
            }),
            lmsEnabled && adm.lms_handoff_status !== "Synced"
              ? CRM.el("button", {
                  type: "button",
                  className: "btn btn-primary btn-sm",
                  text: "Sync LMS",
                  onClick: async function (ev) {
                    await CRM.withButtonLock(ev.currentTarget, "Syncing...", async function () {
                      try {
                        await CRM.api("/api/admissions/" + adm.id + "/lms-sync", { method: "POST" });
                        CRM.toast("Student synced to Nobeth LMS.");
                        loadAdmissions();
                      } catch (err) {
                        CRM.toast(err.message, "error");
                        loadAdmissions();
                      }
                    });
                  },
                })
              : null,
            adm.lms_handoff_status !== "Synced"
              ? CRM.el("button", {
                  type: "button",
                  className: "btn btn-soft btn-sm",
                  text: "Confirm Transfer",
                  onClick: function () { openManualConfirmModal(adm); },
                })
              : null,
            CRM.el("button", {
              type: "button",
              className: "btn btn-outline btn-sm",
              text: "History",
              onClick: function () { openLogsModal(adm); },
            }),
          ]);

          tr.appendChild(
            CRM.el("td", { style: "font-weight:700;white-space:nowrap;", text: adm.admission_code })
          );
          tr.appendChild(
            CRM.el("td", null, [
              CRM.el("a", { href: "/leads/" + adm.lead_id, style: "font-weight:600;color:var(--text-primary);", text: adm.student_name }),
              adm.lead_is_archived
                ? CRM.el("span", { className: "badge badge-neutral", style: "margin-left:5px;font-size:11px;", text: "Lead Archived" })
                : null,
            ])
          );
          tr.appendChild(CRM.el("td", null, CRM.el("span", { className: "badge badge-course", text: adm.course_title })));
          tr.appendChild(
            CRM.el("td", null, [
              CRM.el("div", { text: adm.phone }),
              CRM.el("div", { className: "text-muted", style: "font-size:12px;", text: adm.email || "No email" }),
            ])
          );
          tr.appendChild(CRM.el("td", { style: "white-space:nowrap;", text: adm.admission_date_display }));
          tr.appendChild(CRM.el("td", null, CRM.lmsBadge(adm.lms_handoff_status)));
          tr.appendChild(CRM.el("td", { className: "text-secondary", style: "font-size:12.5px;", text: adm.lms_student_id || "—" }));
          tr.appendChild(CRM.el("td", null, actions));
          tbody.appendChild(tr);
        });

        pagEl.classList.remove("hidden");
        document.getElementById("admissionsPageInfo").textContent =
          "Page " + pag.page + " of " + pag.total_pages + " (" + pag.total + " admissions)";
        document.getElementById("admissionsPrevPage").disabled = pag.page <= 1;
        document.getElementById("admissionsNextPage").disabled = pag.page >= pag.total_pages;
      } catch (err) {
        errBanner.textContent = err.message;
        errBanner.classList.remove("hidden");
      }
    }

    document.getElementById("lmsConfirmForm").addEventListener("submit", async function (e) {
      e.preventDefault();
      CRM.hideAlert("lmsConfirmAlert");
      const admId = document.getElementById("lmsConfirmAdmissionId").value;
      const studentRef = document.getElementById("lmsStudentRefInput").value.trim();
      const enrollmentRef = document.getElementById("lmsEnrollmentRefInput").value.trim() || null;
      const notes = document.getElementById("lmsConfirmNotes").value.trim() || null;
      if (studentRef.length < 2) {
        CRM.showAlert("lmsConfirmAlert", "Enter the LMS Student ID or reference.");
        return;
      }
      const submitBtn = document.getElementById("lmsConfirmSubmit");
      await CRM.withButtonLock(submitBtn, "Saving...", async function () {
        try {
          await CRM.api("/api/admissions/" + admId + "/lms-manual-confirmation", {
            method: "POST",
            body: { lms_student_id: studentRef, lms_enrollment_id: enrollmentRef, notes: notes },
          });
          CRM.closeModal("lmsConfirmModal");
          CRM.toast("Manual LMS transfer confirmed.");
          loadAdmissions();
        } catch (err) {
          CRM.showAlert("lmsConfirmAlert", err.message);
        }
      });
    });

    let searchTimer = null;
    document.getElementById("admSearch").addEventListener("input", function (e) {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(function () {
        state.search = e.target.value.trim();
        state.page = 1;
        loadAdmissions();
      }, 220);
    });
    document.getElementById("admCourseFilter").addEventListener("change", function (e) {
      state.courseId = e.target.value;
      state.page = 1;
      loadAdmissions();
    });
    document.getElementById("admLmsFilter").addEventListener("change", function (e) {
      state.lmsStatus = e.target.value;
      state.page = 1;
      loadAdmissions();
    });
    document.getElementById("admClearFilters").addEventListener("click", function () {
      state.search = "";
      state.courseId = "";
      state.lmsStatus = "";
      state.page = 1;
      document.getElementById("admSearch").value = "";
      document.getElementById("admCourseFilter").value = "";
      document.getElementById("admLmsFilter").value = "";
      loadAdmissions();
    });
    document.getElementById("admissionsPrevPage").addEventListener("click", function () {
      if (state.page > 1) { state.page -= 1; loadAdmissions(); }
    });
    document.getElementById("admissionsNextPage").addEventListener("click", function () {
      state.page += 1; loadAdmissions();
    });

    window.addEventListener("crm:data-changed", loadAdmissions);
    loadAdmissions();
  });
})();

