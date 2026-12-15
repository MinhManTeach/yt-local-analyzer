(() => {
  "use strict";

  // ─── Application State ───────────────────────────────────────────────────────
  const state = {
    currentView: "outliers",
    displayMode: "grid", // "grid" | "table"
    channels: [],
    videos: [],
    topKeywords: [],
    scheduler: null,
    hasEnvApiKey: false,
    externalAiVideo: null, // Cho phép mở bất kỳ video nào từ Keyword Inspector sang AI Coach
    ideaTab: "new", // "new" | "saved" | "dismissed"
    dailyIdeas: [],
    activeBlueprintIdeaId: null,
    activeSpyVideoId: null,
    charts: {
      nicheKw: null,
      vphVelocity: null,
      vphViews: null,
    },
  };

  const VIEW_TITLES = {
    outliers: "Outliers & Phân tích Đối thủ",
    keywords: "Keyword Inspector — Chấm điểm Từ khóa YouTube",
    ideas: "Daily Ideas — Gợi ý Ý tưởng & Kịch bản Chuẩn SEO",
    spy: "Video Deep Spy & SEO Scorecard (0–100)",
    "niche-kw": "Từ khóa Ngách Nổi bật (Outlier Titles)",
    ai: "AI Content Coach & Gemini Vision Thumbnail",
    channels: "Quản lý Kênh, Auto-Scheduler & Biểu đồ VPH",
  };

  // ─── Helpers ─────────────────────────────────────────────────────────────────
  const $ = (id) => document.getElementById(id);

  function esc(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function fmtNum(n) {
    if (n === null || n === undefined || Number.isNaN(Number(n))) return "0";
    return Number(n).toLocaleString("en-US");
  }

  function fmtCompact(n) {
    const val = Number(n || 0);
    if (val >= 1_000_000) return `${(val / 1_000_000).toFixed(1)}M`;
    if (val >= 1_000) return `${(val / 1_000).toFixed(1)}K`;
    return String(val);
  }

  function outlierBadgeClass(score) {
    const s = Number(score || 0);
    if (s >= 2.5) return "badge-outlier-mega";
    if (s >= 1.5) return "badge-outlier-high";
    return "badge-outlier-normal";
  }

  function getStoredApiKey() {
    return localStorage.getItem("vidiq_local_gemini_key") || "";
  }

  function getStoredModel() {
    return localStorage.getItem("vidiq_local_gemini_model") || "gemini-3.8-flash";
  }

  function updateApiKeyIndicator() {
    const hasKey = Boolean(getStoredApiKey().trim()) || state.hasEnvApiKey;
    const dot = $("apiKeyStatusBadge");
    if (!dot) return;
    dot.className = hasKey
      ? "w-2 h-2 rounded-full bg-emerald-400"
      : "w-2 h-2 rounded-full bg-amber-300";
    dot.title = hasKey ? "Đã sẵn sàng Gemini API Key" : "Chưa nhập Gemini API Key";
  }

  function toast(message, type = "info") {
    const container = $("toastContainer");
    if (!container) return;
    const colors = {
      info: "border-blue-500/40 bg-[#11192c] text-slate-100",
      success: "border-emerald-500/40 bg-[#0e221d] text-emerald-200",
      error: "border-rose-500/40 bg-[#271219] text-rose-200",
    };
    const el = document.createElement("div");
    el.className = `px-4 py-3 rounded-lg border shadow-xl text-xs font-medium transition-opacity duration-300 ${colors[type] || colors.info}`;
    el.textContent = message;
    container.appendChild(el);
    setTimeout(() => {
      el.style.opacity = "0";
      setTimeout(() => el.remove(), 300);
    }, 3600);
  }

  async function apiFetch(url, options = {}) {
    const opts = {
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...options,
    };
    const resp = await fetch(url, opts);
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      throw new Error(data.detail || `Lỗi HTTP ${resp.status}`);
    }
    return data;
  }

  function refreshIcons() {
    if (window.lucide) {
      window.lucide.createIcons();
    }
  }

  // ─── Navigation ──────────────────────────────────────────────────────────────
  function switchView(viewName) {
    state.currentView = viewName;
    document.querySelectorAll("[id^='view-']").forEach((sec) => {
      sec.classList.toggle("hidden", sec.id !== `view-${viewName}`);
    });
    document.querySelectorAll(".nav-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.view === viewName);
    });
    $("pageTitle").textContent = VIEW_TITLES[viewName] || "Creator Studio";

    if (viewName === "niche-kw") {
      renderNicheKeywords();
    } else if (viewName === "keywords") {
      loadRecentKeywords();
    } else if (viewName === "ideas") {
      loadDailyIdeas();
    } else if (viewName === "spy") {
      loadRecentSpiedVideos();
    } else if (viewName === "channels") {
      const sel = $("vphHistoryVideoSelect");
      if (sel && sel.value) {
        loadVphHistoryChart(sel.value);
      }
    }
    refreshIcons();
  }

  // ─── Load Overview Data ──────────────────────────────────────────────────────
  let searchDebounce = null;

  async function loadOverview() {
    const channelId = $("filterChannelSelect").value || "ALL";
    const minOutlier = $("filterMinOutlier").value || "0";
    const sortBy = $("filterSortSelect").value || "outlier";
    const search = $("filterSearchInput").value || "";

    const qs = new URLSearchParams({
      channel_id: channelId,
      min_outlier: minOutlier,
      sort_by: sortBy,
      search,
    });

    try {
      const data = await apiFetch(`/api/overview?${qs.toString()}`);
      state.channels = data.channels || [];
      state.videos = data.videos || [];
      state.topKeywords = data.top_keywords || [];
      state.scheduler = data.scheduler || null;
      state.hasEnvApiKey = Boolean(data.has_env_api_key);

      updateApiKeyIndicator();
      renderChannelFilterOptions(channelId);
      renderKpis(data.metrics || {});
      renderOutliersList();
      renderTrackedChannelsPanel();
      renderSchedulerStatus();
      populateVideoSelectors();

      if (state.currentView === "niche-kw") {
        renderNicheKeywords();
      }
      refreshIcons();
    } catch (err) {
      toast(`Không tải được dữ liệu tổng quan: ${err.message}`, "error");
    }
  }

  function renderChannelFilterOptions(selectedId) {
    const sel = $("filterChannelSelect");
    const html = ['<option value="ALL">Tất cả kênh (' + state.channels.length + ')</option>'];
    state.channels.forEach((ch) => {
      const isSel = ch.channel_id === selectedId ? "selected" : "";
      html.push(`<option value="${esc(ch.channel_id)}" ${isSel}>${esc(ch.channel_name)}</option>`);
    });
    sel.innerHTML = html.join("");

    const ideaChSel = $("ideaSourceChannelSelect");
    if (ideaChSel) {
      const prevIdeaCh = ideaChSel.value || "ALL";
      const ideaHtml = ['<option value="ALL">Tất cả kênh đối thủ</option>'];
      state.channels.forEach((ch) => {
        const isSel = ch.channel_id === prevIdeaCh ? "selected" : "";
        ideaHtml.push(`<option value="${esc(ch.channel_id)}" ${isSel}>${esc(ch.channel_name)}</option>`);
      });
      ideaChSel.innerHTML = ideaHtml.join("");
    }
  }

  function renderKpis(m) {
    $("kpiTotalVideos").textContent = fmtNum(m.total_videos || 0);
    $("kpiChannelCount").textContent = `${fmtNum(m.channel_count || 0)} kênh đang theo dõi`;
    $("kpiMaxOutlier").textContent = `${Number(m.max_outlier || 0).toFixed(2)}x`;
    $("kpiMaxVph").textContent = `${fmtNum(m.max_vph || 0)}/h`;
    $("kpiMedianViews").textContent = fmtCompact(m.median_views || 0);
  }

  // ─── Outliers Grid & Table Rendering ─────────────────────────────────────────
  function renderOutliersList() {
    const emptyEl = $("outliersEmptyState");
    const gridEl = $("outliersGridContainer");
    const tableWrap = $("outliersTableContainer");
    const tableBody = $("outliersTableBody");

    if (!state.videos.length) {
      emptyEl.classList.remove("hidden");
      gridEl.classList.add("hidden");
      tableWrap.classList.add("hidden");
      return;
    }

    emptyEl.classList.add("hidden");

    if (state.displayMode === "grid") {
      gridEl.classList.remove("hidden");
      tableWrap.classList.add("hidden");

      gridEl.innerHTML = state.videos.slice(0, 48).map((v) => {
        const badgeCls = outlierBadgeClass(v.outlier_score);
        const cachePill = v.has_ai_cache
          ? `<span class="px-1.5 py-0.5 rounded text-[10px] font-medium bg-blue-500/20 text-blue-300 border border-blue-500/30">AI Cached</span>`
          : "";
        const durBadge = v.duration_min
          ? `<span class="absolute bottom-2 right-2 px-1.5 py-0.5 rounded bg-black/80 text-[11px] font-mono-num text-slate-100">${v.duration_min}p</span>`
          : "";

        return `
          <article class="panel overflow-hidden flex flex-col hover:border-[#32466b] transition group">
            <div class="relative aspect-video bg-[#0b101b] overflow-hidden">
              <a href="${esc(v.url)}" target="_blank" rel="noopener">
                <img src="${esc(v.thumbnail)}" alt="${esc(v.title)}" loading="lazy" class="w-full h-full object-cover group-hover:scale-[1.02] transition duration-300" />
              </a>
              <div class="absolute top-2 left-2 flex items-center gap-1.5">
                <span class="px-2 py-0.5 rounded-md text-xs font-bold font-mono-num backdrop-blur-md ${badgeCls}">
                  ${Number(v.outlier_score).toFixed(2)}x Outlier
                </span>
                ${cachePill}
              </div>
              ${durBadge}
            </div>

            <div class="p-3.5 flex-1 flex flex-col justify-between space-y-3">
              <div>
                <a href="${esc(v.url)}" target="_blank" rel="noopener" class="text-sm font-semibold text-slate-100 hover:text-blue-400 line-clamp-2 leading-snug">
                  ${esc(v.title)}
                </a>
                <div class="mt-1.5 flex items-center justify-between text-xs text-slate-400">
                  <span class="truncate font-medium text-slate-300">${esc(v.channel_name)}</span>
                  <span class="font-mono-num">${fmtCompact(v.views)} views</span>
                </div>
              </div>

              <div class="pt-2.5 border-t border-[#1f2a40] flex items-center justify-between gap-2">
                <span class="text-[11px] font-mono-num text-amber-400">
                  VPH: ${esc(v.vph_display)}
                </span>
                <div class="flex items-center gap-1.5">
                  <button type="button" data-action="open-spy" data-vid="${esc(v.video_id)}"
                    class="px-2 py-1 rounded bg-[#172033] hover:bg-[#22304c] text-[11px] font-medium text-cyan-300 transition" title="Bóc Tags ẩn & chấm điểm SEO">
                    Soi SEO
                  </button>
                  <button type="button" data-action="open-vph" data-vid="${esc(v.video_id)}"
                    class="px-2 py-1 rounded bg-[#172033] hover:bg-[#22304c] text-[11px] font-medium text-slate-300 transition">
                    VPH
                  </button>
                  <button type="button" data-action="open-ai" data-vid="${esc(v.video_id)}"
                    class="px-2.5 py-1 rounded bg-[#0066ff]/20 hover:bg-[#0066ff] text-[11px] font-semibold text-blue-300 hover:text-white border border-blue-500/30 transition">
                    AI Coach
                  </button>
                </div>
              </div>
            </div>
          </article>
        `;
      }).join("");
    } else {
      gridEl.classList.add("hidden");
      tableWrap.classList.remove("hidden");

      tableBody.innerHTML = state.videos.map((v) => {
        const badgeCls = outlierBadgeClass(v.outlier_score);
        return `
          <tr class="hover:bg-[#151d2f] transition">
            <td class="py-2.5 px-4 max-w-md">
              <div class="flex items-center gap-3">
                <img src="${esc(v.thumbnail)}" alt="" loading="lazy" class="w-16 h-9 rounded object-cover shrink-0 border border-[#1f2a40]" />
                <div class="min-w-0">
                  <a href="${esc(v.url)}" target="_blank" rel="noopener" class="text-xs font-semibold text-slate-100 hover:text-blue-400 line-clamp-2">
                    ${esc(v.title)}
                  </a>
                  ${v.has_ai_cache ? '<span class="inline-block mt-0.5 text-[10px] text-blue-400">● Đã có Cache AI</span>' : ""}
                </div>
              </div>
            </td>
            <td class="py-2.5 px-3 text-xs text-slate-300 whitespace-nowrap">${esc(v.channel_name)}</td>
            <td class="py-2.5 px-3 text-right whitespace-nowrap">
              <span class="px-2 py-0.5 rounded text-xs font-bold font-mono-num ${badgeCls}">
                ${Number(v.outlier_score).toFixed(2)}x
              </span>
            </td>
            <td class="py-2.5 px-3 text-right text-xs font-mono-num text-slate-200 whitespace-nowrap">${fmtNum(v.views)}</td>
            <td class="py-2.5 px-3 text-right text-xs font-mono-num text-amber-400 whitespace-nowrap">${esc(v.vph_display)}</td>
            <td class="py-2.5 px-3 text-right text-xs font-mono-num text-slate-400 whitespace-nowrap">${v.duration_min ? v.duration_min + "p" : "-"}</td>
            <td class="py-2.5 px-4 text-right whitespace-nowrap">
              <div class="inline-flex items-center gap-1.5">
                <button type="button" data-action="open-spy" data-vid="${esc(v.video_id)}"
                  class="px-2 py-1 rounded bg-[#172033] hover:bg-[#22304c] text-[11px] text-cyan-300">
                  Soi SEO
                </button>
                <button type="button" data-action="open-vph" data-vid="${esc(v.video_id)}"
                  class="px-2 py-1 rounded bg-[#172033] hover:bg-[#22304c] text-[11px] text-slate-300">
                  VPH
                </button>
                <button type="button" data-action="open-ai" data-vid="${esc(v.video_id)}"
                  class="px-2.5 py-1 rounded bg-[#0066ff] hover:bg-[#1a75ff] text-[11px] font-semibold text-white">
                  AI Coach
                </button>
              </div>
            </td>
          </tr>
        `;
      }).join("");
    }
  }

  // ─── VIEW 2: Keyword Inspector (vidIQ Flagship) ──────────────────────────────
  async function loadRecentKeywords() {
    try {
      const data = await apiFetch("/api/keywords/recent");
      const items = data.items || [];
      const bar = $("kwRecentBar");
      if (!items.length) {
        bar.innerHTML = `<span class="text-slate-500">Gợi ý thử ngay:</span>
          ${["black hole", "james webb telescope", "fermi paradox", "vũ trụ song song"].map((sample) =>
            `<button type="button" data-kw="${esc(sample)}" class="kw-quick-pill px-2.5 py-1 rounded-full bg-[#172033] hover:bg-[#212e49] text-slate-300 border border-[#263450] transition">${esc(sample)}</button>`
          ).join("")}`;
        return;
      }

      bar.innerHTML = `<span class="text-slate-500 mr-1">Đã nghiên cứu gần đây:</span>` +
        items.map((it) => {
          const scoreColor = it.overall_score >= 60 ? "text-emerald-400" : (it.overall_score >= 42 ? "text-amber-400" : "text-rose-400");
          return `
            <button type="button" data-kw="${esc(it.keyword_display)}"
              class="kw-quick-pill px-2.5 py-1 rounded-full bg-[#172033] hover:bg-[#212e49] border border-[#263450] text-slate-200 inline-flex items-center gap-1.5 transition">
              <span>${esc(it.keyword_display)}</span>
              <span class="font-mono-num font-bold ${scoreColor}">${it.overall_score}</span>
            </button>
          `;
        }).join("");
    } catch (_) {
      // Ignore silent history fetch error
    }
  }

  async function runKeywordInspection(keyword, forceRefresh = false) {
    const kw = (keyword || "").trim();
    if (!kw) return;

    $("kwSearchInput").value = kw;
    $("kwLoadingSkeleton").classList.remove("hidden");
    $("kwResultContainer").classList.add("hidden");
    $("kwSearchBtn").disabled = true;

    try {
      const report = await apiFetch("/api/keywords/inspect", {
        method: "POST",
        body: JSON.stringify({
          keyword: kw,
          max_results: 25,
          force_refresh: forceRefresh,
        }),
      });
      renderKeywordReport(report);
      loadRecentKeywords();
      if (report.from_cache) {
        toast(`Đã tải nhanh "${kw}" từ SQLite Cache.`, "info");
      } else {
        toast(`Hoàn tất phân tích từ khóa "${kw}"!`, "success");
      }
    } catch (err) {
      toast(err.message, "error");
    } finally {
      $("kwLoadingSkeleton").classList.add("hidden");
      $("kwSearchBtn").disabled = false;
      refreshIcons();
    }
  }

  function renderKeywordReport(r) {
    $("kwResultContainer").classList.remove("hidden");

    // 1. Gauge & Verdict
    const arcLen = 226.2;
    const score = Math.max(0, Math.min(100, Number(r.overall_score || 0)));
    const offset = arcLen - (score / 100) * arcLen;
    const arcEl = $("kwGaugeArc");

    let strokeColor = "#10b981";
    let badgeClass = "bg-emerald-500/15 text-emerald-400 border-emerald-500/30";
    if (r.verdict_level === "high") {
      strokeColor = "#06b6d4";
      badgeClass = "bg-cyan-500/15 text-cyan-400 border-cyan-500/30";
    } else if (r.verdict_level === "medium") {
      strokeColor = "#f59e0b";
      badgeClass = "bg-amber-500/15 text-amber-400 border-amber-500/30";
    } else if (r.verdict_level === "low") {
      strokeColor = "#f43f5e";
      badgeClass = "bg-rose-500/15 text-rose-400 border-rose-500/30";
    }

    arcEl.style.strokeDashoffset = String(offset);
    arcEl.style.stroke = strokeColor;
    $("kwOverallScoreNum").textContent = String(score);

    const verdictEl = $("kwVerdictBadge");
    verdictEl.className = `mt-2 px-3 py-1 rounded-full text-xs font-semibold border ${badgeClass}`;
    verdictEl.textContent = r.verdict || "--";

    // 2. Demand & Competition meters
    const demand = Number(r.demand_score || 0);
    const comp = Number(r.competition_score || 0);
    $("kwDemandNum").textContent = `${demand}/100`;
    $("kwDemandBar").style.width = `${demand}%`;

    const compColor = comp <= 45 ? "bg-emerald-500" : (comp <= 70 ? "bg-amber-500" : "bg-rose-500");
    const compTextColor = comp <= 45 ? "text-emerald-400" : (comp <= 70 ? "text-amber-400" : "text-rose-400");
    $("kwCompNum").className = `font-bold font-mono-num ${compTextColor}`;
    $("kwCompNum").textContent = `${comp}/100`;
    $("kwCompBar").className = `h-full rounded-full transition-all duration-500 ${compColor}`;
    $("kwCompBar").style.width = `${comp}%`;

    // 3. Stats
    const st = r.stats || {};
    $("kwStatMedianViews").textContent = fmtCompact(st.median_views || 0);
    $("kwStatMaxViews").textContent = fmtCompact(st.max_views || 0);
    $("kwStatVerified").textContent = `${st.verified_ratio || 0}%`;
    $("kwStatDuration").textContent = `${st.avg_duration_min || 0}p`;

    // 4. Autocomplete pills
    const autoList = r.autocomplete || [];
    $("kwAutocompleteList").innerHTML = autoList.length
      ? autoList.map((s) => `
          <button type="button" data-kw="${esc(s)}"
            class="kw-quick-pill px-3 py-1.5 rounded-md bg-[#172033] hover:bg-[#0066ff]/20 border border-[#263450] hover:border-blue-500/40 text-xs text-slate-200 flex items-center gap-1.5 transition">
            <span>${esc(s)}</span>
            <i data-lucide="arrow-up-right" class="w-3 h-3 text-blue-400"></i>
          </button>
        `).join("")
      : `<span class="text-xs text-slate-500">Không có gợi ý mở rộng cho cụm từ này.</span>`;

    // 5. Related phrases table
    const rel = r.related_terms || [];
    $("kwRelatedTableBody").innerHTML = rel.length
      ? rel.map((item) => `
          <tr class="hover:bg-[#151d2f]">
            <td class="py-2 pr-2 font-medium text-slate-200">${esc(item.term)}</td>
            <td class="py-2 px-2 text-right font-mono-num text-slate-400">${item.count}</td>
            <td class="py-2 px-2 text-right font-mono-num text-emerald-400">${fmtCompact(item.avg_views)}</td>
            <td class="py-2 pl-2 text-right">
              <button type="button" data-kw="${esc(item.suggested_query)}"
                class="kw-quick-pill px-2 py-0.5 rounded bg-[#172033] hover:bg-[#0066ff] text-[11px] text-blue-300 hover:text-white transition">
                Chấm điểm
              </button>
            </td>
          </tr>
        `).join("")
      : `<tr><td colspan="4" class="py-4 text-center text-slate-500">Chưa đủ cụm từ lặp lại.</td></tr>`;

    // 6. Top channels dominating keyword
    const topCh = r.top_channels || [];
    $("kwTopChannelsList").innerHTML = topCh.map((ch) => {
      const alreadyTracked = state.channels.some(
        (c) => c.channel_name.toLowerCase() === ch.channel_name.toLowerCase()
      );
      const trackBtn = alreadyTracked
        ? `<span class="text-[11px] text-emerald-400 font-medium">Đang theo dõi</span>`
        : (ch.channel_url
          ? `<button type="button" data-track-url="${esc(ch.channel_url)}" data-track-name="${esc(ch.channel_name)}"
              class="track-from-kw-btn px-2.5 py-1 rounded bg-[#172033] hover:bg-[#0066ff] text-[11px] font-medium text-blue-300 hover:text-white border border-[#2b3b5c] transition">
              + Theo dõi
            </button>`
          : "");

      return `
        <div class="panel-elevated p-2.5 flex items-center justify-between gap-2">
          <div class="min-w-0">
            <div class="text-xs font-semibold text-slate-100 truncate flex items-center gap-1">
              <span>${esc(ch.channel_name)}</span>
              ${ch.is_verified ? '<span class="text-blue-400" title="Kênh xác minh">✓</span>' : ""}
            </div>
            <div class="text-[11px] text-slate-400 font-mono-num">
              ${ch.video_count} video top đầu • Tổng ${fmtCompact(ch.total_views)} views
            </div>
          </div>
          <div class="shrink-0">${trackBtn}</div>
        </div>
      `;
    }).join("");

    // 7. Top ranking videos table
    const vids = r.videos || [];
    $("kwVideoCountLabel").textContent = `${vids.length} video trang đầu`;
    $("kwVideosTableBody").innerHTML = vids.map((v) => {
      const payloadAttr = esc(JSON.stringify({
        video_id: v.video_id,
        title: v.title,
        channel_name: v.channel_name,
        views: v.views,
        outlier_score: 1.0,
        thumbnail: v.thumbnail,
        url: v.url,
      }));

      return `
        <tr class="hover:bg-[#151d2f]">
          <td class="py-2.5 px-4 text-xs font-mono-num text-slate-500">${v.rank}</td>
          <td class="py-2.5 px-3 max-w-md">
            <div class="flex items-center gap-3">
              <img src="${esc(v.thumbnail)}" alt="" loading="lazy" class="w-16 h-9 rounded object-cover shrink-0 border border-[#1f2a40]" />
              <a href="${esc(v.url)}" target="_blank" rel="noopener" class="text-xs font-semibold text-slate-100 hover:text-blue-400 line-clamp-2">
                ${esc(v.title)}
              </a>
            </div>
          </td>
          <td class="py-2.5 px-3 text-xs text-slate-300 whitespace-nowrap">
            ${esc(v.channel_name)} ${v.channel_is_verified ? '<span class="text-blue-400">✓</span>' : ""}
          </td>
          <td class="py-2.5 px-3 text-right text-xs font-mono-num text-slate-200 whitespace-nowrap">${fmtNum(v.views)}</td>
          <td class="py-2.5 px-3 text-right text-xs font-mono-num text-slate-400 whitespace-nowrap">${v.duration_min ? v.duration_min + "p" : "-"}</td>
          <td class="py-2.5 px-4 text-right whitespace-nowrap">
            <div class="inline-flex items-center gap-1.5">
              <button type="button" data-action="open-spy" data-vid="${esc(v.video_id)}"
                class="px-2 py-1 rounded bg-[#172033] hover:bg-[#22304c] text-[11px] font-medium text-cyan-300 transition">
                Soi SEO
              </button>
              <button type="button" data-ext-ai="${payloadAttr}"
                class="ext-ai-btn px-2.5 py-1 rounded bg-[#0066ff]/20 hover:bg-[#0066ff] text-[11px] font-semibold text-blue-300 hover:text-white border border-blue-500/30 transition">
                AI Coach
              </button>
            </div>
          </td>
        </tr>
      `;
    }).join("");
  }

  // ─── VIEW 2B: Daily Ideas & AI Script/SEO Blueprint ──────────────────────────
  function predictionBadgeHtml(prediction, score) {
    const p = String(prediction || "High");
    if (p === "Very High") {
      return `<span class="px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-emerald-500/15 text-emerald-400 border border-emerald-500/35 font-mono-num">
        Dự đoán View: Rất Cao • ${score}đ
      </span>`;
    }
    if (p === "Medium") {
      return `<span class="px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-amber-500/15 text-amber-400 border border-amber-500/35 font-mono-num">
        Dự đoán View: Khá • ${score}đ
      </span>`;
    }
    return `<span class="px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-cyan-500/15 text-cyan-400 border border-cyan-500/35 font-mono-num">
      Dự đoán View: Cao • ${score}đ
    </span>`;
  }

  function updateIdeaSubTabStyles(counts = {}) {
    if (counts.new !== undefined) $("ideaCountNew").textContent = String(counts.new);
    if (counts.saved !== undefined) $("ideaCountSaved").textContent = String(counts.saved);
    if (counts.dismissed !== undefined) $("ideaCountDismissed").textContent = String(counts.dismissed);

    document.querySelectorAll(".idea-tab-btn").forEach((btn) => {
      const active = btn.dataset.ideaTab === state.ideaTab;
      btn.className = active
        ? "idea-tab-btn px-3 py-1.5 rounded-md text-xs font-semibold bg-[#0066ff]/20 text-blue-300 border border-blue-500/35"
        : "idea-tab-btn px-3 py-1.5 rounded-md text-xs font-medium bg-[#172033] text-slate-400 hover:text-white border border-transparent";
    });
  }

  async function loadDailyIdeas() {
    try {
      const data = await apiFetch(`/api/ideas?status=${encodeURIComponent(state.ideaTab)}`);
      state.dailyIdeas = data.items || [];
      updateIdeaSubTabStyles(data.counts || {});
      renderDailyIdeasList();
      refreshIcons();
    } catch (err) {
      toast(`Không tải được Daily Ideas: ${err.message}`, "error");
    }
  }

  function renderDailyIdeasList() {
    const col = $("ideasListColumn");
    if (!state.dailyIdeas.length) {
      const emptyMsg = state.ideaTab === "saved"
        ? "Chưa có ý tưởng nào được lưu. Hãy bấm nút 'Lưu' ở các ý tưởng mới tâm đắc!"
        : (state.ideaTab === "dismissed"
          ? "Danh sách ý tưởng đã ẩn đang trống."
          : "Chưa có ý tưởng nào. Hãy bấm nút 'Tạo 8 Ý Tưởng' ở thanh phía trên để Gemini khai thác dữ liệu Outlier của đối thủ!");
      col.innerHTML = `
        <div class="panel p-10 text-center space-y-2">
          <div class="w-10 h-10 rounded-full bg-emerald-500/10 border border-emerald-500/25 flex items-center justify-center mx-auto text-emerald-400">
            <i data-lucide="lightbulb" class="w-5 h-5"></i>
          </div>
          <div class="text-sm font-semibold text-slate-200">Kho Ý Tưởng Daily Ideas</div>
          <p class="text-xs text-slate-400 max-w-md mx-auto">${esc(emptyMsg)}</p>
        </div>
      `;
      return;
    }

    col.innerHTML = state.dailyIdeas.map((idea) => {
      const isSaved = idea.status === "saved";
      const isDismissed = idea.status === "dismissed";
      const isActive = state.activeBlueprintIdeaId === idea.id;
      const hasBlueprint = Boolean(idea.blueprint_md);

      return `
        <article class="panel p-4 space-y-3 transition ${isActive ? "border-blue-500 bg-[#141d30]" : "hover:border-[#314468]"}">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <div class="flex items-center gap-2">
              ${predictionBadgeHtml(idea.prediction, idea.score)}
              ${hasBlueprint ? '<span class="px-2 py-0.5 rounded text-[10px] font-medium bg-blue-500/20 text-blue-300 border border-blue-500/30">Đã có Kịch bản</span>' : ""}
            </div>
            <div class="flex items-center gap-1.5">
              ${!isSaved
                ? `<button type="button" data-idea-status="saved" data-idea-id="${idea.id}"
                    class="px-2.5 py-1 rounded bg-[#172033] hover:bg-emerald-600/25 text-xs font-medium text-emerald-400 border border-emerald-500/25 transition">
                    ★ Lưu
                  </button>`
                : `<button type="button" data-idea-status="new" data-idea-id="${idea.id}"
                    class="px-2.5 py-1 rounded bg-emerald-500/20 text-xs font-semibold text-emerald-300 border border-emerald-500/30">
                    ★ Đã lưu
                  </button>`
              }
              ${!isDismissed
                ? `<button type="button" data-idea-status="dismissed" data-idea-id="${idea.id}" title="Ẩn ý tưởng này"
                    class="px-2 py-1 rounded bg-[#172033] hover:bg-rose-500/20 text-xs text-slate-400 hover:text-rose-300 transition">
                    Ẩn
                  </button>`
                : `<button type="button" data-idea-delete="${idea.id}" title="Xóa vĩnh viễn"
                    class="px-2 py-1 rounded bg-rose-500/15 hover:bg-rose-600 text-xs text-rose-300 hover:text-white transition">
                    Xóa hẳn
                  </button>`
              }
            </div>
          </div>

          <h3 class="text-base font-bold text-slate-100 leading-snug">${esc(idea.title)}</h3>

          <div class="grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-xs">
            <div class="panel-elevated p-2.5">
              <div class="text-[10px] font-semibold uppercase tracking-wider text-blue-400 mb-0.5">Góc mở đầu (Hook 15s)</div>
              <div class="text-slate-300 leading-relaxed">${esc(idea.hook_angle || "Tạo khoảng trống tò mò ngay câu đầu tiên.")}</div>
            </div>
            <div class="panel-elevated p-2.5">
              <div class="text-[10px] font-semibold uppercase tracking-wider text-cyan-400 mb-0.5">Ý tưởng Thumbnail</div>
              <div class="text-slate-300 leading-relaxed">${esc(idea.thumbnail_concept || "Chủ thể tương phản mạnh + 3 từ khóa kích thích.")}</div>
            </div>
          </div>

          <div class="pt-2 border-t border-[#1f2a40] flex flex-wrap items-center justify-between gap-2">
            <span class="text-[11px] text-slate-500 truncate max-w-xs" title="${esc(idea.inspired_by)}">
              Nguồn cảm hứng: ${esc(idea.inspired_by || "Xu hướng Outlier đối thủ")}
            </span>
            <button type="button" data-idea-blueprint="${idea.id}"
              class="px-3 py-1.5 rounded-md bg-[#0066ff] hover:bg-[#1a75ff] text-xs font-semibold text-white flex items-center gap-1.5 transition">
              <span>${hasBlueprint ? "Xem Kịch bản & SEO" : "Viết Kịch bản & SEO"}</span>
            </button>
          </div>
        </article>
      `;
    }).join("");
  }

  async function handleGenerateDailyIdeas(e) {
    e.preventDefault();
    const btn = $("generateIdeasBtn");
    const origHtml = btn.innerHTML;
    btn.disabled = true;
    btn.innerHTML = `<span>Đang sáng tạo...</span>`;
    $("ideasLoadingSkeleton").classList.remove("hidden");

    try {
      await apiFetch("/api/ideas/generate", {
        method: "POST",
        body: JSON.stringify({
          niche_focus: $("ideaFocusInput").value.trim(),
          output_lang: $("ideaLangSelect").value,
          channel_id: $("ideaSourceChannelSelect").value || "ALL",
          count: 8,
          api_key: getStoredApiKey(),
          model_name: getStoredModel(),
        }),
      });
      state.ideaTab = "new";
      await loadDailyIdeas();
      toast("Đã tạo 8 ý tưởng Daily Ideas mới từ dữ liệu Outlier!", "success");
    } catch (err) {
      toast(err.message, "error");
      if (err.message.includes("API Key")) openAiModal();
    } finally {
      $("ideasLoadingSkeleton").classList.add("hidden");
      btn.disabled = false;
      btn.innerHTML = origHtml;
      refreshIcons();
    }
  }

  async function openOrGenerateBlueprint(ideaId, forceRefresh = false) {
    state.activeBlueprintIdeaId = Number(ideaId);
    renderDailyIdeasList();

    const regenBtn = $("regenerateBlueprintBtn");
    regenBtn.disabled = true;
    regenBtn.textContent = "Đang viết...";
    toast("Đang triển khai Kịch bản Hook, Dàn ý & Bộ Tags SEO...", "info");

    try {
      const res = await apiFetch(`/api/ideas/${ideaId}/blueprint`, {
        method: "POST",
        body: JSON.stringify({
          api_key: getStoredApiKey(),
          model_name: getStoredModel(),
          force_refresh: forceRefresh,
        }),
      });
      renderBlueprintDrawer(res.idea);
      await loadDailyIdeas();
      toast(res.from_cache ? "Đã mở Kịch bản từ SQLite Cache!" : "Đã tạo xong Kịch bản & 18 Tags chuẩn SEO!", "success");
    } catch (err) {
      toast(err.message, "error");
      if (err.message.includes("API Key")) openAiModal();
    } finally {
      regenBtn.disabled = false;
      regenBtn.textContent = "Viết lại";
      refreshIcons();
    }
  }

  function renderBlueprintDrawer(idea) {
    if (!idea || !idea.blueprint_md) return;
    $("blueprintEmptyPlaceholder").classList.add("hidden");
    $("blueprintActiveContent").classList.remove("hidden");
    $("blueprintTitleHeading").textContent = idea.title;

    const tagsRaw = (idea.seo_tags || "").split(",").map((t) => t.trim()).filter(Boolean);
    $("blueprintTagsPills").innerHTML = tagsRaw.length
      ? tagsRaw.map((t) =>
          `<span class="px-2 py-0.5 rounded bg-[#0d1320] border border-[#263450] text-[11px] text-cyan-300">${esc(t)}</span>`
        ).join("")
      : `<span class="text-xs text-slate-500">Không có dữ liệu tags.</span>`;

    $("copySeoTagsBtn").dataset.tags = tagsRaw.join(", ");
    $("blueprintMarkdownBody").innerHTML = window.marked
      ? window.marked.parse(idea.blueprint_md)
      : esc(idea.blueprint_md);
  }

  // ─── VIEW 2C: Video Deep Spy & SEO Scorecard ─────────────────────────────────
  function fmtSecToClock(sec) {
    const s = Math.max(0, Number(sec || 0));
    const m = Math.floor(s / 60);
    const r = Math.floor(s % 60);
    return `${m}:${r < 10 ? "0" : ""}${r}`;
  }

  async function loadRecentSpiedVideos() {
    try {
      const data = await apiFetch("/api/spy/recent");
      const items = data.items || [];
      const bar = $("spyRecentBar");
      if (!items.length) {
        bar.innerHTML = `<span class="text-slate-500">Bấm nút <strong class="text-cyan-300">Soi SEO</strong> trên bất kỳ video nào ở tab Outliers / Keyword Inspector hoặc dán link YouTube vào ô trên.</span>`;
        return;
      }
      bar.innerHTML = `<span class="text-slate-500 mr-1">Đã soi gần đây:</span>` +
        items.map((it) => {
          const c = it.seo_score >= 65 ? "text-emerald-400" : (it.seo_score >= 40 ? "text-amber-400" : "text-rose-400");
          const shortTitle = it.title.length > 34 ? it.title.slice(0, 34) + "…" : it.title;
          return `
            <button type="button" data-spy-vid="${esc(it.video_id)}"
              class="px-2.5 py-1 rounded-full bg-[#172033] hover:bg-[#212e49] border border-[#263450] text-slate-200 inline-flex items-center gap-1.5 transition">
              <span>${esc(shortTitle)}</span>
              <span class="font-mono-num font-bold ${c}">${it.seo_score}đ</span>
            </button>
          `;
        }).join("");
    } catch (_) {}
  }

  async function runVideoDeepSpy(videoInput, forceRefresh = false) {
    const raw = (videoInput || "").trim();
    if (!raw) return;

    $("spyVideoInput").value = raw;
    $("spyLoadingSkeleton").classList.remove("hidden");
    $("spyResultContainer").classList.add("hidden");
    $("spySubmitBtn").disabled = true;

    try {
      const report = await apiFetch("/api/spy/inspect", {
        method: "POST",
        body: JSON.stringify({
          video_input: raw,
          force_refresh: forceRefresh,
        }),
      });
      state.activeSpyVideoId = report.video_id;
      renderVideoSpyScorecard(report);
      loadRecentSpiedVideos();
      toast(
        report.from_cache
          ? `Đã tải Scorecard "${report.title.slice(0, 30)}..." từ SQLite Cache.`
          : `Đã bóc tách ${report.tags.length} Tags ẩn & chấm điểm SEO (${report.seo_score}/100)!`,
        "success"
      );
    } catch (err) {
      toast(err.message, "error");
    } finally {
      $("spyLoadingSkeleton").classList.add("hidden");
      $("spySubmitBtn").disabled = false;
      refreshIcons();
    }
  }

  function renderVideoSpyScorecard(r) {
    $("spyResultContainer").classList.remove("hidden");

    // Header & KPIs
    $("spyThumbLink").href = r.url;
    $("spyThumbImg").src = r.thumbnail;
    $("spyChannelLink").textContent = r.channel_name;
    $("spyChannelLink").href = r.channel_url || r.url;
    $("spySubsLabel").textContent = r.subscribers ? `${fmtCompact(r.subscribers)} subscribers` : "Ẩn sub";
    $("spyPubDateLabel").textContent = r.published_date ? `Đăng ngày ${r.published_date} (${r.age_days} ngày)` : `${r.age_days} ngày trước`;
    $("spyDurationLabel").textContent = `${r.duration_min} phút`;
    $("spyTitleLink").textContent = r.title;
    $("spyTitleLink").href = r.url;

    const perf = r.performance || {};
    $("spyMetricViews").textContent = fmtCompact(perf.views || 0);
    $("spyMetricVph").textContent = `~${fmtNum(perf.avg_vph || 0)}/giờ (${fmtCompact(perf.views_per_day || 0)}/ngày)`;
    $("spyMetricLikeRate").textContent = `${perf.like_rate || 0}%`;
    $("spyMetricLikes").textContent = `${fmtCompact(perf.likes || 0)} likes`;
    $("spyMetricViewSub").textContent = r.subscribers ? `${perf.views_per_sub}x Sub` : "N/A";
    $("spyMetricComments").textContent = fmtCompact(perf.comments || 0);
    $("spyMetricCommentRate").textContent = `${perf.comment_rate || 0}% tỷ lệ bình luận`;

    // Gauge 0-100
    const arcLen = 226.2;
    const score = Math.max(0, Math.min(100, Number(r.seo_score || 0)));
    const offset = arcLen - (score / 100) * arcLen;
    let strokeColor = "#10b981";
    let badgeClass = "bg-emerald-500/15 text-emerald-400 border-emerald-500/30";
    if (r.verdict_level === "high") {
      strokeColor = "#06b6d4";
      badgeClass = "bg-cyan-500/15 text-cyan-400 border-cyan-500/30";
    } else if (r.verdict_level === "medium") {
      strokeColor = "#f59e0b";
      badgeClass = "bg-amber-500/15 text-amber-400 border-amber-500/30";
    } else if (r.verdict_level === "low") {
      strokeColor = "#f43f5e";
      badgeClass = "bg-rose-500/15 text-rose-400 border-rose-500/30";
    }
    $("spyGaugeArc").style.strokeDashoffset = String(offset);
    $("spyGaugeArc").style.stroke = strokeColor;
    $("spySeoScoreNum").textContent = String(score);
    const vBadge = $("spyVerdictBadge");
    vBadge.className = `mt-2 px-3 py-1 rounded-full text-xs font-semibold border ${badgeClass}`;
    vBadge.textContent = r.verdict || "--";

    // 5 Pillars
    const p = r.pillars || {};
    const pillarRows = [
      ["Tối ưu Tiêu đề (Title)", p.title_score || 0],
      ["Hệ thống Tags ẩn (500 chars)", p.tags_score || 0],
      ["Tam giác vàng (Tripled KW)", p.tripled_score || 0],
      ["Mô tả & Chia chương Chapters", p.desc_score || 0],
      ["Tương tác & Sức bật Đề xuất", p.engagement_score || 0],
    ];
    $("spyPillarsBars").innerHTML = pillarRows.map(([label, pts]) => {
      const pct = Math.min(100, Math.round((pts / 20) * 100));
      const barClr = pts >= 15 ? "bg-emerald-500" : (pts >= 10 ? "bg-cyan-500" : "bg-amber-500");
      return `
        <div>
          <div class="flex justify-between mb-1">
            <span class="text-slate-300">${esc(label)}</span>
            <span class="font-mono-num font-semibold text-slate-200">${pts}/20</span>
          </div>
          <div class="w-full h-1.5 rounded-full bg-[#1a2438] overflow-hidden">
            <div class="h-full rounded-full ${barClr}" style="width: ${pct}%"></div>
          </div>
        </div>
      `;
    }).join("");

    // 8-Point Checklist
    $("spyChecklistItems").innerHTML = (r.checklist || []).map((item) => `
      <div class="panel-elevated p-2.5 flex items-start gap-2.5 text-xs">
        <span class="mt-0.5 font-bold ${item.passed ? "text-emerald-400" : "text-amber-400"}">
          ${item.passed ? "✓" : "⚠"}
        </span>
        <div class="min-w-0 flex-1">
          <div class="font-medium ${item.passed ? "text-slate-200" : "text-slate-300"}">${esc(item.label)}</div>
          <div class="text-[11px] text-slate-500 font-mono-num">${esc(item.detail)}</div>
        </div>
      </div>
    `).join("");

    // Tripled Keywords
    const tripled = r.tripled_keywords || [];
    $("spyTripledList").innerHTML = tripled.length
      ? tripled.map((kw) =>
          `<button type="button" data-inspect-kw="${esc(kw)}"
            class="px-2.5 py-1 rounded-md bg-emerald-500/15 hover:bg-emerald-500/30 border border-emerald-500/35 text-xs font-semibold text-emerald-300 transition">
            ★ ${esc(kw)}
          </button>`
        ).join("")
      : `<span class="text-xs text-slate-500">Chưa có từ khóa nào khớp đồng thời cả 3 vị trí.</span>`;

    // Hidden Tags
    const tags = r.tags || [];
    $("spyTagsQuotaLabel").textContent = `${tags.length} tags (${r.tags_char_len || 0}/500 ký tự)`;
    $("spyCopyTagsBtn").dataset.tags = tags.join(", ");
    $("spyHiddenTagsList").innerHTML = tags.length
      ? tags.map((t) => {
          const isTripled = tripled.includes(t);
          const cls = isTripled
            ? "bg-emerald-500/15 border-emerald-500/40 text-emerald-300"
            : "bg-[#0d1320] hover:bg-[#0066ff]/20 border-[#263450] text-slate-200";
          return `<button type="button" data-inspect-kw="${esc(t)}"
            class="px-2.5 py-1 rounded border text-xs transition ${cls}" title="Bấm để chấm điểm từ khóa này">
            ${esc(t)}
          </button>`;
        }).join("")
      : `<span class="text-xs text-rose-300">Video này không gắn bất kỳ thẻ Tag ẩn nào!</span>`;

    // Chapters & Description
    const chaps = r.chapters || [];
    $("spyChaptersList").innerHTML = chaps.length
      ? chaps.map((c) => `<div><span class="text-blue-400">${fmtSecToClock(c.start_time)}</span> — ${esc(c.title)}</div>`).join("")
      : `<div class="text-slate-500">Không chia chương tự động.</div>`;
    $("spyFullDescription").textContent = r.description || "(Không có mô tả)";

    // AI Boost (if already cached)
    if (r.ai_boost) {
      renderSpyBoostResult(r.ai_boost);
    } else {
      $("spyBoostResultBox").classList.add("hidden");
    }
  }

  function renderSpyBoostResult(boost) {
    if (!boost) return;
    $("spyBoostResultBox").classList.remove("hidden");
    $("spyBoostTitles").innerHTML = (boost.optimized_titles || []).map((t) =>
      `<li class="font-semibold">${esc(t)} <span class="text-[11px] text-slate-400 font-mono-num">(${t.length} ký tự)</span></li>`
    ).join("");
    $("spyBoostDesc").textContent = boost.optimized_desc_intro || "";

    const bTags = boost.optimized_tags || [];
    const totalChars = bTags.join(", ").length;
    $("spyBoostTagsHeader").textContent = `Gói Tags Tối Ưu (${bTags.length} tags • ${totalChars}/500 ký tự)`;
    $("copyBoostTagsBtn").dataset.tags = bTags.join(", ");
    $("spyBoostTagsList").innerHTML = bTags.map((t) =>
      `<span class="px-2 py-0.5 rounded bg-[#0d1320] border border-[#263450] text-[11px] text-cyan-300">${esc(t)}</span>`
    ).join("");

    $("spyBoostNotes").innerHTML = (boost.strategy_notes || []).map((n) => `<li>${esc(n)}</li>`).join("");
  }

  async function triggerSpyAiBoost() {
    if (!state.activeSpyVideoId) return;
    const btn = $("runSpyBoostBtn");
    const origHtml = btn.innerHTML;
    btn.disabled = true;
    btn.innerHTML = `<span>Đang tối ưu gói SEO bằng ${esc(getStoredModel())}...</span>`;

    try {
      const res = await apiFetch("/api/spy/boost", {
        method: "POST",
        body: JSON.stringify({
          video_id: state.activeSpyVideoId,
          api_key: getStoredApiKey(),
          model_name: getStoredModel(),
          force_refresh: true,
        }),
      });
      renderSpyBoostResult(res.ai_boost);
      toast("Đã tạo Gói SEO Boost nâng cấp vượt mặt đối thủ!", "success");
    } catch (err) {
      toast(err.message, "error");
      if (err.message.includes("API Key")) openAiModal();
    } finally {
      btn.disabled = false;
      btn.innerHTML = origHtml;
      refreshIcons();
    }
  }

  // ─── VIEW 3: Niche Outlier Keywords Chart ────────────────────────────────────
  function renderNicheKeywords() {
    const tbody = $("nicheKwTableBody");
    const kws = state.topKeywords || [];

    tbody.innerHTML = kws.length
      ? kws.map((item) => `
          <tr class="hover:bg-[#151d2f]">
            <td class="py-2.5 px-4 font-medium text-slate-200">${esc(item.keyword)}</td>
            <td class="py-2.5 px-3 text-right font-mono-num text-blue-400 font-semibold">${item.count}</td>
            <td class="py-2.5 px-4 text-right">
              <button type="button" data-inspect-kw="${esc(item.keyword)}"
                class="px-2.5 py-1 rounded bg-[#172033] hover:bg-[#0066ff] text-xs font-medium text-blue-300 hover:text-white transition">
                Chấm điểm →
              </button>
            </td>
          </tr>
        `).join("")
      : `<tr><td colspan="3" class="py-8 text-center text-slate-500">Chưa có dữ liệu từ khóa.</td></tr>`;

    if (state.charts.nicheKw) {
      state.charts.nicheKw.destroy();
      state.charts.nicheKw = null;
    }

    const canvas = $("nicheKwChart");
    if (!canvas || !kws.length) return;

    state.charts.nicheKw = new Chart(canvas.getContext("2d"), {
      type: "bar",
      data: {
        labels: kws.map((k) => k.keyword),
        datasets: [{
          label: "Số lần xuất hiện trong Video Outlier",
          data: kws.map((k) => k.count),
          backgroundColor: "rgba(0, 102, 255, 0.72)",
          borderColor: "#3b82f6",
          borderWidth: 1,
          borderRadius: 5,
        }],
      },
      options: {
        indexAxis: "y",
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { display: false },
        },
        scales: {
          x: {
            ticks: { color: "#94a3b8", precision: 0 },
            grid: { color: "rgba(31, 42, 64, 0.6)" },
          },
          y: {
            ticks: { color: "#e2e8f0", font: { weight: "500" } },
            grid: { display: false },
          },
        },
      },
    });
  }

  // ─── VIEW 4: AI Coach & Thumbnail Vision ─────────────────────────────────────
  function populateVideoSelectors() {
    const aiSel = $("aiVideoSelect");
    const vphSel = $("vphHistoryVideoSelect");
    const prevAiVal = aiSel.value;
    const prevVphVal = vphSel.value;

    const topVids = state.videos.slice(0, 80);
    const optionsHtml = [];

    if (state.externalAiVideo && !topVids.some((v) => v.video_id === state.externalAiVideo.video_id)) {
      const ev = state.externalAiVideo;
      optionsHtml.push(
        `<option value="${esc(ev.video_id)}">[Từ Keyword Search] ${esc(ev.title)} (${esc(ev.channel_name)})</option>`
      );
    }

    topVids.forEach((v) => {
      const cachePrefix = v.has_ai_cache ? "[Đã Cache AI] " : "";
      optionsHtml.push(
        `<option value="${esc(v.video_id)}">${cachePrefix}[${Number(v.outlier_score).toFixed(2)}x] ${esc(v.title)} (${esc(v.channel_name)})</option>`
      );
    });

    if (!optionsHtml.length) {
      aiSel.innerHTML = '<option value="">-- Chưa có video --</option>';
      vphSel.innerHTML = '<option value="">-- Chưa có video --</option>';
      $("aiSelectedCard").classList.add("hidden");
      return;
    }

    aiSel.innerHTML = optionsHtml.join("");
    if (prevAiVal && [...aiSel.options].some((o) => o.value === prevAiVal)) {
      aiSel.value = prevAiVal;
    }
    onAiVideoSelectionChange();

    vphSel.innerHTML = topVids.map((v) =>
      `<option value="${esc(v.video_id)}">[${esc(v.vph_display)}] ${esc(v.title)} (${esc(v.channel_name)})</option>`
    ).join("");
    if (prevVphVal && [...vphSel.options].some((o) => o.value === prevVphVal)) {
      vphSel.value = prevVphVal;
    }
  }

  function getSelectedAiVideoObject() {
    const vidId = $("aiVideoSelect").value;
    if (!vidId) return null;
    return (
      state.videos.find((v) => v.video_id === vidId) ||
      (state.externalAiVideo && state.externalAiVideo.video_id === vidId ? state.externalAiVideo : null)
    );
  }

  async function onAiVideoSelectionChange() {
    const v = getSelectedAiVideoObject();
    const card = $("aiSelectedCard");
    if (!v) {
      card.classList.add("hidden");
      return;
    }

    card.classList.remove("hidden");
    $("aiThumbImg").src = v.thumbnail;
    $("aiOutlierBadge").className = `px-2 py-0.5 rounded text-xs font-semibold font-mono-num ${outlierBadgeClass(v.outlier_score)}`;
    $("aiOutlierBadge").textContent = `${Number(v.outlier_score || 1).toFixed(2)}x Outlier`;
    $("aiViewsBadge").textContent = `${fmtNum(v.views)} views`;
    $("aiChannelBadge").textContent = v.channel_name;
    $("aiVideoTitleLink").textContent = v.title;
    $("aiVideoTitleLink").href = v.url;

    // Fetch cached AI analysis from SQLite
    try {
      const res = await apiFetch(`/api/ai/${encodeURIComponent(v.video_id)}`);
      renderAiCachedOutput(res.cached);
    } catch (_) {
      renderAiCachedOutput(null);
    }
  }

  function renderAiCachedOutput(cached) {
    const tag = $("aiCacheStatusTag");
    const hookCard = $("aiHookResultCard");
    const thumbCard = $("aiThumbResultCard");
    const transBox = $("aiTranscriptBox");

    if (!cached) {
      tag.classList.add("hidden");
      hookCard.classList.add("hidden");
      thumbCard.classList.add("hidden");
      transBox.classList.add("hidden");
      return;
    }

    tag.classList.remove("hidden");
    const savedTime = (cached.created_at || "").slice(0, 16).replace("T", " ");
    tag.textContent = `SQLite Cache • ${savedTime} UTC (${cached.model_name || "Gemini"})`;

    if (cached.transcript) {
      transBox.classList.remove("hidden");
      const txt = cached.transcript;
      $("aiTranscriptText").textContent = txt.slice(0, 2500) + (txt.length > 2500 ? "..." : "");
    } else {
      transBox.classList.add("hidden");
    }

    if (cached.analysis_md) {
      hookCard.classList.remove("hidden");
      $("aiHookMarkdown").innerHTML = window.marked ? window.marked.parse(cached.analysis_md) : esc(cached.analysis_md);
    } else {
      hookCard.classList.add("hidden");
    }

    if (cached.thumbnail_md) {
      thumbCard.classList.remove("hidden");
      $("aiThumbMarkdown").innerHTML = window.marked ? window.marked.parse(cached.thumbnail_md) : esc(cached.thumbnail_md);
    } else {
      thumbCard.classList.add("hidden");
    }
  }

  async function triggerHookAnalysis() {
    const v = getSelectedAiVideoObject();
    if (!v) return;

    const btn = $("runHookAiBtn");
    const origHtml = btn.innerHTML;
    btn.disabled = true;
    btn.innerHTML = `<span>Đang tải phụ đề & phân tích bằng ${esc(getStoredModel())}...</span>`;

    const langs = [...document.querySelectorAll(".ai-lang-cb:checked")].map((cb) => cb.value);

    try {
      const res = await apiFetch("/api/ai/hook", {
        method: "POST",
        body: JSON.stringify({
          video_id: v.video_id,
          title: v.title,
          channel_name: v.channel_name,
          outlier_score: Number(v.outlier_score || 1.0),
          languages: langs.length ? langs : ["vi", "en"],
          api_key: getStoredApiKey(),
          model_name: getStoredModel(),
          force_refresh: $("aiForceRefreshCheck").checked,
        }),
      });
      renderAiCachedOutput(res.cached);
      toast(res.from_cache ? "Đã tải phân tích Hook từ SQLite Cache!" : "Đã phân tích Hook & lưu vào SQLite Cache!", "success");
      loadOverview();
    } catch (err) {
      toast(err.message, "error");
      if (err.message.includes("API Key")) openAiModal();
    } finally {
      btn.disabled = false;
      btn.innerHTML = origHtml;
      refreshIcons();
    }
  }

  async function triggerThumbAnalysis() {
    const v = getSelectedAiVideoObject();
    if (!v) return;

    const btn = $("runThumbAiBtn");
    const origHtml = btn.innerHTML;
    btn.disabled = true;
    btn.innerHTML = `<span>Đang chấm điểm Vision bằng ${esc(getStoredModel())}...</span>`;

    try {
      const res = await apiFetch("/api/ai/thumbnail", {
        method: "POST",
        body: JSON.stringify({
          video_id: v.video_id,
          thumbnail_url: v.thumbnail,
          title: v.title,
          channel_name: v.channel_name,
          outlier_score: Number(v.outlier_score || 1.0),
          api_key: getStoredApiKey(),
          model_name: getStoredModel(),
          force_refresh: $("aiForceRefreshCheck").checked,
        }),
      });
      renderAiCachedOutput(res.cached);
      toast(res.from_cache ? "Đã tải điểm Thumbnail từ SQLite Cache!" : "Đã chấm điểm Thumbnail & lưu vào SQLite Cache!", "success");
      loadOverview();
    } catch (err) {
      toast(err.message, "error");
      if (err.message.includes("API Key")) openAiModal();
    } finally {
      btn.disabled = false;
      btn.innerHTML = origHtml;
      refreshIcons();
    }
  }

  // ─── VIEW 5: Channels, Auto-Scheduler & VPH Charts ───────────────────────────
  function renderTrackedChannelsPanel() {
    const box = $("trackedChannelsList");
    if (!state.channels.length) {
      box.innerHTML = `<div class="p-6 text-center text-xs text-slate-500">Chưa theo dõi kênh nào. Nhập @handle ở ô phía trên để bắt đầu.</div>`;
      return;
    }

    box.innerHTML = state.channels.map((ch) => `
      <div class="px-4 py-3 bg-[#0d1320] flex items-center justify-between gap-3">
        <div class="min-w-0">
          <a href="${esc(ch.channel_url)}" target="_blank" rel="noopener" class="text-sm font-semibold text-slate-100 hover:text-blue-400 truncate block">
            ${esc(ch.channel_name)}
          </a>
          <div class="text-[11px] text-slate-500 truncate">${esc(ch.channel_url)}</div>
        </div>
        <button type="button" data-del-channel="${esc(ch.channel_id)}" data-del-name="${esc(ch.channel_name)}"
          class="px-2.5 py-1 rounded bg-rose-500/10 hover:bg-rose-600 text-xs font-medium text-rose-400 hover:text-white border border-rose-500/25 transition shrink-0">
          Xóa
        </button>
      </div>
    `).join("");
  }

  function renderSchedulerStatus() {
    const sc = state.scheduler;
    if (!sc) return;

    const dot = $("schedDot");
    const sub = $("schedSubtext");
    const badge = $("schedPanelStatusBadge");
    const btn = $("toggleSchedulerBtn");
    const nextBox = $("schedNextRunBox");

    if (sc.running) {
      dot.innerHTML = `<span class="w-2 h-2 rounded-full bg-emerald-400 animate-pulse"></span> Đang bật`;
      sub.textContent = sc.is_scraping ? "Đang quét ngầm..." : `Lần tới: ${sc.next_run_utc || "..."}`;
      badge.className = "px-2.5 py-1 rounded-full text-xs font-semibold bg-emerald-500/15 text-emerald-400 border border-emerald-500/30";
      badge.textContent = sc.is_scraping ? "Đang quét..." : `Đang chạy (${sc.interval_minutes}p/lần)`;
      btn.className = "px-4 py-2 rounded-md bg-rose-600 hover:bg-rose-500 text-sm font-semibold text-white";
      btn.textContent = "Tắt Auto-Scheduler";
      nextBox.textContent = sc.next_run_utc ? `Mốc quét tự động kế tiếp: ${sc.next_run_utc}` : "Đang thực thi chu kỳ quét...";
    } else {
      dot.innerHTML = `<span class="w-2 h-2 rounded-full bg-slate-500"></span> Tắt`;
      sub.textContent = "Bấm mục Kênh & Auto-VPH để bật";
      badge.className = "px-2.5 py-1 rounded-full text-xs font-semibold bg-slate-800 text-slate-400";
      badge.textContent = "Đang tắt";
      btn.className = "px-4 py-2 rounded-md bg-emerald-600 hover:bg-emerald-500 text-sm font-semibold text-white";
      btn.textContent = "Bật Auto-Scheduler";
      nextBox.textContent = "Bật để tự động ghi nhận biến động lượt xem mỗi giờ.";
    }

    const runs = sc.recent_runs || [];
    $("schedRunsHistory").innerHTML = runs.length
      ? runs.map((r) => {
          const t = (r.finished_at || r.started_at || "").slice(0, 16).replace("T", " ");
          return `<div class="flex items-center justify-between py-1 border-b border-[#1f2a40]/50">
            <span class="font-mono-num">${esc(t)} UTC</span>
            <span>${r.channels_ok}/${r.channels_total} kênh (${r.videos_saved} vids) • <strong class="text-slate-300">${esc(r.status)}</strong></span>
          </div>`;
        }).join("")
      : `<div class="text-slate-500">Chưa có lịch sử chạy tự động.</div>`;
  }

  async function loadVphHistoryChart(videoId) {
    if (!videoId) return;
    try {
      const data = await apiFetch(`/api/videos/${encodeURIComponent(videoId)}/history`);
      const pts = data.points || [];

      $("vphChartNotice").classList.toggle("hidden", pts.length >= 2);

      if (state.charts.vphVelocity) state.charts.vphVelocity.destroy();
      if (state.charts.vphViews) state.charts.vphViews.destroy();

      const labels = pts.map((p) => p.timestamp);
      const vphVals = pts.map((p) => p.vph);
      const viewVals = pts.map((p) => p.views);

      state.charts.vphVelocity = new Chart($("vphVelocityChart").getContext("2d"), {
        type: "line",
        data: {
          labels,
          datasets: [{
            label: "Tốc độ VPH (View/giờ)",
            data: vphVals,
            borderColor: "#f59e0b",
            backgroundColor: "rgba(245, 158, 11, 0.14)",
            fill: true,
            tension: 0.25,
            pointRadius: 4,
          }],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: { legend: { labels: { color: "#e2e8f0" } } },
          scales: {
            x: { ticks: { color: "#94a3b8" }, grid: { color: "rgba(31,42,64,0.5)" } },
            y: { ticks: { color: "#94a3b8" }, grid: { color: "rgba(31,42,64,0.5)" } },
          },
        },
      });

      state.charts.vphViews = new Chart($("vphViewsChart").getContext("2d"), {
        type: "line",
        data: {
          labels,
          datasets: [{
            label: "Tổng lượt xem tích lũy",
            data: viewVals,
            borderColor: "#0066ff",
            backgroundColor: "rgba(0, 102, 255, 0.14)",
            fill: true,
            tension: 0.25,
            pointRadius: 4,
          }],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: { legend: { labels: { color: "#e2e8f0" } } },
          scales: {
            x: { ticks: { color: "#94a3b8" }, grid: { color: "rgba(31,42,64,0.5)" } },
            y: { ticks: { color: "#94a3b8" }, grid: { color: "rgba(31,42,64,0.5)" } },
          },
        },
      });
    } catch (err) {
      toast(`Lỗi tải biểu đồ VPH: ${err.message}`, "error");
    }
  }

  // ─── Channel & Modal Actions ─────────────────────────────────────────────────
  async function addCompetitorChannel(channelInput, maxVideos = 40) {
    toast(`Đang quét kênh ${channelInput} bằng yt-dlp...`, "info");
    const res = await apiFetch("/api/channels", {
      method: "POST",
      body: JSON.stringify({ channel_input: channelInput, max_videos: Number(maxVideos) }),
    });
    toast(`Đã lưu ${res.videos_saved} video từ kênh ${res.channel.channel_name}!`, "success");
    await loadOverview();
  }

  function openAiModal() {
    $("modalApiKeyInput").value = getStoredApiKey();
    $("modalModelSelect").value = getStoredModel();
    $("aiConfigModal").classList.remove("hidden");
    $("modalApiKeyInput").focus();
  }

  function closeAiModal() {
    $("aiConfigModal").classList.add("hidden");
  }

  // ─── Event Listeners Wiring ──────────────────────────────────────────────────
  function bindEvents() {
    // Mobile nav toggle
    $("mobileMenuBtn").addEventListener("click", () => {
      $("navContainer").classList.toggle("hidden");
      $("navContainer").classList.toggle("flex");
    });

    // Left rail navigation
    document.querySelectorAll(".nav-btn").forEach((btn) => {
      btn.addEventListener("click", () => switchView(btn.dataset.view));
    });

    // Header buttons
    $("quickAddChannelBtn").addEventListener("click", () => {
      switchView("channels");
      $("channelUrlInput").focus();
    });
    $("emptyAddChannelCta").addEventListener("click", () => {
      switchView("channels");
      $("channelUrlInput").focus();
    });

    $("quickRefreshBtn").addEventListener("click", async () => {
      const btn = $("quickRefreshBtn");
      btn.disabled = true;
      toast("Đang quét lại toàn bộ kênh để cập nhật VPH...", "info");
      try {
        const res = await apiFetch("/api/channels/refresh", {
          method: "POST",
          body: JSON.stringify({ max_videos: 40 }),
        });
        toast(`Đã cập nhật VPH: ${res.summary.channels_ok}/${res.summary.channels_total} kênh!`, "success");
        await loadOverview();
      } catch (err) {
        toast(err.message, "error");
      } finally {
        btn.disabled = false;
      }
    });

    // AI Modal
    $("openAiConfigBtn").addEventListener("click", openAiModal);
    $("closeAiModalBtn").addEventListener("click", closeAiModal);
    $("cancelAiModalBtn").addEventListener("click", closeAiModal);
    $("saveAiConfigBtn").addEventListener("click", () => {
      localStorage.setItem("vidiq_local_gemini_key", $("modalApiKeyInput").value.trim());
      localStorage.setItem("vidiq_local_gemini_model", $("modalModelSelect").value);
      updateApiKeyIndicator();
      closeAiModal();
      toast("Đã lưu cấu hình Gemini AI trên trình duyệt!", "success");
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && !$("aiConfigModal").classList.contains("hidden")) {
        closeAiModal();
      }
    });

    // Filters
    $("filterChannelSelect").addEventListener("change", loadOverview);
    $("filterMinOutlier").addEventListener("change", loadOverview);
    $("filterSortSelect").addEventListener("change", loadOverview);
    $("filterSearchInput").addEventListener("input", () => {
      clearTimeout(searchDebounce);
      searchDebounce = setTimeout(loadOverview, 260);
    });

    // Grid / Table toggle
    $("modeGridBtn").addEventListener("click", () => {
      state.displayMode = "grid";
      $("modeGridBtn").className = "px-2.5 py-1.5 rounded text-xs font-medium bg-[#172033] text-white flex items-center gap-1";
      $("modeTableBtn").className = "px-2.5 py-1.5 rounded text-xs font-medium text-slate-400 hover:text-slate-200 flex items-center gap-1";
      renderOutliersList();
    });
    $("modeTableBtn").addEventListener("click", () => {
      state.displayMode = "table";
      $("modeTableBtn").className = "px-2.5 py-1.5 rounded text-xs font-medium bg-[#172033] text-white flex items-center gap-1";
      $("modeGridBtn").className = "px-2.5 py-1.5 rounded text-xs font-medium text-slate-400 hover:text-slate-200 flex items-center gap-1";
      renderOutliersList();
    });

    // Delegated clicks across cards & tables
    document.body.addEventListener("click", async (e) => {
      const openAiBtn = e.target.closest("[data-action='open-ai']");
      if (openAiBtn) {
        const vid = openAiBtn.dataset.vid;
        switchView("ai");
        $("aiVideoSelect").value = vid;
        onAiVideoSelectionChange();
        return;
      }

      const openVphBtn = e.target.closest("[data-action='open-vph']");
      if (openVphBtn) {
        const vid = openVphBtn.dataset.vid;
        switchView("channels");
        $("vphHistoryVideoSelect").value = vid;
        loadVphHistoryChart(vid);
        return;
      }

      const openSpyBtn = e.target.closest("[data-action='open-spy']");
      if (openSpyBtn) {
        const vid = openSpyBtn.dataset.vid;
        switchView("spy");
        runVideoDeepSpy(vid, false);
        return;
      }

      const recentSpyBtn = e.target.closest("[data-spy-vid]");
      if (recentSpyBtn) {
        runVideoDeepSpy(recentSpyBtn.dataset.spyVid, $("spyForceRefreshCheck").checked);
        return;
      }

      const kwPill = e.target.closest(".kw-quick-pill");
      if (kwPill) {
        const kw = kwPill.dataset.kw;
        runKeywordInspection(kw, $("kwForceRefreshCheck").checked);
        return;
      }

      const inspectKwBtn = e.target.closest("[data-inspect-kw]");
      if (inspectKwBtn) {
        const kw = inspectKwBtn.dataset.inspectKw;
        switchView("keywords");
        runKeywordInspection(kw, false);
        return;
      }

      const extAiBtn = e.target.closest(".ext-ai-btn");
      if (extAiBtn) {
        try {
          const vObj = JSON.parse(extAiBtn.dataset.extAi);
          state.externalAiVideo = vObj;
          populateVideoSelectors();
          switchView("ai");
          $("aiVideoSelect").value = vObj.video_id;
          onAiVideoSelectionChange();
        } catch (_) {}
        return;
      }

      const trackBtn = e.target.closest(".track-from-kw-btn");
      if (trackBtn) {
        trackBtn.disabled = true;
        trackBtn.textContent = "Đang quét...";
        try {
          await addCompetitorChannel(trackBtn.dataset.trackUrl, 40);
          trackBtn.textContent = "Đang theo dõi";
        } catch (err) {
          toast(err.message, "error");
          trackBtn.disabled = false;
          trackBtn.textContent = "+ Theo dõi";
        }
        return;
      }

      const delBtn = e.target.closest("[data-del-channel]");
      if (delBtn) {
        const cid = delBtn.dataset.delChannel;
        const cname = delBtn.dataset.delName;
        if (!window.confirm(`Xóa kênh "${cname}" và toàn bộ dữ liệu snapshot của kênh này?`)) return;
        try {
          await apiFetch(`/api/channels/${encodeURIComponent(cid)}`, { method: "DELETE" });
          toast(`Đã xóa kênh ${cname}.`, "info");
          await loadOverview();
        } catch (err) {
          toast(err.message, "error");
        }
        return;
      }

      const ideaTabBtn = e.target.closest(".idea-tab-btn");
      if (ideaTabBtn) {
        state.ideaTab = ideaTabBtn.dataset.ideaTab;
        loadDailyIdeas();
        return;
      }

      const ideaStatusBtn = e.target.closest("[data-idea-status]");
      if (ideaStatusBtn) {
        const id = ideaStatusBtn.dataset.ideaId;
        const newSt = ideaStatusBtn.dataset.ideaStatus;
        try {
          await apiFetch(`/api/ideas/${id}/status`, {
            method: "PATCH",
            body: JSON.stringify({ status: newSt }),
          });
          toast(newSt === "saved" ? "Đã lưu vào kho ý tưởng!" : "Đã cập nhật trạng thái ý tưởng.", "success");
          await loadDailyIdeas();
        } catch (err) {
          toast(err.message, "error");
        }
        return;
      }

      const ideaDelBtn = e.target.closest("[data-idea-delete]");
      if (ideaDelBtn) {
        const id = ideaDelBtn.dataset.ideaDelete;
        try {
          await apiFetch(`/api/ideas/${id}`, { method: "DELETE" });
          toast("Đã xóa vĩnh viễn ý tưởng.", "info");
          await loadDailyIdeas();
        } catch (err) {
          toast(err.message, "error");
        }
        return;
      }

      const ideaBpBtn = e.target.closest("[data-idea-blueprint]");
      if (ideaBpBtn) {
        openOrGenerateBlueprint(ideaBpBtn.dataset.ideaBlueprint, false);
      }
    });

    // Daily Ideas generator & blueprint buttons
    $("generateIdeasForm").addEventListener("submit", handleGenerateDailyIdeas);
    $("regenerateBlueprintBtn").addEventListener("click", () => {
      if (state.activeBlueprintIdeaId) {
        openOrGenerateBlueprint(state.activeBlueprintIdeaId, true);
      }
    });
    $("copySeoTagsBtn").addEventListener("click", async () => {
      const tags = $("copySeoTagsBtn").dataset.tags || "";
      if (!tags) return;
      try {
        await navigator.clipboard.writeText(tags);
        toast("Đã copy toàn bộ Tags chuẩn SEO vào Clipboard!", "success");
      } catch (_) {
        toast("Không thể truy cập Clipboard tự động.", "error");
      }
    });

    // Keyword Inspector form
    $("kwSearchForm").addEventListener("submit", (e) => {
      e.preventDefault();
      runKeywordInspection($("kwSearchInput").value, $("kwForceRefreshCheck").checked);
    });

    // Video Deep Spy form & copy handlers
    $("spySearchForm").addEventListener("submit", (e) => {
      e.preventDefault();
      runVideoDeepSpy($("spyVideoInput").value, $("spyForceRefreshCheck").checked);
    });
    $("spyCopyTagsBtn").addEventListener("click", async () => {
      const tags = $("spyCopyTagsBtn").dataset.tags || "";
      if (!tags) {
        toast("Video này không có thẻ Tag ẩn để copy.", "info");
        return;
      }
      try {
        await navigator.clipboard.writeText(tags);
        toast("Đã copy toàn bộ Tags ẩn của đối thủ vào Clipboard!", "success");
      } catch (_) {
        toast("Không thể truy cập Clipboard tự động.", "error");
      }
    });
    $("runSpyBoostBtn").addEventListener("click", triggerSpyAiBoost);
    $("copyBoostTagsBtn").addEventListener("click", async () => {
      const tags = $("copyBoostTagsBtn").dataset.tags || "";
      if (!tags) return;
      try {
        await navigator.clipboard.writeText(tags);
        toast("Đã copy Gói Tags nâng cấp vào Clipboard!", "success");
      } catch (_) {
        toast("Không thể truy cập Clipboard tự động.", "error");
      }
    });

    // AI Coach actions
    $("aiVideoSelect").addEventListener("change", onAiVideoSelectionChange);
    $("runHookAiBtn").addEventListener("click", triggerHookAnalysis);
    $("runThumbAiBtn").addEventListener("click", triggerThumbAnalysis);

    // Add channel form
    $("addChannelForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      const btn = $("submitAddChannelBtn");
      const val = $("channelUrlInput").value.trim();
      if (!val) return;
      btn.disabled = true;
      btn.textContent = "Đang quét...";
      try {
        await addCompetitorChannel(val, $("channelMaxVideos").value);
        $("channelUrlInput").value = "";
      } catch (err) {
        toast(err.message, "error");
      } finally {
        btn.disabled = false;
        btn.textContent = "Quét & Lưu Kênh";
      }
    });

    // Scheduler toggle
    $("toggleSchedulerBtn").addEventListener("click", async () => {
      const isRunning = Boolean(state.scheduler && state.scheduler.running);
      const interval = Number($("schedIntervalInput").value || 60);
      try {
        const sc = await apiFetch("/api/scheduler", {
          method: "POST",
          body: JSON.stringify({
            action: isRunning ? "stop" : "start",
            interval_minutes: interval,
            max_videos: Number($("channelMaxVideos").value || 40),
          }),
        });
        state.scheduler = sc;
        renderSchedulerStatus();
        toast(sc.running ? `Đã bật Auto-Scheduler (${sc.interval_minutes} phút/lần)!` : "Đã tắt Auto-Scheduler.", "success");
      } catch (err) {
        toast(err.message, "error");
      }
    });

    // VPH History selector
    $("vphHistoryVideoSelect").addEventListener("change", (e) => {
      loadVphHistoryChart(e.target.value);
    });
  }

  // ─── Bootstrap ───────────────────────────────────────────────────────────────
  document.addEventListener("DOMContentLoaded", () => {
    bindEvents();
    refreshIcons();
    loadOverview();
  });
})();
