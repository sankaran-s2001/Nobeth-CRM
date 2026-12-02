/* Nobeth Analytics CRM - Standalone Public Enquiry Handler */
(function () {
  "use strict";

  function newKey() {
    if (window.crypto && typeof window.crypto.randomUUID === "function") {
      return window.crypto.randomUUID();
    }
    return "enq-" + Date.now() + "-" + Math.random().toString(16).slice(2);
  }

  document.addEventListener("DOMContentLoaded", function () {
    const form = document.getElementById("publicEnquiryForm");
    const errorBox = document.getElementById("enquiryErrorAlert");
    const successCard = document.getElementById("enquirySuccessCard");
    const submitBtn = document.getElementById("enquirySubmitBtn");
    const anotherBtn = document.getElementById("enquiryAnotherBtn");
    if (!form) return;

    let idempotencyKey = newKey();

    function showError(msg) {
      errorBox.textContent = msg;
      errorBox.classList.remove("hidden");
    }

    if (anotherBtn) {
      anotherBtn.addEventListener("click", function () {
        form.reset();
        idempotencyKey = newKey();
        successCard.classList.add("hidden");
        errorBox.classList.add("hidden");
        form.classList.remove("hidden");
      });
    }

    form.addEventListener("submit", async function (e) {
      e.preventDefault();
      errorBox.classList.add("hidden");

      const fullName = document.getElementById("enqFullName").value.trim();
      const phone = document.getElementById("enqPhone").value.trim();
      const email = document.getElementById("enqEmail").value.trim() || null;
      const courseId = Number(document.getElementById("enqCourse").value);
      const message = document.getElementById("enqMessage").value.trim() || null;
      const consentGiven = document.getElementById("enqConsent").checked;
      const websiteUrl = document.getElementById("websiteUrlTrap").value;

      if (fullName.length < 2) {
        showError("Please enter your full name (at least 2 characters).");
        return;
      }
      if (phone.length < 7) {
        showError("Please enter a valid phone number.");
        return;
      }
      if (!courseId) {
        showError("Please select the course you are interested in.");
        return;
      }
      if (!consentGiven) {
        showError("Please check the consent box so our team can contact you.");
        return;
      }

      const origText = submitBtn.textContent;
      submitBtn.disabled = true;
      submitBtn.textContent = "Submitting enquiry...";

      try {
        const resp = await fetch("/api/public/enquiries", {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-Idempotency-Key": idempotencyKey,
          },
          body: JSON.stringify({
            full_name: fullName,
            phone: phone,
            email: email,
            course_id: courseId,
            message: message,
            consent_given: consentGiven,
            idempotency_key: idempotencyKey,
            website_url: websiteUrl,
          }),
        });
        const data = await resp.json().catch(function () { return {}; });
        if (!resp.ok) {
          showError(data.message || "Could not submit your enquiry. Please check your details.");
          return;
        }
        form.classList.add("hidden");
        successCard.classList.remove("hidden");
      } catch (_err) {
        showError("Network error while submitting enquiry. Please try again.");
      } finally {
        submitBtn.disabled = false;
        submitBtn.textContent = origText;
      }
    });
  });
})();

