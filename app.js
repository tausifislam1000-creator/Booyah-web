/* BOOYAH TOURNAMENT — countdown + copy buttons */
(function () {
  "use strict";

  function pad(n) { return String(n).padStart(2, "0"); }

  function tickCountdowns() {
    var now = Math.floor(Date.now() / 1000);
    document.querySelectorAll(".countdown").forEach(function (el) {
      var target = parseInt(el.getAttribute("data-deadline") || "0", 10);
      var doneText = el.getAttribute("data-done") || "Ended";
      var diff = target - now;
      if (diff <= 0) {
        el.innerHTML = '<span class="cd-unit"><b>0</b><small>' + doneText + '</small></span>';
        return;
      }
      var days = Math.floor(diff / 86400);
      var hrs = Math.floor((diff % 86400) / 3600);
      var mins = Math.floor((diff % 3600) / 60);
      var secs = diff % 60;
      var map = { days: days, hrs: hrs, min: mins, sec: secs };
      el.querySelectorAll("[data-part]").forEach(function (node) {
        node.textContent = map[node.getAttribute("data-part")];
      });
    });
  }

  document.addEventListener("click", function (ev) {
    var btn = ev.target.closest(".copy");
    if (!btn) return;
    var text = btn.getAttribute("data-copy") || "";
    var fallback = function () {
      var ta = document.createElement("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      try { document.execCommand("copy"); } catch (err) {}
      document.body.removeChild(ta);
      done();
    };
    function done() {
      var old = btn.textContent;
      btn.textContent = "Copied!";
      btn.classList.add("copied");
      setTimeout(function () {
        btn.textContent = old;
        btn.classList.remove("copied");
      }, 1400);
    }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done).catch(fallback);
    } else {
      fallback();
    }
  });

  tickCountdowns();
  setInterval(tickCountdowns, 1000);
})();