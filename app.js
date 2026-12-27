/* Good Only — client app. Fetches data/stories.json fresh on every load. */
(function () {
  "use strict";

  var SITE_URL = "https://3784127193.github.io/goodnews-app/";
  var REPO_ISSUES = "https://github.com/3784127193/goodnews-app/issues/new";
  var BOUNTY_URL = "https://poidh.xyz/base/bounty/1627";
  var PAGE_SIZE = 24;

  var CATS = {
    all: { label: "All good news", short: "All", dot: "#2d7a56" },
    science: { label: "Science", zh: "科学突破", dot: "#5b63d8", color: "#4a53b8", light: "#a8b0ff", grad: ["#2a347a", "#5b5fd0", "#8668c7"], word: "Discovery" },
    environment: { label: "Environment", zh: "环境", dot: "#2e8b57", color: "#26774a", light: "#7fdca9", grad: ["#174c38", "#267e56", "#69a84f"], word: "Nature" },
    kindness: { label: "Kindness", zh: "善举", dot: "#e07a3c", color: "#c95b2c", light: "#ffab7a", grad: ["#9e3e24", "#d66636", "#ea9a42"], word: "Kindness" },
    community: { label: "Community", zh: "社区", dot: "#c7922e", color: "#a6741d", light: "#f2ca6b", grad: ["#6e4814", "#a97822", "#d3a343"], word: "Together" },
    health: { label: "Health", zh: "健康", dot: "#268f8a", color: "#1e7d78", light: "#7adcd5", grad: ["#125955", "#1f8a82", "#52b79a"], word: "Wellbeing" },
  };

  var ICONS = {
    science: '<svg width="44" height="44" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="2"/><ellipse cx="12" cy="12" rx="10" ry="4" transform="rotate(30 12 12)"/><ellipse cx="12" cy="12" rx="10" ry="4" transform="rotate(-30 12 12)"/></svg>',
    environment: '<svg width="44" height="44" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M20 4c-8 0-14 4-14 11 0 2 1 4 2 5 1-6 5-10 10-11-4 2-7 5-8 11 7 1 10-6 10-16Z"/></svg>',
    kindness: '<svg width="44" height="44" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M19.5 12.6 12 20l-7.5-7.4A5 5 0 1 1 12 6.2a5 5 0 1 1 7.5 6.4Z"/></svg>',
    community: '<svg width="44" height="44" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><circle cx="9" cy="8" r="3"/><circle cx="17" cy="9" r="2.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0M14 14.5a5.5 5.5 0 0 1 7.5 5"/></svg>',
    health: '<svg width="44" height="44" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M3 12h4l2.5-6 4.5 12 2.5-6H21"/><path d="M12 21c-5-3.5-8-6.5-8-10" opacity="0.25"/></svg>',
  };

  var state = {
    stories: [],
    meta: null,
    category: "all",
    query: "",
    savedOnly: false,
    sort: "curated",
    saved: loadSaved(),
    visibleLimit: PAGE_SIZE,
    activeModalId: null,
  };

  var el = {
    grid: document.getElementById("cardsGrid"),
    catPills: document.getElementById("catPills"),
    search: document.getElementById("searchInput"),
    sort: document.getElementById("sortSelect"),
    savedToggle: document.getElementById("savedToggle"),
    savedCount: document.getElementById("savedCount"),
    resultSummary: document.getElementById("resultSummary"),
    activeFilters: document.getElementById("activeFilters"),
    empty: document.getElementById("emptyState"),
    loadMore: document.getElementById("loadMoreBtn"),
    storyModal: document.getElementById("storyModal"),
    modalBody: document.getElementById("modalBody"),
    howModal: document.getElementById("howModal"),
    howBody: document.getElementById("howBody"),
    toast: document.getElementById("toast"),
  };

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  function loadSaved() {
    try { return JSON.parse(localStorage.getItem("goodonly-saved") || "[]"); } catch (e) { return []; }
  }
  function persistSaved() {
    try { localStorage.setItem("goodonly-saved", JSON.stringify(state.saved)); } catch (e) {}
  }

  var toastTimer = null;
  function toast(msg) {
    el.toast.textContent = msg;
    el.toast.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { el.toast.classList.remove("show"); }, 2600);
  }

  function copyText(text, okMsg) {
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text).then(function () { toast(okMsg); }, function () { fallbackCopy(text, okMsg); });
    } else {
      fallbackCopy(text, okMsg);
    }
  }
  function fallbackCopy(text, okMsg) {
    var ta = document.createElement("textarea");
    ta.value = text; ta.style.position = "fixed"; ta.style.opacity = "0";
    document.body.appendChild(ta); ta.select();
    try { document.execCommand("copy"); toast(okMsg); } catch (e) { toast("Copy: " + text); }
    document.body.removeChild(ta);
  }

  function timeAgo(iso) {
    if (!iso) return "from the archive";
    var t = Date.parse(iso);
    if (isNaN(t)) return "recently";
    var diff = Date.now() - t;
    var mins = Math.floor(diff / 60000);
    if (mins < 1) return "just now";
    if (mins < 60) return mins + "m ago";
    var hours = Math.floor(mins / 60);
    if (hours < 24) return hours + "h ago";
    var days = Math.floor(hours / 24);
    if (days < 30) return days + "d ago";
    return new Date(t).toLocaleDateString("en-US", { month: "short", day: "numeric" });
  }

  function formatDate(iso) {
    if (!iso) return "";
    var d = new Date(iso);
    if (isNaN(d.getTime())) return "";
    return d.toLocaleDateString("en-US", { year: "numeric", month: "short", day: "numeric" });
  }

  function categoryMeta(cat) {
    return CATS[cat] || CATS.community;
  }

  function renderCoverArt(story, large) {
    var cm = categoryMeta(story.category);
    var g = cm.grad || ["#1f5a42", "#2f7e5c", "#5aa46a"];
    return (
      '<div class="cover-art" style="background:linear-gradient(135deg,' + g[0] + ',' + g[1] + " 55%," + g[2] + '); position:absolute; inset:0;">' +
        '<span class="cover-bg-word">' + esc(cm.word) + "</span>" +
        '<span class="cover-icon" style="' + (large ? "transform:scale(1.35); transform-origin:top right; margin-top:26px; margin-right:22px;" : "") + '">' + (ICONS[story.category] || ICONS.kindness) + "</span>" +
      "</div>"
    );
  }

  function cardHTML(s, idx) {
    var cm = categoryMeta(s.category);
    var isSaved = state.saved.indexOf(s.id) !== -1;
    var summary = s.summary ? '<p class="card-summary">' + esc(s.summary) + "</p>" : "";
    var imgTag = s.image
      ? '<img class="card-img" src="' + esc(s.image) + '" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer" />'
      : "";
    return (
      '<article class="story-card" data-id="' + esc(s.id) + '" tabindex="0" role="button" aria-label="' + esc(s.title) + '" style="--cat-color:' + cm.color + ";--cat-light:" + cm.light + ";animation-delay:" + Math.min(idx * 25, 220) + 'ms">' +
        '<div class="card-media" style="--cover-a:' + cm.grad[0] + '">' +
          renderCoverArt(s, false) +
          imgTag +
          '<span class="cat-badge"><span class="badge-dot"></span>' + esc(cm.label) + '</span>' +
          '<button type="button" class="bookmark-btn' + (isSaved ? " is-saved" : "") + '" data-save="' + esc(s.id) + '" aria-label="Save story" title="Save to my list">' + (isSaved ? "★" : "☆") + "</button>" +
        "</div>" +
        '<div class="card-body">' +
          '<div class="card-meta"><span class="card-cat-label">' + esc(cm.zh ? cm.label + " · " + cm.zh : cm.label) + "</span><span>" + esc(timeAgo(s.publishedAt)) + "</span></div>" +
          '<h2 class="card-title">' + esc(s.title) + "</h2>" +
          summary +
          '<div class="card-footer">' +
            '<span class="card-source" title="' + esc(s.source) + '">' + esc(s.source) + "</span>" +
            '<div class="card-actions">' +
              '<button type="button" class="card-icon-link" data-share="' + esc(s.id) + '" title="Copy link to this story" aria-label="Share this story">↗</button>' +
              '<a class="card-open-link" href="' + esc(s.link) + '" target="_blank" rel="noopener noreferrer" data-outlink="1">Source ↗</a>' +
            "</div>" +
          "</div>" +
        "</div>" +
      "</article>"
    );
  }

  // Attach load/error handlers after render via delegation-free listener on grid
  function bindCardImages() {
    var imgs = el.grid.querySelectorAll("img.card-img");
    Array.prototype.forEach.call(imgs, function (img) {
      function mark() { img.classList.add("is-loaded"); }
      if (img.complete && img.naturalWidth > 0) mark();
      img.addEventListener("load", mark);
      img.addEventListener("error", function () { img.classList.remove("is-loaded"); img.style.display = "none"; });
    });
  }

  function renderPills() {
    var counts = { all: state.stories.length, science: 0, environment: 0, kindness: 0, community: 0, health: 0 };
    state.stories.forEach(function (s) { counts[s.category] = (counts[s.category] || 0) + 1; });
    var order = ["all", "science", "environment", "kindness", "community", "health"];
    el.catPills.innerHTML = order.map(function (key) {
      var c = CATS[key];
      var active = state.category === key ? " active" : "";
      var dot = key !== "all" ? '<span class="pill-dot" style="background:' + c.dot + '"></span>' : "";
      return '<button type="button" class="pill' + active + '" data-cat="' + key + '" aria-pressed="' + (state.category === key) + '">' + dot + esc(c.label) + ' <span class="pill-count">' + (counts[key] || 0) + "</span></button>";
    }).join("");
    el.savedCount.textContent = String(state.saved.length);
    el.savedToggle.setAttribute("aria-pressed", state.savedOnly ? "true" : "false");
  }

  function filteredStories() {
    var q = state.query.trim().toLowerCase();
    var list = state.stories.filter(function (s) {
      if (state.category !== "all" && s.category !== state.category) return false;
      if (state.savedOnly && state.saved.indexOf(s.id) === -1) return false;
      if (q) {
        var hay = (s.title + " " + (s.summary || "") + " " + s.source + " " + categoryMeta(s.category).label).toLowerCase();
        if (hay.indexOf(q) === -1) return false;
      }
      return true;
    });
    if (state.sort === "newest") {
      list.sort(function (a, b) { return (b.publishedAt || "").localeCompare(a.publishedAt || ""); });
    } else if (state.sort === "oldest") {
      list.sort(function (a, b) { return (a.publishedAt || "9999").localeCompare(b.publishedAt || "9999"); });
    } else {
      // Curated mix: recency buckets (48h) + photo/richness boost for visual variety on first screen
      list.sort(function (a, b) {
        var ta = a.publishedAt ? Date.parse(a.publishedAt) : 0;
        var tb = b.publishedAt ? Date.parse(b.publishedAt) : 0;
        var bucketA = Math.floor(ta / (48 * 3600 * 1000));
        var bucketB = Math.floor(tb / (48 * 3600 * 1000));
        if (bucketB !== bucketA) return bucketB - bucketA;
        var sa = (a.image ? 10 : 0) + (a.summary && a.summary.length > 60 ? 4 : 0);
        var sb = (b.image ? 10 : 0) + (b.summary && b.summary.length > 60 ? 4 : 0);
        if (sb !== sa) return sb - sa;
        return tb - ta;
      });
    }
    return list;
  }

  function renderGrid() {
    renderPills();
    var all = filteredStories();
    var shown = all.slice(0, state.visibleLimit);
    el.grid.innerHTML = shown.map(cardHTML).join("");
    bindCardImages();
    el.empty.hidden = all.length !== 0;
    el.loadMore.hidden = all.length <= state.visibleLimit;
    if (!el.loadMore.hidden) {
      el.loadMore.innerHTML = 'Show more good news (' + (all.length - state.visibleLimit) + " more) <span aria-hidden=\"true\">↓</span>";
    }

    var parts = ["Showing " + shown.length + " of " + all.length + " good news stories"];
    if (state.category !== "all") parts.push("in " + CATS[state.category].label);
    if (state.savedOnly) parts.push("from your saved list");
    if (state.query.trim()) parts.push('matching "' + state.query.trim() + '"');
    el.resultSummary.textContent = parts.join(" ");

    var chips = [];
    if (state.category !== "all") chips.push('<button type="button" class="chip-clear" data-clear="category">× ' + esc(CATS[state.category].label) + "</button>");
    if (state.query.trim()) chips.push('<button type="button" class="chip-clear" data-clear="query">× Search: ' + esc(state.query.trim()) + "</button>");
    if (state.savedOnly) chips.push('<button type="button" class="chip-clear" data-clear="saved">× Saved only</button>');
    el.activeFilters.innerHTML = chips.join("");
  }

  function fillMeta(m) {
    state.meta = m;
    var fs = m.filterStats || {};
    document.getElementById("statStories").textContent = String(m.count || state.stories.length);
    document.getElementById("statScanned").textContent = String(fs.fetched || m.sourcesTotal * 30 || "—");
    var blocked = (fs.clickbaitRemoved || 0) + (fs.negativeRemoved || 0) + (fs.lowSignalRemoved || 0);
    document.getElementById("statBlocked").textContent = String(blocked);
    document.getElementById("statUpdated").textContent = timeAgo(m.generatedAt);
    document.getElementById("sourcesOkTag").textContent = (m.sourcesOk || 0) + "/" + (m.sourcesTotal || 0) + " feeds online";
    document.getElementById("refreshBadge").textContent =
      "Auto-curated every " + (m.refreshIntervalHours || 6) + "h from public RSS · Updated " + timeAgo(m.generatedAt);
    document.getElementById("footerRefreshNote").textContent =
      "Last snapshot: " + (m.generatedAt || "unknown") + " · Next auto-refresh within 6 hours via GitHub Actions cron.";
    document.getElementById("yearSpan").textContent = String(new Date().getFullYear());
  }

  function loadStories() {
    // Cache-busting query so repeat visitors always see latest committed snapshot
    var url = "data/stories.json?t=" + Date.now();
    fetch(url, { cache: "no-store" })
      .then(function (r) {
        if (!r.ok) throw new Error("HTTP " + r.status);
        return r.json();
      })
      .then(function (data) {
        state.stories = data.stories || [];
        fillMeta(data.meta || {});
        renderGrid();
        handleHashOpen();
      })
      .catch(function (err) {
        el.resultSummary.textContent = "Could not load stories.json (" + err.message + "). Please retry.";
        el.grid.innerHTML = '<div style="grid-column:1/-1;padding:40px;text-align:center;color:var(--muted)">We couldn’t fetch the latest snapshot. <button type="button" class="btn btn-primary" onclick="location.reload()">Reload</button></div>';
      });
  }

  // ---------------- Modals & hash routing ----------------

  function findStory(id) {
    for (var i = 0; i < state.stories.length; i++) if (state.stories[i].id === id) return state.stories[i];
    return null;
  }

  function storyUrl(id) {
    return location.origin + location.pathname + "#s=" + encodeURIComponent(id);
  }

  function openStory(id, updateHash) {
    var s = findStory(id);
    if (!s) {
      if (state.stories.length) toast("That story is no longer in the current snapshot — here are today’s picks.");
      return;
    }
    var cm = categoryMeta(s.category);
    var isSaved = state.saved.indexOf(s.id) !== -1;
    var imgHtml = s.image ? '<img class="card-img" src="' + esc(s.image) + '" alt="" referrerpolicy="no-referrer" />' : "";
    var reportUrl = REPO_ISSUES + "?title=" + encodeURIComponent("[Report] Review story: " + s.title.slice(0, 70)) +
      "&body=" + encodeURIComponent("Story URL: " + s.link + "\nOriginal source: " + s.source + "\n\nReason for review: ");

    el.modalBody.innerHTML =
      '<div class="modal-media" style="background:' + cm.grad[0] + '">' + renderCoverArt(s, true) + imgHtml + "</div>" +
      '<div class="modal-content">' +
        '<div class="modal-kicker">' +
          '<span class="cat-badge" style="position:static;box-shadow:none;background:var(--bg-soft);color:var(--ink)"><span class="badge-dot" style="background:' + cm.color + '"></span>' + esc(cm.label) + " · " + esc(cm.zh) + "</span>" +
          "<span>Published " + esc(formatDate(s.publishedAt) || "recently") + " (" + esc(timeAgo(s.publishedAt)) + ")</span>" +
        "</div>" +
        '<h2 class="modal-title" id="modalTitle">' + esc(s.title) + "</h2>" +
        (s.summary ? '<p class="modal-summary">' + esc(s.summary) + "</p>" : '<p class="modal-summary">Read the complete, original reporting from ' + esc(s.source) + " below — we always link straight to the source.</p>") +
        '<div class="modal-actions">' +
          '<a class="btn btn-primary" href="' + esc(s.link) + '" target="_blank" rel="noopener noreferrer">Read full story on ' + esc(s.source) + " ↗</a>" +
          '<button type="button" class="btn btn-ghost" data-copy-story="' + esc(s.id) + '">🔗 Copy story link</button>' +
          '<button type="button" class="btn btn-ghost" data-native-share="' + esc(s.id) + '">Share</button>' +
          '<button type="button" class="btn btn-ghost" data-modal-save="' + esc(s.id) + '">' + (isSaved ? "★ Saved" : "☆ Save") + "</button>" +
        "</div>" +
        '<p class="modal-source-note">Original publisher: <a href="' + esc(s.sourceUrl || s.link) + '" target="_blank" rel="noopener noreferrer" style="text-decoration:underline">' + esc(s.source) + "</a> · " +
          'Direct article URL: <span class="tag-code">' + esc(s.link) + '</span> · ' +
          '<a href="' + reportUrl + '" target="_blank" rel="noopener noreferrer" style="text-decoration:underline">Report a problem with this story ↗</a>' +
        "</p>" +
      "</div>";

    var mImg = el.modalBody.querySelector("img.card-img");
    if (mImg) {
      if (mImg.complete && mImg.naturalWidth > 0) mImg.classList.add("is-loaded");
      mImg.addEventListener("load", function () { mImg.classList.add("is-loaded"); });
      mImg.addEventListener("error", function () { mImg.style.display = "none"; });
    }

    el.storyModal.hidden = false;
    document.body.classList.add("modal-open");
    state.activeModalId = id;
    if (updateHash) {
      try { history.pushState({ s: id }, "", "#s=" + encodeURIComponent(id)); } catch (e) { location.hash = "#s=" + encodeURIComponent(id); }
    }
    var closeBtn = el.storyModal.querySelector(".modal-close");
    if (closeBtn) closeBtn.focus();
  }

  function closeStoryModal() {
    if (el.storyModal.hidden) return;
    el.storyModal.hidden = true;
    state.activeModalId = null;
    if (!el.howModal.hidden === false) document.body.classList.remove("modal-open");
    document.body.classList.remove("modal-open");
    if (location.hash.indexOf("#s=") === 0) {
      try { history.replaceState(null, "", location.pathname + location.search); } catch (e) { location.hash = ""; }
    }
  }

  function openHowModal() {
    var m = state.meta || {};
    var fs = m.filterStats || {};
    var policy = m.policy || {};
    var cbExamples = (policy.clickbaitExamples || ["you won't believe", "miracle cure", "shocking", "multiple exclamation marks (!!) or 4+ consecutive ALL-CAPS words"]);
    var sourcesRows = (m.sources || []).map(function (s) {
      return "<tr><td><a href=\"" + esc(s.homepage) + "\" target=\"_blank\" rel=\"noopener noreferrer\">" + esc(s.name) + " ↗</a><br><span style=\"color:var(--muted);font-size:11.5px\">" + esc(s.blurb || "") + "</span></td>" +
        '<td><span class="status-pill' + (s.ok ? "" : " err") + '">' + (s.ok ? "Live" : "Failed") + "</span></td>" +
        "<td>" + (s.fetched || 0) + "</td><td><strong>" + (s.accepted || 0) + "</strong></td></tr>";
    }).join("");

    el.howBody.innerHTML =
      '<h2 id="howTitle">How we curate only the good</h2>' +
      '<p class="how-lead">No fake stories, no recycled filler, no doom-scrolling. Every card on Good Only comes from a real public RSS feed and links to the original publisher’s article.</p>' +
      '<div class="how-stats-row">' +
        '<div class="how-stat"><strong>' + (fs.fetched || 0) + '</strong><span>RSS items scanned</span></div>' +
        '<div class="how-stat"><strong>' + (fs.negativeRemoved || 0) + '</strong><span>negative / doom items cut</span></div>' +
        '<div class="how-stat"><strong>' + ((fs.lowSignalRemoved || 0) + (fs.nonNewsRemoved || 0)) + '</strong><span>off-topic / non-news cut</span></div>' +
        '<div class="how-stat"><strong>' + (fs.duplicatesRemoved || 0) + '</strong><span>duplicates merged</span></div>' +
      "</div>" +
      '<div class="how-section"><h3>1. Whitelisted public RSS sources</h3><p>We pull 12 public RSS feeds from dedicated positive-news publishers plus science, space and health desks. Dedicated good-news publishers are trusted with lighter topic gating; general-interest feeds (ScienceDaily, Phys.org, NASA, UN News, Medical Xpress) must pass a strict positive-benefit keyword gate as well.</p></div>' +
      '<div class="how-section"><h3>2. Clickbait &amp; sensationalism blocklist</h3><p>Titles containing hype phrases or patterns are rejected before entering the dataset. Blocked patterns include: ' +
        cbExamples.map(function (t) { return '<span class="tag-code">' + esc(t) + "</span>"; }).join(" ") + "</p>" +
        '<p>Unit tests for these rules run on every scheduled refresh (<span class="tag-code">tests/test_refresh.py</span>). Note: because most of our sources already write constructive headlines, the live clickbait counter is sometimes 0 — the guard is active and tested nonetheless.</p></div>' +
      '<div class="how-section"><h3>3. Hard-news &amp; non-news filters</h3><ul>' +
        "<li><strong>Hard-news filter:</strong> blocks war, shootings, fatalities, disasters, crime, layoffs and disease-outbreak framing — with mitigation-awareness so positive turnaround stories (e.g. <em>vaccine prevents outbreak</em>, <em>pollution drops</em>) still pass.</li>" +
        "<li><strong>Non-news filter:</strong> removes horoscopes, recipes, gift guides, sponsored posts, obituaries and podcast transcripts.</li>" +
        "<li><strong>Deduplication &amp; diversity:</strong> " + esc(policy.dedupMethod || "Normalized URL + title similarity") + ", plus per-source caps so one publisher cannot crowd the feed.</li>" +
      "</ul></div>" +
      '<div class="how-section"><h3>4. Keeps evolving after the bounty</h3><p>GitHub Actions runs <span class="tag-code">scripts/refresh.py</span> on a cron schedule every 6 hours (<span class="tag-code">23 */6 * * *</span>), commits fresh snapshots to <span class="tag-code">data/stories.json</span>, and the frontend fetches that JSON fresh every time you open the site. Community tips are welcome via GitHub Issues — reviewed tips and new feeds can be merged straight into the curator.</p></div>' +
      '<div class="how-section"><h3>5. Honest limitations</h3><p>Automated keyword scoring is transparent and predictable, not omniscient: a story’s nuance can occasionally sit in a neighboring category, or a publisher’s RSS teaser may be brief. Always read the full original story via the publisher link. Sources that blocked automated access during testing (e.g. Positive News returned HTTP 403) were excluded rather than scraped around — details are in our README.</p>' +
        (sourcesRows ? '<table class="source-table"><thead><tr><th>Source</th><th>Status</th><th>Fetched</th><th>Kept</th></tr></thead><tbody>' + sourcesRows + "</tbody></table>" : "") +
      "</div>";

    el.howModal.hidden = false;
    document.body.classList.add("modal-open");
  }

  function closeHowModal() {
    if (el.howModal.hidden) return;
    el.howModal.hidden = true;
    if (el.storyModal.hidden) document.body.classList.remove("modal-open");
  }

  function handleHashOpen() {
    var h = location.hash || "";
    if (h.indexOf("#s=") === 0) {
      var id = decodeURIComponent(h.slice(3));
      openStory(id, false);
    } else if (!el.storyModal.hidden) {
      closeStoryModal();
    }
  }

  function toggleSave(id) {
    var idx = state.saved.indexOf(id);
    if (idx === -1) { state.saved.push(id); toast("Saved to your list ★"); }
    else { state.saved.splice(idx, 1); toast("Removed from saved"); }
    persistSaved();
    renderGrid();
  }

  // ---------------- Events ----------------

  el.catPills.addEventListener("click", function (e) {
    var b = e.target.closest("[data-cat]");
    if (!b) return;
    state.category = b.getAttribute("data-cat");
    state.visibleLimit = PAGE_SIZE;
    renderGrid();
  });

  var searchTimer = null;
  el.search.addEventListener("input", function () {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(function () {
      state.query = el.search.value;
      state.visibleLimit = PAGE_SIZE;
      renderGrid();
    }, 120);
  });

  el.sort.addEventListener("change", function () {
    state.sort = el.sort.value;
    renderGrid();
  });

  el.savedToggle.addEventListener("click", function () {
    state.savedOnly = !state.savedOnly;
    state.visibleLimit = PAGE_SIZE;
    renderGrid();
  });

  el.loadMore.addEventListener("click", function () {
    state.visibleLimit += PAGE_SIZE;
    renderGrid();
  });

  document.getElementById("resetFiltersBtn").addEventListener("click", function () {
    state.category = "all"; state.query = ""; el.search.value = "";
    state.savedOnly = false; state.visibleLimit = PAGE_SIZE;
    renderGrid();
  });

  el.activeFilters.addEventListener("click", function (e) {
    var b = e.target.closest("[data-clear]");
    if (!b) return;
    var k = b.getAttribute("data-clear");
    if (k === "category") state.category = "all";
    if (k === "query") { state.query = ""; el.search.value = ""; }
    if (k === "saved") state.savedOnly = false;
    renderGrid();
  });

  // Delegate card clicks & modal buttons
  document.addEventListener("click", function (e) {
    var saveBtn = e.target.closest("[data-save]");
    if (saveBtn) { e.stopPropagation(); toggleSave(saveBtn.getAttribute("data-save")); return; }

    var shareBtn = e.target.closest("[data-share]");
    if (shareBtn) {
      e.stopPropagation();
      copyText(storyUrl(shareBtn.getAttribute("data-share")), "Story link copied to clipboard ↗");
      return;
    }

    var out = e.target.closest("[data-outlink]");
    if (out) { e.stopPropagation(); return; }

    var card = e.target.closest(".story-card");
    if (card) { openStory(card.getAttribute("data-id"), true); return; }

    if (e.target.closest("[data-open-how]")) { openHowModal(); return; }
    if (e.target.closest("[data-close-how]")) { closeHowModal(); return; }
    if (e.target === el.howModal) { closeHowModal(); return; }

    if (e.target.closest("[data-close-modal]") || e.target === el.storyModal) { closeStoryModal(); return; }

    var cs = e.target.closest("[data-copy-story]");
    if (cs) { copyText(storyUrl(cs.getAttribute("data-copy-story")), "Story link copied! Share the good news ↗"); return; }

    var ns = e.target.closest("[data-native-share]");
    if (ns) {
      var st = findStory(ns.getAttribute("data-native-share"));
      var url = storyUrl(ns.getAttribute("data-native-share"));
      if (navigator.share && st) {
        navigator.share({ title: st.title + " — Good Only", text: st.title, url: url }).catch(function () {});
      } else {
        copyText(url, "Link copied (share sheet not available here)");
      }
      return;
    }

    var ms = e.target.closest("[data-modal-save]");
    if (ms) {
      var id = ms.getAttribute("data-modal-save");
      toggleSave(id);
      var nowSaved = state.saved.indexOf(id) !== -1;
      ms.textContent = nowSaved ? "★ Saved" : "☆ Save";
      return;
    }
  });

  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") {
      if (!el.howModal.hidden) closeHowModal();
      else if (!el.storyModal.hidden) closeStoryModal();
    }
    if (e.key === "/" && document.activeElement !== el.search && !el.storyModal.hidden === false) {
      e.preventDefault();
      el.search.focus();
    } else if (e.key === "/" && document.activeElement !== el.search && el.storyModal.hidden && el.howModal.hidden) {
      e.preventDefault();
      el.search.focus();
    }
  });

  el.grid.addEventListener("keydown", function (e) {
    if ((e.key === "Enter" || e.key === " ") && e.target.classList.contains("story-card")) {
      e.preventDefault();
      openStory(e.target.getAttribute("data-id"), true);
    }
  });

  window.addEventListener("hashchange", handleHashOpen);
  window.addEventListener("popstate", handleHashOpen);

  document.getElementById("themeToggle").addEventListener("click", function () {
    var cur = document.documentElement.getAttribute("data-theme") || "light";
    var next = cur === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    try { localStorage.setItem("goodonly-theme", next); } catch (e) {}
  });

  document.getElementById("shareSiteBtn").addEventListener("click", function () {
    if (navigator.share) {
      navigator.share({
        title: "Good Only — Only Good News",
        text: "A calmer corner of the internet: real, source-linked good news.",
        url: SITE_URL,
      }).catch(function () { copyText(SITE_URL, "Site link copied!"); });
    } else {
      copyText(SITE_URL, "Site link copied to clipboard!");
    }
  });

  // Expose tiny debug/test hook (read-only)
  window.__goodOnly = { state: state, openStory: openStory };

  loadStories();
})();
