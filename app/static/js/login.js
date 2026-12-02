/* Nobeth Analytics CRM - Staff Login Handler */
(function () {
  "use strict";

  document.addEventListener("DOMContentLoaded", function () {
    const form = document.getElementById("loginForm");
    const alertBox = document.getElementById("loginAlert");
    const submitBtn = document.getElementById("loginSubmitBtn");
    if (!form) return;

    function showError(msg) {
      alertBox.textContent = msg;
      alertBox.classList.remove("hidden");
    }

    form.addEventListener("submit", async function (e) {
      e.preventDefault();
      alertBox.classList.add("hidden");
      const email = document.getElementById("loginEmail").value.trim();
      const password = document.getElementById("loginPassword").value;

      if (!email || !password) {
        showError("Enter both your email address and password.");
        return;
      }

      const origText = submitBtn.textContent;
      submitBtn.disabled = true;
      submitBtn.textContent = "Signing in...";

      try {
        const resp = await fetch("/api/auth/login", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          credentials: "same-origin",
          body: JSON.stringify({ email: email, password: password }),
        });
        const data = await resp.json().catch(function () { return {}; });
        if (!resp.ok) {
          showError(data.message || "Sign-in failed. Check your credentials.");
          return;
        }
        const nextUrl = form.getAttribute("data-next-url") || "/dashboard";
        window.location.href = nextUrl;
      } catch (_err) {
        showError("Unable to reach server. Please try again.");
      } finally {
        submitBtn.disabled = false;
        submitBtn.textContent = origText;
      }
    });
  });
})();

