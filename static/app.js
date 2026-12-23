(() => {
  "use strict";

  // ─── Trạng thái Ứng dụng ─────────────────────────────────────────────────────
  const state = {
    currentView: "outliers",
    displayMode: "grid", // "grid" | "table"
    channels: [],
    videos: [],
    topKeywords: [],
    scheduler: null,
    hasEnvApiKey: false,
    externalAiVideo: null,
    ideaTab: "new", // "new" | "saved" | "dismissed"
    dailyIdeas: [],
    activeBlueprintIdeaId: null,
    activeSpyVideoId: null,
    abTest: {
      mode: "competitor", // "competitor" | "custom"
      imageA: "",
      imageB: "",
      simTheme: "dark", // "dark" | "light"
      simDevice: "desktop", // "desktop" | "mobile"
      draftSlotIndex: 1,
    },
    charts: {
      nicheKw: null,
      vphVelocity: null,
      vphViews: null,
      auditDuration: null,
      auditPattern: null,
      myCompDuration: null,
      myCompPattern: null,
    },
    googleAuth: null,
    activeMyChannelId: "",
    myAiPlanMd: "",
  };

  const VIEW_TITLES = {
    outliers: "Video Đột Phá & Phân Tích Đối Thủ",
    keywords: "Nghiên Cứu Từ Khóa — Nhu Cầu Xem & Độ Cạnh Tranh",
    ideas: "Gợi Ý Ý Tưởng Hàng Ngày & Viết Kịch Bản Chi Tiết",
    spy: "Soi Thẻ Từ Khóa Ẩn & Kiểm Tra Điểm Tối Ưu SEO (0–100)",
    abtest: "Ướm Thử Ảnh Bìa Lên Trang Chủ YouTube & Chấm Điểm So Sánh A/B",
    "niche-kw": "15 Từ Khóa Xu Hướng Trong Nhóm Video Đột Phá",
    audit: "Kiểm Toán Kênh Đối Thủ — Khung Thời Lượng Vàng & Tỷ Lệ Thắng",
    ai: "Phân Tích Cách Mở Đầu Video & Chấm Điểm Ảnh Bìa (AI)",
    "my-channel": "Kênh Của Tôi (Google) & Đề Xuất Tối Ưu Tăng Trưởng",
    channels: "Quản Lý Kênh Đối Thủ, Quét Tự Động & Biểu Đồ Tăng Trưởng",
  };

  // Ảnh bìa mẫu SVG nét cao khi người dùng chưa tải tệp lên để khung mô phỏng YouTube luôn trực quan
  const DEFAULT_DRAFT_SVG =
    "data:image/svg+xml;utf8," +
    encodeURIComponent(`
      <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720">
        <defs>
          <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stop-color="#071326"/>
            <stop offset="55%" stop-color="#0d2347"/>
            <stop offset="100%" stop-color="#040914"/>
          </linearGradient>
          <radialGradient id="glow" cx="65%" cy="45%" r="40%">
            <stop offset="0%" stop-color="#ff8a00" stop-opacity="0.95"/>
            <stop offset="45%" stop-color="#e52e71" stop-opacity="0.45"/>
            <stop offset="100%" stop-color="#071326" stop-opacity="0"/>
          </radialGradient>
        </defs>
        <rect width="1280" height="720" fill="url(#bg)"/>
        <rect width="1280" height="720" fill="url(#glow)"/>
        <circle cx="830" cy="330" r="145" fill="#03050a" stroke="#ffb703" stroke-width="10"/>
        <ellipse cx="830" cy="330" rx="250" ry="52" fill="none" stroke="#fb8500" stroke-width="14" transform="rotate(-14 830 330)"/>
        <text x="76" y="300" fill="#ffffff" font-family="Arial, sans-serif" font-weight="900" font-size="78">BẢN NHÁP</text>
        <text x="76" y="400" fill="#38bdf8" font-family="Arial, sans-serif" font-weight="900" font-size="84">CỦA BẠN</text>
        <text x="78" y="475" fill="#cbd5e1" font-family="Arial, sans-serif" font-weight="600" font-size="34">Tải ảnh bìa thật lên ở khung phía trên</text>
      </svg>
    `);

  // ─── Hàm tiện ích ────────────────────────────────────────────────────────────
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
    return Number(n).toLocaleString("vi-VN");
  }

  function fmtCompact(n) {
    const val = Number(n || 0);
    if (val >= 1_000_000) return `${(val / 1_000_000).toFixed(1)} Tr`;
    if (val >= 1_000) return `${(val / 1_000).toFixed(1)} N`;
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
    dot.title = hasKey ? "Đã sẵn sàng khóa kết nối AI" : "Chưa nhập khóa kết nối AI";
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
    if (type === "error") {
      // Errors stay until the user dismisses them, so there is time to read them
      el.classList.add("cursor-pointer");
      el.title = "Bấm để đóng";
      el.addEventListener("click", () => el.remove());
      return;
    }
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
      throw new Error(data.detail || `Không tải được dữ liệu (lỗi ${resp.status}). Kiểm tra server đang chạy rồi thử lại.`);
    }
    return data;
  }

  function refreshIcons() {
    if (window.lucide) {
      window.lucide.createIcons();
    }
  }

  // ─── Điều hướng Phân hệ ──────────────────────────────────────────────────────
  function switchView(viewName) {
    state.currentView = viewName;
    document.querySelectorAll("[id^='view-']").forEach((sec) => {
      sec.classList.toggle("hidden", sec.id !== `view-${viewName}`);
    });
    document.querySelectorAll(".nav-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.view === viewName);
    });
    $("pageTitle").textContent = VIEW_TITLES[viewName] || "Trạm Phân Tích YouTube";

    if (viewName === "niche-kw") {
      renderNicheKeywords();
    } else if (viewName === "keywords") {
      loadRecentKeywords();
    } else if (viewName === "ideas") {
      loadDailyIdeas();
    } else if (viewName === "spy") {
      loadRecentSpiedVideos();
    } else if (viewName === "abtest") {
      syncAbCompetitorOptions();
      renderYoutubeHomeSimulator();
    } else if (viewName === "audit") {
      loadChannelAudit();
    } else if (viewName === "my-channel") {
      loadMyChannelView();
    } else if (viewName === "channels") {
      const sel = $("vphHistoryVideoSelect");
      if (sel && sel.value) {
        loadVphHistoryChart(sel.value);
      }
    }
    refreshIcons();
  }

  // ─── Tải Dữ Liệu Tổng Quan ───────────────────────────────────────────────────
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
      syncAbCompetitorOptions();

      if (state.currentView === "niche-kw") {
        renderNicheKeywords();
      } else if (state.currentView === "abtest") {
        renderYoutubeHomeSimulator();
      } else if (state.currentView === "audit") {
        loadChannelAudit();
      }
      refreshIcons();
    } catch (err) {
      toast(`Không tải được dữ liệu tổng quan: ${err.message}`, "error");
    }
  }

  function renderChannelFilterOptions(selectedId) {
    const sel = $("filterChannelSelect");
    const html = ['<option value="ALL">Tất cả các kênh (' + state.channels.length + ")</option>"];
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

    const auditChSel = $("auditChannelSelect");
    if (auditChSel) {
      const prevAuditCh = auditChSel.value || "ALL";
      const auditHtml = ['<option value="ALL">Gộp tất cả kênh đối thủ</option>'];
      state.channels.forEach((ch) => {
        const isSel = ch.channel_id === prevAuditCh ? "selected" : "";
        auditHtml.push(`<option value="${esc(ch.channel_id)}" ${isSel}>${esc(ch.channel_name)}</option>`);
      });
      auditChSel.innerHTML = auditHtml.join("");
    }
  }

  function renderKpis(m) {
    $("kpiTotalVideos").textContent = fmtNum(m.total_videos || 0);
    $("kpiChannelCount").textContent = `${fmtNum(m.channel_count || 0)} kênh đang theo dõi`;
    $("kpiMaxOutlier").textContent = `Gấp ${Number(m.max_outlier || 0).toFixed(2)} lần`;
    $("kpiMaxVph").textContent = `${fmtNum(m.max_vph || 0)}/giờ`;
    $("kpiMedianViews").textContent = fmtCompact(m.median_views || 0);
  }

  // ─── PHÂN HỆ 1: Danh sách Video Đột Phá (Lưới & Bảng) ────────────────────────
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
          ? `<span class="px-1.5 py-0.5 rounded text-xs font-medium bg-blue-500/20 text-blue-300 border border-blue-500/30">Đã lưu AI</span>`
          : "";
        const durBadge = v.duration_min
          ? `<span class="absolute bottom-2 right-2 px-1.5 py-0.5 rounded bg-black/80 text-xs font-mono-num text-slate-100">${v.duration_min} phút</span>`
          : "";

        return `
          <article class="panel overflow-hidden flex flex-col hover:border-[var(--border-strong)] transition-colors group">
            <div class="relative aspect-video bg-[var(--bg-input)] overflow-hidden">
              <a href="${esc(v.url)}" target="_blank" rel="noopener">
                <img src="${esc(v.thumbnail)}" alt="${esc(v.title)}" loading="lazy" class="w-full h-full object-cover group-hover:scale-[1.02] transition duration-300" />
              </a>
              ${durBadge}
            </div>

            <div class="p-4 flex-1 flex flex-col gap-3">
              <div class="flex flex-wrap items-center gap-1.5">
                <span class="px-2.5 py-1 rounded-full text-xs font-extrabold ${badgeCls}">
                  Đột phá gấp ${Number(v.outlier_score).toFixed(2)} lần
                </span>
                ${cachePill}
              </div>
              <div class="flex-1">
                <a href="${esc(v.url)}" target="_blank" rel="noopener" class="text-[15px] font-bold text-slate-100 hover:text-blue-400 line-clamp-2 leading-snug">
                  ${esc(v.title)}
                </a>
                <div class="mt-1 text-xs font-medium text-slate-400 truncate">${esc(v.channel_name)}</div>
              </div>

              <div class="grid grid-cols-2 gap-2">
                <div class="stat-tile">
                  <div class="text-xs text-slate-400">Lượt xem</div>
                  <div class="text-sm font-bold text-slate-100 tabular-nums">${fmtCompact(v.views)}</div>
                </div>
                <div class="stat-tile">
                  <div class="text-xs text-slate-400">Tốc độ tăng</div>
                  <div class="text-sm font-bold text-amber-400 tabular-nums">${esc(v.vph_display)}</div>
                </div>
              </div>

              <div class="flex flex-wrap gap-2">
                <button type="button" data-action="open-ai" data-vid="${esc(v.video_id)}" class="card-btn card-btn-primary flex-1">
                  Phân tích AI
                </button>
                <button type="button" data-action="open-spy" data-vid="${esc(v.video_id)}" class="card-btn" title="Soi thẻ từ khóa ẩn & điểm SEO">
                  Soi từ khóa
                </button>
                <button type="button" data-action="open-vph" data-vid="${esc(v.video_id)}" class="card-btn" title="Xem biểu đồ tăng trưởng">
                  Biểu đồ
                </button>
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
          <tr class="hover:bg-[var(--bg-elevated)] transition">
            <td class="py-2.5 px-4 max-w-md">
              <div class="flex items-center gap-3">
                <img src="${esc(v.thumbnail)}" alt="" loading="lazy" class="w-16 h-9 rounded object-cover shrink-0 border border-[var(--border-subtle)]" />
                <div class="min-w-0">
                  <a href="${esc(v.url)}" target="_blank" rel="noopener" class="text-xs font-semibold text-slate-100 hover:text-blue-400 line-clamp-2">
                    ${esc(v.title)}
                  </a>
                  ${v.has_ai_cache ? '<span class="inline-block mt-0.5 text-xs text-blue-400">● Đã lưu phân tích AI</span>' : ""}
                </div>
              </div>
            </td>
            <td class="py-2.5 px-3 text-xs text-slate-300 whitespace-nowrap">${esc(v.channel_name)}</td>
            <td class="py-2.5 px-3 text-right whitespace-nowrap">
              <span class="px-2 py-0.5 rounded text-xs font-bold font-mono-num ${badgeCls}">
                Gấp ${Number(v.outlier_score).toFixed(2)} lần
              </span>
            </td>
            <td class="py-2.5 px-3 text-right text-xs font-mono-num text-slate-200 whitespace-nowrap">${fmtNum(v.views)}</td>
            <td class="py-2.5 px-3 text-right text-xs font-mono-num text-amber-400 whitespace-nowrap">${esc(v.vph_display)}</td>
            <td class="py-2.5 px-3 text-right text-xs font-mono-num text-slate-400 whitespace-nowrap">${v.duration_min ? v.duration_min + " phút" : "-"}</td>
            <td class="py-2.5 px-4 text-right whitespace-nowrap">
              <div class="inline-flex items-center gap-1.5">
                <button type="button" data-action="open-spy" data-vid="${esc(v.video_id)}"
                  class="px-2 py-1 rounded bg-[var(--bg-elevated)] hover:bg-[var(--bg-hover)] text-xs text-cyan-300">
                  Soi từ khóa
                </button>
                <button type="button" data-action="open-vph" data-vid="${esc(v.video_id)}"
                  class="px-2 py-1 rounded bg-[var(--bg-elevated)] hover:bg-[var(--bg-hover)] text-xs text-slate-300">
                  Biểu đồ
                </button>
                <button type="button" data-action="open-ai" data-vid="${esc(v.video_id)}"
                  class="px-2.5 py-1 rounded bg-[var(--brand-blue)] hover:bg-[var(--brand-blue-hover)] text-xs font-semibold text-white">
                  Phân tích AI
                </button>
              </div>
            </td>
          </tr>
        `;
      }).join("");
    }
  }

  // ─── PHÂN HỆ 2: Nghiên Cứu Từ Khóa ───────────────────────────────────────────
  async function loadRecentKeywords() {
    try {
      const data = await apiFetch("/api/keywords/recent");
      const items = data.items || [];
      const bar = $("kwRecentBar");
      if (!items.length) {
        bar.innerHTML = `<span class="text-slate-400">Gợi ý bấm thử ngay:</span>
          ${["hố đen vũ trụ", "kính viễn vọng james webb", "nghịch lý fermi", "black hole"].map((sample) =>
            `<button type="button" data-kw="${esc(sample)}" class="kw-quick-pill px-2.5 py-1 rounded-full bg-[var(--bg-elevated)] hover:bg-[#212e49] text-slate-300 border border-[var(--border-input)] transition">${esc(sample)}</button>`
          ).join("")}`;
        return;
      }

      bar.innerHTML = `<span class="text-slate-400 mr-1">Từ khóa đã tra cứu:</span>` +
        items.map((it) => {
          const scoreColor = it.overall_score >= 60 ? "text-emerald-400" : (it.overall_score >= 42 ? "text-amber-400" : "text-rose-400");
          return `
            <button type="button" data-kw="${esc(it.keyword_display)}"
              class="kw-quick-pill px-2.5 py-1 rounded-full bg-[var(--bg-elevated)] hover:bg-[#212e49] border border-[var(--border-input)] text-slate-200 inline-flex items-center gap-1.5 transition">
              <span>${esc(it.keyword_display)}</span>
              <span class="font-mono-num font-bold ${scoreColor}">${it.overall_score}đ</span>
            </button>
          `;
        }).join("");
    } catch (_) {}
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
      toast(
        report.from_cache
          ? `Đã mở nhanh kết quả từ khóa "${kw}" đã lưu sẵn.`
          : `Đã chấm điểm xong từ khóa "${kw}"!`,
        "success"
      );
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

    const demand = Number(r.demand_score || 0);
    const comp = Number(r.competition_score || 0);
    $("kwDemandNum").textContent = `${demand}/100`;
    $("kwDemandBar").style.width = `${demand}%`;

    const compColor = comp <= 45 ? "bg-emerald-500" : (comp <= 70 ? "bg-amber-500" : "bg-rose-500");
    const compTextColor = comp <= 45 ? "text-emerald-400" : (comp <= 70 ? "text-amber-400" : "text-rose-400");
    $("kwCompNum").className = `font-bold font-mono-num ${compTextColor}`;
    $("kwCompNum").textContent = `${comp}/100`;
    $("kwCompBar").className = `h-full rounded-full transition-[width] duration-500 ${compColor}`;
    $("kwCompBar").style.width = `${comp}%`;

    const st = r.stats || {};
    $("kwStatMedianViews").textContent = fmtCompact(st.median_views || 0);
    $("kwStatMaxViews").textContent = fmtCompact(st.max_views || 0);
    $("kwStatVerified").textContent = `${st.verified_ratio || 0}%`;
    $("kwStatDuration").textContent = `${st.avg_duration_min || 0} phút`;

    const autoList = r.autocomplete || [];
    $("kwAutocompleteList").innerHTML = autoList.length
      ? autoList.map((s) => `
          <button type="button" data-kw="${esc(s)}"
            class="kw-quick-pill px-3 py-1.5 rounded-md bg-[var(--bg-elevated)] hover:bg-[#0066ff]/20 border border-[var(--border-input)] hover:border-blue-500/40 text-xs text-slate-200 flex items-center gap-1.5 transition">
            <span>${esc(s)}</span>
            <i data-lucide="arrow-up-right" class="w-3 h-3 text-blue-400"></i>
          </button>
        `).join("")
      : `<span class="text-xs text-slate-400">Chưa có gợi ý mở rộng cho cụm từ này.</span>`;

    const rel = r.related_terms || [];
    $("kwRelatedTableBody").innerHTML = rel.length
      ? rel.map((item) => `
          <tr class="hover:bg-[var(--bg-elevated)]">
            <td class="py-2 pr-2 font-medium text-slate-200">${esc(item.term)}</td>
            <td class="py-2 px-2 text-right font-mono-num text-slate-400">${item.count}</td>
            <td class="py-2 px-2 text-right font-mono-num text-emerald-400">${fmtCompact(item.avg_views)}</td>
            <td class="py-2 pl-2 text-right">
              <button type="button" data-kw="${esc(item.suggested_query)}"
                class="kw-quick-pill px-2 py-0.5 rounded bg-[var(--bg-elevated)] hover:bg-[var(--brand-blue)] text-xs text-blue-300 hover:text-white transition">
                Chấm điểm
              </button>
            </td>
          </tr>
        `).join("")
      : `<tr><td colspan="4" class="py-4 text-center text-slate-400">Chưa đủ cụm từ lặp lại.</td></tr>`;

    const topCh = r.top_channels || [];
    $("kwTopChannelsList").innerHTML = topCh.map((ch) => {
      const alreadyTracked = state.channels.some(
        (c) => c.channel_name.toLowerCase() === ch.channel_name.toLowerCase()
      );
      const trackBtn = alreadyTracked
        ? `<span class="text-xs text-emerald-400 font-medium">Đang theo dõi</span>`
        : (ch.channel_url
          ? `<button type="button" data-track-url="${esc(ch.channel_url)}" data-track-name="${esc(ch.channel_name)}"
              class="track-from-kw-btn px-2.5 py-1 rounded bg-[var(--bg-elevated)] hover:bg-[var(--brand-blue)] text-xs font-medium text-blue-300 hover:text-white border border-[#2b3b5c] transition">
              + Theo dõi kênh
            </button>`
          : "");

      return `
        <div class="panel-elevated p-2.5 flex items-center justify-between gap-2">
          <div class="min-w-0">
            <div class="text-xs font-semibold text-slate-100 truncate flex items-center gap-1">
              <span>${esc(ch.channel_name)}</span>
              ${ch.is_verified ? '<span class="text-blue-400" title="Kênh đã xác minh">✓</span>' : ""}
            </div>
            <div class="text-xs text-slate-400 font-mono-num">
              ${ch.video_count} video trang nhất • Tổng ${fmtCompact(ch.total_views)} lượt xem
            </div>
          </div>
          <div class="shrink-0">${trackBtn}</div>
        </div>
      `;
    }).join("");

    const vids = r.videos || [];
    $("kwVideoCountLabel").textContent = `${vids.length} video dẫn đầu`;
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
        <tr class="hover:bg-[var(--bg-elevated)]">
          <td class="py-2.5 px-4 text-xs font-mono-num text-slate-400">${v.rank}</td>
          <td class="py-2.5 px-3 max-w-md">
            <div class="flex items-center gap-3">
              <img src="${esc(v.thumbnail)}" alt="" loading="lazy" class="w-16 h-9 rounded object-cover shrink-0 border border-[var(--border-subtle)]" />
              <a href="${esc(v.url)}" target="_blank" rel="noopener" class="text-xs font-semibold text-slate-100 hover:text-blue-400 line-clamp-2">
                ${esc(v.title)}
              </a>
            </div>
          </td>
          <td class="py-2.5 px-3 text-xs text-slate-300 whitespace-nowrap">
            ${esc(v.channel_name)} ${v.channel_is_verified ? '<span class="text-blue-400">✓</span>' : ""}
          </td>
          <td class="py-2.5 px-3 text-right text-xs font-mono-num text-slate-200 whitespace-nowrap">${fmtNum(v.views)}</td>
          <td class="py-2.5 px-3 text-right text-xs font-mono-num text-slate-400 whitespace-nowrap">${v.duration_min ? v.duration_min + " phút" : "-"}</td>
          <td class="py-2.5 px-4 text-right whitespace-nowrap">
            <div class="inline-flex items-center gap-1.5">
              <button type="button" data-action="open-spy" data-vid="${esc(v.video_id)}"
                class="px-2 py-1 rounded bg-[var(--bg-elevated)] hover:bg-[var(--bg-hover)] text-xs font-medium text-cyan-300 transition">
                Soi từ khóa
              </button>
              <button type="button" data-ext-ai="${payloadAttr}"
                class="ext-ai-btn px-2.5 py-1 rounded bg-[#0066ff]/20 hover:bg-[var(--brand-blue)] text-xs font-semibold text-blue-300 hover:text-white border border-blue-500/30 transition">
                Phân tích AI
              </button>
            </div>
          </td>
        </tr>
      `;
    }).join("");
  }

  // ─── PHÂN HỆ 3: Gợi Ý Ý Tưởng & Viết Kịch Bản ────────────────────────────────
  function predictionBadgeHtml(prediction, score) {
    const p = String(prediction || "High");
    if (p === "Very High") {
      return `<span class="px-2.5 py-0.5 rounded-full text-xs font-bold bg-emerald-500/15 text-emerald-400 border border-emerald-500/35 font-mono-num">
        Dự báo lượt xem: Rất Cao • ${score}đ
      </span>`;
    }
    if (p === "Medium") {
      return `<span class="px-2.5 py-0.5 rounded-full text-xs font-bold bg-amber-500/15 text-amber-400 border border-amber-500/35 font-mono-num">
        Dự báo lượt xem: Khá • ${score}đ
      </span>`;
    }
    return `<span class="px-2.5 py-0.5 rounded-full text-xs font-bold bg-cyan-500/15 text-cyan-400 border border-cyan-500/35 font-mono-num">
      Dự báo lượt xem: Cao • ${score}đ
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
        : "idea-tab-btn px-3 py-1.5 rounded-md text-xs font-medium bg-[var(--bg-elevated)] text-slate-400 hover:text-white border border-transparent";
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
      toast(`Không tải được danh sách ý tưởng: ${err.message}`, "error");
    }
  }

  function renderDailyIdeasList() {
    const col = $("ideasListColumn");
    if (!state.dailyIdeas.length) {
      const emptyMsg = state.ideaTab === "saved"
        ? "Chưa có ý tưởng nào được lưu. Hãy bấm nút 'Lưu lại' ở các ý tưởng mới bạn tâm đắc!"
        : (state.ideaTab === "dismissed"
          ? "Danh sách ý tưởng đã bỏ qua đang trống."
          : "Chưa có ý tưởng nào. Hãy bấm nút 'Tạo 8 Ý Tưởng' ở thanh phía trên để AI học từ các video đột phá của đối thủ!");
      col.innerHTML = `
        <div class="panel p-10 text-center space-y-2">
          <div class="w-10 h-10 rounded-full bg-emerald-500/10 border border-emerald-500/25 flex items-center justify-center mx-auto text-emerald-400">
            <i data-lucide="lightbulb" class="w-5 h-5"></i>
          </div>
          <div class="text-sm font-semibold text-slate-200">Kho Ý Tưởng Đề Xuất</div>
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
              ${hasBlueprint ? '<span class="px-2 py-0.5 rounded text-xs font-medium bg-blue-500/20 text-blue-300 border border-blue-500/30">Đã viết sẵn kịch bản</span>' : ""}
            </div>
            <div class="flex items-center gap-1.5">
              ${!isSaved
                ? `<button type="button" data-idea-status="saved" data-idea-id="${idea.id}"
                    class="px-2.5 py-1 rounded bg-[var(--bg-elevated)] hover:bg-emerald-600/25 text-xs font-medium text-emerald-400 border border-emerald-500/25 transition">
                    ★ Lưu lại
                  </button>`
                : `<button type="button" data-idea-status="new" data-idea-id="${idea.id}"
                    class="px-2.5 py-1 rounded bg-emerald-500/20 text-xs font-semibold text-emerald-300 border border-emerald-500/30">
                    ★ Đã lưu
                  </button>`
              }
              ${!isDismissed
                ? `<button type="button" data-idea-status="dismissed" data-idea-id="${idea.id}"
                    class="px-2 py-1 rounded bg-[var(--bg-elevated)] hover:bg-rose-500/20 text-xs text-slate-400 hover:text-rose-300 transition">
                    Bỏ qua
                  </button>`
                : `<button type="button" data-idea-delete="${idea.id}"
                    class="px-2 py-1 rounded bg-rose-500/15 hover:bg-rose-600 text-xs text-rose-300 hover:text-white transition">
                    Xóa hẳn
                  </button>`
              }
            </div>
          </div>

          <h3 class="text-base font-bold text-slate-100 leading-snug">${esc(idea.title)}</h3>

          <div class="grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-xs">
            <div class="panel-elevated p-2.5">
              <div class="text-xs font-semibold uppercase tracking-wider text-blue-400 mb-0.5">Cách mở đầu 15 giây đầu</div>
              <div class="text-slate-300 leading-relaxed">${esc(idea.hook_angle || "Đặt câu hỏi nghịch lý tạo sự tò mò ngay câu đầu tiên.")}</div>
            </div>
            <div class="panel-elevated p-2.5">
              <div class="text-xs font-semibold uppercase tracking-wider text-cyan-400 mb-0.5">Bố cục Ảnh bìa gợi ý</div>
              <div class="text-slate-300 leading-relaxed">${esc(idea.thumbnail_concept || "Chủ thể tương phản mạnh + 3 chữ ngắn gọn gây tò mò.")}</div>
            </div>
          </div>

          <div class="pt-2 border-t border-[var(--border-subtle)] flex flex-wrap items-center justify-between gap-2">
            <span class="text-xs text-slate-400 truncate max-w-xs" title="${esc(idea.inspired_by)}">
              Bắt sóng từ: ${esc(idea.inspired_by || "Xu hướng video đột phá của đối thủ")}
            </span>
            <button type="button" data-idea-blueprint="${idea.id}"
              class="px-3 py-1.5 rounded-md bg-[var(--brand-blue)] hover:bg-[var(--brand-blue-hover)] text-xs font-semibold text-white flex items-center gap-1.5 transition">
              <span>${hasBlueprint ? "Xem Kịch bản & Từ khóa" : "Viết Kịch bản & Từ khóa"}</span>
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
    btn.innerHTML = `<span>Đang suy nghĩ...</span>`;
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
      toast("Đã tạo xong 8 ý tưởng video mới!", "success");
    } catch (err) {
      toast(err.message, "error");
      if (err.message.includes("API Key") || err.message.includes("Cấu hình AI")) openAiModal();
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
    toast("Đang soạn lời thoại 45 giây đầu, dàn ý & bộ thẻ từ khóa...", "info");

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
      toast(res.from_cache ? "Đã mở kịch bản lưu sẵn trong máy!" : "Đã viết xong kịch bản & 18 thẻ từ khóa!", "success");
    } catch (err) {
      toast(err.message, "error");
      if (err.message.includes("API Key") || err.message.includes("Cấu hình AI")) openAiModal();
    } finally {
      regenBtn.disabled = false;
      regenBtn.textContent = "Viết bản khác";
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
          `<span class="px-2 py-0.5 rounded bg-[var(--bg-sidebar)] border border-[var(--border-input)] text-xs text-cyan-300">${esc(t)}</span>`
        ).join("")
      : `<span class="text-xs text-slate-400">Không có thẻ từ khóa.</span>`;

    $("copySeoTagsBtn").dataset.tags = tagsRaw.join(", ");
    $("blueprintMarkdownBody").innerHTML = window.marked
      ? window.marked.parse(idea.blueprint_md)
      : esc(idea.blueprint_md);
  }

  // ─── PHÂN HỆ 4: Soi Thẻ Từ Khóa Ẩn & Điểm SEO ────────────────────────────────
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
        bar.innerHTML = `<span class="text-slate-400">Mẹo: Bạn có thể bấm nút <strong class="text-cyan-300">Soi từ khóa</strong> trên bất kỳ video nào ở mục Video Đột Phá / Nghiên Cứu Từ Khóa hoặc dán đường dẫn vào ô trên.</span>`;
        return;
      }
      bar.innerHTML = `<span class="text-slate-400 mr-1">Video đã soi gần đây:</span>` +
        items.map((it) => {
          const c = it.seo_score >= 65 ? "text-emerald-400" : (it.seo_score >= 40 ? "text-amber-400" : "text-rose-400");
          const shortTitle = it.title.length > 34 ? it.title.slice(0, 34) + "…" : it.title;
          return `
            <button type="button" data-spy-vid="${esc(it.video_id)}"
              class="px-2.5 py-1 rounded-full bg-[var(--bg-elevated)] hover:bg-[#212e49] border border-[var(--border-input)] text-slate-200 inline-flex items-center gap-1.5 transition">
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
          ? `Đã mở nhanh kết quả soi video đã lưu sẵn.`
          : `Đã bóc tách ${report.tags.length} thẻ từ khóa ẩn & chấm điểm SEO (${report.seo_score}/100)!`,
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

    $("spyThumbLink").href = r.url;
    $("spyThumbImg").src = r.thumbnail;
    $("spyChannelLink").textContent = r.channel_name;
    $("spyChannelLink").href = r.channel_url || r.url;
    $("spySubsLabel").textContent = r.subscribers ? `${fmtCompact(r.subscribers)} người đăng ký` : "Ẩn người đăng ký";
    $("spyPubDateLabel").textContent = r.published_date ? `Đăng ngày ${r.published_date} (${r.age_days} ngày)` : `${r.age_days} ngày trước`;
    $("spyDurationLabel").textContent = `${r.duration_min} phút`;
    $("spyTitleLink").textContent = r.title;
    $("spyTitleLink").href = r.url;

    const perf = r.performance || {};
    $("spyMetricViews").textContent = fmtCompact(perf.views || 0);
    $("spyMetricVph").textContent = `~${fmtNum(perf.avg_vph || 0)}/giờ (${fmtCompact(perf.views_per_day || 0)}/ngày)`;
    $("spyMetricLikeRate").textContent = `${perf.like_rate || 0}%`;
    $("spyMetricLikes").textContent = `${fmtCompact(perf.likes || 0)} lượt thích`;
    $("spyMetricViewSub").textContent = r.subscribers ? `Gấp ${perf.views_per_sub} lần` : "Không rõ";
    $("spyMetricComments").textContent = fmtCompact(perf.comments || 0);
    $("spyMetricCommentRate").textContent = `${perf.comment_rate || 0}% tỷ lệ bình luận`;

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

    const p = r.pillars || {};
    const pillarRows = [
      ["Độ cuốn hút & Độ dài Tiêu đề", p.title_score || 0],
      ["Độ phủ Thẻ từ khóa ẩn (Tối đa 500 ký tự)", p.tags_score || 0],
      ["Khớp Tam Giác Vàng (Đủ cả 3 nơi)", p.tripled_score || 0],
      ["Mô tả chi tiết & Chia phân đoạn", p.desc_score || 0],
      ["Tỷ lệ Thích, Bình luận & Đề xuất", p.engagement_score || 0],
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

    $("spyChecklistItems").innerHTML = (r.checklist || []).map((item) => `
      <div class="panel-elevated p-2.5 flex items-start gap-2.5 text-xs">
        <span class="mt-0.5 font-bold ${item.passed ? "text-emerald-400" : "text-amber-400"}">
          ${item.passed ? "✓" : "⚠"}
        </span>
        <div class="min-w-0 flex-1">
          <div class="font-medium ${item.passed ? "text-slate-200" : "text-slate-300"}">${esc(item.label)}</div>
          <div class="text-xs text-slate-400 font-mono-num">${esc(item.detail)}</div>
        </div>
      </div>
    `).join("");

    const tripled = r.tripled_keywords || [];
    $("spyTripledList").innerHTML = tripled.length
      ? tripled.map((kw) =>
          `<button type="button" data-inspect-kw="${esc(kw)}"
            class="px-2.5 py-1 rounded-md bg-emerald-500/15 hover:bg-emerald-500/30 border border-emerald-500/35 text-xs font-semibold text-emerald-300 transition">
            ★ ${esc(kw)}
          </button>`
        ).join("")
      : `<span class="text-xs text-slate-400">Chưa có từ khóa nào xuất hiện đủ ở cả 3 vị trí.</span>`;

    const tags = r.tags || [];
    $("spyTagsQuotaLabel").textContent = `${tags.length} thẻ (${r.tags_char_len || 0}/500 ký tự)`;
    $("spyCopyTagsBtn").dataset.tags = tags.join(", ");
    $("spyHiddenTagsList").innerHTML = tags.length
      ? tags.map((t) => {
          const isTripled = tripled.includes(t);
          const cls = isTripled
            ? "bg-emerald-500/15 border-emerald-500/40 text-emerald-300"
            : "bg-[var(--bg-sidebar)] hover:bg-[#0066ff]/20 border-[var(--border-input)] text-slate-200";
          return `<button type="button" data-inspect-kw="${esc(t)}"
            class="px-2.5 py-1 rounded border text-xs transition ${cls}" title="Bấm để kiểm tra độ cạnh tranh của từ khóa này">
            ${esc(t)}
          </button>`;
        }).join("")
      : `<span class="text-xs text-rose-300">Video này không gắn bất kỳ thẻ từ khóa ẩn nào!</span>`;

    const chaps = r.chapters || [];
    $("spyChaptersList").innerHTML = chaps.length
      ? chaps.map((c) => `<div><span class="text-blue-400">${fmtSecToClock(c.start_time)}</span> — ${esc(c.title)}</div>`).join("")
      : `<div class="text-slate-400">Video không chia phân đoạn thời gian.</div>`;
    $("spyFullDescription").textContent = r.description || "(Không có nội dung mô tả)";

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
      `<li class="font-semibold">${esc(t)} <span class="text-xs text-slate-400 font-mono-num">(${t.length} ký tự)</span></li>`
    ).join("");
    $("spyBoostDesc").textContent = boost.optimized_desc_intro || "";

    const bTags = boost.optimized_tags || [];
    const totalChars = bTags.join(", ").length;
    $("spyBoostTagsHeader").textContent = `Bộ Thẻ Tối Ưu Mới (${bTags.length} thẻ • ${totalChars}/500 ký tự)`;
    $("copyBoostTagsBtn").dataset.tags = bTags.join(", ");
    $("spyBoostTagsList").innerHTML = bTags.map((t) =>
      `<span class="px-2 py-0.5 rounded bg-[var(--bg-sidebar)] border border-[var(--border-input)] text-xs text-cyan-300">${esc(t)}</span>`
    ).join("");

    $("spyBoostNotes").innerHTML = (boost.strategy_notes || []).map((n) => `<li>${esc(n)}</li>`).join("");
  }

  async function triggerSpyAiBoost() {
    if (!state.activeSpyVideoId) return;
    const btn = $("runSpyBoostBtn");
    const origHtml = btn.innerHTML;
    btn.disabled = true;
    btn.innerHTML = `<span>Đang viết lại gói từ khóa tối ưu...</span>`;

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
      toast("Đã tạo xong gói tiêu đề & thẻ từ khóa tối ưu vượt đối thủ!", "success");
    } catch (err) {
      toast(err.message, "error");
      if (err.message.includes("API Key") || err.message.includes("Cấu hình AI")) openAiModal();
    } finally {
      btn.disabled = false;
      btn.innerHTML = origHtml;
      refreshIcons();
    }
  }

  // ─── PHÂN HỆ 5 (MỚI): Ướm Thử Trang Chủ YouTube & So Sánh Ảnh Bìa A/B ───────
  function syncAbCompetitorOptions() {
    const sel = $("abCompetitorVideoSelect");
    if (!sel) return;
    const prev = sel.value;
    const topVids = state.videos.slice(0, 40);

    if (!topVids.length) {
      sel.innerHTML = '<option value="">-- Chưa có video đối thủ (Hãy chuyển sang chế độ tải ảnh B tự chọn) --</option>';
      updateAbPreviewBoxes();
      return;
    }

    sel.innerHTML = topVids.map((v) =>
      `<option value="${esc(v.video_id)}">[Gấp ${Number(v.outlier_score).toFixed(2)} lần] ${esc(v.title)} (${esc(v.channel_name)})</option>`
    ).join("");

    if (prev && [...sel.options].some((o) => o.value === prev)) {
      sel.value = prev;
    }
    updateAbPreviewBoxes();
  }

  function getAbComparisonTargetB() {
    if (state.abTest.mode === "competitor") {
      const vidId = $("abCompetitorVideoSelect").value;
      const compVid = state.videos.find((v) => v.video_id === vidId) || state.videos[0];
      if (compVid) {
        return {
          image: compVid.thumbnail,
          title: compVid.title,
          label: `Ảnh đối thủ (${compVid.channel_name})`,
        };
      }
      return { image: "", title: "", label: "Ảnh đối thủ" };
    }
    return {
      image: state.abTest.imageB || $("abUrlB").value.trim(),
      title: $("abTitleB").value.trim() || "Phương án B",
      label: "Phương án B (Thiết kế thứ 2)",
    };
  }

  function updateAbPreviewBoxes() {
    const srcA = state.abTest.imageA || $("abUrlA").value.trim();
    const imgA = $("abPreviewImgA");
    const phA = $("abPlaceholderA");
    if (srcA) {
      imgA.src = srcA;
      imgA.classList.remove("hidden");
      phA.classList.add("hidden");
    } else {
      imgA.classList.add("hidden");
      phA.classList.remove("hidden");
    }

    const targetB = getAbComparisonTargetB();
    const imgB = $("abPreviewImgB");
    const phB = $("abPlaceholderB");
    if (targetB.image) {
      imgB.src = targetB.image;
      imgB.classList.remove("hidden");
      phB.classList.add("hidden");
    } else {
      imgB.classList.add("hidden");
      phB.classList.remove("hidden");
    }

    renderYoutubeHomeSimulator();
  }

  function readFileInputAsDataUrl(file, callback) {
    if (!file) return;
    const reader = new FileReader();
    reader.onload = (ev) => {
      callback(String(ev.target?.result || ""));
    };
    reader.readAsDataURL(file);
  }

  function renderYoutubeHomeSimulator() {
    const canvas = $("ytSimulatorCanvas");
    const grid = $("ytSimulatorGrid");
    if (!canvas || !grid) return;

    canvas.className = `${state.abTest.simTheme === "light" ? "yt-sim-light" : "yt-sim-dark"} rounded-xl p-4 sm:p-5 transition-colors duration-200`;

    if (state.abTest.simDevice === "mobile") {
      grid.className = "max-w-[380px] mx-auto flex flex-col gap-5";
    } else {
      grid.className = "grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-x-4 gap-y-6";
    }

    const userSrcA = state.abTest.imageA || $("abUrlA").value.trim() || DEFAULT_DRAFT_SVG;
    const userTitleA = $("abTitleA").value.trim() || "Tiêu đề video dự kiến của bạn";
    const userChannel = $("abChannelName").value.trim() || "Kênh Của Bạn";

    const draftCards = [{
      isDraft: true,
      badge: "BẢN NHÁP CỦA BẠN (A)",
      thumbnail: userSrcA,
      title: userTitleA,
      channel_name: userChannel,
      views_text: "Vừa đăng • 12,4 N lượt xem",
      duration_text: "12:45",
    }];

    if (state.abTest.mode === "custom") {
      const customB = state.abTest.imageB || $("abUrlB").value.trim();
      if (customB) {
        draftCards.push({
          isDraft: true,
          badge: "PHƯƠNG ÁN B CỦA BẠN",
          thumbnail: customB,
          title: $("abTitleB").value.trim() || userTitleA,
          channel_name: userChannel,
          views_text: "Vừa đăng • 12,4 N lượt xem",
          duration_text: "12:45",
        });
      }
    }

    let competitorCards = state.videos.slice(0, 6 - draftCards.length).map((v) => ({
      isDraft: false,
      badge: "",
      thumbnail: v.thumbnail,
      title: v.title,
      channel_name: v.channel_name,
      views_text: `${fmtCompact(v.views)} lượt xem • Đột phá gấp ${Number(v.outlier_score).toFixed(1)} lần`,
      duration_text: v.duration_min ? `${Math.floor(v.duration_min)}:20` : "14:10",
    }));

    if (!competitorCards.length) {
      competitorCards = [
        {
          isDraft: false,
          thumbnail: "https://i.ytimg.com/vi/uD4izuDMUQA/hqdefault.jpg",
          title: "TIMELAPSE OF THE FUTURE: Hành Trình Đến Tận Cùng Thời Gian (4K)",
          channel_name: "melodysheep",
          views_text: "113,6 Tr lượt xem • 5 năm trước",
          duration_text: "29:23",
        },
        {
          isDraft: false,
          thumbnail: "https://i.ytimg.com/vi/e-P5IFTqB98/hqdefault.jpg",
          title: "Hố Đen Vũ Trụ Thực Sự Đáng Sợ Đến Mức Nào?",
          channel_name: "Kurzgesagt – In a Nutshell",
          views_text: "24,8 Tr lượt xem • 2 năm trước",
          duration_text: "11:54",
        },
      ];
    }

    const combined = [...competitorCards];
    const insertIdx = Math.min(combined.length, Math.max(0, state.abTest.draftSlotIndex));
    combined.splice(insertIdx, 0, ...draftCards);

    grid.innerHTML = combined.slice(0, 6).map((item) => {
      const ringCls = item.isDraft ? "ring-2 ring-[var(--brand-blue)] rounded-xl p-1.5 -m-1.5" : "";
      const initial = (item.channel_name || "Y").trim().charAt(0).toUpperCase();
      return `
        <div class="flex flex-col gap-2.5 ${ringCls}">
          <div class="relative aspect-video rounded-xl overflow-hidden bg-black/20">
            <img src="${esc(item.thumbnail)}" alt="${esc(item.title)}" class="w-full h-full object-cover" />
            ${item.badge
              ? `<span class="absolute top-2 left-2 px-2 py-0.5 rounded bg-[var(--brand-blue)] text-white text-xs font-bold shadow">${esc(item.badge)}</span>`
              : ""
            }
            <span class="absolute bottom-1.5 right-1.5 px-1.5 py-0.5 rounded bg-black/85 text-white text-xs font-mono-num font-medium">
              ${esc(item.duration_text)}
            </span>
          </div>

          <div class="flex items-start gap-3">
            <div class="yt-sim-avatar w-9 h-9 rounded-full flex items-center justify-center font-bold text-xs shrink-0">
              ${esc(initial)}
            </div>
            <div class="min-w-0 flex-1">
              <div class="yt-sim-title text-sm font-semibold leading-snug line-clamp-2">
                ${esc(item.title)}
              </div>
              <div class="yt-sim-meta mt-1 text-xs truncate">
                ${esc(item.channel_name)}
              </div>
              <div class="yt-sim-meta text-xs">
                ${esc(item.views_text)}
              </div>
            </div>
          </div>
        </div>
      `;
    }).join("");
  }

  async function runThumbnailAbBattle() {
    const srcA = state.abTest.imageA || $("abUrlA").value.trim();
    if (!srcA) {
      toast("Vui lòng tải ảnh bìa Phương án A từ máy lên (hoặc dán đường dẫn ảnh) trước khi chấm điểm!", "error");
      return;
    }

    const targetB = getAbComparisonTargetB();
    if (!targetB.image) {
      toast("Vui lòng chọn video đối thủ hoặc tải ảnh Phương án B để so sánh!", "error");
      return;
    }

    const btn = $("runAbBattleBtn");
    const origHtml = btn.innerHTML;
    btn.disabled = true;
    btn.innerHTML = `<span>AI đang đặt 2 ảnh bìa cạnh nhau để chấm điểm...</span>`;

    try {
      const res = await apiFetch("/api/ab-test/evaluate", {
        method: "POST",
        body: JSON.stringify({
          title_a: $("abTitleA").value.trim(),
          image_a: srcA,
          label_a: "Phương án A (Của bạn)",
          title_b: targetB.title,
          image_b: targetB.image,
          label_b: targetB.label,
          api_key: getStoredApiKey(),
          model_name: getStoredModel(),
        }),
      });
      renderAbBattleResult(res.result);
      toast("Đã chấm điểm đối kháng xong 2 ảnh bìa!", "success");
    } catch (err) {
      toast(err.message, "error");
      if (err.message.includes("API Key") || err.message.includes("Cấu hình AI")) openAiModal();
    } finally {
      btn.disabled = false;
      btn.innerHTML = origHtml;
      refreshIcons();
    }
  }

  function renderAbBattleResult(r) {
    if (!r) return;
    $("abResultPanel").classList.remove("hidden");

    const winLabel = r.winner === "A" ? r.label_a : r.label_b;
    $("abWinnerHeadline").textContent = `Chiến thắng: ${winLabel} — Thu hút ánh nhìn tốt hơn!`;
    $("abWinReasonText").textContent = r.win_reason || "";
    $("abScoreANum").textContent = `${r.score_a}/100`;
    $("abScoreBNum").textContent = `${r.score_b}/100`;

    $("abCriteriaList").innerHTML = (r.criteria || []).map((c) => {
      const sa = Number(c.score_a || 0);
      const sb = Number(c.score_b || 0);
      return `
        <div class="panel-elevated p-3 space-y-1.5 text-xs">
          <div class="flex items-center justify-between font-semibold">
            <span class="text-slate-100">${esc(c.name)}</span>
            <span class="font-mono-num">
              <span class="text-blue-400">A: ${sa}đ</span> • <span class="text-emerald-400">B: ${sb}đ</span>
            </span>
          </div>
          <div class="grid grid-cols-2 gap-2">
            <div class="h-1.5 rounded-full bg-[#1a2438] overflow-hidden">
              <div class="h-full bg-blue-500 rounded-full" style="width: ${Math.min(100, sa)}%"></div>
            </div>
            <div class="h-1.5 rounded-full bg-[#1a2438] overflow-hidden">
              <div class="h-full bg-emerald-500 rounded-full" style="width: ${Math.min(100, sb)}%"></div>
            </div>
          </div>
          <p class="text-xs text-slate-400">${esc(c.comment || "")}</p>
        </div>
      `;
    }).join("");

    $("abImprovementsList").innerHTML = (r.improvements || []).map((imp) => `<li>${esc(imp)}</li>`).join("");
  }

  // ─── PHÂN HỆ 6: Từ Khóa Xu Hướng Ngách ───────────────────────────────────────
  function renderNicheKeywords() {
    const tbody = $("nicheKwTableBody");
    const kws = state.topKeywords || [];

    tbody.innerHTML = kws.length
      ? kws.map((item) => `
          <tr class="hover:bg-[var(--bg-elevated)]">
            <td class="py-2.5 px-4 font-medium text-slate-200">${esc(item.keyword)}</td>
            <td class="py-2.5 px-3 text-right font-mono-num text-blue-400 font-semibold">${item.count}</td>
            <td class="py-2.5 px-4 text-right">
              <button type="button" data-inspect-kw="${esc(item.keyword)}"
                class="px-2.5 py-1 rounded bg-[var(--bg-elevated)] hover:bg-[var(--brand-blue)] text-xs font-medium text-blue-300 hover:text-white transition">
                Kiểm tra độ cạnh tranh →
              </button>
            </td>
          </tr>
        `).join("")
      : `<tr><td colspan="3" class="py-8 text-center text-slate-400">Chưa có dữ liệu từ khóa.</td></tr>`;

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
          label: "Số lần lặp lại trong tiêu đề video đột phá",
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
        plugins: { legend: { display: false } },
        scales: {
          x: { ticks: { color: "#94a3b8", precision: 0 }, grid: { color: "rgba(31, 42, 64, 0.6)" } },
          y: { ticks: { color: "#e2e8f0", font: { weight: "500" } }, grid: { display: false } },
        },
      },
    });
  }

  // ─── PHÂN HỆ 6B (MỚI): Kiểm Toán Kênh Đối Thủ & Xuất Báo Cáo ─────────────────
  function downloadTextFile(filename, content, mimeType = "text/plain;charset=utf-8") {
    const blob = new Blob([content], { type: mimeType });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }

  function exportOutliersToCsv() {
    if (!state.videos.length) {
      toast("Chưa có dữ liệu video nào để xuất tệp Excel!", "error");
      return;
    }
    const headers = ["Kênh", "Tiêu đề video", "Độ đột phá (Lần)", "Lượt xem", "Tốc độ Xem/giờ", "Thời lượng (Phút)", "Cập nhật lúc", "Đường dẫn"];
    const rows = state.videos.map((v) => [
      v.channel_name,
      v.title,
      v.outlier_score,
      v.views,
      v.vph_display,
      v.duration_min ?? "",
      v.last_scraped ?? "",
      v.url,
    ]);
    const csvLines = [headers, ...rows].map((row) =>
      row.map((cell) => `"${String(cell ?? "").replace(/"/g, '""')}"`).join(",")
    );
    // Thêm BOM \uFEFF để mở bằng Microsoft Excel trên Windows hiển thị tiếng Việt chuẩn 100%
    downloadTextFile("danh_sach_video_dot_pha.csv", "\uFEFF" + csvLines.join("\r\n"), "text/csv;charset=utf-8");
    toast("Đã tải tệp Excel (danh_sach_video_dot_pha.csv) về máy!", "success");
  }

  function exportDailyIdeasToMarkdown() {
    if (!state.dailyIdeas.length) {
      toast("Danh sách ý tưởng ở tab hiện tại đang trống!", "error");
      return;
    }
    const lines = [
      `# Danh Sách Ý Tưởng & Kịch Bản Video YouTube (${state.ideaTab.toUpperCase()})`,
      "",
    ];
    state.dailyIdeas.forEach((it, idx) => {
      lines.push(`## ${idx + 1}. ${it.title}`);
      lines.push(`- **Dự báo lượt xem:** ${it.prediction} (${it.score}/100 điểm)`);
      lines.push(`- **Cách mở đầu 15s đầu:** ${it.hook_angle || ""}`);
      lines.push(`- **Bố cục ảnh bìa:** ${it.thumbnail_concept || ""}`);
      if (it.seo_tags) {
        lines.push(`- **Bộ thẻ từ khóa SEO:** \`${it.seo_tags}\``);
      }
      if (it.blueprint_md) {
        lines.push("", it.blueprint_md);
      }
      lines.push("", "---", "");
    });
    downloadTextFile("kho_y_tuong_youtube.md", lines.join("\n"), "text/markdown;charset=utf-8");
    toast("Đã tải tệp kho_y_tuong_youtube.md về máy!", "success");
  }

  async function loadChannelAudit() {
    const cid = $("auditChannelSelect")?.value || "ALL";
    try {
      const r = await apiFetch(`/api/audit?channel_id=${encodeURIComponent(cid)}`);
      if (!r.has_data) {
        $("auditEmptyNotice").classList.remove("hidden");
        $("auditMainContent").classList.add("hidden");
        return;
      }
      $("auditEmptyNotice").classList.add("hidden");
      $("auditMainContent").classList.remove("hidden");

      const s = r.summary || {};
      $("auditWinRateNum").textContent = `${s.win_rate || 0}%`;
      $("auditWinCountSub").textContent = `${s.win_count || 0} / ${s.total_videos || 0} video vượt mốc 1.5 lần`;
      $("auditBestDuration").textContent = s.best_duration || "--";
      $("auditBestPattern").textContent = s.best_pattern || "--";
      $("auditAvgSpec").textContent = `${s.avg_duration_min || 0} phút • ${s.avg_title_len || 0} ký tự`;
      $("auditUnderCountSub").textContent = `${s.under_count || 0} video hụt hơi (< 0.65 lần mức TB)`;

      // Biểu đồ Thời lượng vàng
      const dBuckets = r.duration_buckets || [];
      $("auditDurationTable").innerHTML = dBuckets.map((b) => `
        <div class="panel-elevated px-3 py-2 flex items-center justify-between">
          <span class="font-medium text-slate-200">${esc(b.bucket)} <span class="text-slate-400">(${b.video_count} video)</span></span>
          <span class="font-mono-num text-slate-300">
            TB gấp <strong class="text-blue-400">${b.avg_outlier}x</strong> • Thắng <strong class="text-emerald-400">${b.win_rate}%</strong> • ${fmtCompact(b.avg_views)} xem
          </span>
        </div>
      `).join("");

      if (state.charts.auditDuration) state.charts.auditDuration.destroy();
      state.charts.auditDuration = new Chart($("auditDurationChart").getContext("2d"), {
        type: "bar",
        data: {
          labels: dBuckets.map((b) => b.bucket),
          datasets: [{
            label: "Độ đột phá trung bình (Lần)",
            data: dBuckets.map((b) => b.avg_outlier),
            backgroundColor: "rgba(0, 102, 255, 0.72)",
            borderColor: "#3b82f6",
            borderWidth: 1,
            borderRadius: 6,
          }],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: { legend: { display: false } },
          scales: {
            x: { ticks: { color: "#cbd5e1", font: { size: 11 } }, grid: { display: false } },
            y: { ticks: { color: "#94a3b8" }, grid: { color: "rgba(31,42,64,0.5)" } },
          },
        },
      });

      // Biểu đồ Công thức tiêu đề
      const tPats = r.title_patterns || [];
      $("auditPatternTable").innerHTML = tPats.map((p) => `
        <div class="panel-elevated px-3 py-2 flex items-center justify-between">
          <span class="font-medium text-slate-200">${esc(p.pattern)} <span class="text-slate-400">(${p.video_count} video)</span></span>
          <span class="font-mono-num text-slate-300">
            TB gấp <strong class="text-cyan-400">${p.avg_outlier}x</strong> • Thắng <strong class="text-emerald-400">${p.win_rate}%</strong>
          </span>
        </div>
      `).join("");

      if (state.charts.auditPattern) state.charts.auditPattern.destroy();
      state.charts.auditPattern = new Chart($("auditPatternChart").getContext("2d"), {
        type: "bar",
        data: {
          labels: tPats.map((p) => p.pattern),
          datasets: [{
            label: "Tỷ lệ video đột phá (%)",
            data: tPats.map((p) => p.win_rate),
            backgroundColor: "rgba(16, 185, 129, 0.7)",
            borderColor: "#10b981",
            borderWidth: 1,
            borderRadius: 6,
          }],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: { legend: { display: false } },
          scales: {
            x: { ticks: { color: "#cbd5e1", font: { size: 11 } }, grid: { display: false } },
            y: { ticks: { color: "#94a3b8" }, grid: { color: "rgba(31,42,64,0.5)" } },
          },
        },
      });

      // Bảng xếp hạng kênh
      $("auditLeaderboardBody").innerHTML = (r.channel_leaderboard || []).map((c) => `
        <tr class="hover:bg-[var(--bg-elevated)]">
          <td class="py-2.5 px-4 font-semibold text-slate-100">${esc(c.channel_name)}</td>
          <td class="py-2.5 px-3 text-right font-mono-num text-slate-300">${c.video_count}</td>
          <td class="py-2.5 px-3 text-right font-mono-num text-slate-200">${fmtCompact(c.median_views)}</td>
          <td class="py-2.5 px-3 text-right font-mono-num text-emerald-400 font-semibold">${c.win_rate}%</td>
          <td class="py-2.5 px-3 text-right font-mono-num text-blue-400 font-semibold">Gấp ${c.max_outlier} lần</td>
          <td class="py-2.5 px-4 text-right font-mono-num text-slate-400">${c.avg_duration_min} phút</td>
        </tr>
      `).join("");

      const renderMiniCard = (v, isWinner) => `
        <div class="panel-elevated p-2.5 flex items-center gap-3">
          <img src="${esc(v.thumbnail)}" alt="" class="w-20 h-11 rounded object-cover shrink-0 border border-[var(--border-subtle)]" />
          <div class="min-w-0 flex-1">
            <a href="${esc(v.url)}" target="_blank" rel="noopener" class="text-xs font-semibold text-slate-100 hover:text-blue-400 line-clamp-1">
              ${esc(v.title)}
            </a>
            <div class="mt-0.5 flex items-center justify-between text-xs text-slate-400">
              <span class="truncate">${esc(v.channel_name)}</span>
              <span class="font-mono-num font-bold ${isWinner ? "text-emerald-400" : "text-rose-400"}">
                Gấp ${Number(v.outlier_score).toFixed(2)} lần • ${fmtCompact(v.views)} xem
              </span>
            </div>
          </div>
        </div>
      `;

      $("auditWinnersList").innerHTML = (r.top_winners || []).map((v) => renderMiniCard(v, true)).join("");
      $("auditLosersList").innerHTML = (r.underperformers || []).map((v) => renderMiniCard(v, false)).join("");
      refreshIcons();
    } catch (err) {
      toast(`Lỗi tải báo cáo kiểm toán kênh: ${err.message}`, "error");
    }
  }

  // ─── PHÂN HỆ 7: Phân Tích Mở Đầu & Ảnh Bìa Video (AI) ────────────────────────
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
        `<option value="${esc(ev.video_id)}">[Từ Nghiên cứu từ khóa] ${esc(ev.title)} (${esc(ev.channel_name)})</option>`
      );
    }

    topVids.forEach((v) => {
      const cachePrefix = v.has_ai_cache ? "[Đã lưu AI] " : "";
      optionsHtml.push(
        `<option value="${esc(v.video_id)}">${cachePrefix}[Gấp ${Number(v.outlier_score).toFixed(2)} lần] ${esc(v.title)} (${esc(v.channel_name)})</option>`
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
    $("aiOutlierBadge").textContent = `Đột phá gấp ${Number(v.outlier_score || 1).toFixed(2)} lần`;
    $("aiViewsBadge").textContent = `${fmtNum(v.views)} lượt xem`;
    $("aiChannelBadge").textContent = v.channel_name;
    $("aiVideoTitleLink").textContent = v.title;
    $("aiVideoTitleLink").href = v.url;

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
    tag.textContent = `Đã lưu sẵn • ${savedTime} (${cached.model_name || "Gemini"})`;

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
    btn.innerHTML = `<span>Đang tải phụ đề & phân tích mở đầu...</span>`;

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
      toast(res.from_cache ? "Đã mở kết quả phân tích lưu sẵn!" : "Đã phân tích xong & lưu vào máy!", "success");
      loadOverview();
    } catch (err) {
      toast(err.message, "error");
      if (err.message.includes("API Key") || err.message.includes("Cấu hình AI")) openAiModal();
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
    btn.innerHTML = `<span>AI đang chấm điểm thiết kế ảnh bìa...</span>`;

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
      toast(res.from_cache ? "Đã mở bảng điểm ảnh bìa lưu sẵn!" : "Đã chấm điểm ảnh bìa & lưu vào máy!", "success");
      loadOverview();
    } catch (err) {
      toast(err.message, "error");
      if (err.message.includes("API Key") || err.message.includes("Cấu hình AI")) openAiModal();
    } finally {
      btn.disabled = false;
      btn.innerHTML = origHtml;
      refreshIcons();
    }
  }

  // ─── PHÂN HỆ 8: Quản Lý Kênh, Quét Tự Động & Biểu Đồ Tăng Trưởng ────────────
  function renderTrackedChannelsPanel() {
    const box = $("trackedChannelsList");
    if (!state.channels.length) {
      box.innerHTML = `<div class="p-6 text-center text-xs text-slate-400">Chưa theo dõi kênh nào. Nhập @tên_kênh ở ô phía trên để bắt đầu.</div>`;
      return;
    }

    box.innerHTML = state.channels.map((ch) => `
      <div class="px-4 py-3 bg-[var(--bg-sidebar)] flex items-center justify-between gap-3">
        <div class="min-w-0">
          <a href="${esc(ch.channel_url)}" target="_blank" rel="noopener" class="text-sm font-semibold text-slate-100 hover:text-blue-400 truncate block">
            ${esc(ch.channel_name)}
          </a>
          <div class="text-xs text-slate-400 truncate">${esc(ch.channel_url)}</div>
        </div>
        <button type="button" data-del-channel="${esc(ch.channel_id)}" data-del-name="${esc(ch.channel_name)}"
          class="px-2.5 py-1 rounded bg-rose-500/10 hover:bg-rose-600 text-xs font-medium text-rose-400 hover:text-white border border-rose-500/25 transition shrink-0">
          Xóa kênh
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
      sub.textContent = sc.is_scraping ? "Đang quét ngầm..." : `Lần kế: ${sc.next_run_utc || "..."}`;
      badge.className = "px-2.5 py-1 rounded-full text-xs font-semibold bg-emerald-500/15 text-emerald-400 border border-emerald-500/30";
      badge.textContent = sc.is_scraping ? "Đang cập nhật..." : `Đang chạy (${sc.interval_minutes} phút/lần)`;
      btn.className = "px-4 py-2 rounded-md bg-rose-600 hover:bg-rose-500 text-sm font-semibold text-white";
      btn.textContent = "Tắt quét tự động";
      nextBox.textContent = sc.next_run_utc ? `Lần tự động cập nhật kế tiếp: ${sc.next_run_utc}` : "Đang tiến hành quét dữ liệu...";
    } else {
      dot.innerHTML = `<span class="w-2 h-2 rounded-full bg-slate-500"></span> Đang tắt`;
      sub.textContent = "Vào Quản lý kênh để bật";
      badge.className = "px-2.5 py-1 rounded-full text-xs font-semibold bg-slate-800 text-slate-400";
      badge.textContent = "Đang tắt";
      btn.className = "px-4 py-2 rounded-md bg-emerald-600 hover:bg-emerald-500 text-sm font-semibold text-white";
      btn.textContent = "Bật quét tự động";
      nextBox.textContent = "Bật chế độ này để máy tự động ghi nhận tốc độ tăng lượt xem mỗi giờ.";
    }

    const runs = sc.recent_runs || [];
    $("schedRunsHistory").innerHTML = runs.length
      ? runs.map((r) => {
          const t = (r.finished_at || r.started_at || "").slice(0, 16).replace("T", " ");
          const stText = r.status === "completed" ? "Hoàn tất" : (r.status === "running" ? "Đang chạy" : r.status);
          return `<div class="flex items-center justify-between py-1 border-b border-[#1f2a40]/50">
            <span class="font-mono-num">${esc(t)}</span>
            <span>${r.channels_ok}/${r.channels_total} kênh (${r.videos_saved} video) • <strong class="text-slate-300">${esc(stText)}</strong></span>
          </div>`;
        }).join("")
      : `<div class="text-slate-400">Chưa có lịch sử quét tự động.</div>`;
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
            label: "Tốc độ tăng (Lượt xem / giờ)",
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
      toast(`Lỗi tải biểu đồ tăng trưởng: ${err.message}`, "error");
    }
  }

  // ─── Thao tác Kênh & Hộp thoại ───────────────────────────────────────────────
  async function addCompetitorChannel(channelInput, maxVideos = 40) {
    toast(`Đang quét dữ liệu kênh ${channelInput}...`, "info");
    const res = await apiFetch("/api/channels", {
      method: "POST",
      body: JSON.stringify({ channel_input: channelInput, max_videos: Number(maxVideos) }),
    });
    toast(`Đã lưu ${res.videos_saved} video từ kênh ${res.channel.channel_name}!`, "success");
    await loadOverview();
  }

  function getStoredModelCatalog() {
    try {
      const raw = localStorage.getItem("vidiq_local_gemini_models_cache");
      if (!raw) return null;
      const parsed = JSON.parse(raw);
      return Array.isArray(parsed) && parsed.length ? parsed : null;
    } catch (_) {
      return null;
    }
  }

  function renderModelCatalogOptions(models, selectedId) {
    const sel = $("modalModelSelect");
    if (!sel || !Array.isArray(models) || !models.length) return;

    const freeModels = models.filter((m) => m.tier !== "paid");
    const paidModels = models.filter((m) => m.tier === "paid");

    const buildOpts = (arr) =>
      arr.map((m) => `<option value="${esc(m.id)}">${esc(m.name || m.id)}</option>`).join("");

    let html = "";
    if (freeModels.length) {
      html += `<optgroup label="Miễn phí & Tiết kiệm (Free Tier / Flash)">${buildOpts(freeModels)}</optgroup>`;
    }
    if (paidModels.length) {
      html += `<optgroup label="Cao cấp & Chuyên sâu (Trả phí / Paid Tier)">${buildOpts(paidModels)}</optgroup>`;
    }
    sel.innerHTML = html;

    const badge = $("modalModelCountBadge");
    if (badge) {
      badge.textContent = `${models.length} mô hình khả dụng`;
    }

    if (selectedId && [...sel.options].some((o) => o.value === selectedId)) {
      sel.value = selectedId;
      $("modalCustomModelInput").value = "";
    } else if (selectedId) {
      $("modalCustomModelInput").value = selectedId;
    }
  }

  function setModalModelStatus(msg, type = "info") {
    const box = $("modalModelStatus");
    if (!box) return;
    if (!msg) {
      box.classList.add("hidden");
      return;
    }
    const styles = {
      info: "border-blue-500/35 bg-blue-500/10 text-blue-200",
      success: "border-emerald-500/35 bg-emerald-500/10 text-emerald-200",
      error: "border-rose-500/35 bg-rose-500/10 text-rose-200",
    };
    box.className = `text-xs px-3 py-2 rounded-md border ${styles[type] || styles.info}`;
    box.textContent = msg;
    box.classList.remove("hidden");
  }

  async function discoverGoogleModelsFromKey() {
    const btn = $("discoverModelsBtn");
    const apiKey = $("modalApiKeyInput").value.trim();
    const origText = btn.textContent;
    btn.disabled = true;
    btn.textContent = "Đang tải...";
    setModalModelStatus("Đang kết nối Google AI để lấy danh sách tất cả mô hình khả dụng...", "info");

    try {
      const res = await apiFetch("/api/ai/models/discover", {
        method: "POST",
        body: JSON.stringify({ api_key: apiKey }),
      });
      const models = res.models || [];
      localStorage.setItem("vidiq_local_gemini_models_cache", JSON.stringify(models));
      renderModelCatalogOptions(models, getStoredModel());
      setModalModelStatus(
        `Kết nối thành công! Đã nạp ${models.length} mô hình Google (từ Miễn phí đến Trả phí).`,
        "success"
      );
      toast(`Đã nạp ${models.length} mô hình Google Gemini!`, "success");
    } catch (err) {
      setModalModelStatus(err.message, "error");
      toast(err.message, "error");
    } finally {
      btn.disabled = false;
      btn.textContent = origText;
    }
  }

  let aiModalTrigger = null;
  function setBackgroundInert(on) {
    for (const el of document.body.children) {
      if (el.id !== "aiConfigModal" && el.id !== "toastContainer") el.inert = on;
    }
  }

  function openAiModal() {
    aiModalTrigger = document.activeElement;
    setBackgroundInert(true);
    $("modalApiKeyInput").value = getStoredApiKey();
    setModalModelStatus("");
    const currentModel = getStoredModel();
    const cachedCatalog = getStoredModelCatalog();
    if (cachedCatalog) {
      renderModelCatalogOptions(cachedCatalog, currentModel);
    } else {
      const sel = $("modalModelSelect");
      if ([...sel.options].some((o) => o.value === currentModel)) {
        sel.value = currentModel;
        $("modalCustomModelInput").value = "";
      } else {
        $("modalCustomModelInput").value = currentModel;
      }
    }
    $("aiConfigModal").classList.remove("hidden");
    $("modalApiKeyInput").focus();
  }

  function closeAiModal() {
    $("aiConfigModal").classList.add("hidden");
    setBackgroundInert(false);
    aiModalTrigger?.focus?.();
    aiModalTrigger = null;
  }

  // ─── Gắn Sự Kiện Tương Tác ───────────────────────────────────────────────────
  function bindEvents() {
    $("mobileMenuBtn").addEventListener("click", () => {
      $("navContainer").classList.toggle("hidden");
      $("navContainer").classList.toggle("flex");
    });

    document.querySelectorAll(".nav-btn").forEach((btn) => {
      btn.addEventListener("click", () => switchView(btn.dataset.view));
    });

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
      toast("Đang cập nhật lượt xem mới nhất của toàn bộ kênh...", "info");
      try {
        const res = await apiFetch("/api/channels/refresh", {
          method: "POST",
          body: JSON.stringify({ max_videos: 40 }),
        });
        toast(`Đã cập nhật lượt xem/giờ cho ${res.summary.channels_ok}/${res.summary.channels_total} kênh!`, "success");
        await loadOverview();
      } catch (err) {
        toast(err.message, "error");
      } finally {
        btn.disabled = false;
      }
    });

    // Hộp thoại cài đặt AI
    $("openAiConfigBtn").addEventListener("click", openAiModal);
    $("closeAiModalBtn").addEventListener("click", closeAiModal);
    $("cancelAiModalBtn").addEventListener("click", closeAiModal);
    $("discoverModelsBtn").addEventListener("click", discoverGoogleModelsFromKey);
    $("modalModelSelect").addEventListener("change", () => {
      $("modalCustomModelInput").value = "";
    });
    $("saveAiConfigBtn").addEventListener("click", () => {
      const customModel = $("modalCustomModelInput").value.trim();
      const chosenModel = customModel || $("modalModelSelect").value || "gemini-3.8-flash";
      localStorage.setItem("vidiq_local_gemini_key", $("modalApiKeyInput").value.trim());
      localStorage.setItem("vidiq_local_gemini_model", chosenModel);
      updateApiKeyIndicator();
      closeAiModal();
      toast(`Đã lưu cấu hình AI (Mô hình: ${chosenModel})!`, "success");
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && !$("aiConfigModal").classList.contains("hidden")) {
        closeAiModal();
      }
    });

    // Bộ lọc Video đột phá
    const syncClearSearchBtn = () => {
      const btn = $("clearSearchFilterBtn");
      if (btn) btn.classList.toggle("hidden", !($("filterSearchInput")?.value || "").trim());
    };
    $("filterChannelSelect").addEventListener("change", loadOverview);
    $("filterMinOutlier").addEventListener("change", loadOverview);
    $("filterSortSelect").addEventListener("change", loadOverview);
    $("filterSearchInput").addEventListener("input", () => {
      syncClearSearchBtn();
      clearTimeout(searchDebounce);
      searchDebounce = setTimeout(loadOverview, 260);
    });
    $("clearSearchFilterBtn")?.addEventListener("click", () => {
      $("filterSearchInput").value = "";
      syncClearSearchBtn();
      loadOverview();
    });
    $("resetOutliersFilterBtn")?.addEventListener("click", () => {
      $("filterChannelSelect").value = "ALL";
      $("filterMinOutlier").value = "1";
      $("filterSearchInput").value = "";
      syncClearSearchBtn();
      loadOverview();
    });

    $("modeGridBtn").addEventListener("click", () => {
      state.displayMode = "grid";
      $("modeGridBtn").className = "px-2.5 py-1.5 rounded text-xs font-medium bg-[var(--bg-elevated)] text-white flex items-center gap-1";
      $("modeTableBtn").className = "px-2.5 py-1.5 rounded text-xs font-medium text-slate-400 hover:text-slate-200 flex items-center gap-1";
      renderOutliersList();
    });
    $("modeTableBtn").addEventListener("click", () => {
      state.displayMode = "table";
      $("modeTableBtn").className = "px-2.5 py-1.5 rounded text-xs font-medium bg-[var(--bg-elevated)] text-white flex items-center gap-1";
      $("modeGridBtn").className = "px-2.5 py-1.5 rounded text-xs font-medium text-slate-400 hover:text-slate-200 flex items-center gap-1";
      renderOutliersList();
    });

    // Sự kiện ủy quyền trên toàn trang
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
        runKeywordInspection(kwPill.dataset.kw, $("kwForceRefreshCheck").checked);
        return;
      }

      const inspectKwBtn = e.target.closest("[data-inspect-kw]");
      if (inspectKwBtn) {
        switchView("keywords");
        runKeywordInspection(inspectKwBtn.dataset.inspectKw, false);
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
          trackBtn.textContent = "+ Theo dõi kênh";
        }
        return;
      }

      const delBtn = e.target.closest("[data-del-channel]");
      if (delBtn) {
        const cid = delBtn.dataset.delChannel;
        const cname = delBtn.dataset.delName;
        if (!window.confirm(`Xóa kênh "${cname}" khỏi danh sách theo dõi?`)) return;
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
          toast(newSt === "saved" ? "Đã lưu vào danh sách làm video!" : "Đã cập nhật trạng thái ý tưởng.", "success");
          await loadDailyIdeas();
        } catch (err) {
          toast(err.message, "error");
        }
        return;
      }

      const ideaDelBtn = e.target.closest("[data-idea-delete]");
      if (ideaDelBtn) {
        const id = ideaDelBtn.dataset.ideaDelete;
        if (!window.confirm("Xóa vĩnh viễn ý tưởng này? Không thể khôi phục.")) return;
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

    // Ý tưởng & Kịch bản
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
        toast("Đã sao chép toàn bộ thẻ từ khóa!", "success");
      } catch (_) {
        toast("Trình duyệt chặn sao chép tự động.", "error");
      }
    });

    // Nghiên cứu từ khóa
    $("kwSearchForm").addEventListener("submit", (e) => {
      e.preventDefault();
      runKeywordInspection($("kwSearchInput").value, $("kwForceRefreshCheck").checked);
    });

    // Soi thẻ từ khóa ẩn
    $("spySearchForm").addEventListener("submit", (e) => {
      e.preventDefault();
      runVideoDeepSpy($("spyVideoInput").value, $("spyForceRefreshCheck").checked);
    });
    $("spyCopyTagsBtn").addEventListener("click", async () => {
      const tags = $("spyCopyTagsBtn").dataset.tags || "";
      if (!tags) {
        toast("Video này không có thẻ từ khóa nào để sao chép.", "info");
        return;
      }
      try {
        await navigator.clipboard.writeText(tags);
        toast("Đã sao chép toàn bộ thẻ từ khóa ẩn của đối thủ!", "success");
      } catch (_) {
        toast("Trình duyệt chặn sao chép tự động.", "error");
      }
    });
    $("runSpyBoostBtn").addEventListener("click", triggerSpyAiBoost);
    $("copyBoostTagsBtn").addEventListener("click", async () => {
      const tags = $("copyBoostTagsBtn").dataset.tags || "";
      if (!tags) return;
      try {
        await navigator.clipboard.writeText(tags);
        toast("Đã sao chép gói thẻ từ khóa tối ưu mới!", "success");
      } catch (_) {
        toast("Trình duyệt chặn sao chép tự động.", "error");
      }
    });

    // Ướm thử & So sánh Ảnh bìa A/B
    $("abModeSelect").addEventListener("change", (e) => {
      state.abTest.mode = e.target.value;
      $("abCompetitorPickerBox").classList.toggle("hidden", state.abTest.mode !== "competitor");
      $("abCustomPickerBox").classList.toggle("hidden", state.abTest.mode !== "custom");
      updateAbPreviewBoxes();
    });
    $("abCompetitorVideoSelect").addEventListener("change", updateAbPreviewBoxes);
    $("abTitleA").addEventListener("input", renderYoutubeHomeSimulator);
    $("abChannelName").addEventListener("input", renderYoutubeHomeSimulator);
    $("abTitleB").addEventListener("input", renderYoutubeHomeSimulator);
    $("abUrlA").addEventListener("input", () => {
      state.abTest.imageA = "";
      updateAbPreviewBoxes();
    });
    $("abUrlB").addEventListener("input", () => {
      state.abTest.imageB = "";
      updateAbPreviewBoxes();
    });
    $("abFileA").addEventListener("change", (e) => {
      readFileInputAsDataUrl(e.target.files?.[0], (dataUrl) => {
        state.abTest.imageA = dataUrl;
        $("abUrlA").value = "";
        updateAbPreviewBoxes();
      });
    });
    $("abFileB").addEventListener("change", (e) => {
      readFileInputAsDataUrl(e.target.files?.[0], (dataUrl) => {
        state.abTest.imageB = dataUrl;
        $("abUrlB").value = "";
        updateAbPreviewBoxes();
      });
    });
    $("simThemeDarkBtn").addEventListener("click", () => {
      state.abTest.simTheme = "dark";
      $("simThemeDarkBtn").className = "px-2.5 py-1 rounded bg-[var(--bg-elevated)] text-white font-medium";
      $("simThemeLightBtn").className = "px-2.5 py-1 rounded text-slate-400 hover:text-slate-200 font-medium";
      renderYoutubeHomeSimulator();
    });
    $("simThemeLightBtn").addEventListener("click", () => {
      state.abTest.simTheme = "light";
      $("simThemeLightBtn").className = "px-2.5 py-1 rounded bg-[var(--bg-elevated)] text-white font-medium";
      $("simThemeDarkBtn").className = "px-2.5 py-1 rounded text-slate-400 hover:text-slate-200 font-medium";
      renderYoutubeHomeSimulator();
    });
    $("simDeviceDesktopBtn").addEventListener("click", () => {
      state.abTest.simDevice = "desktop";
      $("simDeviceDesktopBtn").className = "px-2.5 py-1 rounded bg-[var(--bg-elevated)] text-white font-medium";
      $("simDeviceMobileBtn").className = "px-2.5 py-1 rounded text-slate-400 hover:text-slate-200 font-medium";
      renderYoutubeHomeSimulator();
    });
    $("simDeviceMobileBtn").addEventListener("click", () => {
      state.abTest.simDevice = "mobile";
      $("simDeviceMobileBtn").className = "px-2.5 py-1 rounded bg-[var(--bg-elevated)] text-white font-medium";
      $("simDeviceDesktopBtn").className = "px-2.5 py-1 rounded text-slate-400 hover:text-slate-200 font-medium";
      renderYoutubeHomeSimulator();
    });
    $("simShuffleBtn").addEventListener("click", () => {
      state.abTest.draftSlotIndex = (state.abTest.draftSlotIndex + 1) % 5;
      renderYoutubeHomeSimulator();
    });
    $("runAbBattleBtn").addEventListener("click", runThumbnailAbBattle);

    // Kiểm toán kênh & Xuất tệp
    $("auditChannelSelect").addEventListener("change", loadChannelAudit);
    $("exportOutliersCsvBtn").addEventListener("click", exportOutliersToCsv);
    $("exportIdeasMdBtn").addEventListener("click", exportDailyIdeasToMarkdown);

    // Phân tích Mở đầu & Ảnh bìa AI
    $("aiVideoSelect").addEventListener("change", onAiVideoSelectionChange);
    $("runHookAiBtn").addEventListener("click", triggerHookAnalysis);
    $("runThumbAiBtn").addEventListener("click", triggerThumbAnalysis);

    // Quản lý kênh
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
        toast(sc.running ? `Đã bật quét tự động (${sc.interval_minutes} phút/lần)!` : "Đã tắt quét tự động.", "success");
      } catch (err) {
        toast(err.message, "error");
      }
    });

    $("vphHistoryVideoSelect").addEventListener("change", (e) => {
      loadVphHistoryChart(e.target.value);
    });

    bindMyChannelEvents();
  }

  // ─── Phân hệ 10: Google Login, Chọn Kênh & Tối Ưu So Với Đối Thủ ────────────
  async function loadGoogleAuthStatus() {
    try {
      const data = await apiFetch("/api/auth/google/status");
      state.googleAuth = data;
      renderGoogleAuthHeader();
      renderMyChannelAuthSection();
      return data;
    } catch (err) {
      return null;
    }
  }

  function renderGoogleAuthHeader() {
    const auth = state.googleAuth;
    const labelEl = $("headerGoogleLabel");
    const btnEl = $("headerGoogleBtn");
    if (!labelEl || !btnEl) return;

    if (auth && auth.signed_in && auth.selected_channel) {
      labelEl.textContent = auth.selected_channel.title;
      btnEl.title = `Đã đăng nhập: ${auth.user?.email || ""}`;
    } else if (auth && auth.signed_in) {
      labelEl.textContent = auth.user?.name || "Đã đăng nhập Google";
    } else {
      labelEl.textContent = "Đăng nhập Google";
    }
  }

  function renderMyChannelAuthSection() {
    const auth = state.googleAuth;
    if (!auth) return;

    const uriEl = $("googleRedirectUriText");
    if (uriEl) {
      uriEl.textContent = `${window.location.origin}/api/auth/google/callback`;
    }

    const setupBox = $("googleOauthSetupBox");
    const signInBtn = $("googleSignInBtn");
    const signOutBtn = $("googleSignOutBtn");
    const signedInBox = $("myChannelSignedInBox");
    const analyticsArea = $("myChannelAnalyticsArea");

    if (!auth.has_oauth_config && !auth.signed_in) {
      setupBox.classList.remove("hidden");
    }

    const channels = auth.channels || [];
    if (auth.signed_in) {
      signInBtn.classList.add("hidden");
      signOutBtn.classList.remove("hidden");
      signedInBox.classList.remove("hidden");
      $("syncMyChannelBtn")?.classList.remove("hidden");

      $("googleUserName").textContent = auth.user?.name || "Tài khoản Google";
      $("googleUserEmail").textContent = auth.user?.email || "";
      $("googleUserAvatar").src = auth.user?.picture || "";
    } else {
      signInBtn.classList.remove("hidden");
      signOutBtn.classList.add("hidden");
      $("syncMyChannelBtn")?.classList.add("hidden");
      if (channels.length) {
        signedInBox.classList.remove("hidden");
        $("googleUserName").textContent = "Chưa đăng nhập Google (Đang xem dữ liệu đã lưu)";
        $("googleUserEmail").textContent = "Đăng nhập Google mới để đồng bộ thêm kênh khác";
        $("googleUserAvatar").src = "";
      } else {
        signedInBox.classList.add("hidden");
      }
    }

    const sel = $("myChannelSelect");
    if (!channels.length) {
      sel.innerHTML = `<option value="">Chưa có kênh YouTube nào được lưu</option>`;
      $("selectedMyChannelCard").classList.add("hidden");
      analyticsArea.classList.add("hidden");
      state.activeMyChannelId = "";
    } else {
      if (!state.activeMyChannelId || !channels.some((c) => c.channel_id === state.activeMyChannelId)) {
        state.activeMyChannelId = auth.selected_channel_id || channels[0].channel_id;
      }
      sel.innerHTML = channels
        .map(
          (c) =>
            `<option value="${esc(c.channel_id)}" ${c.channel_id === state.activeMyChannelId ? "selected" : ""}>${esc(c.title)} (${fmtCompact(c.subscriber_count)} sub • ${fmtNum(c.video_count)} video${c.google_email ? ` • ${c.google_email}` : ""})</option>`
        )
        .join("");

      const activeCh = channels.find((c) => c.channel_id === state.activeMyChannelId) || channels[0];
      if (activeCh) {
        $("selectedMyChannelCard").classList.remove("hidden");
        $("myChannelThumb").src = activeCh.thumbnail || "";
        $("myChannelTitle").textContent = activeCh.title;
        $("myChannelHandle").textContent = activeCh.custom_url || activeCh.channel_id;
        $("myChannelSubs").textContent = fmtNum(activeCh.subscriber_count);
        $("myChannelTotals").textContent = `${fmtCompact(activeCh.view_count)} views • ${fmtNum(activeCh.video_count)} video`;
        analyticsArea.classList.remove("hidden");
      }
    }
  }

  async function loadMyChannelView() {
    const auth = await loadGoogleAuthStatus();
    if (auth && (auth.selected_channel_id || (auth.channels && auth.channels.length))) {
      await loadMyChannelComparison();
    }
    refreshIcons();
  }

  async function loadMyChannelComparison() {
    const compId = $("myCompareCompetitorSelect")?.value || "ALL";
    const myCid = state.activeMyChannelId || "";
    try {
      const data = await apiFetch(
        `/api/my-channel/compare?competitor_channel_id=${encodeURIComponent(compId)}&my_channel_id=${encodeURIComponent(myCid)}`
      );
      const compSelect = $("myCompareCompetitorSelect");
      if (compSelect && data.competitor_channels) {
        const currentVal = compSelect.value || "ALL";
        compSelect.innerHTML =
          `<option value="ALL">Tất cả kênh đối thủ (${data.competitor_channels.length})</option>` +
          data.competitor_channels
            .map((c) => `<option value="${esc(c.channel_id)}">${esc(c.channel_name)}</option>`)
            .join("");
        compSelect.value = currentVal;
      }

      renderMyChannelComparison(data.comparison);
      renderMyAiPlan(data.ai_plan);
    } catch (err) {
      toast(err.message, "error");
    }
  }

  function renderMyChannelComparison(cmp) {
    if (!cmp) return;
    const my = cmp.kpis?.my || {};
    const comp = cmp.kpis?.competitors || {};

    const kpiCards = [
      {
        label: "Trung vị Lượt xem / Video",
        myVal: fmtNum(my.median_views),
        compVal: cmp.has_competitors ? fmtNum(comp.median_views) : "—",
        sub: `TB của bạn: ${fmtNum(my.avg_views)}`,
      },
      {
        label: "Tỷ lệ Video Đột phá (≥ 1.5x)",
        myVal: `${my.win_rate || 0}%`,
        compVal: cmp.has_competitors ? `${comp.win_rate || 0}%` : "—",
        sub: `Tương tác kênh bạn: ${my.engagement_rate || 0}%`,
      },
      {
        label: "Thời lượng Trung bình",
        myVal: `${my.avg_duration_min || 0} phút`,
        compVal: cmp.has_competitors ? `${comp.avg_duration_min || 0} phút` : "—",
        sub: `Khung thắng của bạn: ${my.best_duration || "—"}`,
      },
      {
        label: "Công thức Tiêu đề hiệu quả",
        myVal: my.best_pattern || "—",
        compVal: cmp.has_competitors ? comp.best_pattern || "—" : "—",
        sub: `Độ dài TB: ${my.avg_title_len || 0} ký tự`,
        isText: true,
      },
    ];

    $("myCompareKpiGrid").innerHTML = kpiCards
      .map(
        (c) => `
      <div class="panel-elevated p-4 space-y-1.5">
        <div class="text-xs font-medium text-slate-400">${esc(c.label)}</div>
        <div class="flex items-baseline justify-between gap-2">
          <div>
            <span class="text-xs uppercase text-blue-400 font-semibold block">Kênh bạn</span>
            <span class="${c.isText ? "text-xs font-bold" : "text-lg font-bold font-mono"} text-slate-100">${esc(c.myVal)}</span>
          </div>
          <div class="text-right">
            <span class="text-xs uppercase text-amber-400 font-semibold block">Đối thủ</span>
            <span class="${c.isText ? "text-xs font-semibold" : "text-sm font-semibold font-mono"} text-slate-300">${esc(c.compVal)}</span>
          </div>
        </div>
        <div class="text-xs text-slate-400 pt-1 border-t border-[var(--border-subtle)]">${esc(c.sub)}</div>
      </div>`
      )
      .join("");

    // Biểu đồ Khung thời lượng
    const durRows = cmp.duration_comparison || [];
    if (state.charts.myCompDuration) state.charts.myCompDuration.destroy();
    state.charts.myCompDuration = new Chart($("myCompDurationChart"), {
      type: "bar",
      data: {
        labels: durRows.map((d) => d.bucket),
        datasets: [
          {
            label: "Kênh của bạn (Views TB)",
            data: durRows.map((d) => d.my_avg_views),
            backgroundColor: "rgba(59, 130, 246, 0.75)",
            borderRadius: 4,
          },
          {
            label: "Đối thủ (Views TB)",
            data: durRows.map((d) => d.comp_avg_views),
            backgroundColor: "rgba(245, 158, 11, 0.75)",
            borderRadius: 4,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { labels: { color: "#cbd5e1", font: { size: 11 } } } },
        scales: {
          x: { ticks: { color: "#94a3b8", font: { size: 10 } }, grid: { color: "#1f2a40" } },
          y: { ticks: { color: "#94a3b8", font: { size: 10 } }, grid: { color: "#1f2a40" } },
        },
      },
    });

    // Biểu đồ Công thức tiêu đề
    const patRows = cmp.title_pattern_comparison || [];
    if (state.charts.myCompPattern) state.charts.myCompPattern.destroy();
    state.charts.myCompPattern = new Chart($("myCompPatternChart"), {
      type: "bar",
      data: {
        labels: patRows.map((p) => p.pattern),
        datasets: [
          {
            label: "Kênh của bạn (% Đột phá)",
            data: patRows.map((p) => p.my_win_rate),
            backgroundColor: "rgba(16, 185, 129, 0.75)",
            borderRadius: 4,
          },
          {
            label: "Đối thủ (% Đột phá)",
            data: patRows.map((p) => p.comp_win_rate),
            backgroundColor: "rgba(245, 158, 11, 0.75)",
            borderRadius: 4,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { labels: { color: "#cbd5e1", font: { size: 11 } } } },
        scales: {
          x: { ticks: { color: "#94a3b8", font: { size: 10 } }, grid: { color: "#1f2a40" } },
          y: { ticks: { color: "#94a3b8", font: { size: 10 } }, grid: { color: "#1f2a40" }, suggestedMax: 100 },
        },
      },
    });

    // Khoảng trống từ khóa
    const gaps = cmp.missing_opportunities || [];
    const gapsEl = $("myKeywordGapsList");
    if (!gaps.length) {
      gapsEl.innerHTML = `<div class="text-xs text-slate-400">Chưa có khoảng trống từ khóa rõ rệt (hoặc hãy thêm thêm kênh đối thủ để đối chiếu).</div>`;
    } else {
      gapsEl.innerHTML = gaps
        .map(
          (g) => `
        <button type="button" class="my-gap-kw-chip px-2.5 py-1.5 rounded-md bg-[var(--bg-input)] hover:bg-[var(--bg-elevated)] border border-blue-500/30 text-xs text-slate-200 flex items-center gap-1.5 transition" data-kw="${esc(g.keyword)}">
          <span class="font-medium text-blue-300">${esc(g.keyword)}</span>
          <span class="text-xs text-slate-400 font-mono">(${g.comp_outlier_hits}x • ${fmtCompact(g.comp_avg_views)} views)</span>
        </button>`
        )
        .join("");

      gapsEl.querySelectorAll(".my-gap-kw-chip").forEach((btn) => {
        btn.addEventListener("click", () => {
          const kw = btn.dataset.kw;
          if ($("kwSearchInput")) $("kwSearchInput").value = kw;
          switchView("keywords");
          toast(`Đã nạp từ khóa "${kw}" sang Nghiên cứu Từ khóa.`, "info");
        });
      });
    }

    // Gợi ý tối ưu nhanh từ dữ liệu
    const recs = cmp.recommendations || [];
    const recsEl = $("myRuleRecommendations");
    if (!recs.length) {
      recsEl.innerHTML = `<div class="text-xs text-slate-400">Đồng bộ thêm video hoặc thêm kênh đối thủ để nhận đề xuất tự động.</div>`;
    } else {
      recsEl.innerHTML = recs
        .map((r) => {
          const badge =
            r.priority === "high"
              ? `<span class="px-1.5 py-0.5 rounded text-xs font-semibold bg-rose-500/20 text-rose-300 border border-rose-500/30">Ưu tiên cao</span>`
              : `<span class="px-1.5 py-0.5 rounded text-xs font-semibold bg-blue-500/20 text-blue-300 border border-blue-500/30">Gợi ý</span>`;
          return `
          <div class="p-3 rounded-lg bg-[var(--bg-input)] border border-[var(--border-subtle)] space-y-1">
            <div class="flex items-center justify-between gap-2">
              <span class="text-xs font-semibold text-slate-100">${esc(r.title)}</span>
              ${badge}
            </div>
            <p class="text-xs text-slate-400 leading-relaxed">${esc(r.detail)}</p>
          </div>`;
        })
        .join("");
    }

    // Phân loại Video Mới Tải Lên (< 7 ngày) vs Video >= 7 ngày view thấp + nút Tối ưu AI từng video
    const newUploads = cmp.my_new_uploads || [];
    const staleLow = cmp.my_stale_low_views || [];
    $("myNewUploadsCount").textContent = String(newUploads.length);
    $("myStaleLowCount").textContent = String(staleLow.length);

    const renderActionVideoList = (list, elId, emptyMsg, isNewGroup) => {
      const el = $(elId);
      if (!list || !list.length) {
        el.innerHTML = `<div class="text-xs text-slate-400 py-3">${esc(emptyMsg)}</div>`;
        return;
      }
      el.innerHTML = list
        .map((v) => {
          const ageBadge = v.age_days !== null && v.age_days !== undefined
            ? (isNewGroup
              ? `<span class="px-1.5 py-0.5 rounded text-xs font-semibold bg-blue-500/20 text-blue-300 border border-blue-500/30">Mới ${v.age_days} ngày</span>`
              : `<span class="px-1.5 py-0.5 rounded text-xs font-semibold bg-amber-500/20 text-amber-300 border border-amber-500/30">${v.age_days} ngày</span>`)
            : `<span class="px-1.5 py-0.5 rounded text-xs bg-slate-700/60 text-slate-300">≥ 7 ngày</span>`;

          return `
          <div class="flex items-center justify-between gap-2.5 p-2.5 rounded-lg bg-[var(--bg-input)] border border-[var(--border-subtle)] hover:border-[#2e4063] transition">
            <a href="${esc(v.url)}" target="_blank" rel="noopener" class="flex items-center gap-2.5 min-w-0 flex-1">
              <img src="${esc(v.thumbnail || "")}" alt="" class="w-20 h-12 rounded object-cover shrink-0 bg-[var(--bg-elevated)]" />
              <div class="min-w-0 flex-1">
                <div class="text-xs font-medium text-slate-100 line-clamp-2 hover:text-blue-400">${esc(v.title)}</div>
                <div class="mt-1 flex flex-wrap items-center gap-1.5 text-xs text-slate-400 font-mono">
                  ${ageBadge}
                  <span>${fmtNum(v.views)} views</span>
                  <span>•</span>
                  <span>${v.duration_min ?? "?"} phút</span>
                </div>
              </div>
            </a>
            <button type="button" data-opt-my-vid="${esc(v.video_id)}" data-opt-my-title="${esc(v.title)}"
              class="opt-my-vid-btn px-2.5 py-1.5 rounded-md bg-[var(--brand-blue)] hover:bg-[var(--brand-blue-hover)] text-xs font-semibold text-white shrink-0 flex items-center gap-1 transition">
              <i data-lucide="sparkles" class="w-3 h-3"></i>
              <span>Tối ưu AI</span>
            </button>
          </div>`;
        })
        .join("");
    };

    renderActionVideoList(
      newUploads,
      "myNewUploadsList",
      "Không có video nào mới tải lên trong 7 ngày gần đây.",
      true
    );
    renderActionVideoList(
      staleLow,
      "myStaleLowList",
      "Tuyệt vời! Không có video nào ≥ 7 ngày bị tụt lượt xem.",
      false
    );

    const winnersEl = $("myTopWinnersList");
    const winnersList = cmp.my_top_winners || [];
    if (!winnersList.length) {
      winnersEl.innerHTML = `<div class="text-xs text-slate-400">Chưa có video đột phá.</div>`;
    } else {
      winnersEl.innerHTML = winnersList
        .map(
          (v) => `
        <a href="${esc(v.url)}" target="_blank" rel="noopener" class="flex items-center gap-3 p-2 rounded-lg bg-[var(--bg-input)] hover:bg-[var(--bg-elevated)] border border-[var(--border-subtle)] transition">
          <img src="${esc(v.thumbnail || "")}" alt="" class="w-24 h-14 rounded object-cover shrink-0 bg-[var(--bg-elevated)]" />
          <div class="min-w-0 flex-1">
            <div class="text-xs font-medium text-slate-100 line-clamp-2">${esc(v.title)}</div>
            <div class="mt-1 flex items-center gap-2 text-xs text-slate-400 font-mono">
              <span>${fmtNum(v.views)} views</span>
              <span>•</span>
              <span class="${outlierBadgeClass(v.outlier_score)} px-1.5 py-0.5 rounded text-xs">${v.outlier_score}x</span>
              <span>•</span>
              <span>${v.duration_min ?? "?"} phút</span>
            </div>
          </div>
        </a>`
        )
        .join("");
    }
  }

  async function optimizeSingleMyVideo(videoId, videoTitle, forceRefresh = false) {
    const box = $("mySingleVideoOptBox");
    if (!box || !videoId) return;

    box.classList.remove("hidden");
    box.innerHTML = `
      <div class="flex items-center gap-2 text-xs text-blue-300 py-2">
        <i data-lucide="loader-2" class="w-4 h-4 animate-spin"></i>
        <span>AI đang tối ưu trọn gói (Tiêu đề, Mô tả, Thẻ Tag &amp; Ảnh bìa) cho video: <strong>${esc(videoTitle)}</strong>...</span>
      </div>`;
    refreshIcons();
    box.scrollIntoView({ behavior: "smooth", block: "nearest" });

    try {
      const compId = $("myCompareCompetitorSelect")?.value || "ALL";
      const data = await apiFetch("/api/my-channel/optimize-video", {
        method: "POST",
        body: JSON.stringify({
          video_id: videoId,
          competitor_channel_id: compId,
          my_channel_id: state.activeMyChannelId || null,
          api_key: getStoredApiKey(),
          model_name: getStoredModel(),
          force_refresh: forceRefresh,
        }),
      });
      renderSingleMyVideoOptimization(data.optimization, videoTitle, Boolean(data.from_cache));
    } catch (err) {
      box.innerHTML = `<div class="text-xs text-rose-300">Không tối ưu được video này: ${esc(err.message)}</div>`;
      toast(err.message, "error");
      if (err.message.includes("API Key") || err.message.includes("Khóa")) openAiModal();
    }
  }

  function renderSingleMyVideoOptimization(opt, videoTitle, fromCache) {
    const box = $("mySingleVideoOptBox");
    if (!box || !opt) return;
    const tagsJoined = (opt.new_tags || []).join(", ");

    box.classList.remove("hidden");
    box.innerHTML = `
      <div class="flex flex-wrap items-center justify-between gap-2 pb-2.5 border-b border-[var(--border-subtle)]">
        <div>
          <div class="flex items-center gap-2">
            <span class="px-2 py-0.5 rounded text-xs font-semibold bg-blue-500/20 text-blue-300 border border-blue-500/30">${esc(opt.status_badge || "Tối ưu AI")}</span>
            ${fromCache ? '<span class="text-xs text-emerald-400">● Đã lưu sẵn</span>' : ""}
          </div>
          <h4 class="text-sm font-bold text-slate-100 mt-1">${esc(videoTitle)}</h4>
          ${opt.action_note ? `<p class="text-xs text-amber-300 mt-0.5">${esc(opt.action_note)}</p>` : ""}
        </div>
        <div class="flex items-center gap-2">
          <button type="button" id="refreshSingleMyOptBtn" data-vid="${esc(opt.video_id)}" data-title="${esc(videoTitle)}"
            class="px-2.5 py-1 rounded bg-[var(--bg-elevated)] hover:bg-[var(--bg-hover)] text-xs text-slate-200 border border-[var(--border-subtle)]">
            Viết lại mới
          </button>
          <button type="button" id="closeSingleMyOptBtn" class="px-2 py-1 rounded bg-[var(--bg-elevated)] text-xs text-slate-400 hover:text-white">Đóng</button>
        </div>
      </div>

      <div class="grid grid-cols-1 lg:grid-cols-2 gap-3.5 text-xs">
        <div class="space-y-3">
          <div class="panel-elevated p-3 space-y-1.5">
            <div class="font-semibold text-blue-400">1. Gợi ý 3 Tiêu đề mới dễ bấm hơn</div>
            <ul class="space-y-1 text-slate-100 list-disc pl-4">
              ${(opt.new_titles || []).map((t) => `<li>${esc(t)}</li>`).join("")}
            </ul>
          </div>

          <div class="panel-elevated p-3 space-y-1.5">
            <div class="flex items-center justify-between">
              <span class="font-semibold text-emerald-400">2. Đoạn Mô tả mới chuẩn SEO</span>
              <button type="button" class="copy-text-btn px-2 py-0.5 rounded bg-emerald-600/25 hover:bg-emerald-600 text-xs text-emerald-200 hover:text-white" data-copy-text="${esc(opt.new_description || "")}">
                Sao chép Mô tả
              </button>
            </div>
            <p class="text-slate-200 whitespace-pre-wrap leading-relaxed">${esc(opt.new_description || "")}</p>
          </div>
        </div>

        <div class="space-y-3">
          <div class="panel-elevated p-3 space-y-2">
            <div class="flex items-center justify-between">
              <span class="font-semibold text-cyan-400">3. Bộ Thẻ Tag mới (${(opt.new_tags || []).length} thẻ • ${tagsJoined.length}/500 ký tự)</span>
              <button type="button" class="copy-text-btn px-2 py-0.5 rounded bg-[var(--brand-blue)] hover:bg-[var(--brand-blue-hover)] text-xs font-semibold text-white" data-copy-text="${esc(tagsJoined)}">
                Sao chép Tags
              </button>
            </div>
            <div class="flex flex-wrap gap-1.5">
              ${(opt.new_tags || []).map((t) => `<span class="px-2 py-0.5 rounded bg-[var(--bg-input)] border border-[var(--border-input)] text-xs text-cyan-300">${esc(t)}</span>`).join("")}
            </div>
          </div>

          <div class="panel-elevated p-3 space-y-1.5">
            <div class="font-semibold text-amber-400">4. Sửa Ảnh Bìa (Thumbnail)</div>
            ${opt.thumbnail_audit ? `<p class="text-slate-300"><strong class="text-slate-100">Điểm yếu ảnh cũ:</strong> ${esc(opt.thumbnail_audit)}</p>` : ""}
            ${opt.new_thumbnail_concept ? `<p class="text-slate-200"><strong class="text-emerald-300">Thiết kế mới:</strong> ${esc(opt.new_thumbnail_concept)}</p>` : ""}
            ${opt.new_thumbnail_text ? `<p class="text-cyan-300"><strong>Chữ đặt lên ảnh:</strong> "${esc(opt.new_thumbnail_text)}"</p>` : ""}
          </div>
        </div>
      </div>`;
    refreshIcons();
  }

  function formatPlanJsonToMarkdown(plan) {
    const lines = [];
    const diag = plan.diagnosis || {};
    lines.push("# Kế Hoạch Tối Ưu & Phát Triển Kênh YouTube\n");
    if (diag.summary) lines.push(`${diag.summary}\n`);
    if (diag.strengths?.length) {
      lines.push("## Điểm mạnh cần giữ");
      diag.strengths.forEach((s) => lines.push(`- ${s}`));
      lines.push("");
    }
    if (diag.bottlenecks?.length) {
      lines.push("## Điểm nghẽn cần sửa");
      diag.bottlenecks.forEach((b) => lines.push(`- ${b}`));
      lines.push("");
    }
    const kt = plan.keywords_and_tags || {};
    if (kt.niche_keywords?.length) {
      lines.push("## Từ khóa ngách đề xuất");
      lines.push(kt.niche_keywords.join(", ") + "\n");
    }
    if (kt.recommended_tags?.length) {
      lines.push("## Bộ Thẻ Tag Kênh");
      lines.push(kt.recommended_tags.join(", ") + "\n");
    }
    if (kt.thumbnail_style_rules?.length) {
      lines.push("## Quy tắc Ảnh bìa (Thumbnail)");
      kt.thumbnail_style_rules.forEach((r) => lines.push(`- ${r}`));
      lines.push("");
    }
    if (plan.video_ideas?.length) {
      lines.push("## Ý tưởng Video Mới (Tiêu đề + Ảnh bìa + Tags)");
      plan.video_ideas.forEach((v, i) => {
        lines.push(`### ${i + 1}. ${v.title}`);
        lines.push(`- **Ảnh bìa:** ${v.thumbnail_concept} (Chữ trên ảnh: "${v.thumbnail_text || ""}")`);
        lines.push(`- **Hook 15s đầu:** ${v.hook_angle}`);
        lines.push(`- **Từ khóa:** ${(v.keywords || []).join(", ")}`);
        lines.push(`- **Tags:** ${(v.tags || []).join(", ")}\n`);
      });
    }
    if (plan.repackage_underperformers?.length) {
      lines.push("## Tối ưu lại Video Hụt Hơi (Before -> After)");
      plan.repackage_underperformers.forEach((u, i) => {
        lines.push(`### ${i + 1}. Gốc: ${u.original_title}`);
        (u.new_titles || []).forEach((nt, idx) => lines.push(`- **Tiêu đề mới ${idx + 1}:** ${nt}`));
        lines.push(`- **Ảnh bìa mới:** ${u.new_thumbnail}`);
        lines.push(`- **Tags mới:** ${(u.new_tags || []).join(", ")}\n`);
      });
    }
    const dr = plan.duration_and_retention || {};
    if (dr.target_duration) {
      lines.push("## Thời lượng & Giữ chân");
      lines.push(`- **Mục tiêu:** ${dr.target_duration}`);
      lines.push(`- **Chi tiết:** ${dr.advice || ""}\n`);
    }
    if (plan.action_plan_30_days?.length) {
      lines.push("## Lộ trình 30 Ngày");
      plan.action_plan_30_days.forEach((w) => {
        lines.push(`### ${w.week}: ${w.focus}`);
        (w.tasks || []).forEach((t) => lines.push(`- [ ] ${t}`));
        lines.push("");
      });
    }
    return lines.join("\n");
  }

  function renderMyAiPlan(aiPlan) {
    const contentEl = $("myAiPlanContent");
    const exportBtn = $("exportMyPlanMdBtn");
    const refreshBtn = $("refreshMyAiPlanBtn");
    if (!aiPlan || !aiPlan.report_md) {
      state.myAiPlanMd = "";
      contentEl.innerHTML = `
        <div class="p-4 rounded-lg bg-[var(--bg-input)] border border-[var(--border-subtle)] text-xs text-slate-400">
          Bấm <strong>"Đề xuất Tối ưu Kênh bằng AI"</strong> để Gemini đọc dữ liệu kênh của bạn + đối thủ và lập kế hoạch tối ưu Tiêu đề, Ảnh bìa, Thẻ Tag, Từ khóa chi tiết.
        </div>`;
      exportBtn.classList.add("hidden");
      refreshBtn.classList.add("hidden");
      return;
    }

    const raw = String(aiPlan.report_md).trim();
    let parsed = null;
    if (raw.startsWith("{")) {
      try {
        parsed = JSON.parse(raw);
      } catch {
        parsed = null;
      }
    }

    if (!parsed) {
      state.myAiPlanMd = raw;
      contentEl.innerHTML = window.marked ? window.marked.parse(raw) : `<pre>${esc(raw)}</pre>`;
      exportBtn.classList.remove("hidden");
      refreshBtn.classList.remove("hidden");
      return;
    }

    state.myAiPlanMd = formatPlanJsonToMarkdown(parsed);
    const diag = parsed.diagnosis || {};
    const kt = parsed.keywords_and_tags || {};
    const ideas = parsed.video_ideas || [];
    const repacks = parsed.repackage_underperformers || [];
    const dr = parsed.duration_and_retention || {};
    const weeks = parsed.action_plan_30_days || [];
    const allChannelTags = (kt.recommended_tags || []).join(", ");

    contentEl.innerHTML = `
      <div class="space-y-5">
        <!-- 1. Chẩn đoán Tổng quan -->
        <div class="p-4 rounded-lg bg-[var(--bg-input)] border border-[var(--border-subtle)] space-y-3">
          <div class="text-xs font-semibold uppercase tracking-wider text-blue-400">1. Chẩn đoán Vị thế Kênh</div>
          ${diag.summary ? `<p class="text-xs text-slate-200 leading-relaxed">${esc(diag.summary)}</p>` : ""}
          <div class="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div class="p-3 rounded-md bg-emerald-500/5 border border-emerald-500/20 space-y-1.5">
              <div class="text-xs font-semibold text-emerald-400">Điểm mạnh cần giữ</div>
              <ul class="space-y-1 text-xs text-slate-300 list-disc list-inside">
                ${(diag.strengths || []).map((s) => `<li>${esc(s)}</li>`).join("")}
              </ul>
            </div>
            <div class="p-3 rounded-md bg-rose-500/5 border border-rose-500/20 space-y-1.5">
              <div class="text-xs font-semibold text-rose-400">Điểm nghẽn cần khắc phục</div>
              <ul class="space-y-1 text-xs text-slate-300 list-disc list-inside">
                ${(diag.bottlenecks || []).map((b) => `<li>${esc(b)}</li>`).join("")}
              </ul>
            </div>
          </div>
        </div>

        <!-- 2. Từ khóa, Thẻ Tag & Quy tắc Ảnh bìa -->
        <div class="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <div class="p-4 rounded-lg bg-[var(--bg-input)] border border-[var(--border-subtle)] space-y-3">
            <div class="flex items-center justify-between gap-2">
              <div class="text-xs font-semibold uppercase tracking-wider text-blue-400">2. Từ khóa Ngách &amp; Bộ Thẻ Tag Kênh</div>
              ${allChannelTags ? `<button type="button" class="ai-copy-btn px-2.5 py-1 rounded bg-[var(--bg-elevated)] hover:bg-[var(--brand-blue)] text-xs font-medium text-slate-200 transition" data-copy="${esc(allChannelTags)}">Sao chép tất cả Tags</button>` : ""}
            </div>
            <div>
              <div class="text-xs text-slate-400 mb-1.5">Từ khóa nên tập trung (bấm để soi từ khóa):</div>
              <div class="flex flex-wrap gap-1.5">
                ${(kt.niche_keywords || []).map((k) => `<button type="button" class="ai-inspect-kw-btn px-2 py-1 rounded bg-[var(--bg-elevated)] hover:bg-blue-600/30 border border-blue-500/30 text-xs text-blue-300 transition" data-kw="${esc(k)}">${esc(k)}</button>`).join("")}
              </div>
            </div>
            <div>
              <div class="text-xs text-slate-400 mb-1.5">Bộ Thẻ Tag đề xuất (${(kt.recommended_tags || []).length} tags):</div>
              <div class="flex flex-wrap gap-1.5">
                ${(kt.recommended_tags || []).map((t) => `<span class="px-2 py-0.5 rounded bg-[var(--bg-surface)] border border-[var(--border-input)] text-xs text-slate-300 font-mono">${esc(t)}</span>`).join("")}
              </div>
            </div>
          </div>

          <div class="p-4 rounded-lg bg-[var(--bg-input)] border border-[var(--border-subtle)] space-y-3">
            <div class="text-xs font-semibold uppercase tracking-wider text-amber-400">3. Quy tắc Ảnh Bìa (Thumbnail) &amp; Thời lượng</div>
            <ul class="space-y-1.5 text-xs text-slate-300 list-disc list-inside">
              ${(kt.thumbnail_style_rules || []).map((r) => `<li>${esc(r)}</li>`).join("")}
            </ul>
            ${dr.target_duration ? `
              <div class="pt-2 border-t border-[var(--border-subtle)] space-y-1">
                <div class="text-xs font-semibold text-emerald-400">Thời lượng mục tiêu: ${esc(dr.target_duration)}</div>
                <p class="text-xs text-slate-400 leading-relaxed">${esc(dr.advice || "")}</p>
              </div>
            ` : ""}
          </div>
        </div>

        <!-- 3. Ý tưởng Video Mới (Tiêu đề + Ảnh bìa + Hook + Tags) -->
        <div class="space-y-2.5">
          <div class="text-xs font-semibold uppercase tracking-wider text-emerald-400">4. Đề xuất Video Mới (Tiêu đề • Ảnh bìa • Hook • Tags)</div>
          <div class="grid grid-cols-1 lg:grid-cols-2 gap-3">
            ${ideas.map((v, idx) => {
              const tagsStr = (v.tags || []).join(", ");
              return `
              <div class="p-4 rounded-lg bg-[var(--bg-input)] border border-[var(--border-subtle)] flex flex-col justify-between gap-2.5">
                <div class="space-y-2">
                  <div class="flex items-start justify-between gap-2">
                    <div class="text-sm font-semibold text-slate-100">${idx + 1}. ${esc(v.title)}</div>
                  </div>
                  <div class="p-2.5 rounded bg-[var(--bg-surface)] border border-amber-500/20 space-y-1">
                    <div class="flex items-center justify-between gap-2">
                      <span class="text-xs font-semibold uppercase text-amber-400">Gợi ý Ảnh bìa (Thumbnail)</span>
                      ${v.thumbnail_text ? `<span class="px-1.5 py-0.5 rounded bg-amber-500/20 text-amber-300 text-xs font-bold">Chữ: "${esc(v.thumbnail_text)}"</span>` : ""}
                    </div>
                    <p class="text-xs text-slate-300 leading-relaxed">${esc(v.thumbnail_concept || "")}</p>
                  </div>
                  <div class="text-xs text-slate-300"><span class="text-blue-400 font-semibold">Hook 15s đầu:</span> ${esc(v.hook_angle || "")}</div>
                  <div class="text-xs text-slate-400"><span class="text-slate-300 font-medium">Từ khóa:</span> ${esc((v.keywords || []).join(" • "))}</div>
                </div>
                <div class="pt-2 border-t border-[var(--border-subtle)] flex items-center justify-between gap-2">
                  <div class="text-xs text-slate-400 truncate font-mono">${esc(tagsStr)}</div>
                  ${tagsStr ? `<button type="button" class="ai-copy-btn shrink-0 px-2 py-1 rounded bg-[var(--bg-elevated)] hover:bg-[var(--brand-blue)] text-xs text-slate-200 transition" data-copy="${esc(tagsStr)}">Copy Tags</button>` : ""}
                </div>
              </div>`;
            }).join("")}
          </div>
        </div>

        <!-- 4. Tối ưu lại Video Hụt Hơi (Before -> After) -->
        ${repacks.length ? `
          <div class="space-y-2.5">
            <div class="text-xs font-semibold uppercase tracking-wider text-amber-400">5. Sửa lại Video Hụt Hơi (Tiêu đề • Ảnh bìa • Tags mới)</div>
            <div class="space-y-2.5">
              ${repacks.map((u) => {
                const tagsStr = (u.new_tags || []).join(", ");
                return `
                <div class="p-4 rounded-lg bg-[var(--bg-input)] border border-[var(--border-subtle)] grid grid-cols-1 lg:grid-cols-12 gap-3 items-start">
                  <div class="lg:col-span-4 space-y-1">
                    <span class="text-xs uppercase font-semibold text-rose-400">Tiêu đề cũ</span>
                    <div class="text-xs text-slate-400 line-through">${esc(u.original_title)}</div>
                  </div>
                  <div class="lg:col-span-4 space-y-1">
                    <span class="text-xs uppercase font-semibold text-emerald-400">Đề xuất Tiêu đề mới (CTR cao)</span>
                    <ul class="space-y-1 text-xs font-medium text-slate-100 list-disc list-inside">
                      ${(u.new_titles || []).map((nt) => `<li>${esc(nt)}</li>`).join("")}
                    </ul>
                  </div>
                  <div class="lg:col-span-4 space-y-1.5">
                    <span class="text-xs uppercase font-semibold text-amber-400">Ảnh bìa &amp; Tags mới</span>
                    <p class="text-xs text-slate-300 leading-relaxed">${esc(u.new_thumbnail || "")}</p>
                    <div class="flex items-center justify-between gap-2 pt-1">
                      <span class="text-xs text-slate-400 truncate font-mono">${esc(tagsStr)}</span>
                      ${tagsStr ? `<button type="button" class="ai-copy-btn shrink-0 px-2 py-0.5 rounded bg-[var(--bg-elevated)] hover:bg-[var(--brand-blue)] text-xs text-slate-200 transition" data-copy="${esc(tagsStr)}">Copy Tags</button>` : ""}
                    </div>
                  </div>
                </div>`;
              }).join("")}
            </div>
          </div>
        ` : ""}

        <!-- 5. Lộ trình 30 Ngày -->
        ${weeks.length ? `
          <div class="space-y-2.5">
            <div class="text-xs font-semibold uppercase tracking-wider text-blue-400">6. Lộ trình Hành động 30 Ngày</div>
            <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
              ${weeks.map((w) => `
                <div class="p-3.5 rounded-lg bg-[var(--bg-input)] border border-[var(--border-subtle)] space-y-2">
                  <div class="text-xs font-bold text-slate-100">${esc(w.week)}</div>
                  <div class="text-xs font-medium text-blue-300">${esc(w.focus)}</div>
                  <ul class="space-y-1 text-xs text-slate-400 list-disc list-inside">
                    ${(w.tasks || []).map((t) => `<li>${esc(t)}</li>`).join("")}
                  </ul>
                </div>
              `).join("")}
            </div>
          </div>
        ` : ""}
      </div>
    `;

    contentEl.querySelectorAll(".ai-copy-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        try {
          await navigator.clipboard.writeText(btn.dataset.copy || "");
          toast("Đã sao chép vào bộ nhớ tạm!", "success");
        } catch {
          toast("Không thể tự động sao chép.", "error");
        }
      });
    });

    contentEl.querySelectorAll(".ai-inspect-kw-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const kw = btn.dataset.kw || "";
        if ($("kwSearchInput")) $("kwSearchInput").value = kw;
        switchView("keywords");
        toast(`Đã nạp từ khóa "${kw}" sang Nghiên cứu Từ khóa.`, "info");
      });
    });

    exportBtn.classList.remove("hidden");
    refreshBtn.classList.remove("hidden");
  }

  async function runMyChannelAiOptimization(forceRefresh = false) {
    const btn = $("runMyAiPlanBtn");
    const orig = btn.innerHTML;
    btn.disabled = true;
    btn.innerHTML = `<span class="animate-pulse">Đang phân tích chiến lược AI...</span>`;
    try {
      const compId = $("myCompareCompetitorSelect")?.value || "ALL";
      const res = await apiFetch("/api/my-channel/optimize", {
        method: "POST",
        body: JSON.stringify({
          competitor_channel_id: compId,
          my_channel_id: state.activeMyChannelId || null,
          api_key: getStoredApiKey(),
          model_name: getStoredModel(),
          force_refresh: forceRefresh,
        }),
      });
      renderMyAiPlan(res.ai_plan);
      toast(res.from_cache ? "Đã tải kế hoạch tối ưu từ bộ nhớ đệm." : "Đã tạo kế hoạch tối ưu kênh bằng AI!", "success");
    } catch (err) {
      toast(err.message, "error");
    } finally {
      btn.disabled = false;
      btn.innerHTML = orig;
      refreshIcons();
    }
  }

  function bindMyChannelEvents() {
    $("headerGoogleBtn")?.addEventListener("click", () => switchView("my-channel"));

    $("toggleGoogleOauthCfgBtn")?.addEventListener("click", () => {
      $("googleOauthSetupBox")?.classList.toggle("hidden");
    });

    $("copyRedirectUriBtn")?.addEventListener("click", async () => {
      const txt = $("googleRedirectUriText")?.textContent || "";
      try {
        await navigator.clipboard.writeText(txt);
        toast("Đã sao chép Redirect URI!", "success");
      } catch {
        toast("Không thể tự động sao chép, hãy copy thủ công.", "info");
      }
    });

    $("googleClientJsonFile")?.addEventListener("change", (e) => {
      const file = e.target.files?.[0];
      if (!file) return;
      const reader = new FileReader();
      reader.onload = async () => {
        try {
          await apiFetch("/api/auth/google/config", {
            method: "POST",
            body: JSON.stringify({ client_secret_json: String(reader.result || "") }),
          });
          toast("Đã nhập cấu hình Google OAuth từ file JSON!", "success");
          $("googleOauthSetupBox").classList.add("hidden");
          await loadGoogleAuthStatus();
        } catch (err) {
          toast(err.message, "error");
        }
      };
      reader.readAsText(file);
    });

    $("saveGoogleOauthBtn")?.addEventListener("click", async () => {
      try {
        await apiFetch("/api/auth/google/config", {
          method: "POST",
          body: JSON.stringify({
            client_id: $("googleClientIdInput").value.trim(),
            client_secret: $("googleClientSecretInput").value.trim(),
          }),
        });
        toast("Đã lưu Google OAuth Client ID & Secret!", "success");
        $("googleOauthSetupBox").classList.add("hidden");
        await loadGoogleAuthStatus();
      } catch (err) {
        toast(err.message, "error");
      }
    });

    $("googleSignInBtn")?.addEventListener("click", async () => {
      try {
        const res = await apiFetch("/api/auth/google/url");
        if (res.auth_url) {
          window.location.href = res.auth_url;
        }
      } catch (err) {
        $("googleOauthSetupBox")?.classList.remove("hidden");
        toast(err.message, "error");
      }
    });

    $("googleSignOutBtn")?.addEventListener("click", async () => {
      try {
        await apiFetch("/api/auth/google/logout", { method: "POST" });
        toast("Đã đăng xuất tài khoản Google.", "info");
        await loadGoogleAuthStatus();
      } catch (err) {
        toast(err.message, "error");
      }
    });

    $("myChannelSelect")?.addEventListener("change", async (e) => {
      const cid = e.target.value;
      if (!cid) return;
      state.activeMyChannelId = cid;
      const auth = state.googleAuth;
      const picked = (auth?.channels || []).find((c) => c.channel_id === cid);
      const canLiveSync = Boolean(
        auth?.signed_in && picked && (!picked.google_email || picked.google_email === auth.user?.email)
      );

      if (!canLiveSync) {
        renderMyChannelAuthSection();
        await loadMyChannelComparison();
        toast(`Đang xem dữ liệu đã lưu của kênh ${picked?.title || cid}.`, "info");
        return;
      }

      toast("Đang chuyển kênh và đồng bộ video...", "info");
      try {
        const res = await apiFetch("/api/my-channel/select", {
          method: "POST",
          body: JSON.stringify({ channel_id: cid, max_videos: 50 }),
        });
        toast(`Đã chọn kênh và đồng bộ ${res.videos_synced} video!`, "success");
        await loadMyChannelView();
      } catch (err) {
        toast(err.message, "error");
      }
    });

    $("syncMyChannelBtn")?.addEventListener("click", async () => {
      const btn = $("syncMyChannelBtn");
      const orig = btn.innerHTML;
      btn.disabled = true;
      btn.innerHTML = `<span class="animate-pulse">Đang đồng bộ...</span>`;
      try {
        const res = await apiFetch("/api/my-channel/sync", {
          method: "POST",
          body: JSON.stringify({ max_videos: 50 }),
        });
        toast(`Đã đồng bộ ${res.videos_synced} video mới nhất từ YouTube!`, "success");
        await loadMyChannelView();
      } catch (err) {
        toast(err.message, "error");
      } finally {
        btn.disabled = false;
        btn.innerHTML = orig;
        refreshIcons();
      }
    });

    $("myCompareCompetitorSelect")?.addEventListener("change", () => {
      loadMyChannelComparison();
    });

    const renderDiscoveredCompetitors = (list, emptyMsg) => {
      const box = $("nicheDiscoverResults");
      if (!list.length) {
        box.classList.remove("hidden");
        box.innerHTML = `<div class="col-span-full text-xs text-slate-400">${esc(emptyMsg)}</div>`;
        return;
      }
      box.classList.remove("hidden");
      box.innerHTML = list
        .map(
          (ch) => `
        <div class="p-3 rounded-lg bg-[var(--bg-input)] border border-[var(--border-subtle)] flex flex-col justify-between gap-2">
          <div class="flex items-start gap-2.5">
            <img src="${esc(ch.sample_thumbnail || "")}" alt="" referrerpolicy="no-referrer" class="w-16 h-10 rounded object-cover shrink-0 bg-[var(--bg-elevated)]" />
            <div class="min-w-0 flex-1">
              <div class="text-xs font-semibold text-slate-100 truncate">${esc(ch.channel_name)}</div>
              <div class="text-xs text-slate-400 truncate">${esc(ch.sample_title)}</div>
              <div class="text-xs text-emerald-400 font-mono mt-0.5">${ch.hits_in_search} video top • Max ${fmtCompact(ch.top_video_views)} views</div>
            </div>
          </div>
          <button type="button" class="niche-add-comp-btn w-full py-1.5 rounded bg-[var(--bg-elevated)] hover:bg-[var(--brand-blue)] border border-[var(--border-subtle)] text-xs font-semibold text-slate-200 hover:text-white transition"
            data-url="${esc(ch.channel_url)}" ${ch.already_added ? "disabled" : ""}>
            ${ch.already_added ? "Đã thêm vào đối thủ" : "+ Thêm & Quét kênh đối thủ"}
          </button>
        </div>`
        )
        .join("");

      box.querySelectorAll(".niche-add-comp-btn").forEach((addBtn) => {
        addBtn.addEventListener("click", async () => {
          const url = addBtn.dataset.url;
          if (!url) return;
          addBtn.disabled = true;
          addBtn.textContent = "Đang quét video...";
          try {
            const added = await apiFetch("/api/channels", {
              method: "POST",
              body: JSON.stringify({ channel_input: url, max_videos: 40 }),
            });
            addBtn.textContent = `Đã thêm (${added.videos_saved} video)`;
            toast(`Đã thêm đối thủ ${added.channel?.channel_name} (${added.videos_saved} video)!`, "success");
            await Promise.all([loadMyChannelComparison(), loadOverview()]);
          } catch (err) {
            addBtn.disabled = false;
            addBtn.textContent = "+ Thêm & Quét kênh đối thủ";
            toast(err.message, "error");
          }
        });
      });
    };

    const runNicheDiscover = async () => {
      const niche = ($("nicheDiscoverInput")?.value || "").trim();
      if (!niche) {
        toast("Hãy nhập ngách hoặc chủ đề (VD: chuyện làm ăn, kinh doanh).", "info");
        return;
      }
      const btn = $("nicheDiscoverBtn");
      const orig = btn.innerHTML;
      btn.disabled = true;
      btn.innerHTML = `<span class="animate-pulse">Đang tìm đối thủ...</span>`;
      $("aiDiscoverSummary")?.classList.add("hidden");
      try {
        const res = await apiFetch("/api/channels/discover", {
          method: "POST",
          body: JSON.stringify({ niche, max_results: 25 }),
        });
        renderDiscoveredCompetitors(
          res.channels || [],
          `Không tìm thấy kênh nào phù hợp với "${niche}". Thử từ khóa khác ngắn hơn.`
        );
      } catch (err) {
        toast(err.message, "error");
      } finally {
        btn.disabled = false;
        btn.innerHTML = orig;
        refreshIcons();
      }
    };

    $("nicheDiscoverBtn")?.addEventListener("click", runNicheDiscover);
    $("nicheDiscoverInput")?.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        runNicheDiscover();
      }
    });

    $("aiDiscoverCompetitorsBtn")?.addEventListener("click", async () => {
      const btn = $("aiDiscoverCompetitorsBtn");
      const orig = btn.innerHTML;
      btn.disabled = true;
      btn.innerHTML = `<span class="animate-pulse">AI đang đọc kênh &amp; tìm đối thủ...</span>`;
      try {
        const res = await apiFetch("/api/my-channel/ai-discover-competitors", {
          method: "POST",
          body: JSON.stringify({
            my_channel_id: state.activeMyChannelId || null,
            api_key: getStoredApiKey(),
            model_name: getStoredModel(),
          }),
        });
        const sumEl = $("aiDiscoverSummary");
        if (sumEl) {
          sumEl.classList.remove("hidden");
          sumEl.innerHTML = `
            <div><span class="font-semibold text-blue-300">Ngách AI nhận diện:</span> ${esc(res.niche_summary || "—")}</div>
            <div class="mt-1 text-xs text-slate-400">Từ khóa AI đã quét: ${(res.search_queries || []).map((q) => `<code class="px-1.5 py-0.5 rounded bg-[var(--bg-elevated)] text-slate-200 mr-1">${esc(q)}</code>`).join("")}</div>
          `;
        }
        renderDiscoveredCompetitors(
          res.channels || [],
          "AI chưa tìm thấy kênh đối thủ phù hợp. Bạn thử nhập thêm từ khóa thủ công ở ô bên cạnh nhé."
        );
        toast(`AI đã tìm thấy ${(res.channels || []).length} kênh đối thủ cùng ngách!`, "success");
      } catch (err) {
        toast(err.message, "error");
      } finally {
        btn.disabled = false;
        btn.innerHTML = orig;
        refreshIcons();
      }
    });

    $("runMyAiPlanBtn")?.addEventListener("click", () => runMyChannelAiOptimization(false));
    $("refreshMyAiPlanBtn")?.addEventListener("click", () => runMyChannelAiOptimization(true));

    $("exportMyPlanMdBtn")?.addEventListener("click", () => {
      if (!state.myAiPlanMd) return;
      const blob = new Blob([state.myAiPlanMd], { type: "text/markdown;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "ke-hoach-toi-uu-kenh-youtube.md";
      a.click();
      URL.revokeObjectURL(url);
    });

    // Tối ưu từng video bằng AI + Copy Mô tả / Tag nhanh
    $("view-my-channel")?.addEventListener("click", async (e) => {
      const optBtn = e.target.closest(".opt-my-vid-btn");
      if (optBtn) {
        optimizeSingleMyVideo(optBtn.dataset.optMyVid, optBtn.dataset.optMyTitle, false);
        return;
      }

      const refBtn = e.target.closest("#refreshSingleMyOptBtn");
      if (refBtn) {
        optimizeSingleMyVideo(refBtn.dataset.vid, refBtn.dataset.title, true);
        return;
      }

      if (e.target.closest("#closeSingleMyOptBtn")) {
        $("mySingleVideoOptBox")?.classList.add("hidden");
        return;
      }

      const copyBtn = e.target.closest(".copy-text-btn");
      if (copyBtn) {
        const text = copyBtn.dataset.copyText || "";
        if (!text) return;
        try {
          await navigator.clipboard.writeText(text);
          toast("Đã sao chép vào Clipboard!", "success");
        } catch (_) {
          toast("Trình duyệt chặn sao chép tự động.", "error");
        }
      }
    });
  }

  // ─── Khởi động ───────────────────────────────────────────────────────────────
  document.addEventListener("DOMContentLoaded", () => {
    const cleanAutofilledSearch = () => {
      const inp = $("filterSearchInput");
      if (!inp) return false;
      const val = (inp.value || "").trim();
      if (val.includes(".apps.googleusercontent.com") || val.startsWith("AIza")) {
        inp.value = "";
        $("clearSearchFilterBtn")?.classList.add("hidden");
        return true;
      }
      $("clearSearchFilterBtn")?.classList.toggle("hidden", !val);
      return false;
    };

    bindEvents();
    cleanAutofilledSearch();
    refreshIcons();
    loadOverview();
    loadGoogleAuthStatus();

    // Trình duyệt đôi khi tự điền sau DOMContentLoaded vài trăm ms
    setTimeout(() => {
      if (cleanAutofilledSearch()) {
        loadOverview();
      }
    }, 500);

    const params = new URLSearchParams(window.location.search);
    const targetView = params.get("view");
    const authOk = params.get("auth_ok");
    const authErr = params.get("auth_error");
    if (authOk) {
      toast("Đăng nhập Google & đồng bộ kênh YouTube thành công!", "success");
    } else if (authErr) {
      toast(authErr, "error");
    }
    if (targetView) {
      switchView(targetView);
      window.history.replaceState({}, document.title, window.location.pathname);
    }
  });
})();
