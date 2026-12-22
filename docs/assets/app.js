/* PrismTools Landing JS: Legato UI theme switcher + live GitHub Releases resolver + copy helper */
(function () {
  var REPO = "whitewolf06/PrismTools";
  var YM_ID = 115263707;
  var PERMANENT_SETUP_URL = "https://github.com/" + REPO + "/releases/latest/download/PrismTools-Setup.exe";
  var FALLBACK_RELEASES_URL = "https://github.com/" + REPO + "/releases/latest";

  function trackGoal(goalName) {
    try {
      if (typeof window.ym === "function") {
        window.ym(YM_ID, "reachGoal", goalName);
      }
    } catch (e) {}
  }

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
      trackGoal("copy_ps_cmd");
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

  // 4. Screenshot zoom lightbox (native <dialog> with Fit / 1:1 toggle)
  var zoomTargets = document.querySelectorAll("[data-lightbox]");
  if (zoomTargets.length) {
    var isEnPage = (root.lang || "").toLowerCase().indexOf("en") === 0;
    var dlg = document.createElement("dialog");
    dlg.className = "pt-lightbox";
    dlg.setAttribute("aria-label", isEnPage ? "Screenshot preview" : "Просмотр скриншота");
    dlg.innerHTML =
      '<div class="pt-lb-bar">' +
      '  <span class="pt-lb-title" data-lb-title></span>' +
      '  <div class="pt-lb-actions">' +
      '    <button type="button" class="pt-lb-btn" data-lb-scale>1:1</button>' +
      '    <button type="button" class="pt-lb-btn" data-lb-close aria-label="' + (isEnPage ? "Close" : "Закрыть") + '">✕</button>' +
      "  </div>" +
      "</div>" +
      '<div class="pt-lb-stage" data-lb-stage><img class="pt-lb-img" data-lb-img alt=""></div>';
    document.body.appendChild(dlg);

    var lbTitle = dlg.querySelector("[data-lb-title]");
    var lbStage = dlg.querySelector("[data-lb-stage]");
    var lbImg = dlg.querySelector("[data-lb-img]");
    var lbScale = dlg.querySelector("[data-lb-scale]");
    var lbClose = dlg.querySelector("[data-lb-close]");

    var setActual = function (actual) {
      lbStage.classList.toggle("is-actual", actual);
      lbScale.textContent = actual ? (isEnPage ? "Fit" : "Вписать") : "1:1";
    };

    var openLightbox = function (trigger) {
      var img = trigger.tagName === "IMG" ? trigger : trigger.querySelector("img");
      if (!img) return;
      trackGoal("zoom_screenshot");
      lbImg.src = img.currentSrc || img.getAttribute("src") || "";
      lbImg.alt = img.alt || "";
      lbTitle.textContent = trigger.getAttribute("data-lightbox-title") || img.alt || "PrismTools";
      setActual(false);
      if (typeof dlg.showModal === "function") {
        dlg.showModal();
      } else {
        dlg.setAttribute("open", "");
      }
    };

    zoomTargets.forEach(function (el) {
      el.addEventListener("click", function () {
        openLightbox(el);
      });
      el.addEventListener("keydown", function (ev) {
        if (ev.key === "Enter" || ev.key === " ") {
          ev.preventDefault();
          openLightbox(el);
        }
      });
    });

    lbScale.addEventListener("click", function () {
      setActual(!lbStage.classList.contains("is-actual"));
    });
    lbImg.addEventListener("click", function () {
      setActual(!lbStage.classList.contains("is-actual"));
    });
    lbClose.addEventListener("click", function () {
      dlg.close();
    });
    dlg.addEventListener("click", function (ev) {
      if (ev.target === dlg) dlg.close();
    });
  }

  // 4b. Yandex.Metrika click goals (EXE download, ZIP download, GitHub)
  document.querySelectorAll("[data-download-btn]").forEach(function (el) {
    el.addEventListener("click", function () {
      trackGoal("download_exe");
    });
  });
  document.querySelectorAll("[data-portable-link]").forEach(function (el) {
    el.addEventListener("click", function () {
      trackGoal("download_zip");
    });
  });
  document.querySelectorAll('a[href*="github.com/' + REPO + '"]').forEach(function (el) {
    if (el.hasAttribute("data-download-btn") || el.hasAttribute("data-portable-link")) return;
    el.addEventListener("click", function () {
      trackGoal("open_github");
    });
  });

  // 4c. Live Single-Source Changelog modal (reads ./assets/changelog.json or ../assets/changelog.json)
  var clTriggers = document.querySelectorAll("[data-open-changelog]");
  if (clTriggers.length) {
    var isEnCl = (root.lang || "").toLowerCase().indexOf("en") === 0;
    var clJsonUrl = isEnCl ? "../assets/changelog.json" : "./assets/changelog.json";
    var clDlg = document.createElement("dialog");
    clDlg.className = "pt-changelog-dlg";
    clDlg.setAttribute("aria-label", isEnCl ? "Changelog" : "История изменений");
    clDlg.innerHTML =
      '<div class="pt-lb-bar">' +
      '  <span class="pt-lb-title">' + (isEnCl ? "PrismTools — Release History" : "PrismTools — История изменений") + "</span>" +
      '  <div class="pt-lb-actions">' +
      '    <a class="pt-lb-btn" href="https://github.com/' + REPO + '/blob/main/CHANGELOG.md" target="_blank" rel="noopener">GitHub ↗</a>' +
      '    <button type="button" class="pt-lb-btn" data-cl-close aria-label="' + (isEnCl ? "Close" : "Закрыть") + '">✕</button>' +
      "  </div>" +
      "</div>" +
      '<div class="pt-cl-body" data-cl-body><p style="margin:0;color:var(--wl-text-2);">' +
      (isEnCl ? "Loading changelog…" : "Загрузка истории изменений…") +
      "</p></div>";
    document.body.appendChild(clDlg);

    var clBody = clDlg.querySelector("[data-cl-body]");
    var clLoaded = false;

    function escHtml(s) {
      return String(s || "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
        .replace(/`([^`]+)`/g, "<code>$1</code>");
    }

    function openChangelogModal(ev) {
      ev.preventDefault();
      trackGoal("open_changelog");
      if (typeof clDlg.showModal === "function") {
        clDlg.showModal();
      } else {
        clDlg.setAttribute("open", "");
      }
      if (clLoaded) return;
      clLoaded = true;
      fetch(clJsonUrl)
        .then(function (r) {
          if (!r.ok) throw new Error("HTTP " + r.status);
          return r.json();
        })
        .then(function (data) {
          var rels = Array.isArray(data.releases) ? data.releases.slice(0, 12) : [];
          if (!rels.length) throw new Error("empty");
          clBody.innerHTML = rels
            .map(function (rel) {
              var items = (rel.items || [])
                .map(function (it) {
                  var cls = it && it.sub ? ' class="is-sub"' : "";
                  var txt = it && typeof it === "object" ? it.text : it;
                  return "<li" + cls + ">" + escHtml(txt) + "</li>";
                })
                .join("");
              return (
                '<article class="pt-cl-release">' +
                '  <div class="pt-cl-head"><span class="pt-cl-ver">v' + escHtml(rel.version) + '</span><span class="pt-cl-date">' + escHtml(rel.date) + "</span></div>" +
                '  <ul class="pt-cl-list">' + items + "</ul>" +
                "</article>"
              );
            })
            .join("");
        })
        .catch(function () {
          clBody.innerHTML =
            '<p style="margin:0;color:var(--wl-text-2);">' +
            (isEnCl ? "Could not load local changelog. Open full history on GitHub." : "Не удалось загрузить историю. Откройте полный список на GitHub.") +
            "</p>";
        });
    }

    clTriggers.forEach(function (el) {
      el.addEventListener("click", openChangelogModal);
    });
    clDlg.querySelector("[data-cl-close]").addEventListener("click", function () {
      clDlg.close();
    });
    clDlg.addEventListener("click", function (ev) {
      if (ev.target === clDlg) clDlg.close();
    });
  }

  // 5. Live GitHub Releases API fetch (non-blocking)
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
