/* Nobeth Analytics CRM - Settings, Courses & SQLite Backup Controller */
(function () {
  "use strict";

  document.addEventListener("DOMContentLoaded", function () {
    const coursesTbody = document.getElementById("coursesTableBody");
    if (!coursesTbody) return;

    // Ensure password fields always start empty (never prefilled by browser autofill)
    ["currPwd", "newPwd", "confPwd"].forEach(function (id) {
      const inp = document.getElementById(id);
      if (inp) inp.value = "";
    });

    function formatBytes(bytes) {
      if (!bytes) return "0 B";
      if (bytes < 1024) return bytes + " B";
      if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + " KB";
      return (bytes / (1024 * 1024)).toFixed(2) + " MB";
    }

    async function loadSystemInfo() {
      const kv = document.getElementById("settingsSystemKv");
      const backupsEl = document.getElementById("backupsList");
      try {
        const info = await CRM.api("/api/settings/info");
        kv.innerHTML = "";
        [
          ["Application Version", "v" + info.version + " (" + info.environment + ")"],
          ["Configured Timezone", info.timezone],
          ["SQLite Status", info.database_status],
          ["Database Path", info.database_path + " (" + formatBytes(info.database_size_bytes) + ")"],
          ["LMS Handoff Mode", info.lms_mode_label],
        ].forEach(function (pair) {
          kv.appendChild(
            CRM.el("div", { className: "kv-row" }, [
              CRM.el("span", { className: "kv-key", text: pair[0] }),
              CRM.el("span", { className: "kv-val", text: pair[1] }),
            ])
          );
        });

        backupsEl.innerHTML = "";
        const list = info.backups || [];
        if (list.length === 0) {
          backupsEl.appendChild(CRM.el("p", { className: "text-muted", text: "No backups created yet." }));
        } else {
          list.slice(0, 6).forEach(function (b) {
            backupsEl.appendChild(
              CRM.el("div", { className: "kv-row" }, [
                CRM.el("span", { text: b.filename + " (" + formatBytes(b.size_bytes) + ")" }),
                CRM.el("a", {
                  href: "/api/settings/backups/" + encodeURIComponent(b.filename),
                  className: "btn btn-outline btn-sm",
                  text: "Download",
                }),
              ])
            );
          });
        }
      } catch (err) {
        kv.innerHTML = "";
        kv.appendChild(CRM.el("div", { className: "text-danger", text: err.message }));
      }
    }

    async function loadCourses() {
      const errBanner = document.getElementById("coursesErrorBanner");
      errBanner.classList.add("hidden");
      try {
        const courses = await CRM.api("/api/courses?include_inactive=true");
        coursesTbody.innerHTML = "";
        if (!courses.length) {
          coursesTbody.appendChild(
            CRM.el("tr", null, CRM.el("td", { colspan: "7", className: "text-muted", text: "No courses configured." }))
          );
          return;
        }
        courses.forEach(function (c) {
          const tr = CRM.el("tr");
          tr.appendChild(
            CRM.el("td", null, [
              CRM.el("div", { style: "font-weight:600;", text: c.title }),
              c.description ? CRM.el("div", { className: "text-muted", style: "font-size:12px;max-width:420px;", text: c.description }) : null,
            ])
          );
          tr.appendChild(CRM.el("td", { text: c.duration_text || "—" }));
          tr.appendChild(CRM.el("td", { text: c.level || "—" }));
          tr.appendChild(CRM.el("td", { text: String(c.lead_count) }));
          tr.appendChild(CRM.el("td", { text: String(c.admission_count) }));
          tr.appendChild(
            CRM.el(
              "td",
              null,
              CRM.el("span", {
                className: "badge " + (c.is_active ? "badge-enrolled" : "badge-neutral"),
                text: c.is_active ? "Active" : "Inactive",
              })
            )
          );
          tr.appendChild(
            CRM.el("td", null, [
              CRM.el("div", { style: "display:flex;gap:6px;flex-wrap:wrap;" }, [
                CRM.el("button", {
                  type: "button",
                  className: "btn btn-outline btn-sm",
                  text: "Edit",
                  onClick: function () {
                    CRM.hideAlert("courseFormAlert");
                    document.getElementById("courseFormId").value = String(c.id);
                    document.getElementById("courseModalTitle").textContent = "Edit Course";
                    document.getElementById("courseTitle").value = c.title;
                    document.getElementById("courseDuration").value = c.duration_text || "";
                    document.getElementById("courseLevel").value = c.level || "beginner";
                    document.getElementById("courseOrder").value = String(c.display_order || 10);
                    document.getElementById("courseDescription").value = c.description || "";
                    CRM.openModal("courseModal");
                  },
                }),
                CRM.el("button", {
                  type: "button",
                  className: c.is_active ? "btn btn-danger-outline btn-sm" : "btn btn-success btn-sm",
                  text: c.is_active ? "Deactivate" : "Activate",
                  onClick: async function (ev) {
                    const action = c.is_active ? "Deactivate" : "Activate";
                    const ok = await CRM.confirmDialog(
                      action + " Course",
                      c.is_active
                        ? "Deactivate '" + c.title + "'? It will be hidden from new public enquiries while existing leads and admissions stay intact."
                        : "Activate '" + c.title + "' so it appears on new lead and enquiry forms?",
                      action,
                      c.is_active ? "btn-danger" : "btn-success"
                    );
                    if (!ok) return;
                    await CRM.withButtonLock(ev.currentTarget, "...", async function () {
                      await CRM.api("/api/courses/" + c.id, {
                        method: "PATCH",
                        body: { is_active: !c.is_active },
                      });
                      CRM.toast("Course " + (c.is_active ? "deactivated" : "activated") + ".");
                      loadCourses();
                    });
                  },
                }),
              ]),
            ])
          );
          coursesTbody.appendChild(tr);
        });
      } catch (err) {
        errBanner.textContent = err.message;
        errBanner.classList.remove("hidden");
      }
    }

    document.getElementById("addCourseBtn").addEventListener("click", function () {
      CRM.hideAlert("courseFormAlert");
      document.getElementById("courseForm").reset();
      document.getElementById("courseFormId").value = "";
      document.getElementById("courseModalTitle").textContent = "Add Course";
      document.getElementById("courseOrder").value = "10";
      CRM.openModal("courseModal");
    });

    document.getElementById("courseForm").addEventListener("submit", async function (e) {
      e.preventDefault();
      CRM.hideAlert("courseFormAlert");
      const id = document.getElementById("courseFormId").value;
      const payload = {
        title: document.getElementById("courseTitle").value.trim(),
        duration_text: document.getElementById("courseDuration").value.trim() || null,
        level: document.getElementById("courseLevel").value,
        display_order: Number(document.getElementById("courseOrder").value) || 10,
        description: document.getElementById("courseDescription").value.trim() || null,
      };
      if (payload.title.length < 2) {
        CRM.showAlert("courseFormAlert", "Course title must be at least 2 characters.");
        return;
      }
      const btn = document.getElementById("courseFormSubmit");
      await CRM.withButtonLock(btn, "Saving...", async function () {
        try {
          if (id) {
            await CRM.api("/api/courses/" + id, { method: "PATCH", body: payload });
            CRM.toast("Course updated.");
          } else {
            await CRM.api("/api/courses", { method: "POST", body: payload });
            CRM.toast("Course added.");
          }
          CRM.closeModal("courseModal");
          loadCourses();
        } catch (err) {
          CRM.showAlert("courseFormAlert", err.message);
        }
      });
    });

    document.getElementById("createBackupBtn").addEventListener("click", async function (ev) {
      await CRM.withButtonLock(ev.currentTarget, "Backing up...", async function () {
        try {
          const res = await CRM.api("/api/settings/backup", { method: "POST" });
          CRM.toast(res.message);
          loadSystemInfo();
        } catch (err) {
          CRM.toast(err.message, "error");
        }
      });
    });

    document.getElementById("changePasswordForm").addEventListener("submit", async function (e) {
      e.preventDefault();
      CRM.hideAlert("pwdAlert");
      const curr = document.getElementById("currPwd").value;
      const np = document.getElementById("newPwd").value;
      const cp = document.getElementById("confPwd").value;
      if (!curr || !np || !cp) {
        CRM.showAlert("pwdAlert", "Fill in all password fields.");
        return;
      }
      if (np !== cp) {
        CRM.showAlert("pwdAlert", "New password and confirmation do not match.");
        return;
      }
      const btn = document.getElementById("changePwdSubmit");
      await CRM.withButtonLock(btn, "Updating...", async function () {
        try {
          const res = await CRM.api("/api/auth/change-password", {
            method: "POST",
            body: { current_password: curr, new_password: np, confirm_password: cp },
          });
          if (res && res.csrf_token) CRM.setCsrfToken(res.csrf_token);
          document.getElementById("changePasswordForm").reset();
          CRM.showAlert("pwdAlert", "Password updated. Other sessions have been invalidated.", "success");
          CRM.toast("Password updated.");
        } catch (err) {
          CRM.showAlert("pwdAlert", err.message, "error");
        }
      });
    });

    document.getElementById("settingsLogoutBtn").addEventListener("click", async function () {
      try {
        await CRM.api("/api/auth/logout", { method: "POST" });
      } catch (_e) {}
      window.location.href = "/login";
    });

    loadSystemInfo();
    loadCourses();
  });
})();

