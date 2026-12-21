/* PrismTools Landing JS: live GitHub Releases download resolver + manual language persistence */
(function () {
  var REPO = "whitewolf06/PrismTools";
  var FALLBACK_URL = "https://github.com/" + REPO + "/releases/latest";

  // Persist explicit user clicks on RU / EN links so browser auto-redirect respects choice
  document.querySelectorAll("[data-set-lang]").forEach(function (el) {
    el.addEventListener("click", function () {
      try {
        localStorage.setItem("prism_lang", el.getAttribute("data-set-lang") || "ru");
      } catch (e) {}
    });
  });

  // Live GitHub Releases API fetch (non-blocking)
  fetch("https://api.github.com/repos/" + REPO + "/releases/latest", {
    headers: { Accept: "application/vnd.github+json" }
  })
    .then(function (r) {
      if (!r.ok) throw new Error("HTTP " + r.status);
      return r.json();
    })
    .then(function (rel) {
      var tag = rel.tag_name || "";
      var assets = Array.isArray(rel.assets) ? rel.assets : [];
      var exe =
        assets.find(function (a) {
          return /setup.*\.exe$/i.test(a.name || "");
        }) ||
        assets.find(function (a) {
          return /\.exe$/i.test(a.name || "");
        });

      var dlUrl = exe && exe.browser_download_url ? exe.browser_download_url : rel.html_url || FALLBACK_URL;
      var sizeMb = exe && exe.size ? (exe.size / (1024 * 1024)).toFixed(0) : "";
      var isEn = (document.documentElement.lang || "").toLowerCase().indexOf("en") === 0;

      document.querySelectorAll("[data-download-btn]").forEach(function (btn) {
        btn.setAttribute("href", dlUrl);
      });

      if (tag) {
        document.querySelectorAll("[data-release-version]").forEach(function (el) {
          el.textContent = tag;
        });
      }

      if (sizeMb) {
        document.querySelectorAll("[data-release-size]").forEach(function (el) {
          el.textContent = isEn ? sizeMb + " MB · Setup EXE" : sizeMb + " МБ · Установщик EXE";
        });
      }
    })
    .catch(function () {
      // Keep clean fallback link to /releases/latest
    });
})();
