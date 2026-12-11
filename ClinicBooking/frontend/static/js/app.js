/* Small progressive enhancements. Every page still works without JavaScript. */
(function () {
  // Show / hide password
  document.querySelectorAll("[data-toggle-password]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var input = document.getElementById(btn.getAttribute("data-toggle-password"));
      var show = input.type === "password";
      input.type = show ? "text" : "password";
      btn.textContent = show ? "Hide" : "Show";
      btn.setAttribute("aria-pressed", show);
    });
  });

  // Confirm before destructive actions
  document.querySelectorAll("form[data-confirm]").forEach(function (f) {
    f.addEventListener("submit", function (e) {
      if (!window.confirm(f.getAttribute("data-confirm"))) e.preventDefault();
    });
  });

  // Pick a date -> load that day's times
  var dateForm = document.getElementById("date-form");
  if (dateForm) {
    dateForm.querySelector("input[type=date]").addEventListener("change", function () { dateForm.submit(); });
  }

  // Live booking summary (visit fee + services - coupon - points)
  var summary = document.getElementById("summary");
  if (summary) {
    var fee = parseFloat(summary.getAttribute("data-fee")) || 0;
    var points = parseInt(summary.getAttribute("data-points"), 10) || 0;
    var pointValue = parseFloat(summary.getAttribute("data-point-value")) || 1;
    var checkUrl = summary.getAttribute("data-check-url");
    var percent = 0, couponCode = "";
    var money = function (n) { return n.toLocaleString("en-US", { maximumFractionDigits: 2 }) + " EGP"; };
    var $ = function (id) { return document.getElementById(id); };
    var couponInput = $("coupon"), couponMsg = $("coupon-msg"), usePoints = $("use-points");

    var update = function () {
      var t = document.querySelector("input[name=time]:checked");
      var svcs = Array.prototype.slice.call(document.querySelectorAll("input[name=service_ids]:checked"));
      var svcTotal = svcs.reduce(function (sum, i) { return sum + parseFloat(i.getAttribute("data-price")); }, 0);
      var subtotal = fee + svcTotal;
      var couponOff = percent ? Math.round(subtotal * percent) / 100 : 0;
      var afterCoupon = subtotal - couponOff;
      var pts = usePoints && usePoints.checked ? Math.min(points, Math.floor(afterCoupon / pointValue + 1e-9)) : 0;
      var ptsOff = pts * pointValue;

      $("sum-time").textContent = t ? t.getAttribute("data-range") : "Choose a time";
      $("sum-service").textContent = svcs.length ? svcs.map(function (i) { return i.getAttribute("data-name"); }).join(", ") : "None";
      $("sum-service-price").textContent = svcs.length ? money(svcTotal) : "—";
      $("row-coupon").hidden = !couponOff;
      $("sum-coupon-label").textContent = "Coupon " + couponCode;
      $("sum-coupon").textContent = "−" + money(couponOff);
      $("row-points").hidden = !pts;
      $("sum-points").textContent = "−" + money(ptsOff) + " (" + pts + " pts)";
      $("sum-total").textContent = money(Math.max(0, afterCoupon - ptsOff));
      $("confirm-btn").disabled = !t;
    };

    var checkCoupon = function () {
      var code = couponInput.value.trim();
      percent = 0; couponCode = "";
      couponMsg.className = "";
      if (!code) { couponMsg.textContent = ""; update(); return; }
      fetch(checkUrl + "?code=" + encodeURIComponent(code), { credentials: "same-origin" })
        .then(function (r) { return r.json(); })
        .then(function (d) {
          if (d.ok) { percent = d.percent; couponCode = d.code; }
          couponMsg.textContent = d.message;
          couponMsg.className = d.ok ? "ok" : "err";
          update();
        })
        .catch(function () { couponMsg.textContent = "Couldn't check the code. It will be checked when you submit."; });
    };

    document.querySelectorAll("input[name=time],input[name=service_ids]").forEach(function (i) { i.addEventListener("change", update); });
    if (usePoints) usePoints.addEventListener("change", update);
    if (couponInput) {
      $("coupon-apply").addEventListener("click", checkCoupon);
      couponInput.addEventListener("change", checkCoupon);
      couponInput.addEventListener("keydown", function (e) { if (e.key === "Enter") { e.preventDefault(); checkCoupon(); } });
      if (couponInput.value.trim()) checkCoupon();
    }
    update();
  }
})();
