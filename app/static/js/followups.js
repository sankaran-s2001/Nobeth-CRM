/* Nobeth Analytics CRM - Follow-ups Queue Controller */
(function () {
  "use strict";

  document.addEventListener("DOMContentLoaded", function () {
    const tbody = document.getElementById("followupsTableBody");
    if (!tbody) return;

    let currentBucket = "due";

    async function loadFollowups() {
      const errBanner = document.getElementById("followupsErrorBanner");
      const emptyEl = document.getElementById("followupsEmptyState");
      errBanner.classList.add("hidden");

      try {
        const res = await CRM.api("/api/follow-ups?bucket=" + encodeURIComponent(currentBucket));
        const items = res.items || [];
        const counts = res.counts || {};

        document.getElementById("cntDue").textContent = String(counts.due_total || 0);
        document.getElementById("cntOverdue").textContent = String(counts.overdue || 0);
        document.getElementById("cntToday").textContent = String(counts.due_today || 0);
        document.getElementById("cntUpcoming").textContent = String(counts.upcoming || 0);
        document.getElementById("cntCompleted").textContent = String(counts.completed || 0);
        document.getElementById("cntCancelled").textContent = String(counts.cancelled || 0);

        tbody.innerHTML = "";
        if (items.length === 0) {
          emptyEl.classList.remove("hidden");
          return;
        }
        emptyEl.classList.add("hidden");

        items.forEach(function (fu) {
          const tr = CRM.el("tr");
          const bucketCls =
            fu.bucket === "overdue"
              ? "badge-overdue"
              : fu.bucket === "due_today"
              ? "badge-today"
              : fu.bucket === "completed"
              ? "badge-completed"
              : fu.bucket === "cancelled"
              ? "badge-neutral"
              : "badge-upcoming";
          const statusLabel =
            fu.bucket === "overdue" ? "Overdue" : fu.bucket === "due_today" ? "Due Today" : fu.status;

          const actions = CRM.el("div", { style: "display:flex;gap:6px;flex-wrap:wrap;" }, [
            CRM.el("a", { href: "/leads/" + fu.lead_id, className: "btn btn-outline btn-sm", text: "Open Lead" }),
            fu.status === "Pending"
              ? CRM.el("button", {
                  type: "button",
                  className: "btn btn-success btn-sm",
                  text: "Complete",
                  onClick: async function (ev) {
                    await CRM.withButtonLock(ev.currentTarget, "...", async function () {
                      await CRM.api("/api/follow-ups/" + fu.id + "/complete", { method: "POST" });
                      CRM.toast("Follow-up completed.");
                      CRM.emitDataChanged({ type: "followup" });
                    });
                  },
                })
              : null,
            fu.status === "Pending"
              ? CRM.el("button", {
                  type: "button",
                  className: "btn btn-outline btn-sm",
                  text: "Reschedule",
                  onClick: function () { CRM.openRescheduleFollowupModal(fu); },
                })
              : null,
            fu.status === "Pending"
              ? CRM.el("button", {
                  type: "button",
                  className: "btn btn-danger-outline btn-sm",
                  text: "Cancel",
                  onClick: function () { CRM.openCancelFollowupModal(fu.id); },
                })
              : null,
          ]);

          tr.appendChild(
            CRM.el("td", null, [
              CRM.el("a", { href: "/leads/" + fu.lead_id, style: "font-weight:600;color:var(--text-primary);", text: fu.lead_name }),
              CRM.el("div", { className: "text-muted", style: "font-size:11.5px;", text: fu.lead_status }),
            ])
          );
          tr.appendChild(
            CRM.el(
              "td",
              null,
              CRM.isDemoMode()
                ? CRM.el("span", { text: fu.lead_phone })
                : CRM.el("a", { href: "tel:" + fu.lead_phone, text: fu.lead_phone })
            )
          );
          tr.appendChild(CRM.el("td", { text: fu.course_title }));
          tr.appendChild(
            CRM.el("td", null, [
              CRM.el("div", { style: "font-weight:600;", text: fu.title }),
              fu.notes ? CRM.el("div", { className: "text-muted", style: "font-size:12px;", text: fu.notes }) : null,
              fu.cancellation_reason
                ? CRM.el("div", { className: "text-muted", style: "font-size:12px;", text: "Reason: " + fu.cancellation_reason })
                : null,
            ])
          );
          tr.appendChild(
            CRM.el("td", {
              className: fu.is_overdue ? "text-danger" : "",
              style: "font-weight:500;white-space:nowrap;",
              text: fu.due_at_display,
            })
          );
          tr.appendChild(CRM.el("td", null, CRM.el("span", { className: "badge " + bucketCls, text: statusLabel })));
          tr.appendChild(CRM.el("td", null, actions));
          tbody.appendChild(tr);
        });
      } catch (err) {
        errBanner.textContent = err.message;
        errBanner.classList.remove("hidden");
      }
    }

    document.querySelectorAll("#followupBucketTabs .filter-pill").forEach(function (pill) {
      pill.addEventListener("click", function () {
        document.querySelectorAll("#followupBucketTabs .filter-pill").forEach(function (p) {
          p.classList.remove("active");
        });
        pill.classList.add("active");
        currentBucket = pill.getAttribute("data-bucket") || "due";
        loadFollowups();
      });
    });

    document.getElementById("openNewFollowupBtn").addEventListener("click", function () {
      CRM.openFollowupModal(null);
    });
    document.getElementById("emptyNewFollowupBtn").addEventListener("click", function () {
      CRM.openFollowupModal(null);
    });

    window.addEventListener("crm:data-changed", loadFollowups);
    loadFollowups();
  });
})();

