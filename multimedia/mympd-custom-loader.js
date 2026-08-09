/* Traumuhr: myMPD custom_js stub (size limit) — loads full script via /traum/ */
(function () {
  if (document.getElementById("traumCustomJs")) return;
  var s = document.createElement("script");
  s.id = "traumCustomJs";
  s.src = "/traum/mympd-custom.js?v=42";
  document.head.appendChild(s);
})();
