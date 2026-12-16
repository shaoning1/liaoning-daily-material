(() => {
  "use strict";

  const LIB_ROOT = new URL("../", window.location.href);
  const MANIFEST_URL = new URL("manifest.json", window.location.href);
  const MEMORY_LIMIT = 16;
  const STORAGE = {
    checklist: "ldrb-checklist-v1",
    dayCheckins: "ldrb-daycheckins-v1",
    memoryMode: "ldrb-memory-mode-v1",
  };

  const view = document.getElementById("view");
  const reader = document.getElementById("reader");
  const readerBody = document.getElementById("reader-body");
  const readerTitle = document.getElementById("reader-title");
  const readerClose = document.getElementById("reader-close");
  const headerSubtitle = document.getElementById("header-subtitle");
  const refreshBtn = document.getElementById("refresh-btn");
  const tabbar = document.getElementById("tabbar");
  const toast = document.getElementById("toast");

  const state = {
    manifest: null,
    checklist: loadJSON(STORAGE.checklist, {}),
    dayCheckins: loadJSON(STORAGE.dayCheckins, {}),
    memoryMode: loadJSON(STORAGE.memoryMode, false),
    activeTab: "today",
    appToday: todayStr(),
    calendarMonth: null,
    overlayOpen: false,
    overlayDoc: null,
    lanInfo: null,
  };

  /* ---------- 工具函数 ---------- */

  function todayStr(date = new Date()) {
    const y = date.getFullYear();
    const m = String(date.getMonth() + 1).padStart(2, "0");
    const d = String(date.getDate()).padStart(2, "0");
    return `${y}-${m}-${d}`;
  }

  function parseDateStr(dateStr) {
    const [y, m, d] = dateStr.split("-").map(Number);
    return new Date(y, m - 1, d);
  }

  function formatDate(dateStr, withWeekday = true) {
    if (!dateStr) return "";
    const date = parseDateStr(dateStr);
    const weekdays = ["周日", "周一", "周二", "周三", "周四", "周五", "周六"];
    const base = `${date.getFullYear()}年${date.getMonth() + 1}月${date.getDate()}日`;
    return withWeekday ? `${base} ${weekdays[date.getDay()]}` : base;
  }

  function loadJSON(key, fallback) {
    try {
      const raw = window.localStorage.getItem(key);
      return raw ? JSON.parse(raw) : fallback;
    } catch (error) {
      return fallback;
    }
  }

  function saveJSON(key, value) {
    try {
      window.localStorage.setItem(key, JSON.stringify(value));
    } catch (error) {
      console.warn("保存本机进度失败：", error);
    }
  }

  function escapeHTML(value) {
    return String(value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function hashString(value) {
    let hash = 5381;
    for (let index = 0; index < value.length; index += 1) {
      hash = ((hash << 5) + hash + value.charCodeAt(index)) >>> 0;
    }
    return hash.toString(36);
  }

  function showToast(message) {
    window.clearTimeout(showToast.timer);
    toast.textContent = message;
    toast.classList.add("show");
    showToast.timer = window.setTimeout(() => {
      toast.classList.remove("show");
    }, 2200);
  }

  function markdownUrl(path) {
    return new URL(path, LIB_ROOT);
  }

  function internalPathFromUrl(url) {
    let pathname = url.pathname;
    if (pathname.startsWith(LIB_ROOT.pathname)) {
      pathname = pathname.slice(LIB_ROOT.pathname.length);
    }
    return decodeURIComponent(pathname);
  }

  function getDailyDoc(dateStr) {
    if (!state.manifest) return null;
    return state.manifest.daily.find((item) => item.date === dateStr) || null;
  }

  function getTodayDoc() {
    if (!state.manifest || state.manifest.daily.length === 0) return null;
    return getDailyDoc(state.appToday) || state.manifest.daily[0];
  }

  function allDocs() {
    if (!state.manifest) return [];
    return [
      ...state.manifest.daily.map((item) => ({ ...item, type: "daily" })),
      ...state.manifest.categories.map((item) => ({ ...item, type: "category" })),
      ...state.manifest.weekly.map((item) => ({ ...item, type: "weekly" })),
      ...state.manifest.monthly.map((item) => ({ ...item, type: "monthly" })),
      ...state.manifest.guides.map((item) => ({ ...item, type: "guide" })),
    ];
  }

  function findDocByPath(path) {
    return allDocs().find((item) => item.path === path) || null;
  }

  function inferDocType(path) {
    if (path.startsWith("01_每日背诵卡/")) return "daily";
    if (path.startsWith("02_分类素材库/")) return "category";
    if (path.startsWith("03_每周汇总/")) return "weekly";
    if (path.startsWith("04_每月复盘/")) return "monthly";
    return "guide";
  }

  function docFromPath(path, fallbackTitle) {
    const found = findDocByPath(path);
    if (found) return found;
    const clean = path.split("/").pop() || path;
    const title = fallbackTitle || clean.replace(/\.md$/i, "").replace(/^\d+_/, "");
    return {
      path,
      title,
      type: inferDocType(path),
      date: path.match(/(\d{4}-\d{2}-\d{2})\.md$/)?.[1] || null,
    };
  }

  function memoryCounts(container) {
    const items = Array.from(
      container.querySelectorAll('.memory-item input[type="checkbox"]')
    );
    return {
      total: items.length,
      checked: items.filter((item) => item.checked).length,
    };
  }

  /* ---------- 数据加载 ---------- */

  async function fetchMarkdown(doc) {
    const response = await fetch(markdownUrl(doc.path), { cache: "no-store" });
    if (!response.ok) {
      throw new Error(`读取失败（${response.status}）：${doc.path}`);
    }
    return response.text();
  }

  async function loadManifestAndRender(showMessage = false) {
    try {
      const response = await fetch(MANIFEST_URL, { cache: "no-store" });
      if (!response.ok) {
        throw new Error(`manifest ${response.status}`);
      }
      state.manifest = await response.json();
      state.appToday = todayStr();
      if (!state.dayCheckins || typeof state.dayCheckins !== "object") {
        state.dayCheckins = {};
      }
      if (!state.checklist || typeof state.checklist !== "object") {
        state.checklist = {};
      }
      updateHeaderSubtitle();
      await loadLanInfo();
      if (!state.calendarMonth) {
        const monthKeys = state.manifest.daily.map((item) => item.date.slice(0, 7));
        const todayMonth = state.appToday.slice(0, 7);
        state.calendarMonth = monthKeys.includes(todayMonth)
          ? todayMonth
          : monthKeys[0] || todayMonth;
      }
      await renderActiveTab();
      if (showMessage) {
        showToast("已重新读取素材库");
      }
    } catch (error) {
      console.error(error);
      renderConnectError();
    }
  }

  async function loadLanInfo() {
    state.lanInfo = null;
    if (!["localhost", "127.0.0.1"].includes(window.location.hostname)) {
      return;
    }
    try {
      const response = await fetch(new URL("lan.json", window.location.href), {
        cache: "no-store",
      });
      if (!response.ok) return;
      const data = await response.json();
      if (Array.isArray(data.urls) && data.urls.length > 0 && window.qrcode) {
        state.lanInfo = data;
      }
    } catch (error) {
      console.warn("读取手机访问地址失败：", error);
    }
  }

  function updateHeaderSubtitle() {
    if (!state.manifest || !headerSubtitle) return;
    const daily = state.manifest.daily || [];
    if (daily.length === 0) {
      headerSubtitle.textContent =
        state.manifest.app?.tagline || "每天 5 个热点 · 8 条金句 · 3 个案例";
      return;
    }
    const updatedToday = daily.some((item) => item.date === state.appToday);
    headerSubtitle.textContent = updatedToday
      ? `已收录 ${daily.length} 天 · 今天已更新`
      : `已收录 ${daily.length} 天 · 最近 ${formatDate(daily[0].date, false)}`;
  }

  function renderConnectError() {
    view.innerHTML = "";
    const box = document.createElement("div");
    box.className = "error-box";
    const local = ["localhost", "127.0.0.1"].includes(window.location.hostname);
    box.innerHTML = local
      ? `
      <h2>还没有连接到手机版</h2>
      <p>请在电脑上双击素材库根目录的 <code>启动手机版.cmd</code>，等窗口显示“手机访问地址”后，再用手机打开它。</p>
      <p>如果已经启动，请点右上角的刷新按钮。直接双击 HTML 文件时，浏览器通常不允许读取素材文件。</p>
    `
      : `
      <h2>素材库暂时连接不上</h2>
      <p>请检查网络后，点右上角的刷新按钮重试。如果一直失败，可能是云端自动更新还在运行。</p>
    `;
    view.appendChild(box);
  }

  /* ---------- Markdown 渲染与增强 ---------- */

  function renderMarkdownToElement(text, body) {
    if (!window.marked || typeof window.marked.parse !== "function") {
      body.textContent = text;
      return;
    }
    body.innerHTML = window.marked.parse(text, {
      gfm: true,
      breaks: false,
    });
  }

  function wrapTables(root) {
    root.querySelectorAll("table").forEach((table) => {
      if (table.parentElement && table.parentElement.classList.contains("table-wrap")) {
        return;
      }
      const wrap = document.createElement("div");
      wrap.className = "table-wrap";
      table.parentNode.insertBefore(wrap, table);
      wrap.appendChild(table);
    });
  }

  function taskTextFor(li) {
    const clone = li.cloneNode(true);
    clone
      .querySelectorAll('input, button, ul, ol, .detail-toggle')
      .forEach((node) => node.remove());
    return clone.textContent.replace(/\s+/g, " ").trim();
  }

  function enhanceMarkdown(root, doc, options = {}) {
    wrapTables(root);
    resolveLinks(root, doc);

    const checkboxes = Array.from(root.querySelectorAll('input[type="checkbox"]'));
    checkboxes.forEach((input, index) => {
      const li = input.closest("li");
      if (!li) return;

      const parentList = li.parentElement;
      if (parentList && parentList.tagName === "UL") {
        parentList.classList.add("task-list");
      }
      li.classList.add("task-item");

      const isMemory =
        Boolean(options.daily) && index < (options.memoryLimit || MEMORY_LIMIT);
      if (isMemory) {
        li.classList.add("memory-item");
      }

      const topText = taskTextFor(li);
      const key = `${doc.path}|${index}|${hashString(topText)}`;
      input.dataset.key = key;
      input.removeAttribute("disabled");
      input.checked = Boolean(state.checklist[key]);
      li.classList.toggle("is-done", input.checked);

      const details = Array.from(li.children).find(
        (child) => child.tagName === "UL" || child.tagName === "OL"
      );
      if (details) {
        const detailButton = document.createElement("button");
        detailButton.type = "button";
        detailButton.className = "detail-toggle";
        detailButton.textContent = "展开解析";
        detailButton.addEventListener("click", (event) => {
          event.preventDefault();
          event.stopPropagation();
          const revealed = li.classList.toggle("revealed");
          detailButton.textContent = revealed ? "收起解析" : "展开解析";
        });
        li.appendChild(detailButton);
      }

      input.addEventListener("change", () => {
        if (input.checked) {
          state.checklist[key] = true;
        } else {
          delete state.checklist[key];
        }
        saveJSON(STORAGE.checklist, state.checklist);
        li.classList.toggle("is-done", input.checked);
        const dailyView = li.closest(".daily-view");
        if (dailyView) {
          updateDailyControls(dailyView, doc);
        }
      });
    });

    syncMemoryToggles();
  }

  function resolveLinks(root, doc) {
    const baseUrl = markdownUrl(doc.path);
    root.querySelectorAll("a[href]").forEach((anchor) => {
      const rawHref = anchor.getAttribute("href") || "";
      if (!rawHref || rawHref.startsWith("#")) return;
      if (/^(mailto:|tel:|javascript:)/i.test(rawHref)) return;

      let resolved;
      try {
        resolved = new URL(rawHref, baseUrl);
      } catch (error) {
        return;
      }

      if (resolved.origin !== LIB_ROOT.origin) {
        anchor.target = "_blank";
        anchor.rel = "noopener noreferrer";
        return;
      }

      anchor.href = resolved.href;
      if (!/\.md$/i.test(resolved.pathname)) return;

      const relPath = internalPathFromUrl(resolved);
      anchor.addEventListener("click", (event) => {
        event.preventDefault();
        const linkedDoc = docFromPath(relPath, anchor.textContent.trim());
        openReader(linkedDoc);
      });
    });
  }

  /* ---------- 每日卡视图 ---------- */

  function updateDailyControls(container, doc) {
    const counts = memoryCounts(container);
    const percent = counts.total > 0 ? Math.round((counts.checked / counts.total) * 100) : 0;
    const text = container.querySelector('[data-role="progress-text"]');
    const bar = container.querySelector('[data-role="progress-bar"]');
    if (text) {
      text.textContent = `${counts.checked} / ${counts.total}`;
    }
    if (bar) {
      bar.style.width = `${percent}%`;
    }

    const checkinBtn = container.querySelector('[data-role="checkin"]');
    if (checkinBtn) {
      const done = Boolean(state.dayCheckins[doc.date]);
      checkinBtn.classList.toggle("is-done", done);
      checkinBtn.textContent = done
        ? "已打卡 ✓"
        : doc.date === state.appToday
          ? "完成打卡"
          : "补打卡";
    }
  }

  async function renderDailyInto(container, doc, options = {}) {
    container.innerHTML = "";
    const wrap = document.createElement("div");
    wrap.className = "daily-view";
    wrap.dataset.date = doc.date || "";

    const controls = document.createElement("section");
    controls.className = "daily-controls";
    controls.innerHTML = `
      <div class="control-row">
        <div class="control-progress">
          <div class="control-label">
            <span>必背进度</span>
            <small data-role="progress-text">0 / 0</small>
          </div>
          <div class="progress"><div class="progress-bar" data-role="progress-bar"></div></div>
        </div>
        <button class="checkin-btn" type="button" data-role="checkin">完成打卡</button>
      </div>
      <div class="control-row memory-row">
        <label class="switch">
          <input type="checkbox" data-role="memory-toggle" aria-label="背诵模式" />
          <span></span>
        </label>
        <span>背诵模式</span>
        <span class="hint">遮住解析，先自己回忆</span>
      </div>
    `;

    const card = document.createElement("article");
    card.className = "markdown-card";
    const body = document.createElement("div");
    body.className = "markdown-body";
    card.appendChild(body);
    wrap.appendChild(controls);
    wrap.appendChild(card);
    container.appendChild(wrap);

    const text = await fetchMarkdown(doc);
    renderMarkdownToElement(text, body);
    enhanceMarkdown(body, doc, {
      daily: true,
      memoryLimit: MEMORY_LIMIT,
    });

    const memoryToggle = controls.querySelector('[data-role="memory-toggle"]');
    if (memoryToggle) {
      memoryToggle.checked = state.memoryMode;
      memoryToggle.addEventListener("change", () => {
        state.memoryMode = memoryToggle.checked;
        saveJSON(STORAGE.memoryMode, state.memoryMode);
        document.body.classList.toggle("memory-mode", state.memoryMode);
        syncMemoryToggles();
      });
    }

    const checkinBtn = controls.querySelector('[data-role="checkin"]');
    if (checkinBtn) {
      checkinBtn.addEventListener("click", () => {
        toggleDayCheckin(doc.date);
      });
    }

    updateDailyControls(wrap, doc);

    if (options.overlay) {
      readerTitle.textContent = doc.title || "每日背诵卡";
    }
  }

  function syncMemoryToggles() {
    document
      .querySelectorAll('[data-role="memory-toggle"]')
      .forEach((toggle) => {
        toggle.checked = state.memoryMode;
      });
    document.body.classList.toggle("memory-mode", state.memoryMode);
  }

  function toggleDayCheckin(dateStr) {
    if (!dateStr) return;
    const wasDone = Boolean(state.dayCheckins[dateStr]);
    if (wasDone) {
      delete state.dayCheckins[dateStr];
    } else {
      state.dayCheckins[dateStr] = Date.now();
    }
    saveJSON(STORAGE.dayCheckins, state.dayCheckins);
    syncDailyViews();
    if (state.activeTab === "calendar" && !state.overlayOpen) {
      renderCalendarTab();
    }
    showToast(wasDone ? "已取消打卡" : "打卡完成，明天继续");
  }

  function syncDailyViews() {
    document.querySelectorAll(".daily-view").forEach((dailyView) => {
      const doc = getDailyDoc(dailyView.dataset.date) || {
        date: dailyView.dataset.date,
      };
      updateDailyControls(dailyView, doc);
    });
  }

  function syncChecklistUI() {
    document
      .querySelectorAll('input[type="checkbox"][data-key]')
      .forEach((input) => {
        const checked = Boolean(state.checklist[input.dataset.key]);
        input.checked = checked;
        const li = input.closest("li");
        if (li) li.classList.toggle("is-done", checked);
      });
    syncDailyViews();
  }

  function createLanBanner() {
    if (!state.lanInfo || !state.lanInfo.urls || !state.lanInfo.urls.length) {
      return null;
    }
    const url = state.lanInfo.urls[0];
    const panel = document.createElement("section");
    panel.className = "lan-banner";
    panel.innerHTML = `
      <div class="lan-copy">
        <strong>手机扫码打开</strong>
        <small>手机与电脑连接同一 Wi-Fi</small>
        <code>${escapeHTML(url)}</code>
      </div>
      <div class="lan-qr" aria-label="手机访问二维码"></div>
    `;
    try {
      const qr = window.qrcode(0, "M");
      qr.addData(url);
      qr.make();
      panel.querySelector(".lan-qr").innerHTML = qr.createSvgTag({
        cellSize: 4,
        margin: 0,
        scalable: true,
      });
    } catch (error) {
      console.warn("生成二维码失败：", error);
    }
    return panel;
  }

  /* ---------- 页面：今日 ---------- */

  async function renderTodayTab() {
    view.innerHTML = "";
    const doc = getTodayDoc();
    if (!doc) {
      view.innerHTML =
        '<div class="empty-state">还没有每日卡。请确认素材库已更新，再点右上角刷新。</div>';
      return;
    }

    if (!getDailyDoc(state.appToday)) {
      const notice = document.createElement("div");
      notice.className = "notice";
      notice.textContent = "今天的素材还没有整理好，先看最近一张。";
      view.appendChild(notice);
    }

    const lanBanner = createLanBanner();
    if (lanBanner) {
      view.appendChild(lanBanner);
    }

    const topline = document.createElement("div");
    topline.className = "today-topline";
    topline.innerHTML = `
      <span class="pill">${doc.date === state.appToday ? "今天" : "最新"}</span>
      <span>${escapeHTML(formatDate(doc.date))}${doc.day ? ` · 第 ${doc.day} 天` : ""}</span>
    `;
    view.appendChild(topline);

    const host = document.createElement("div");
    view.appendChild(host);
    try {
      await renderDailyInto(host, doc, { overlay: false });
    } catch (error) {
      console.error(error);
      host.innerHTML = "";
      const box = document.createElement("div");
      box.className = "error-box";
      box.innerHTML = `<h2>读取失败</h2><p>${escapeHTML(
        error.message || "请稍后点右上角刷新重试"
      )}</p>`;
      host.appendChild(box);
    }
  }

  /* ---------- 页面：日历 ---------- */

  function computeStreak() {
    let cursor = state.appToday;
    if (!state.dayCheckins[cursor]) {
      const yesterday = new Date(parseDateStr(cursor).getTime() - 86400000);
      cursor = todayStr(yesterday);
    }
    let streak = 0;
    while (state.dayCheckins[cursor]) {
      streak += 1;
      const previous = new Date(parseDateStr(cursor).getTime() - 86400000);
      cursor = todayStr(previous);
    }
    return streak;
  }

  function renderCalendarTab() {
    if (!state.manifest) return;
    view.innerHTML = "";

    const months = Array.from(
      new Set(state.manifest.daily.map((item) => item.date.slice(0, 7)))
    ).sort();
    if (months.length === 0) {
      view.innerHTML = '<div class="empty-state">还没有可用的每日卡。</div>';
      return;
    }
    if (!state.calendarMonth || !months.includes(state.calendarMonth)) {
      const todayMonth = state.appToday.slice(0, 7);
      state.calendarMonth = months.includes(todayMonth)
        ? todayMonth
        : months[months.length - 1];
    }

    const weekdays = ["一", "二", "三", "四", "五", "六", "日"];
    const stats = document.createElement("div");
    stats.className = "stats-row";
    stats.innerHTML = `
      <div class="stat-card"><span class="num">${computeStreak()}</span><span class="label">连续打卡</span></div>
      <div class="stat-card"><span class="num">${Object.keys(state.dayCheckins).length}</span><span class="label">累计打卡</span></div>
      <div class="stat-card"><span class="num">${state.manifest.daily.length}</span><span class="label">已收录卡片</span></div>
    `;
    view.appendChild(stats);

    const calendarCard = document.createElement("section");
    calendarCard.className = "calendar-card";
    const monthIndex = months.indexOf(state.calendarMonth);
    calendarCard.innerHTML = `
      <div class="calendar-head">
        <h2>${state.calendarMonth.replace("-", " 年 ")} 月</h2>
        <div class="calendar-nav">
          <button class="icon-btn" type="button" data-calendar-nav="-1" ${
            monthIndex <= 0 ? "disabled" : ""
          } aria-label="上个月">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 18l-6-6 6-6"></path></svg>
          </button>
          <button class="icon-btn" type="button" data-calendar-nav="1" ${
            monthIndex >= months.length - 1 ? "disabled" : ""
          } aria-label="下个月">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 18l6-6-6-6"></path></svg>
          </button>
        </div>
      </div>
      <div class="calendar-weekdays">${weekdays
        .map((day) => `<span>${day}</span>`)
        .join("")}</div>
      <div class="calendar-grid" data-role="calendar-grid"></div>
      <div class="calendar-legend">
        <span class="legend-item"><span class="legend-dot"></span>有卡片</span>
        <span class="legend-item"><span class="legend-check">✓</span>已打卡</span>
        <span class="legend-item"><span class="cal-cell" style="width:14px;height:14px;border:1px solid #ecdcc4;border-radius:4px;display:inline-block"></span>可点击</span>
      </div>
    `;
    view.appendChild(calendarCard);

    const [year, month] = state.calendarMonth.split("-").map(Number);
    const firstDay = new Date(year, month - 1, 1);
    const startOffset = (firstDay.getDay() + 6) % 7;
    const daysInMonth = new Date(year, month, 0).getDate();
    const grid = calendarCard.querySelector('[data-role="calendar-grid"]');
    const dailyByDate = new Map(state.manifest.daily.map((item) => [item.date, item]));

    for (let blank = 0; blank < startOffset; blank += 1) {
      const blankCell = document.createElement("span");
      blankCell.className = "cal-cell";
      grid.appendChild(blankCell);
    }

    for (let dayNum = 1; dayNum <= daysInMonth; dayNum += 1) {
      const dateStr = `${year}-${String(month).padStart(2, "0")}-${String(
        dayNum
      ).padStart(2, "0")}`;
      const daily = dailyByDate.get(dateStr);
      const cell = document.createElement("button");
      cell.type = "button";
      cell.className = "cal-cell";
      if (daily) {
        const done = Boolean(state.dayCheckins[dateStr]);
        cell.classList.add("has-card");
        if (done) cell.classList.add("done");
        cell.dataset.date = dateStr;
        cell.innerHTML = `<span>${dayNum}</span>${
          done ? '<span class="cal-check">✓</span>' : '<span class="cal-dot"></span>'
        }`;
      } else {
        cell.disabled = true;
        cell.innerHTML = `<span>${dayNum}</span>`;
      }
      grid.appendChild(cell);
    }

    calendarCard.querySelectorAll("[data-calendar-nav]").forEach((button) => {
      button.addEventListener("click", () => {
        const delta = Number(button.dataset.calendarNav);
        const nextIndex = months.indexOf(state.calendarMonth) + delta;
        if (nextIndex >= 0 && nextIndex < months.length) {
          state.calendarMonth = months[nextIndex];
          renderCalendarTab();
        }
      });
    });

    grid.addEventListener("click", (event) => {
      const cell = event.target.closest(".cal-cell.has-card");
      if (!cell) return;
      const doc = getDailyDoc(cell.dataset.date);
      if (doc) openReader({ ...doc, type: "daily" });
    });
  }

  /* ---------- 页面：分类 ---------- */

  function categoryIcon(title) {
    return Array.from(title)[0] || "素";
  }

  function createCategoryCard(category) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "category-card";
    button.innerHTML = `
      <span class="category-icon">${escapeHTML(categoryIcon(category.title))}</span>
      <span class="category-main">
        <strong>${escapeHTML(category.title)}</strong>
        <small>${escapeHTML(category.desc || "")}</small>
      </span>
      <span class="category-arrow">›</span>
    `;
    button.addEventListener("click", () => {
      openReader({ ...category, type: "category" });
    });
    return button;
  }

  function renderCategoriesTab() {
    if (!state.manifest) return;
    view.innerHTML = "";
    const groups = [
      {
        title: "五大领域",
        subtitle: "政治 · 经济 · 文化 · 社会 · 生态",
        ids: ["politics", "economy", "culture", "society", "ecology"],
      },
      {
        title: "辽宁特色",
        subtitle: "把辽宁案例用得更准",
        ids: ["liaoning"],
      },
      {
        title: "专项库",
        subtitle: "金句、案例、时政、面试",
        ids: ["quotes", "cases", "facts", "interview"],
      },
    ];

    const categories = state.manifest.categories || [];
    for (const group of groups) {
      const items = group.ids
        .map((id) => categories.find((item) => item.id === id))
        .filter(Boolean);
      if (items.length === 0) continue;
      const heading = document.createElement("div");
      heading.className = "section-title";
      heading.innerHTML = `<h2>${escapeHTML(group.title)}</h2><span>${escapeHTML(
        group.subtitle
      )}</span>`;
      view.appendChild(heading);
      const list = document.createElement("div");
      list.className = "category-list";
      items.forEach((item) => list.appendChild(createCategoryCard(item)));
      view.appendChild(list);
    }
  }

  /* ---------- 页面：复盘 ---------- */

  function createReviewCard(item) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "review-card";
    button.innerHTML = `
      <span class="category-icon">${item.type === "monthly" ? "月" : "周"}</span>
      <span class="review-main">
        <strong>${escapeHTML(item.title)}</strong>
        <small>点击查看，适合周/月末滚动复习</small>
      </span>
      <span class="category-arrow">›</span>
    `;
    button.addEventListener("click", () => {
      openReader({ ...item });
    });
    return button;
  }

  function renderReviewTab() {
    if (!state.manifest) return;
    view.innerHTML = "";
    const weekly = state.manifest.weekly || [];
    const monthly = state.manifest.monthly || [];

    const weeklyTitle = document.createElement("div");
    weeklyTitle.className = "section-title";
    weeklyTitle.innerHTML = "<h2>每周汇总</h2><span>周日晚滚动复习</span>";
    view.appendChild(weeklyTitle);

    if (weekly.length === 0) {
      const empty = document.createElement("div");
      empty.className = "empty-state";
      empty.textContent = "还没有周汇总。";
      view.appendChild(empty);
    } else {
      const list = document.createElement("div");
      list.className = "review-list";
      weekly.forEach((item) =>
        list.appendChild(createReviewCard({ ...item, type: "weekly" }))
      );
      view.appendChild(list);
    }

    const monthlyTitle = document.createElement("div");
    monthlyTitle.className = "section-title";
    monthlyTitle.innerHTML = "<h2>每月复盘</h2><span>月末提炼高频主题</span>";
    view.appendChild(monthlyTitle);

    if (monthly.length === 0) {
      const empty = document.createElement("div");
      empty.className = "empty-state";
      empty.textContent = "还没有月度复盘。";
      view.appendChild(empty);
    } else {
      const list = document.createElement("div");
      list.className = "review-list";
      monthly.forEach((item) =>
        list.appendChild(createReviewCard({ ...item, type: "monthly" }))
      );
      view.appendChild(list);
    }
  }

  /* ---------- 页面：我的 ---------- */

  function renderMeTab() {
    if (!state.manifest) return;
    view.innerHTML = "";
    const local = ["localhost", "127.0.0.1"].includes(window.location.hostname);

    const stats = document.createElement("div");
    stats.className = "stats-row";
    stats.innerHTML = `
      <div class="stat-card"><span class="num">${computeStreak()}</span><span class="label">连续打卡</span></div>
      <div class="stat-card"><span class="num">${Object.keys(state.dayCheckins).length}</span><span class="label">累计打卡</span></div>
      <div class="stat-card"><span class="num">${state.manifest.daily.length}</span><span class="label">已收录卡片</span></div>
    `;
    view.appendChild(stats);

    const grid = document.createElement("div");
    grid.className = "me-grid";

    const dataPanel = document.createElement("section");
    dataPanel.className = "panel";
    dataPanel.innerHTML = '<h2>本机进度</h2>';
    const actions = document.createElement("div");
    actions.className = "action-list";

    const exportBtn = document.createElement("button");
    exportBtn.type = "button";
    exportBtn.className = "action-btn";
    exportBtn.innerHTML = '<span>导出打卡进度</span><span class="action-arrow">↓</span>';
    exportBtn.addEventListener("click", exportProgress);
    actions.appendChild(exportBtn);

    const importInput = document.createElement("input");
    importInput.type = "file";
    importInput.accept = "application/json,.json";
    importInput.className = "file-input";
    importInput.id = "import-progress-file";
    importInput.addEventListener("change", handleImportFile);
    dataPanel.appendChild(importInput);

    const importBtn = document.createElement("button");
    importBtn.type = "button";
    importBtn.className = "action-btn";
    importBtn.innerHTML = '<span>导入打卡进度</span><span class="action-arrow">↑</span>';
    importBtn.addEventListener("click", () => importInput.click());
    actions.appendChild(importBtn);

    const refreshBtn2 = document.createElement("button");
    refreshBtn2.type = "button";
    refreshBtn2.className = "action-btn";
    refreshBtn2.innerHTML = '<span>重新读取素材库</span><span class="action-arrow">↻</span>';
    refreshBtn2.addEventListener("click", () => loadManifestAndRender(true));
    actions.appendChild(refreshBtn2);

    dataPanel.appendChild(actions);

    const note = document.createElement("p");
    note.className = "small-text";
    note.textContent =
      "勾选和打卡记录只保存在当前手机浏览器。换手机、换浏览器或清理缓存前，建议先导出进度。";
    dataPanel.appendChild(note);
    grid.appendChild(dataPanel);

    const helpPanel = document.createElement("section");
    helpPanel.className = "panel";
    helpPanel.innerHTML = "<h2>使用帮助</h2>";

    const guide = (state.manifest.guides || []).find(
      (item) => item.path === "00_使用说明.md"
    );
    const guideBtn = document.createElement("button");
    guideBtn.type = "button";
    guideBtn.className = "action-btn";
    guideBtn.innerHTML = '<span>查看使用说明</span><span class="action-arrow">›</span>';
    guideBtn.addEventListener("click", () => {
      if (guide) openReader({ ...guide, type: "guide" });
    });
    helpPanel.appendChild(guideBtn);

    const installTip = document.createElement("div");
    installTip.className = "install-tip";
    installTip.innerHTML = `
      <strong>添加到主屏幕：</strong>
      iPhone 用 Safari 打开后：分享 → 添加到主屏幕；
      Android 用 Chrome 打开后：右上角菜单 → 添加到主屏幕。
      这样可以从桌面像 App 一样打开。
    `;
    helpPanel.appendChild(installTip);

    const access = document.createElement("p");
    access.style.marginTop = "10px";
    access.className = "small-text";
    access.textContent = local
      ? "手机版需要电脑上的本地服务保持运行，手机和电脑连接同一 Wi-Fi 时才能打开。"
      : "已发布到公网：手机随时可以打开，素材每天由云端定时任务自动更新。";
    helpPanel.appendChild(access);
    grid.appendChild(helpPanel);

    const aboutPanel = document.createElement("section");
    aboutPanel.className = "panel";
    aboutPanel.innerHTML = local
      ? `
      <h2>关于</h2>
      <p>内容来自辽宁日报数字报、辽望客户端和官方转载页。每天的核心体量是 5 个热点、8 条金句、3 个案例。</p>
      <p class="small-text">素材文件保存在电脑的本地文件夹，手机页面只负责读取和展示。更新每日卡后，重新打开或点刷新即可看到。</p>
    `
      : `
      <h2>关于</h2>
      <p>内容来自辽宁日报数字报、辽望客户端和官方转载页。每天的核心体量是 5 个热点、8 条金句、3 个案例。</p>
      <p class="small-text">素材保存在 GitHub 仓库，由云端定时任务自动更新；手机页面只负责读取和展示。每天刷新页面即可看到新内容。</p>
    `;
    grid.appendChild(aboutPanel);

    view.appendChild(grid);
  }

  function exportProgress() {
    const payload = {
      version: 1,
      exportedAt: new Date().toISOString(),
      checklist: state.checklist,
      dayCheckins: state.dayCheckins,
      memoryMode: state.memoryMode,
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], {
      type: "application/json;charset=utf-8",
    });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `辽报素材库-打卡数据-${state.appToday}.json`;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    showToast("已导出进度文件");
  }

  async function handleImportFile(event) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    try {
      const text = await file.text();
      const payload = JSON.parse(text);
      if (
        !payload ||
        typeof payload.checklist !== "object" ||
        typeof payload.dayCheckins !== "object"
      ) {
        throw new Error("文件格式不正确");
      }
      if (
        !window.confirm("导入会覆盖当前本机进度，确定继续吗？")
      ) {
        return;
      }
      state.checklist = payload.checklist || {};
      state.dayCheckins = payload.dayCheckins || {};
      state.memoryMode = Boolean(payload.memoryMode);
      saveJSON(STORAGE.checklist, state.checklist);
      saveJSON(STORAGE.dayCheckins, state.dayCheckins);
      saveJSON(STORAGE.memoryMode, state.memoryMode);
      syncMemoryToggles();
      syncChecklistUI();
      await renderActiveTab();
      showToast("进度已导入");
    } catch (error) {
      console.error(error);
      showToast("导入失败：请选择正确的进度文件");
    }
  }

  /* ---------- 阅读器 ---------- */

  async function renderMarkdownReader(container, doc) {
    container.innerHTML = "";
    const card = document.createElement("article");
    card.className = "markdown-card";
    const body = document.createElement("div");
    body.className = "markdown-body";
    card.appendChild(body);
    container.appendChild(card);

    const text = await fetchMarkdown(doc);
    renderMarkdownToElement(text, body);
    enhanceMarkdown(body, doc, {
      daily: false,
      memoryLimit: 0,
    });
  }

  async function openReader(doc) {
    if (!doc) return;
    const wasOpen = state.overlayOpen;
    state.overlayOpen = true;
    state.overlayDoc = doc;

    if (!wasOpen) {
      try {
        window.history.pushState({ ldrbReader: true }, "", window.location.href);
      } catch (error) {
        console.warn("无法写入历史记录：", error);
      }
    }

    reader.classList.remove("hidden");
    document.body.style.overflow = "hidden";
    readerTitle.textContent = doc.title || "阅读";
    readerBody.innerHTML = "";
    readerBody.scrollTop = 0;

    try {
      if (doc.type === "daily") {
        await renderDailyInto(readerBody, doc, { overlay: true });
      } else {
        await renderMarkdownReader(readerBody, doc);
      }
    } catch (error) {
      console.error(error);
      readerBody.innerHTML = "";
      const box = document.createElement("div");
      box.className = "error-box";
      box.innerHTML = `<h2>读取失败</h2><p>${escapeHTML(
        error.message || "请稍后重试"
      )}</p>`;
      readerBody.appendChild(box);
    }
  }

  function closeReader(fromPopState = false) {
    if (!state.overlayOpen) return;
    state.overlayOpen = false;
    state.overlayDoc = null;
    reader.classList.add("hidden");
    readerBody.innerHTML = "";
    document.body.style.overflow = "";
    syncMemoryToggles();
    syncChecklistUI();
    if (state.activeTab === "calendar") {
      renderCalendarTab();
    }
    if (!fromPopState) {
      try {
        if (window.history.state && window.history.state.ldrbReader) {
          window.history.back();
        }
      } catch (error) {
        console.warn(error);
      }
    }
  }

  /* ---------- 标签与启动 ---------- */

  function updateTabbar() {
    tabbar.querySelectorAll(".tab").forEach((tab) => {
      tab.classList.toggle("active", tab.dataset.tab === state.activeTab);
    });
  }

  async function renderActiveTab() {
    if (!state.manifest) return;
    updateTabbar();
    if (state.activeTab === "today") {
      await renderTodayTab();
    } else if (state.activeTab === "calendar") {
      renderCalendarTab();
    } else if (state.activeTab === "categories") {
      renderCategoriesTab();
    } else if (state.activeTab === "review") {
      renderReviewTab();
    } else {
      renderMeTab();
    }
  }

  function init() {
    document.body.classList.toggle("memory-mode", state.memoryMode);
    updateTabbar();

    tabbar.addEventListener("click", (event) => {
      const tab = event.target.closest(".tab");
      if (!tab) return;
      const nextTab = tab.dataset.tab;
      if (!nextTab || nextTab === state.activeTab) {
        window.scrollTo({ top: 0, behavior: "smooth" });
        return;
      }
      state.activeTab = nextTab;
      updateTabbar();
      renderActiveTab();
      window.scrollTo({ top: 0, behavior: "auto" });
    });

    refreshBtn.addEventListener("click", () => {
      loadManifestAndRender(true);
    });

    readerClose.addEventListener("click", () => closeReader(false));

    window.addEventListener("popstate", () => {
      if (state.overlayOpen) {
        closeReader(true);
      }
    });

    document.addEventListener("visibilitychange", () => {
      if (!document.hidden && !state.overlayOpen) {
        const nextToday = todayStr();
        if (nextToday !== state.appToday) {
          state.appToday = nextToday;
          loadManifestAndRender(false);
        }
      }
    });

    loadManifestAndRender(false);
  }

  init();
})();
