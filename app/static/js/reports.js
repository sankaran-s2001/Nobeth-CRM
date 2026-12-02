/* Nobeth Analytics CRM - Reports Page Controller */
(function () {
  "use strict";

  document.addEventListener("DOMContentLoaded", function () {
    const periodPills = document.getElementById("reportPeriodPills");
    if (!periodPills) return;

    let currentPeriod = "all_time";

    function renderBars(containerId, items, labelKey) {
      const container = document.getElementById(containerId);
      container.innerHTML = "";
      if (!items || items.length === 0) {
        container.appendChild(CRM.el("p", { className: "text-muted", style: "font-size:13px;", text: "No leads recorded in this period." }));
        return;
      }
      const maxVal = items.reduce(function (m, x) { return Math.max(m, x.total_leads); }, 0) || 1;
      items.forEach(function (item) {
        const pct = Math.round((item.total_leads / maxVal) * 100);
        container.appendChild(
          CRM.el("div", { className: "bar-row" }, [
            CRM.el("div", { className: "bar-label-row" }, [
              CRM.el("span", { style: "font-weight:600;", text: item[labelKey] }),
              CRM.el("span", { className: "text-secondary", text: item.total_leads + " leads (" + item.enrolled_leads + " enrolled)" }),
            ]),
            CRM.el("div", { className: "bar-track" }, CRM.el("div", { className: "bar-fill", style: "width:" + pct + "%;" })),
          ])
        );
      });
    }

    function renderTable(tbodyId, items, labelKey) {
      const tbody = document.getElementById(tbodyId);
      tbody.innerHTML = "";
      if (!items || items.length === 0) {
        tbody.appendChild(CRM.el("tr", null, CRM.el("td", { colspan: "4", className: "text-muted", text: "No records in selected period." })));
        return;
      }
      items.forEach(function (item) {
        tbody.appendChild(
          CRM.el("tr", null, [
            CRM.el("td", { style: "font-weight:600;", text: item[labelKey] }),
            CRM.el("td", { text: String(item.total_leads) }),
            CRM.el("td", { text: String(item.enrolled_leads) }),
            CRM.el("td", { text: String(item.conversion_rate) + "%" }),
          ])
        );
      });
    }

    async function loadReport() {
      const errBanner = document.getElementById("reportErrorBanner");
      errBanner.classList.add("hidden");

      const params = new URLSearchParams({ period: currentPeriod });
      if (currentPeriod === "custom") {
        const s = document.getElementById("reportStartDate").value;
        const e = document.getElementById("reportEndDate").value;
        if (!s || !e) {
          errBanner.textContent = "Select both a start date and an end date.";
          errBanner.classList.remove("hidden");
          return;
        }
        params.set("start_date", s);
        params.set("end_date", e);
      }

      try {
        const data = await CRM.api("/api/reports/summary?" + params.toString());
        document.getElementById("repTotalLeads").textContent = String(data.total_leads);
        document.getElementById("repEnrolled").textContent = String(data.enrolled_leads);
        document.getElementById("repConversion").textContent = String(data.conversion_rate) + "%";
        document.getElementById("repFollowupsDue").textContent = String(data.followups_due);
        document.getElementById("repNew").textContent = String(data.new_leads);
        document.getElementById("repContacted").textContent = String(data.contacted_leads);
        document.getElementById("repInterested").textContent = String(data.interested_leads);
        document.getElementById("repLost").textContent = String(data.lost_leads);

        document.getElementById("reportPeriodNote").textContent =
          "Period: " + data.period_label + " · " + data.conversion_formula_note +
          (data.archived_leads > 0 ? " (Includes " + data.archived_leads + " archived historical leads.)" : "");

        renderBars("repCourseBars", data.by_course, "course_title");
        renderTable("repCourseTableBody", data.by_course, "course_title");
        renderBars("repSourceBars", data.by_source, "source");
        renderTable("repSourceTableBody", data.by_source, "source");
      } catch (err) {
        errBanner.textContent = err.message;
        errBanner.classList.remove("hidden");
      }
    }

    const customWrap = document.getElementById("reportCustomRange");
    periodPills.querySelectorAll(".filter-pill").forEach(function (pill) {
      pill.addEventListener("click", function () {
        periodPills.querySelectorAll(".filter-pill").forEach(function (p) { p.classList.remove("active"); });
        pill.classList.add("active");
        currentPeriod = pill.getAttribute("data-period") || "all_time";
        customWrap.classList.toggle("hidden", currentPeriod !== "custom");
        if (currentPeriod !== "custom") loadReport();
      });
    });

    document.getElementById("reportApplyCustomBtn").addEventListener("click", loadReport);
    window.addEventListener("crm:data-changed", loadReport);
    loadReport();
  });
})();

