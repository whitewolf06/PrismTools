(() => {
  const $ = (selector, node = document) => node.querySelector(selector);
  const all = selector => Array.from(document.querySelectorAll(selector));
  const root = document.documentElement;
  const en = root.lang === "en";
  const assets = new URL(".", document.currentScript.src);
  const repo = "whitewolf06/PrismTools";
  const metric = 115263707;

  if (location.hostname === "prismtools.gorbach-dev.ru") {
    window.ym = window.ym || function () { (window.ym.a ||= []).push(arguments); };
    window.ym.l = Date.now();
    const script = document.createElement("script");
    script.src = "https://mc.yandex.ru/metrika/tag.js?id=" + metric;
    script.async = true;
    document.head.append(script);
    window.ym(metric, "init", {
      ssr: true, webvisor: true, clickmap: true, ecommerce: "dataLayer",
      referrer: document.referrer, url: location.href, accurateTrackBounce: true, trackLinks: true
    });
  }
  const goal = name => window.ym?.(metric, "reachGoal", name);

  function setThemeColor() {
    $('meta[name="theme-color"]').content = root.dataset.wlTheme === "legato" ? "#f9fbff" : "#090d16";
  }
  setThemeColor();
  $("[data-theme]").onclick = () => {
    const light = root.dataset.wlTheme !== "legato";
    root.dataset.wlTheme = light ? "legato" : "legato-dark";
    try { localStorage.setItem("prism_theme", root.dataset.wlTheme); } catch {}
    setThemeColor();
  };

  const toggle = $(".toggle");
  function menu(open) {
    toggle.setAttribute("aria-expanded", open);
    $("#nav").classList.toggle("open", open);
  }
  toggle.onclick = () => menu(toggle.getAttribute("aria-expanded") !== "true");
  document.addEventListener("click", event => {
    if (!toggle.contains(event.target)) menu(false);
  });
  document.addEventListener("keydown", event => {
    if (event.key === "Escape" && toggle.getAttribute("aria-expanded") === "true") {
      menu(false);
      toggle.focus();
    }
  });

  // The gallery is a collection of ordinary anchored sections without JavaScript.
  const tabs = all(".dock a");
  $(".dock").setAttribute("role", "tablist");
  function showTool(tab) {
    tabs.forEach(link => {
      const panel = $(link.hash);
      const selected = link === tab;
      link.tabIndex = selected ? 0 : -1;
      link.setAttribute("aria-selected", selected);
      panel.hidden = !selected;
    });
  }
  tabs.forEach((link, index) => {
    const panel = $(link.hash);
    panel.setAttribute("role", "tabpanel");
    panel.setAttribute("aria-labelledby", link.id);
    link.setAttribute("role", "tab");
    link.setAttribute("aria-controls", panel.id);
    link.onclick = event => {
      if (event.metaKey || event.ctrlKey || event.shiftKey) return;
      event.preventDefault();
      showTool(link);
      history.replaceState(null, "", link.hash);
    };
    link.onkeydown = event => {
      const next = {ArrowRight: index + 1, ArrowLeft: index - 1, Home: 0, End: tabs.length - 1, " ": index}[event.key];
      if (next === undefined) return;
      event.preventDefault();
      const target = tabs[(next + tabs.length) % tabs.length];
      target.focus();
      target.click();
    };
  });
  function syncTool() {
    const tab = tabs.find(link => link.hash === location.hash);
    if (tab) showTool(tab);
    else if (!$(".dock [aria-selected=true]")) showTool(tabs[0]);
  }
  syncTool();
  window.addEventListener("hashchange", syncTool);

  all("[data-copy]").forEach(button => {
    let timeout;
    button.onclick = async () => {
      const source = button.previousElementSibling;
      const status = $("span", button);
      try {
        await navigator.clipboard.writeText(source.textContent);
        status.textContent = en ? "Copied" : "Скопировано";
        goal(button.closest("#mcp") ? "copy_mcp_prompt" : "copy_ps_cmd");
      } catch {
        const selection = window.getSelection();
        selection.selectAllChildren(source);
        status.textContent = en ? "Press Ctrl + C" : "Нажмите Ctrl + C";
      }
      clearTimeout(timeout);
      timeout = setTimeout(() => status.textContent = "", 2200);
    };
  });

  all("dialog").forEach(dialog => {
    $("[data-close]", dialog).onclick = () => dialog.close();
    dialog.onclick = event => {
      if (event.target === dialog) dialog.close();
    };
  });
  // Keep a snapshot of every source URL before the first preview starts changing.
  const showcase = $(".showcase");
  const heroLink = $(".preview", showcase);
  const viewer = $("#viewer");
  const scale = $("[data-scale]", viewer);
  const viewport = $(".viewport", viewer);
  const image = $("img", viewport);
  const play = $("[data-play]", viewer);
  const picker = $(".slide-picker", showcase);
  const slides = all("[data-zoom]").map(link => ({
    link,
    src: link.href,
    alt: $("img", link).alt,
    title: link.dataset.title || $("h3", link.closest(".tool")).textContent
  }));
  let current = 0;
  let timer = null;

  function zoom(actual) {
    viewport.classList.toggle("actual", actual);
    viewport.scrollTo(0, 0);
    scale.textContent = actual ? (en ? "Fit" : "Вписать") : "1:1";
  }

  function showSlide(index) {
    current = (index + slides.length) % slides.length;
    const slide = slides[current];
    const number = (current + 1) + " / " + slides.length;
    heroLink.href = slide.src;
    $("img", heroLink).src = slide.src;
    $("img", heroLink).alt = slide.alt;
    $(".slide-label", showcase).textContent = slide.title;
    $(".slide-count", showcase).textContent = number;
    picker.selectedIndex = current;
    if (viewer.open) {
      zoom(false);
      image.src = slide.src;
      image.alt = slide.alt;
      $(".slide-label", viewer).textContent = slide.title;
      $(".slide-count", viewer).textContent = number;
    }
  }

  function setPlaying(active) {
    clearInterval(timer);
    timer = null;
    if (active) {
      zoom(false);
      timer = setInterval(() => showSlide(current + 1), 5000);
    }
    play.classList.toggle("playing", active);
    $("span", play).textContent = active ? (en ? "Pause" : "Пауза") : (en ? "Slideshow" : "Слайд-шоу");
    $(".slide-label", viewer).setAttribute("aria-live", active ? "off" : "polite");
  }

  function openViewer(index, autoplay = false) {
    viewer.showModal();
    showSlide(index);
    setPlaying(autoplay);
    goal("zoom_screenshot");
  }

  function step(delta) {
    if (timer !== null) setPlaying(false);
    showSlide(current + delta);
  }

  slides.forEach(({link, title}, index) => {
    picker.add(new Option((index + 1) + ". " + title));
    link.onclick = event => {
      if (!viewer.showModal || event.metaKey || event.ctrlKey || event.shiftKey) return;
      event.preventDefault();
      openViewer(link === heroLink ? current : index);
    };
  });
  picker.onchange = () => showSlide(picker.selectedIndex);
  $("[data-prev]").onclick = $("[data-view-prev]").onclick = () => step(-1);
  $("[data-next]").onclick = $("[data-view-next]").onclick = () => step(1);
  $("[data-show]").onclick = () => openViewer(current, true);
  play.onclick = () => setPlaying(timer === null);
  viewer.addEventListener("close", () => setPlaying(false));
  document.addEventListener("visibilitychange", () => {
    if (document.hidden && timer !== null) setPlaying(false);
  });
  image.onclick = scale.onclick = () => {
    setPlaying(false);
    zoom(!viewport.classList.contains("actual"));
  };

  document.addEventListener("keydown", event => {
    if (event.altKey || event.ctrlKey || event.metaKey || event.target === picker) return;
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    if (!viewer.open && !showcase.contains(event.target)) {
      if (event.target !== document.body) return;
      const box = showcase.getBoundingClientRect();
      const middle = box.top + box.height / 2;
      if (middle < 0 || middle > window.innerHeight) return;
    }
    event.preventDefault();
    step(event.key === "ArrowLeft" ? -1 : 1);
  });

  // Let the browser handle vertical scrolling, pinch zoom and panning at 1:1.
  for (const surface of [heroLink, viewport]) {
    let start;
    surface.addEventListener("touchstart", event => {
      start = event.touches.length === 1 && !surface.classList.contains("actual")
        ? event.touches[0] : null;
    }, {passive: true});
    surface.addEventListener("touchend", event => {
      if (!start) return;
      const dx = event.changedTouches[0].clientX - start.clientX;
      const dy = event.changedTouches[0].clientY - start.clientY;
      start = null;
      if (Math.abs(dx) > 45 && Math.abs(dx) > 1.5 * Math.abs(dy)) {
        if (event.cancelable) event.preventDefault();
        step(dx < 0 ? 1 : -1);
      }
    }, {passive: false});
  }
  showSlide(0);
  showcase.classList.add("interactive");

  const changelog = $("#history");
  const releases = $(".releases");
  all("[data-history]").forEach(link => {
    link.onclick = async event => {
      if (!changelog.showModal || event.metaKey || event.ctrlKey || event.shiftKey) return;
      event.preventDefault();
      changelog.showModal();
      goal("open_changelog");
      releases.scrollTop = 0;
      if (releases.childElementCount) return;
      releases.textContent = en ? "Loading…" : "Загрузка…";
      try {
        const response = await fetch(new URL("changelog.json", assets));
        if (!response.ok) throw Error(response.status);
        const data = await response.json();
        const content = document.createDocumentFragment();
        data.releases.forEach(release => {
          const heading = document.createElement("h3");
          heading.textContent = "v" + release.version + " · " + release.date;
          const list = document.createElement("ul");
          for (const item of release.items) {
            const li = document.createElement("li");
            li.textContent = item.text;
            list.append(li);
          }
          content.append(heading, list);
        });
        releases.replaceChildren(content);
      } catch {
        releases.textContent = en ? "Open the changelog on GitHub." : "Посмотрите историю изменений на GitHub.";
      }
    };
  });

  all("a[href*='github.com/']").forEach(link => {
    if (link.hasAttribute("data-history")) return;
    link.addEventListener("click", () => goal(link.hasAttribute("data-exe") ? "download_exe"
      : link.hasAttribute("data-zip") ? "download_zip" : "open_github"));
  });

  // Keep working links to the latest release even when GitHub rate-limits its API.
  fetch("https://api.github.com/repos/" + repo + "/releases/latest")
    .then(response => {
      if (!response.ok) throw Error(response.status);
      return response.json();
    })
    .then(release => {
      const items = release.assets || [];
      const setup = items.find(item => /^PrismTools-Setup\.exe$/i.test(item.name))
        || items.find(item => /setup.*\.exe$/i.test(item.name));
      const zip = items.find(item => /\.zip$/i.test(item.name));
      const latest = "https://github.com/" + repo + "/releases/latest";
      const size = item => item?.size ? Math.round(item.size / 1048576) + (en ? " MB" : " МБ") : "—";
      const assetUrl = item => item?.browser_download_url?.startsWith("https://github.com/" + repo + "/releases/download/")
        ? item.browser_download_url : latest;
      all("[data-version]").forEach(element => element.textContent = release.tag_name);
      $("[data-size]").textContent = size(setup);
      $("[data-zipsize]").textContent = size(zip);
      all("[data-zip]").forEach(link => link.href = assetUrl(zip));
      if (setup?.name !== "PrismTools-Setup.exe") all("[data-exe]").forEach(link => link.href = assetUrl(setup));
    })
    .catch(() => {});
})();
