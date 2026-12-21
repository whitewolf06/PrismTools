/* PrismTools Landing JS: Legato UI theme switcher + live GitHub Releases resolver + copy helper */
(function () {
  var REPO = "whitewolf06/PrismTools";
  var PERMANENT_SETUP_URL = "https://github.com/" + REPO + "/releases/latest/download/PrismTools-Setup.exe";
  var FALLBACK_RELEASES_URL = "https://github.com/" + REPO + "/releases/latest";

  // 1. Live Legato Dark / Legato Light theme toggle (Dark-First default)
  var root = document.documentElement;
  try {
    var savedTheme = localStorage.getItem("prism_theme");
    if (savedTheme === "legato" || savedTheme === "legato-dark") {
      root.setAttribute("data-wl-theme", savedTheme);
    }
  } catch (e) {}

  var themeBtn = document.querySelector("[data-theme-toggle]");
  if (themeBtn) {
    themeBtn.addEventListener("click", function () {
      var cur = root.getAttribute("data-wl-theme") === "legato" ? "legato" : "legato-dark";
      var next = cur === "legato-dark" ? "legato" : "legato-dark";
      root.setAttribute("data-wl-theme", next);
      try {
        localStorage.setItem("prism_theme", next);
      } catch (e) {}
    });
  }

  // 2. Persist explicit RU / EN selection
  document.querySelectorAll("[data-set-lang]").forEach(function (el) {
    el.addEventListener("click", function () {
      try {
        localStorage.setItem("prism_lang", el.getAttribute("data-set-lang") || "ru");
      } catch (e) {}
    });
  });

  // 3. Copy-command helper in the quick-start band
  document.querySelectorAll("[data-copy-text]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var text = btn.getAttribute("data-copy-text") || "";
      if (!text || !navigator.clipboard) return;
      navigator.clipboard.writeText(text).then(function () {
        var orig = btn.textContent;
        var isEn = (root.lang || "").toLowerCase().indexOf("en") === 0;
        btn.textContent = isEn ? "Copied ✓" : "Скопировано ✓";
        setTimeout(function () {
          btn.textContent = orig;
        }, 1800);
      });
    });
  });

  // 4. Live GitHub Releases API fetch (non-blocking)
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

      var exactSetup = assets.find(function (a) {
        return /^prismtools-setup\.exe$/i.test(a.name || "");
      });
      var anySetup =
        exactSetup ||
        assets.find(function (a) {
          return /setup.*\.exe$/i.test(a.name || "");
        }) ||
        assets.find(function (a) {
          return /\.exe$/i.test(a.name || "");
        });
      var portableZip = assets.find(function (a) {
        return /\.zip$/i.test(a.name || "");
      });

      var dlUrl = exactSetup
        ? PERMANENT_SETUP_URL
        : anySetup && anySetup.browser_download_url
          ? anySetup.browser_download_url
          : rel.html_url || FALLBACK_RELEASES_URL;

      var sizeMb = anySetup && anySetup.size ? (anySetup.size / (1024 * 1024)).toFixed(0) : "";
      var isEn = (root.lang || "").toLowerCase().indexOf("en") === 0;
      var isWebSetup = Boolean(exactSetup);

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
          if (isEn) {
            el.textContent = isWebSetup ? sizeMb + " MB · Web Installer" : sizeMb + " MB · Setup EXE";
          } else {
            el.textContent = isWebSetup ? sizeMb + " МБ · Онлайн-установщик" : sizeMb + " МБ · Установщик EXE";
          }
        });
      }

      if (portableZip && portableZip.browser_download_url) {
        var zipMb = portableZip.size ? " (" + (portableZip.size / (1024 * 1024)).toFixed(0) + (isEn ? " MB)" : " МБ)") : "";
        document.querySelectorAll("[data-portable-link]").forEach(function (el) {
          el.setAttribute("href", portableZip.browser_download_url);
          if (el.hasAttribute("data-portable-short")) {
            el.textContent = (isEn ? "Portable ZIP" : "Портативный ZIP") + zipMb;
          }
        });
      }
    })
    .catch(function () {
      // Keep permanent Setup.exe URL intact
    });
})();
