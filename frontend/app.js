const state = {
  view: "dashboard",
  activeChatId: null,
  pendingImageB64: "",
  pendingImageName: "",
  dealStatus: "ALL",
  itemStatus: "APPROVED",
  reviewRating: 0,
  pollTimer: null,
  autoSimTimer: null,
  lastAlertsCount: null,
  soundAlerts: true,
  automationCache: null,
  warehouseShelves: [],
  itemsList: [],
  whSearchTimer: null,
  lastDashDeals: null,
  isDemo: false,
  theme: "obsidian",
  perfMode: "auto",
  effectivePerf: "full",
  snowEnabled: false,
  cmdPaletteIdx: 0,
  cmdPaletteItems: [],
  lastOvSig: "",
  bootDone: false,
  lanLocked: false,
  networkInfo: null,
  activePlatform: "playerok",
  loginPlatform: "playerok",
  mpModalTab: "playerok",
  marketplaces: {
    playerok: { id: "playerok", name: "Playerok", mode: "off", connected: false, paused: false, capabilities: { bump: true, restore: true, withdraw: true, chat_images: true, market_check: true } },
    funpay: { id: "funpay", name: "Funpay", mode: "off", connected: false, paused: false, capabilities: { bump: true, restore: true, withdraw: false, chat_images: false, market_check: true } },
    ggsel: { id: "ggsel", name: "GGSEL", mode: "off", connected: false, paused: false, capabilities: { bump: false, restore: true, withdraw: false, chat_images: false, market_check: true } },
  },
  prevKpis: {},
  lastLogsSig: "",
  lastAccSig: "",
  lastSparkSig: "",
  sparkHistory: [0, 0, 0, 0, 0, 0, 0, 0],
  onboarding: { welcome_done: true, tour_done: true, completed_quests: [], quests_hidden: false },
  activeQuestId: null,
  activeQuestStep: 0,
  activeQuestFinished: false,
  welcomeSlide: 0,
  tourIndex: -1,
};

const PLATFORM_NAMES = {
  playerok: "Playerok",
  funpay: "Funpay",
  ggsel: "GGSEL",
};

const PRACTICE_QUESTS = [
  {
    id: "load_stock",
    tag: "Склад · 3 шага",
    title: "Загрузить склад и проверить защиту от дублей",
    whySummary: "Чтобы бот сам выдавал ключи и аккаунты 24/7 и никогда не отправил один ключ двум покупателям.",
    doneSummary: "Отлично! Теперь вы знаете, как пачкой загружать товары, как бот сам сортирует их по полкам и блокирует дубли.",
    steps: [
      {
        view: "warehouse",
        target: "#btn-wh-demo-fill",
        doText: "Нажмите «Вставить пример» в блоке «Приёмка товара» (или введите свои строки ниже).",
        whyText: "В примере смешаны ключи XXXX-XXXX, аккаунты login:pass, гифт-ссылка и промокод — так вы увидите, как бот разбирает разнородный список за секунду.",
        trigger: "wh:fill",
      },
      {
        view: "warehouse",
        target: "#wh-ingest-form button[type='submit']",
        doText: "Нажмите кнопку «Принять на склад».",
        whyText: "Бот автоматически определит формат каждой строки и разложит их по нужным полкам («Ключи», «Аккаунты», «Гифты», «Коды») без ручной сортировки.",
        trigger: "wh:ingest_added",
      },
      {
        view: "warehouse",
        target: "#btn-wh-demo-fill",
        doText: "Проверьте анти-дубль: снова нажмите «Вставить пример» и «Принять на склад».",
        whyText: "Бот сравнит строки со складом и журналом прошлых выдач и отклонит все дубли — вы никогда случайно не продадите использованный ключ повторно.",
        trigger: "wh:ingest_dupes",
      },
    ],
  },
  {
    id: "setup_cost_tpl",
    tag: "Прибыль · 3 шага",
    title: "Настроить себестоимость и шаблон выдачи",
    whySummary: "Чтобы видеть реальную чистую прибыль и ROI %, а покупателям отправлять красивое сообщение с их ником.",
    doneSummary: "Готово! Теперь все будущие выдачи с этой полки будут учитывать себестоимость в отчёте ROI и уходить по вашему шаблону.",
    steps: [
      {
        view: "warehouse",
        target: "#wh-shelves-grid .shelf-card button",
        doText: "В разделе «Склад» нажмите «Цена и шаблон» на карточке любой полки.",
        whyText: "У каждой категории товаров своя закупочная цена и своя инструкция активации — они задаются индивидуально для каждой полки.",
        trigger: "wh:shelf_open",
      },
      {
        view: "warehouse",
        target: "#m-sh-cost",
        doText: "Впишите «Себестоимость 1 шт.» больше нуля (например, 150) и при желании свой «Шаблон выдачи».",
        whyText: "Себестоимость вычитается из выручки для расчёта чистой прибыли и ROI %, а переменные {buyer} и {payload} подставятся в чат автоматически.",
        trigger: "wh:shelf_cost_filled",
      },
      {
        view: "warehouse",
        target: "#m-sh-save",
        doText: "Нажмите «Сохранить полку».",
        whyText: "Настройки сразу вступают в силу для всех новых оплаченных заказов с этой полки.",
        trigger: "wh:shelf_saved",
      },
    ],
  },
  {
    id: "sim_or_deal",
    tag: "Автовыдача · 3 шага",
    title: "Провести автоматическую сделку в симуляторе",
    whySummary: "Чтобы лично проверить весь цикл продажи от оплаты до выдачи и расчёта прибыли до подключения реального аккаунта.",
    doneSummary: "Супер! Вы прошли полный путь сделки: оплата → автовыдача со склада → контроль в сделках → пересчёт прибыли в отчёте.",
    steps: [
      {
        view: "dashboard",
        target: "#demo-sim-bar button[onclick*='deal']",
        doText: "На «Мониторе» нажмите «+ Сделка» в панели «Симулятор демо-режима».",
        whyText: "Симулятор создаст тестовую оплату, а бот сам подберёт подходящую полку, спишет товар, отправит его покупателю и обновит график активности.",
        trigger: "sim:deal",
      },
      {
        view: "deals",
        target: ".nav-item[data-view='deals']",
        doText: "Перейдите в раздел «Сделки» в левом меню.",
        whyText: "Здесь хранятся все заказы со статусами оплаты и выдачи: можно вручную подтвердить сделку, открыть чат или оформить возврат/жалобу.",
        trigger: "view:deals",
      },
      {
        view: "reviews",
        target: ".nav-item[data-view='reviews']",
        doText: "Перейдите в раздел «Отзывы и прибыль».",
        whyText: "В таблице «Продажи и чистая прибыль» видно реальный заработок за вычетом себестоимости со склада и процент ROI за сутки, неделю, месяц и всё время.",
        trigger: "view:reviews",
      },
    ],
  },
  {
    id: "market_spy",
    tag: "Продажи · 3 шага",
    title: "Сравнить цены с конкурентами и обойти их",
    whySummary: "Чтобы не терять покупателей из-за цены выше рынка на 10–30 ₽ и быстро ставить самую выгодную цену.",
    doneSummary: "Отлично! Теперь вы умеете проверять рынок по любому лоту и обновлять цену под конкурентов в один клик.",
    steps: [
      {
        view: "items",
        target: ".nav-item[data-view='items']",
        doText: "Откройте раздел «Товары и рынок» в левом меню.",
        whyText: "Здесь собраны ваши активные, проданные и истёкшие лоты с просмотрами, приоритетом и кнопками быстрого поднятия.",
        trigger: "view:items",
      },
      {
        view: "items",
        target: "#items-tbody .btn-accent",
        doText: "Нажмите кнопку «Рынок» в строке любого активного товара.",
        whyText: "Анализатор покажет цены конкурентов, вашу позицию в выдаче (#1, #2, #3), минимальную/среднюю цену и предложит цену на 1 ₽ ниже лидера.",
        trigger: "market:open",
      },
      {
        view: "items",
        target: "#m-apply-rec",
        doText: "Нажмите «Применить рекомендованную цену» в открывшемся окне.",
        whyText: "Цена обновится мгновенно без ручного редактирования — ваш лот поднимется выше конкурентов и соберёт больше заказов.",
        trigger: "market:apply",
      },
    ],
  },
  {
    id: "auto_rules",
    tag: "Автоматизация · 2 шага",
    title: "Включить фоновую автоматизацию продаж",
    whySummary: "Чтобы бот сам поднимал лоты, восстанавливал проданные позиции и отвечал покупателям в нерабочее время.",
    doneSummary: "Готово! Движок автоматизации сразу подхватил ваши настройки и будет применять их в фоне.",
    steps: [
      {
        view: "automation",
        target: ".nav-item[data-view='automation']",
        doText: "Откройте раздел «Автоматизация» в левом меню.",
        whyText: "В одном месте собраны тумблеры автоподнятия, автовосстановления, автовывода, чёрного списка, ночного графика и !команд.",
        trigger: "view:automation",
      },
      {
        view: "automation",
        target: "#btn-save-toggles",
        doText: "Включите или измените нужные переключатели в «Основных настройках» и нажмите «Сохранить настройки».",
        whyText: "После сохранения планировщик сразу начнёт выполнять выбранные действия по расписанию без перезапуска приложения.",
        trigger: "auto:save",
      },
    ],
  },
  {
    id: "diag_backup",
    tag: "Надёжность · 3 шага",
    title: "Проверить систему и сохранить резервную копию",
    whySummary: "Чтобы перед реальными продажами убедиться в исправности папок/склада и иметь безопасный бэкап всех правил.",
    doneSummary: "Система проверена, бэкап сохранён! Файл .json не содержит секретных cookie — им удобно переносить настройки на другой ПК.",
    steps: [
      {
        view: "profile",
        target: ".nav-item[data-view='profile']",
        doText: "Перейдите в раздел «Профиль и система».",
        whyText: "Здесь находятся вывод средств, переключение стиля интерфейса, диагностика, бэкапы и подключённые плагины.",
        trigger: "view:profile",
      },
      {
        view: "profile",
        target: "#btn-run-diag",
        doText: "Нажмите «Проверить систему» в блоке «Диагностика и резервные копии».",
        whyText: "Диагностика проверит права записи в папки данных, целостность конфигов и состояние склада — вы заранее увидите любую проблему.",
        trigger: "sys:diag",
      },
      {
        view: "profile",
        target: "#btn-export-backup",
        doText: "Нажмите «Скачать копию».",
        whyText: "Сохранится резервная копия всех полок склада, шаблонов, ЧС и правил автоматизации (без секретных токенов и cookie).",
        trigger: "sys:backup",
      },
    ],
  },
];

const THEME_ALIASES = {
  raycast: "obsidian",
  binance: "terminal",
  apple: "light",
  supabase: "emerald",
  arctic: "winter",
  ny: "winter",
  newyear: "winter",
};

const THEME_META = {
  obsidian: { label: "Обсидиан", color: "#07080a" },
  terminal: { label: "Терминал", color: "#0b0e11" },
  light: { label: "Светлая", color: "#f5f5f7" },
  emerald: { label: "Изумруд", color: "#111111" },
  winter: { label: "Арктика", color: "#060b14" },
};

const VIEW_TITLES = {
  dashboard: "Монитор",
  warehouse: "Склад",
  chats: "Чаты",
  deals: "Сделки",
  items: "Товары и рынок",
  reviews: "Отзывы и прибыль",
  automation: "Автоматизация",
  profile: "Профиль и система",
};

function resolveEffectivePerf(mode) {
  if (mode === "lite" || mode === "full") return mode;
  try {
    const lowCores = typeof navigator.hardwareConcurrency === "number" && navigator.hardwareConcurrency <= 2;
    const lowMem = typeof navigator.deviceMemory === "number" && navigator.deviceMemory <= 2;
    const reduced = typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    return lowCores || lowMem || reduced ? "lite" : "full";
  } catch (e) {
    return "full";
  }
}

function applyPerfMode(mode, persist = false) {
  const m = mode === "lite" || mode === "full" || mode === "auto" ? mode : "auto";
  const eff = resolveEffectivePerf(m);
  state.perfMode = m;
  state.effectivePerf = eff;
  document.documentElement.dataset.perf = eff;
  try {
    localStorage.setItem("pw_perf_mode", m);
  } catch (e) {}
  document.querySelectorAll("[data-set-perf]").forEach((b) => {
    b.classList.toggle("active", b.dataset.setPerf === m);
  });
  const hint = document.getElementById("perf-mode-hint");
  if (hint) {
    if (m === "auto") {
      hint.textContent = eff === "lite"
        ? "Авто: выбран лёгкий режим (слабое устройство или reduced motion)"
        : "Авто: включены плавные анимации и эффекты стекла";
    } else if (m === "lite") {
      hint.textContent = "Лёгкий режим: blur, фоновый шум и бесконечные анимации отключены";
    } else {
      hint.textContent = "Полный режим: все визуальные эффекты и переходы активны";
    }
  }
  if (persist) {
    api("/api/ui/perf", { method: "POST", body: JSON.stringify({ perf_mode: m }) }).catch(() => {});
  }
}

function applySnowMode(enabled, persist = false) {
  const on = Boolean(enabled);
  state.snowEnabled = on;
  document.documentElement.dataset.snow = on ? "on" : "off";
  const chk = document.getElementById("tg-snow-mode");
  if (chk) chk.checked = on;
  try {
    localStorage.setItem("pw_snow", on ? "1" : "0");
  } catch (e) {}
  if (persist) {
    api("/api/ui/snow", { method: "POST", body: JSON.stringify({ snow_enabled: on }) }).catch(() => {});
  }
}

function applyTheme(theme, persist = false) {
  const mapped = THEME_ALIASES[theme] || theme;
  const key = THEME_META[mapped] ? mapped : "obsidian";
  state.theme = key;
  document.documentElement.dataset.theme = key;
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.setAttribute("content", THEME_META[key].color);
  try {
    localStorage.setItem("pw_theme", key);
  } catch (e) {}
  document.querySelectorAll("[data-set-theme]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.setTheme === key);
  });
  if (persist && key === "winter" && !state.snowEnabled && state.effectivePerf !== "lite") {
    applySnowMode(true, true);
  }
  if (persist) {
    api("/api/ui/theme", { method: "POST", body: JSON.stringify({ theme: key }) }).catch(() => {});
  }
}

function handleLanAuthRequired() {
  state.lanLocked = true;
  stopKeepalive();
  if (state.pollTimer) {
    clearInterval(state.pollTimer);
    state.pollTimer = null;
  }
  const backdrop = document.getElementById("lan-pin-backdrop");
  if (backdrop && backdrop.classList.contains("hidden")) {
    backdrop.classList.remove("hidden");
    const errEl = document.getElementById("lan-pin-error");
    if (errEl) errEl.classList.add("hidden");
    const inp = document.getElementById("lan-pin-input");
    if (inp) {
      inp.value = "";
      setTimeout(() => inp.focus(), 60);
    }
  }
}

async function api(path, options = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  let data = {};
  try {
    data = await res.json();
  } catch (e) {
    data = {};
  }
  if (res.status === 401 && data.lan_auth_required === true) {
    handleLanAuthRequired();
    const err = new Error(data.error || "Требуется PIN-код");
    err.lanAuthRequired = true;
    throw err;
  }
  if (!res.ok || data.error) {
    throw new Error(data.error || `HTTP ${res.status}`);
  }
  return data;
}

function toast(msg, isError = false) {
  const box = document.getElementById("toast-container");
  if (!box) return;
  const el = document.createElement("div");
  el.className = `toast ${isError ? "err" : ""}`;
  el.textContent = msg;
  box.appendChild(el);
  setTimeout(() => {
    el.classList.add("is-leaving");
    setTimeout(() => el.remove(), 200);
  }, 3600);
}

async function withLoading(btnOrSel, fn) {
  const btn = typeof btnOrSel === "string" ? document.querySelector(btnOrSel) : btnOrSel;
  if (btn) {
    btn.classList.add("is-loading");
    btn.disabled = true;
  }
  try {
    return await fn();
  } finally {
    if (btn) {
      btn.classList.remove("is-loading");
      btn.disabled = false;
    }
  }
}

function flashKpi(id, nextVal) {
  const el = document.getElementById(id);
  if (!el) return;
  const strVal = String(nextVal);
  const prev = state.prevKpis[id];
  el.textContent = strVal;
  if (prev !== undefined && prev !== strVal && state.effectivePerf !== "lite") {
    const card = el.closest(".kpi-card");
    if (card) {
      card.classList.remove("kpi-flash");
      void card.offsetWidth;
      card.classList.add("kpi-flash");
    }
  }
  state.prevKpis[id] = strVal;
}

function playAlertChime() {
  try {
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (!Ctx) return;
    const ctx = new Ctx();
    const now = ctx.currentTime;
    [587.33, 880].forEach((freq, i) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.setValueAtTime(freq, now + i * 0.1);
      gain.gain.setValueAtTime(0.08, now + i * 0.1);
      gain.gain.exponentialRampToValueAtTime(0.001, now + i * 0.1 + 0.18);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(now + i * 0.1);
      osc.stop(now + i * 0.1 + 0.19);
    });
  } catch (e) {}
}

function escapeHtml(s) {
  return String(s ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function icon(name) {
  return `<svg class="i" aria-hidden="true"><use href="#i-${name}" /></svg>`;
}

function openModal(title, html, onReady) {
  document.getElementById("modal-title").textContent = title;
  document.getElementById("modal-body").innerHTML = html;
  document.getElementById("modal-backdrop").classList.remove("hidden");
  if (onReady) onReady();
}

function closeModal() {
  document.getElementById("modal-backdrop").classList.add("hidden");
  document.getElementById("modal-body").innerHTML = "";
}

function getActiveCapabilities() {
  return state.marketplaces[state.activePlatform]?.capabilities || {
    bump: state.activePlatform !== "ggsel",
    restore: true,
    withdraw: state.activePlatform === "playerok",
    chat_images: state.activePlatform === "playerok",
    market_check: true,
  };
}

function updateMarketplacesState(list, activePlatform) {
  if (Array.isArray(list)) {
    list.forEach((m) => {
      if (m && m.id) {
        state.marketplaces[m.id] = { ...(state.marketplaces[m.id] || {}), ...m };
      }
    });
  }
  if (activePlatform && PLATFORM_NAMES[activePlatform]) {
    state.activePlatform = activePlatform;
  }
  syncMarketplaceUI();
}

function syncMarketplaceUI() {
  const active = state.activePlatform || "playerok";
  const caps = getActiveCapabilities();

  // Shell switchers (Topbar + Mobile Drawer)
  document.querySelectorAll("#mp-switcher-top .mp-pill, #sidebar-drawer .mp-pill").forEach((b) => {
    b.classList.toggle("active", b.dataset.mp === active);
  });
  // Login switcher
  document.querySelectorAll(".mp-switcher--login .mp-pill").forEach((b) => {
    b.classList.toggle("active", b.dataset.mp === state.loginPlatform);
  });

  // Status dots across the page
  document.querySelectorAll("[data-mp-dot]").forEach((dot) => {
    const p = dot.dataset.mpDot;
    const info = state.marketplaces[p];
    const mode = info?.connected ? (info.mode === "live" ? "live" : "demo") : "off";
    dot.className = `mp-dot mp-dot--${mode}`;
  });

  // Mobile compact pill
  const mLabel = document.getElementById("mobile-mp-label");
  const mDot = document.getElementById("mobile-mp-dot");
  if (mLabel) mLabel.textContent = PLATFORM_NAMES[active] || active;
  if (mDot) {
    const info = state.marketplaces[active];
    const mode = info?.connected ? (info.mode === "live" ? "live" : "demo") : "off";
    mDot.className = `mp-dot mp-dot--${mode}`;
  }

  // Login screen fields
  ["playerok", "funpay", "ggsel"].forEach((p) => {
    const blk = document.getElementById(`login-fields-${p}`);
    if (blk) blk.classList.toggle("hidden", state.loginPlatform !== p);
  });
  const divLbl = document.getElementById("login-divider-label");
  if (divLbl) divLbl.textContent = `или свой аккаунт ${PLATFORM_NAMES[state.loginPlatform] || ""}`;

  // Capability hints on active shell actions
  const bumpBtn = document.getElementById("btn-bump-now");
  if (bumpBtn) {
    bumpBtn.disabled = caps.bump === false;
    bumpBtn.title = caps.bump === false ? `${PLATFORM_NAMES[active]} не поддерживает ручное поднятие лотов` : "";
  }
  const restoreBtn = document.getElementById("btn-restore-now");
  if (restoreBtn) {
    restoreBtn.disabled = caps.restore === false;
    restoreBtn.title = caps.restore === false ? "Не поддерживается для этой площадки" : "";
  }
  const wdBtn = document.getElementById("btn-withdraw-now");
  if (wdBtn) {
    wdBtn.disabled = caps.withdraw === false;
    wdBtn.title = caps.withdraw === false ? `Вывод средств на ${PLATFORM_NAMES[active]} выполняется в кабинете площадки` : "";
  }
  const chatFileLbl = document.getElementById("chat-file-input")?.closest("label");
  if (chatFileLbl) {
    const noImg = caps.chat_images === false;
    chatFileLbl.style.opacity = noImg ? "0.45" : "";
    chatFileLbl.title = noImg ? `Отправка изображений не поддерживается в API ${PLATFORM_NAMES[active]}` : "Прикрепить изображение";
  }

  renderMpModalStatus();
}

function updateNetworkBanner(net) {
  if (!net) return;
  state.networkInfo = net;
  const active = Boolean(net.lan_active);
  const banner = document.getElementById("lan-active-banner");
  if (banner) banner.classList.toggle("hidden", !active);
  const lanDot = document.getElementById("desktop-lan-dot");
  if (lanDot) lanDot.classList.toggle("hidden", !active);
  const desktopQrBtn = document.getElementById("btn-desktop-qr");
  if (desktopQrBtn) desktopQrBtn.classList.toggle("is-lan-on", active);
  const modalRow = document.getElementById("lan-modal-shutdown-row");
  if (modalRow) modalRow.classList.toggle("hidden", !active);
  const profSum = document.getElementById("profile-lan-summary");
  if (profSum) {
    profSum.textContent = active
      ? `Доступ по Wi-Fi включён (порт ${net.port || "—"})`
      : "Локальный режим (127.0.0.1)";
  }
}

async function selectPlatform(platform) {
  if (!PLATFORM_NAMES[platform]) return;
  try {
    const r = await api("/api/marketplaces/select", {
      method: "POST",
      body: JSON.stringify({ platform }),
    });
    updateMarketplacesState(r.marketplaces, r.active_platform || platform);
    state.activeChatId = null;
    state.lastAlertsCount = null;
    state.lastAccSig = "";
    state.lastLogsSig = "";
    document.getElementById("view-chats")?.classList.remove("chat-open");
    await loadDashboard(true);
    if (state.view === "warehouse") loadWarehouse();
    if (state.view === "chats") loadChats();
    if (state.view === "deals") loadDeals();
    if (state.view === "items") loadItems();
    if (state.view === "reviews") loadReviewsAndStats();
    if (state.view === "automation") loadAutomation();
    if (state.view === "profile") loadProfileAndModules();
    toast(`Площадка: ${PLATFORM_NAMES[platform]}`);
  } catch (e) {
    toast(e.message, true);
  }
}

function openMpModal(tab = null) {
  state.mpModalTab = tab || state.activePlatform || "playerok";
  renderMpModalStatus();
  document.getElementById("mp-connect-backdrop").classList.remove("hidden");
}

function closeMpModal() {
  document.getElementById("mp-connect-backdrop").classList.add("hidden");
}

function renderMpModalStatus() {
  const tab = state.mpModalTab || "playerok";
  document.querySelectorAll("#mp-modal-tabs .mp-tab").forEach((b) => {
    b.classList.toggle("active", b.dataset.mpTab === tab);
  });
  ["playerok", "funpay", "ggsel"].forEach((p) => {
    const el = document.getElementById(`mp-fields-${p}`);
    if (el) el.classList.toggle("hidden", p !== tab);
  });
  const info = state.marketplaces[tab] || {};
  const titleEl = document.getElementById("mp-tab-status-title");
  const subEl = document.getElementById("mp-tab-status-sub");
  const discBtn = document.getElementById("btn-mp-disconnect");
  if (titleEl) titleEl.textContent = PLATFORM_NAMES[tab] || tab;
  if (subEl) {
    if (info.connected) {
      const uname = info.account?.username ? `@${info.account.username} · ` : "";
      subEl.textContent = `${uname}${info.mode === "live" ? "Live-аккаунт" : "Демо-песочница"}`;
    } else {
      subEl.textContent = info.error ? `Ошибка: ${info.error}` : "Не подключено";
    }
  }
  if (discBtn) discBtn.classList.toggle("hidden", !info.connected);
}

async function loadNetworkInfo() {
  try {
    const info = await api("/api/network/info");
    updateNetworkBanner(info);
    const togEn = document.getElementById("lan-toggle-enabled");
    const togPin = document.getElementById("lan-toggle-pin");
    const pinDisp = document.getElementById("lan-pin-display");
    const qrBox = document.getElementById("lan-qr-svg");
    const qrCap = document.getElementById("lan-qr-caption");
    const urlsList = document.getElementById("lan-urls-list");

    if (togEn) togEn.checked = Boolean(info.lan_enabled);
    if (togPin) togPin.checked = Boolean(info.require_pin ?? true);
    if (pinDisp) pinDisp.textContent = info.pin || "------";
    if (qrBox) {
      qrBox.innerHTML = info.qr_svg || `<span class="muted-sm">QR недоступен</span>`;
    }
    if (qrCap) {
      qrCap.textContent = info.lan_active
        ? "Наведите камеру телефона для быстрого входа"
        : "Включите доступ по Wi-Fi выше, чтобы открыть с телефона";
    }
    if (urlsList) {
      const urls = Array.isArray(info.urls) ? info.urls : [];
      if (!urls.length) {
        urlsList.innerHTML = `<div class="muted-sm">Сейчас активен только локальный адрес 127.0.0.1</div>`;
      } else {
        urlsList.innerHTML = urls
          .map(
            (u) => `<div class="ad-rule"><span class="mono-sm" style="word-break:break-all">${escapeHtml(u)}</span><button type="button" class="btn btn-secondary btn-xs" data-copy-url="${escapeHtml(u)}">${icon("copy")}</button></div>`
          )
          .join("");
      }
    }
  } catch (e) {
    if (!e.lanAuthRequired) toast(e.message, true);
  }
}

function openQrModal() {
  document.getElementById("lan-qr-backdrop").classList.remove("hidden");
  loadNetworkInfo();
}

function closeQrModal() {
  document.getElementById("lan-qr-backdrop").classList.add("hidden");
}

window.copyText = async (txt, msg = "Скопировано") => {
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(txt);
    } else {
      const ta = document.createElement("textarea");
      ta.value = txt;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      ta.remove();
    }
    toast(msg);
  } catch (e) {
    toast("Не удалось скопировать", true);
  }
};

function openDrawer() {
  document.getElementById("sidebar-drawer")?.classList.add("drawer-open");
  document.getElementById("sidebar-backdrop")?.classList.remove("hidden");
}

function closeDrawer() {
  document.getElementById("sidebar-drawer")?.classList.remove("drawer-open");
  document.getElementById("sidebar-backdrop")?.classList.add("hidden");
}

async function initAuthScreen() {
  let auth;
  try {
    auth = await api("/api/auth/status");
  } catch (e) {
    if (!e.lanAuthRequired) toast(e.message, true);
    return;
  }
  state.lanLocked = false;
  document.getElementById("app-version").textContent = `Desktop v${auth.version}`;
  if (auth.theme) {
    applyTheme(auth.theme, false);
  }
  if (auth.perf_mode) {
    applyPerfMode(auth.perf_mode, false);
  }
  if (typeof auth.snow_enabled === "boolean") {
    applySnowMode(auth.snow_enabled, false);
  }
  if (auth.marketplaces || auth.active_platform) {
    updateMarketplacesState(auth.marketplaces, auth.active_platform);
  }
  if (auth.network) {
    updateNetworkBanner(auth.network);
  }
  if (auth.onboarding) {
    state.onboarding = {
      welcome_done: Boolean(auth.onboarding.welcome_done),
      tour_done: Boolean(auth.onboarding.tour_done),
      completed_quests: Array.isArray(auth.onboarding.completed_quests) ? auth.onboarding.completed_quests : [],
      quests_hidden: Boolean(auth.onboarding.quests_hidden),
    };
  }
  renderQuestsPill();

  if (auth.authenticated) {
    enterShell(auth.account);
    return;
  }

  endTour(false);
  document.getElementById("login-screen").classList.remove("hidden");
  document.getElementById("app-shell").classList.add("hidden");
  syncMarketplaceUI();

  const savedBox = document.getElementById("saved-login-box");
  if (auth.has_saved_cookie) {
    savedBox.classList.remove("hidden");
    document.getElementById("saved-cookie-info").textContent = auth.saved_cookie_mask;
    document.getElementById("saved-proxy-info").textContent = `Прокси: ${auth.saved_proxy_mask}`;
  } else {
    savedBox.classList.add("hidden");
  }

  const profBox = document.getElementById("profiles-box");
  const profList = document.getElementById("profiles-list");
  if (auth.profiles && auth.profiles.length > 0) {
    profBox.classList.remove("hidden");
    profList.innerHTML = "";
    auth.profiles.forEach((p) => {
      const btn = document.createElement("button");
      btn.className = "btn btn-secondary btn-xs";
      btn.textContent = `@${p.username} (${p.last_login})`;
      btn.onclick = async () => {
        try {
          const r = await api("/api/auth/login-saved", {
            method: "POST",
            body: JSON.stringify({ username: p.username }),
          });
          enterShell(r.account);
        } catch (e) {
          toast(e.message, true);
        }
      };
      profList.appendChild(btn);
    });
  } else {
    profBox.classList.add("hidden");
  }

  document.getElementById("import-console-box").classList.toggle("hidden", !auth.can_import_console);

  if (!state.onboarding.welcome_done) {
    openWelcome(0);
  }
}

function schedulePoll() {
  if (state.pollTimer) {
    clearInterval(state.pollTimer);
    state.pollTimer = null;
  }
  if (state.lanLocked || document.getElementById("app-shell").classList.contains("hidden")) return;
  const intervalMs = document.visibilityState === "hidden" ? 10000 : 1800;
  state.pollTimer = setInterval(() => {
    if (state.lanLocked) return;
    api("/api/heartbeat", { method: "POST", body: "{}" }).catch(() => {});
    loadDashboard(state.view === "dashboard");
  }, intervalMs);
}

function enterShell(acc) {
  state.lastAlertsCount = null;
  state.lastDashDeals = null;
  state.lastLogsSig = "";
  state.lastAccSig = "";
  state.prevKpis = {};
  closeWelcome(false);
  document.getElementById("login-screen").classList.add("hidden");
  document.getElementById("app-shell").classList.remove("hidden");
  updateAccountHeader(acc);
  syncMarketplaceUI();
  renderQuestsPill();
  switchView("dashboard");
  schedulePoll();

  if (!state.onboarding.tour_done) {
    setTimeout(() => startTour(0), 280);
  }
}

function updateAccountHeader(acc) {
  if (!acc) return;
  const sig = `${acc.username}|${acc.is_demo}|${acc.paused}|${acc.platform}|${Math.round(acc.balance?.value || 0)}|${Math.round(acc.balance?.available || 0)}|${Math.round(acc.balance?.pending || 0)}`;
  if (state.lastAccSig === sig) return;
  state.lastAccSig = sig;

  state.isDemo = Boolean(acc.is_demo);
  document.getElementById("acc-username").textContent = `@${acc.username}`;
  const badge = document.getElementById("acc-badge");
  const modeLabel = acc.is_demo ? "Демо" : "Live";
  badge.textContent = modeLabel;
  badge.className = `badge ${acc.is_demo ? "badge-demo" : "badge-ok"}`;

  document.getElementById("acc-balance").textContent = `${Math.round(acc.balance.value)} ₽`;
  document.getElementById("acc-balance-sub").textContent =
    `Доступно: ${Math.round(acc.balance.available)} ₽ · Ожидание: ${Math.round(acc.balance.pending)} ₽`;
  const balBar = document.getElementById("bal-bar-avail");
  if (balBar) {
    const pct = acc.balance.value > 0 ? Math.max(4, Math.min(100, Math.round((acc.balance.available / acc.balance.value) * 100))) : 0;
    balBar.style.width = `${pct}%`;
  }

  document.getElementById("btn-toggle-pause").innerHTML = acc.paused
    ? `${icon("play")}Возобновить`
    : `${icon("pause")}Пауза автоматизации`;
  const pill = document.getElementById("engine-state-pill");
  if (pill) {
    const pillText = document.getElementById("engine-state-text");
    const label = acc.paused ? "На паузе" : "Активен";
    if (pillText) {
      pillText.textContent = label;
    } else {
      pill.textContent = label;
    }
    pill.className = `status-chip ${acc.paused ? "status-chip--warn" : "status-chip--ok"} desktop-only-inline`;
  }
  document.getElementById("demo-sim-bar").classList.toggle("hidden", !acc.is_demo);
}

function switchView(view) {
  state.view = view;
  closeDrawer();
  const topTitle = document.getElementById("topbar-title");
  if (topTitle) topTitle.textContent = VIEW_TITLES[view] || "WaveDesk";
  document.querySelectorAll(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.view === view));
  document.querySelectorAll(".mb-nav-item[data-view]").forEach((b) => b.classList.toggle("active", b.dataset.view === view));
  const moreBtn = document.getElementById("btn-mb-more");
  if (moreBtn) {
    moreBtn.classList.toggle("active", ["items", "reviews", "automation", "profile"].includes(view));
  }
  document.querySelectorAll(".view").forEach((v) => v.classList.toggle("active", v.id === `view-${view}`));
  if (view === "dashboard") loadDashboard(true);
  if (view === "warehouse") loadWarehouse();
  if (view === "chats") loadChats();
  if (view === "deals") loadDeals();
  if (view === "items") loadItems();
  if (view === "reviews") loadReviewsAndStats();
  if (view === "automation") loadAutomation();
  if (view === "profile") loadProfileAndModules();
  emitQuestEvent(`view:${view}`);
}

window.simEvent = async (kind) => {
  try {
    await api("/api/demo/simulate", { method: "POST", body: JSON.stringify({ kind }) });
    if (kind === "deal") emitQuestEvent("sim:deal");
    setTimeout(() => loadDashboard(true), 250);
  } catch (e) {
    toast(e.message, true);
  }
};

async function loadDashboard(renderLogs = true) {
  if (state.lanLocked) return;
  try {
    const d = await api("/api/dashboard");
    if (d.marketplaces || d.active_platform) {
      updateMarketplacesState(d.marketplaces, d.active_platform);
    }
    if (d.network) {
      updateNetworkBanner(d.network);
    }
    if (d.overview) {
      renderMarketplaceOverview(d.overview);
    }
    updateAccountHeader(d.account);
    state.soundAlerts = Boolean(d.ui?.sound_alerts ?? true);

    if (state.lastAlertsCount !== null && d.metrics.alerts > state.lastAlertsCount) {
      if (state.soundAlerts) playAlertChime();
      const latest = d.logs[0];
      if (latest) toast(latest.message);
    }
    state.lastAlertsCount = d.metrics.alerts;

    const whSum = d.warehouse_summary || { total_stock: 0, total_issued: 0, low_alerts: [] };
    const whBadge = document.getElementById("nav-wh-badge");
    whBadge.textContent = whSum.total_stock;
    whBadge.className = `badge ${whSum.low_alerts.length > 0 && whSum.total_stock > 0 ? "badge-warn" : "badge-demo"}`;

    const errBanner = document.getElementById("listener-error-banner");
    if (d.listener_error) {
      const pName = PLATFORM_NAMES[state.activePlatform] || "площадке";
      errBanner.innerHTML = `${icon("alert")}<span>Проблема подключения (${escapeHtml(pName)}): ${escapeHtml(d.listener_error)}</span>`;
      errBanner.classList.remove("hidden");
    } else {
      errBanner.classList.add("hidden");
    }

    if (!renderLogs) return;

    flashKpi("kpi-msg-in", d.metrics.messages_in);
    flashKpi("kpi-deals", d.metrics.deals_new);
    flashKpi("kpi-ad", d.metrics.auto_deliveries);
    flashKpi("kpi-wh", `${whSum.total_stock} / ${whSum.total_issued}`);
    if ((d.metrics.deals_new || 0) > 0 || (d.metrics.auto_deliveries || 0) > 0) {
      emitQuestEvent("sim:deal");
    }

    const whBar = document.getElementById("kpi-wh-bar");
    if (whBar) {
      const totalWh = (whSum.total_stock || 0) + (whSum.total_issued || 0);
      whBar.style.width = totalWh > 0 ? `${Math.round((whSum.total_stock / totalWh) * 100)}%` : "0%";
    }

    const totalEvents = (d.metrics.messages_in || 0) + (d.metrics.deals_new || 0) + (d.metrics.auto_deliveries || 0);
    const sparkTotal = document.getElementById("spark-total");
    if (sparkTotal) sparkTotal.textContent = `${totalEvents} событий`;
    if (state.sparkHistory[state.sparkHistory.length - 1] !== totalEvents) {
      state.sparkHistory = [...state.sparkHistory.slice(-11), totalEvents];
      renderSparkline(state.sparkHistory);
    }

    if (state.lastDashDeals !== d.metrics.deals_new) {
      state.lastDashDeals = d.metrics.deals_new;
      api("/api/reviews?rating=0")
        .then((rev) => {
          const all = rev.stats?.all;
          if (!all) return;
          const roiTxt = all.roi_pct !== null && all.roi_pct !== undefined ? `${all.roi_pct}%` : "—";
          const el = document.getElementById("dash-roi-val");
          if (el) el.textContent = `${all.net_profit ?? all.profit} ₽ · ROI ${roiTxt}`;
        })
        .catch(() => {});
    }

    const logs = Array.isArray(d.logs) ? d.logs : [];
    const logsSig = `${logs.length}|${logs[0]?.time || ""}|${logs[0]?.message || ""}|${logs[logs.length - 1]?.time || ""}`;
    if (state.lastLogsSig !== logsSig) {
      state.lastLogsSig = logsSig;
      const box = document.getElementById("logs-list");
      box.innerHTML = logs
        .map(
          (l) =>
            `<div class="log-row"><span class="log-time">${escapeHtml(l.time)}</span><span class="log-lvl lvl-${escapeHtml(l.level)}">${escapeHtml(l.level)}</span><span>${escapeHtml(l.message)}</span></div>`
        )
        .join("");
    }
  } catch (e) {}
}

// --- SMART WAREHOUSE ---
async function loadWarehouse() {
  try {
    const q = document.getElementById("wh-search").value || "";
    const d = await api(`/api/warehouse?search=${encodeURIComponent(q)}`);
    state.warehouseShelves = d.shelves || [];

    const sel = document.getElementById("wh-target-shelf");
    const curVal = sel.value || "AUTO";
    sel.innerHTML = `<option value="AUTO">Автоматически по формату строки</option>`;
    d.shelves.forEach((s) => {
      const opt = document.createElement("option");
      opt.value = s.id;
      opt.textContent = `Полка: ${s.name} (${s.count} шт.)`;
      sel.appendChild(opt);
    });
    sel.value = Array.from(sel.options).some((o) => o.value === curVal) ? curVal : "AUTO";

    const grid = document.getElementById("wh-shelves-grid");
    grid.innerHTML = "";
    d.shelves.forEach((sh) => {
      const low = sh.count <= sh.low_stock_threshold;
      const badgeCls = sh.count === 0 ? "badge-err" : low ? "badge-warn" : "badge-ok";
      const card = document.createElement("div");
      card.className = "card shelf-card";
      const phrases = (sh.match_phrases || []).join(", ") || "не заданы";
      const previewHtml = sh.preview.length
        ? sh.preview
            .slice(0, 6)
            .map(
              (val, idx) =>
                `<div class="stock-item-row"><span>${escapeHtml(val.slice(0, 48))}</span><button type="button" class="btn btn-ghost btn-xs" aria-label="Удалить строку" data-wh-del-shelf="${escapeHtml(sh.id)}" data-wh-del-idx="${idx}">${icon("x")}</button></div>`
            )
            .join("")
        : `<div class="muted-sm">Полка пуста</div>`;
      const costVal = Number(sh.unit_cost || 0);
      const tplLabel = sh.delivery_template ? "свой" : "стандарт";
      card.innerHTML = `
        <div class="row-between">
          <div>
            <strong>${escapeHtml(sh.name)}</strong>
            <div class="muted-sm">Тип: ${escapeHtml(sh.kind)} · Выдача по ${sh.default_qty} шт. · Себест.: ${costVal} ₽ · Шаблон: ${tplLabel} · Лоты: <code>${escapeHtml(phrases)}</code></div>
          </div>
          <span class="badge ${badgeCls}">${sh.count} шт.</span>
        </div>
        <div class="form-stack">${previewHtml}</div>
        <div class="header-actions">
          <button type="button" class="btn btn-secondary btn-xs" data-shelf-edit="${escapeHtml(sh.id)}">${icon("pencil")}Цена и шаблон</button>
          <button type="button" class="btn btn-ghost btn-xs" data-shelf-clear="${escapeHtml(sh.id)}">${icon("eraser")}Очистить</button>
          <button type="button" class="btn btn-danger-ghost btn-xs" data-shelf-del="${escapeHtml(sh.id)}">${icon("trash")}Удалить</button>
        </div>
      `;
      grid.appendChild(card);
    });

    document.getElementById("wh-issued-tbody").innerHTML =
      d.issued.length === 0
        ? `<tr><td colspan="6" class="muted-sm">Выдач со склада пока не было</td></tr>`
        : d.issued
            .map(
              (r) =>
                `<tr><td class="muted-sm">${escapeHtml(r.timestamp)}</td><td>${escapeHtml(r.shelf_name)}</td><td>${escapeHtml(r.buyer)}</td><td class="mono-sm">${escapeHtml(r.deal_id)}</td><td>${escapeHtml(r.item_name)}</td><td class="mono-sm">${escapeHtml(r.payload)}</td></tr>`
            )
            .join("");
  } catch (e) {
    toast(e.message, true);
  }
}

window.openShelfModalById = (shelfId) => {
  const sh = (state.warehouseShelves || []).find((s) => s.id === shelfId) || null;
  openShelfModal(sh);
};

window.openShelfModal = (sh = null) => {
  const s = sh || { id: "", name: "", kind: "keys", match_phrases: [], default_qty: 1, unit_cost: 0, delivery_template: "", low_stock_threshold: 3, stop_restore_on_empty: true, out_of_stock_message: "" };
  openModal(
    s.id ? `Полка: ${s.name}` : "Новая полка склада",
    `
      <label><span>Название полки</span><input id="m-sh-name" type="text" value="${escapeHtml(s.name)}" placeholder="Напр. Steam Ключи" /></label>
      <div class="grid-2">
        <label><span>Авто-тип приёмки</span>
          <select id="m-sh-kind" class="select-inp">
            <option value="keys" ${s.kind === "keys" ? "selected" : ""}>Ключи (XXXX-XXXX-XXXX)</option>
            <option value="accounts" ${s.kind === "accounts" ? "selected" : ""}>Аккаунты (login:pass)</option>
            <option value="links" ${s.kind === "links" ? "selected" : ""}>Ссылки / Гифты</option>
            <option value="codes" ${s.kind === "codes" ? "selected" : ""}>Коды / Промо</option>
          </select>
        </label>
        <label><span>Выдавать за 1 заказ (шт.)</span><input id="m-sh-qty" type="text" value="${s.default_qty}" /></label>
      </div>
      <div class="grid-2">
        <label><span>Ключевые фразы лотов (через запятую)</span><input id="m-sh-phrases" type="text" value="${escapeHtml((s.match_phrases || []).join(", "))}" placeholder="steam random, ключ, brawl" /></label>
        <label><span>Себестоимость 1 шт. (₽)</span><input id="m-sh-cost" type="text" value="${s.unit_cost || 0}" placeholder="0" /></label>
      </div>
      <label><span>Шаблон выдачи (необязательно; переменные: {payload}, {buyer}, {deal_id}, {item})</span><textarea id="m-sh-tpl" rows="2" placeholder="Спасибо, {buyer}!\n{payload}">${escapeHtml(s.delivery_template || "")}</textarea></label>
      <label><span>Предупреждать при остатке ≤</span><input id="m-sh-thr" type="text" value="${s.low_stock_threshold}" /></label>
      <label class="toggle-row"><span>Не восстанавливать лот после продажи, если полка пуста (0 шт.)</span><input type="checkbox" id="m-sh-stop" ${s.stop_restore_on_empty ? "checked" : ""} /></label>
      <label><span>Сообщение покупателю, если товар на полке закончился (опционально)</span><input id="m-sh-empty-msg" type="text" value="${escapeHtml(s.out_of_stock_message || "")}" placeholder="Товар закончился, продавец скоро пополнит" /></label>
      <button id="m-sh-save" class="btn btn-primary">Сохранить полку</button>
    `,
    () => {
      emitQuestEvent("wh:shelf_open");
      const checkCostTpl = () => {
        const c = Number(document.getElementById("m-sh-cost")?.value || 0);
        const t = (document.getElementById("m-sh-tpl")?.value || "").trim();
        if (c > 0 || t.length > 0) emitQuestEvent("wh:shelf_cost_filled");
      };
      document.getElementById("m-sh-cost").addEventListener("input", checkCostTpl);
      document.getElementById("m-sh-tpl").addEventListener("input", checkCostTpl);
      checkCostTpl();
      document.getElementById("m-sh-save").onclick = async () => {
        try {
          const savedCost = Number(document.getElementById("m-sh-cost").value || 0);
          const savedTpl = document.getElementById("m-sh-tpl").value || "";
          await api("/api/warehouse/shelf/save", {
            method: "POST",
            body: JSON.stringify({
              id: s.id || null,
              name: document.getElementById("m-sh-name").value,
              kind: document.getElementById("m-sh-kind").value,
              default_qty: Number(document.getElementById("m-sh-qty").value || 1),
              unit_cost: savedCost,
              delivery_template: savedTpl,
              match_phrases: document.getElementById("m-sh-phrases").value,
              low_stock_threshold: Number(document.getElementById("m-sh-thr").value || 3),
              stop_restore_on_empty: document.getElementById("m-sh-stop").checked,
              out_of_stock_message: document.getElementById("m-sh-empty-msg").value,
            }),
          });
          closeModal();
          toast("Полка сохранена");
          if (savedCost > 0 || savedTpl.trim().length > 0) {
            emitQuestEvent("wh:shelf_saved");
          }
          loadWarehouse();
        } catch (e) {
          toast(e.message, true);
        }
      };
    }
  );
};

window.delWhItem = async (shelfId, index) => {
  await api("/api/warehouse/item/delete", { method: "POST", body: JSON.stringify({ shelf_id: shelfId, index }) });
  loadWarehouse();
};
window.clearShelf = async (shelfId) => {
  await api("/api/warehouse/shelf/clear", { method: "POST", body: JSON.stringify({ shelf_id: shelfId }) });
  toast("Полка очищена");
  loadWarehouse();
};
window.delShelf = async (shelfId) => {
  await api("/api/warehouse/shelf/delete", { method: "POST", body: JSON.stringify({ shelf_id: shelfId }) });
  toast("Полка удалена");
  loadWarehouse();
};

// --- CHATS ---
async function loadChats() {
  try {
    const d = await api("/api/chats");
    const list = document.getElementById("chat-list");
    list.innerHTML = "";
    d.chats.forEach((c) => {
      const el = document.createElement("button");
      el.className = `chat-item ${state.activeChatId === c.id ? "active" : ""}`;
      el.innerHTML = `<div class="row-between"><strong>${escapeHtml(c.peer)}</strong>${c.unread ? `<span class="badge badge-warn">${c.unread}</span>` : ""}</div><div class="muted-sm">${escapeHtml(c.last_text || "Без текста")}</div>`;
      el.onclick = () => openChat(c.id);
      list.appendChild(el);
    });
  } catch (e) {
    toast(e.message, true);
  }
}

async function openChat(chatId) {
  state.activeChatId = chatId;
  document.getElementById("view-chats")?.classList.add("chat-open");
  try {
    const d = await api(`/api/chats/messages?chat_id=${encodeURIComponent(chatId)}`);
    document.getElementById("chat-thread-title").textContent = `Чат с ${d.peer}`;
    document.getElementById("btn-mark-read").classList.remove("hidden");
    const box = document.getElementById("chat-messages");
    box.innerHTML = d.messages
      .map((m) => {
        const imgs = (m.images || []).length
          ? `<div class="muted-sm" style="display:inline-flex;align-items:center;gap:5px">${icon("image")}Изображений: ${m.images.length}</div>`
          : "";
        return `<div class="msg-bubble ${m.is_me ? "me" : ""}"><div class="muted-sm">${escapeHtml(m.sender)} · ${escapeHtml(m.time)}</div>${imgs}<div>${escapeHtml(m.text)}</div></div>`;
      })
      .join("");
    box.scrollTop = box.scrollHeight;

    const chips = document.getElementById("fast-reply-chips");
    chips.innerHTML = "";
    (d.fast_replies || []).forEach((txt) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "btn btn-secondary btn-xs";
      b.textContent = txt.length > 36 ? txt.slice(0, 36) + "…" : txt;
      b.onclick = async () => {
        await api("/api/chats/send", { method: "POST", body: JSON.stringify({ chat_id: chatId, text: txt }) });
        openChat(chatId);
      };
      chips.appendChild(b);
    });

    document.getElementById("chat-input-text").disabled = false;
    document.getElementById("chat-send-btn").disabled = false;
    loadChats();
  } catch (e) {
    toast(e.message, true);
  }
}

function setPendingImage(b64, name) {
  state.pendingImageB64 = b64 || "";
  state.pendingImageName = name || "";
  const prev = document.getElementById("chat-img-preview");
  if (b64) {
    prev.classList.remove("hidden");
    prev.innerHTML = `${icon("paperclip")}<span>Прикреплено: <strong>${escapeHtml(name)}</strong></span> <button type="button" class="btn btn-ghost btn-xs" aria-label="Убрать файл" data-clear-img="1">${icon("x")}</button>`;
  } else {
    prev.classList.add("hidden");
    prev.innerHTML = "";
  }
}
window.clearPendingImage = () => setPendingImage("", "");

// --- DEALS ---
async function loadDeals() {
  try {
    const d = await api(`/api/deals?status=${encodeURIComponent(state.dealStatus)}`);
    document.getElementById("deals-tbody").innerHTML = d.deals
      .map(
        (x) => `<tr>
          <td class="mono-sm">${escapeHtml(x.id)}</td>
          <td>${escapeHtml(x.buyer)}</td>
          <td>${escapeHtml(x.item_name)}</td>
          <td>${escapeHtml(x.price)} ₽</td>
          <td><span class="badge badge-demo">${escapeHtml(x.status)}</span></td>
          <td class="muted-sm">${escapeHtml(x.created_at)}</td>
          <td class="header-actions">
            <button type="button" class="btn btn-secondary btn-xs" data-deal-id="${escapeHtml(x.id)}" data-deal-action="SENT">Подтвердить</button>
            <button type="button" class="btn btn-danger-ghost btn-xs" data-deal-id="${escapeHtml(x.id)}" data-deal-action="ROLLED_BACK">Возврат</button>
            <button type="button" class="btn btn-ghost btn-xs" data-deal-problem="${escapeHtml(x.id)}">${icon("flag")}Проблема</button>
            ${x.chat_id ? `<button type="button" class="btn btn-ghost btn-xs" data-chat-jump="${escapeHtml(x.chat_id)}">Чат</button>` : ""}
          </td>
        </tr>`
      )
      .join("");
  } catch (e) {
    toast(e.message, true);
  }
}

window.openProblemModal = async (dealId) => {
  const tRes = await api("/api/deals/problem-templates");
  const opts = (tRes.templates || []).map((t) => `<option value="${escapeHtml(t.id)}">${escapeHtml(t.title)}</option>`).join("");
  openModal(
    `Сообщить о проблеме (${dealId})`,
    `
      ${opts ? `<label><span>Категория</span><select id="m-pr-tpl" class="select-inp">${opts}</select></label>` : ""}
      <label><span>Описание проблемы</span><textarea id="m-pr-desc" rows="3" placeholder="Опишите суть спора..."></textarea></label>
      <button id="m-pr-send" class="btn btn-primary">Отправить жалобу</button>
    `,
    () => {
      document.getElementById("m-pr-send").onclick = async () => {
        try {
          await api("/api/deals/problem", {
            method: "POST",
            body: JSON.stringify({
              deal_id: dealId,
              template_id: document.getElementById("m-pr-tpl")?.value || null,
              description: document.getElementById("m-pr-desc").value,
            }),
          });
          closeModal();
          toast("Жалоба отправлена");
          loadDeals();
        } catch (e) {
          toast(e.message, true);
        }
      };
    }
  );
};

window.jumpToChat = (chatId) => {
  switchView("chats");
  openChat(chatId);
};

window.dealAction = async (dealId, status) => {
  try {
    await api("/api/deals/update", { method: "POST", body: JSON.stringify({ deal_id: dealId, status }) });
    toast(`Сделка ${dealId} → ${status}`);
    loadDeals();
  } catch (e) {
    toast(e.message, true);
  }
};

// --- ITEMS ---
async function loadItems() {
  try {
    const d = await api(`/api/items?status=${encodeURIComponent(state.itemStatus)}`);
    state.itemsList = d.items || [];
    const caps = getActiveCapabilities();
    const canBump = caps.bump !== false;
    const canRestore = caps.restore !== false;
    const canMarket = caps.market_check !== false;
    document.getElementById("items-tbody").innerHTML = d.items
      .map(
        (x) => `<tr>
          <td>${escapeHtml(x.name)}</td>
          <td>${escapeHtml(x.price)} ₽</td>
          <td>${escapeHtml(x.priority)}</td>
          <td>${escapeHtml(x.views)}</td>
          <td><span class="badge badge-ok">${escapeHtml(x.status)}</span></td>
          <td class="header-actions">
            <button type="button" class="btn btn-accent btn-xs" ${canMarket ? "" : "disabled"} data-item-market="${escapeHtml(x.id)}" title="Цены конкурентов">${icon("chart")}Рынок</button>
            <button type="button" class="btn btn-secondary btn-xs" ${canBump ? "" : "disabled"} aria-label="Поднять лот" title="${canBump ? "Поднять" : "Не поддерживается на этой площадке"}" data-item-id="${escapeHtml(x.id)}" data-item-op="bump">${icon("arrow-up")}</button>
            <button type="button" class="btn btn-secondary btn-xs" ${canRestore ? "" : "disabled"} aria-label="Восстановить лот" title="${canRestore ? "Восстановить" : "Не поддерживается"}" data-item-id="${escapeHtml(x.id)}" data-item-op="restore">${icon("rotate")}</button>
            <button type="button" class="btn btn-secondary btn-xs" aria-label="Редактировать лот" title="Редактировать" data-item-edit="${escapeHtml(x.id)}">${icon("pencil")}</button>
            <button type="button" class="btn btn-danger-ghost btn-xs" aria-label="Удалить лот" title="Удалить" data-item-del="${escapeHtml(x.id)}">${icon("trash")}</button>
          </td>
        </tr>`
      )
      .join("");
  } catch (e) {
    if (!e.lanAuthRequired) toast(e.message, true);
  }
}

window.openMarketCheck = async (itemId) => {
  try {
    const r = await api("/api/items/market-check", { method: "POST", body: JSON.stringify({ item_id: itemId }) });
    const rows = (r.competitors || [])
      .map((c) => `<tr><td>${escapeHtml(c.seller)}</td><td>${escapeHtml(c.name.slice(0, 32))}</td><td><strong>${c.price} ₽</strong></td><td>${escapeHtml(c.priority)}</td></tr>`)
      .join("");
    openModal(
      `Анализ рынка: ${r.item.name.slice(0, 30)}`,
      `
        <div class="grid-2">
          <div class="panel-inset"><div class="muted-sm">Твоя цена / Позиция</div><strong>${r.item.price} ₽ (#${r.position_estimate})</strong></div>
          <div class="panel-inset"><div class="muted-sm">Мин. / Медиана / Средн.</div><strong>${r.min_price} / ${r.median_price} / ${r.avg_price} ₽</strong></div>
        </div>
        <table class="data-table"><thead><tr><th>Продавец</th><th>Лот</th><th>Цена</th><th>Приор.</th></tr></thead><tbody>${rows || "<tr><td colspan='4' class='muted-sm'>Конкурентов не найдено</td></tr>"}</tbody></table>
        <button id="m-apply-rec" class="btn btn-primary">Применить рекомендованную цену: ${r.recommended_price} ₽</button>
      `,
      () => {
        emitQuestEvent("market:open");
        document.getElementById("m-apply-rec").onclick = async () => {
          try {
            await api("/api/items/update", {
              method: "POST",
              body: JSON.stringify({ item_id: r.item.id, name: r.item.name, price: r.recommended_price, description: "" }),
            });
            closeModal();
            toast(`Цена обновлена: ${r.recommended_price} ₽`);
            emitQuestEvent("market:apply");
            loadItems();
          } catch (e) {
            toast(e.message, true);
          }
        };
      }
    );
  } catch (e) {
    toast(e.message, true);
  }
};

window.openItemModalById = (itemId) => {
  const it = (state.itemsList || []).find((x) => x.id === itemId) || null;
  openItemModal(it);
};

window.openItemModal = (it = null) => {
  const x = it || { id: "", name: "", price: 199, description: "" };
  openModal(
    x.id ? "Редактирование лота" : "Создать новый лот (Demo)",
    `
      <label><span>Название лота</span><input id="m-it-name" type="text" value="${escapeHtml(x.name)}" /></label>
      <label><span>Цена (₽)</span><input id="m-it-price" type="text" value="${escapeHtml(x.price)}" /></label>
      <label><span>Описание</span><textarea id="m-it-desc" rows="3">${escapeHtml(x.description || "")}</textarea></label>
      <button id="m-it-save" class="btn btn-primary">${x.id ? "Сохранить изменения" : "Создать лот"}</button>
    `,
    () => {
      document.getElementById("m-it-save").onclick = async () => {
        try {
          const ep = x.id ? "/api/items/update" : "/api/items/create";
          await api(ep, {
            method: "POST",
            body: JSON.stringify({
              item_id: x.id,
              name: document.getElementById("m-it-name").value,
              price: Number(document.getElementById("m-it-price").value || 0),
              description: document.getElementById("m-it-desc").value,
            }),
          });
          closeModal();
          toast(x.id ? "Лот обновлён" : "Лот создан");
          loadItems();
        } catch (e) {
          toast(e.message, true);
        }
      };
    }
  );
};

window.deleteItem = async (itemId) => {
  try {
    await api("/api/items/delete", { method: "POST", body: JSON.stringify({ item_id: itemId }) });
    toast("Лот удалён");
    loadItems();
  } catch (e) {
    toast(e.message, true);
  }
};

window.itemOp = async (itemId, op) => {
  try {
    await api(`/api/items/${op}`, { method: "POST", body: JSON.stringify({ item_id: itemId }) });
    toast(op === "bump" ? "Товар поднят" : "Товар восстановлен");
    loadItems();
  } catch (e) {
    toast(e.message, true);
  }
};

// --- REVIEWS & STATS ---
async function loadReviewsAndStats() {
  try {
    const d = await api(`/api/reviews?rating=${state.reviewRating}`);
    const labels = [["day", "24 часа"], ["week", "Неделя"], ["month", "Месяц"], ["all", "Всё время"]];
    document.getElementById("stats-tbody").innerHTML = labels
      .map(([k, title]) => {
        const s = d.stats[k];
        const roiTxt =
          s.roi_pct !== null && s.roi_pct !== undefined
            ? ` (${s.roi_pct}% ROI)`
            : ` <span class="muted-sm">(ROI: —)</span>`;
        return `<tr><td><strong>${title}</strong></td><td>${s.orders}</td><td>${s.completed}</td><td>${s.refunded}</td><td>${s.profit} ₽</td><td>${s.cost || 0} ₽</td><td style="color:var(--green);font-weight:700">${s.net_profit ?? s.profit} ₽${roiTxt}</td><td>${escapeHtml(s.best)}</td></tr>`;
      })
      .join("");

    document.getElementById("reviews-tbody").innerHTML =
      d.reviews.length === 0
        ? `<tr><td colspan="5" class="muted-sm">Отзывов по фильтру нет</td></tr>`
        : d.reviews
            .map(
              (r) =>
                `<tr><td style="color:var(--yellow)">${"★".repeat(r.rating)}</td><td>${escapeHtml(r.author)}</td><td>${escapeHtml(r.item)}</td><td>${escapeHtml(r.text)}</td><td class="muted-sm">${escapeHtml(r.date)}</td></tr>`
            )
            .join("");
  } catch (e) {
    toast(e.message, true);
  }
}

// --- AUTOMATION ---
function renderWithdrawFields() {
  const t = document.getElementById("wd-type").value;
  document.getElementById("wd-sbp-fields").classList.toggle("hidden", t !== "sbp");
  document.getElementById("wd-card-fields").classList.toggle("hidden", t !== "card");
  document.getElementById("wd-usdt-fields").classList.toggle("hidden", t !== "usdt");
}

function renderSelectedFilterList() {
  if (!state.automationCache) return;
  const t = document.getElementById("fl-target").value;
  const cfg = state.automationCache.config;
  const fl = state.automationCache.filter_lists[t] || { included: [], excluded: [] };
  document.getElementById("tg-fl-all").checked = Boolean(cfg[t]?.all ?? true);
  document.getElementById("fl-included").value = (fl.included || []).map((g) => g.join(", ")).join("\n");
  document.getElementById("fl-excluded").value = (fl.excluded || []).map((g) => g.join(", ")).join("\n");
}

async function loadAutomation() {
  try {
    const d = await api("/api/automation");
    state.automationCache = d;
    const cfg = d.config;
    document.getElementById("tg-auto-bump").checked = cfg.auto_bump_items.enabled;
    document.getElementById("tg-restore-sold").checked = cfg.auto_restore_items.sold;
    document.getElementById("tg-restore-expired").checked = cfg.auto_restore_items.expired;
    document.getElementById("tg-auto-complete").checked = cfg.auto_complete_deals.enabled;
    document.getElementById("tg-watermark").checked = cfg.watermark.enabled;
    document.getElementById("tg-read-chat").checked = cfg.read_chat;
    document.getElementById("tg-sound-alerts").checked = Boolean(d.ui?.sound_alerts ?? true);
    document.getElementById("inp-bump-interval").value = cfg.auto_bump_items.interval;
    document.getElementById("inp-wm-text").value = cfg.watermark.value;

    // Withdrawal
    const aw = cfg.auto_withdrawal || {};
    document.getElementById("tg-auto-withdraw").checked = Boolean(aw.enabled);
    document.getElementById("wd-type").value = aw.credentials_type || "";
    document.getElementById("wd-interval").value = aw.interval || 86400;
    document.getElementById("wd-sbp-phone").value = aw.sbp_phone_number || "";
    document.getElementById("wd-usdt-addr").value = aw.usdt_address || "";
    document.getElementById("wd-sbp-bank").innerHTML = (d.sbp_banks || []).map((b) => `<option value="${escapeHtml(b.id)}">${escapeHtml(b.name)}</option>`).join("");
    if (aw.sbp_bank_id) document.getElementById("wd-sbp-bank").value = aw.sbp_bank_id;
    document.getElementById("wd-card-id").innerHTML = (d.cards || []).map((c) => `<option value="${escapeHtml(c.id)}">${escapeHtml(c.label)}</option>`).join("");
    if (aw.card_id) document.getElementById("wd-card-id").value = aw.card_id;
    renderWithdrawFields();

    // Extras
    const ex = d.extras || {};
    const ws = ex.work_schedule || {};
    document.getElementById("tg-bl-block").checked = Boolean(ex.blacklist_block_auto ?? true);
    document.getElementById("inp-blacklist").value = (ex.blacklist || []).join(", ");
    document.getElementById("tg-sched-enabled").checked = Boolean(ws.enabled);
    document.getElementById("inp-sched-start").value = ws.start_hour ?? 9;
    document.getElementById("inp-sched-end").value = ws.end_hour ?? 23;
    document.getElementById("inp-sched-msg").value = ws.off_hours_message || "";

    // v1.4.0 Smart Auto-Repricing
    const ar = ex.auto_reprice || {};
    const arEn = document.getElementById("tg-reprice-enabled");
    if (arEn) arEn.checked = Boolean(ar.enabled);
    const arStep = document.getElementById("inp-reprice-step");
    if (arStep) arStep.value = ar.step_rub ?? 1;
    const arMin = document.getElementById("inp-reprice-min");
    if (arMin) arMin.value = ar.min_price ?? 50;
    const arLast = document.getElementById("reprice-last-info");
    if (arLast) {
      arLast.textContent = ar.last_run
        ? `Последний запуск: ${ar.last_run}`
        : "Последний запуск: ещё не запускалась";
    }

    // v1.4.0 Telegram Notifications
    const tg = ex.telegram_notify || {};
    const tgEn = document.getElementById("tg-notify-enabled");
    if (tgEn) tgEn.checked = Boolean(tg.enabled);
    const tgTok = document.getElementById("inp-tg-token");
    if (tgTok) {
      tgTok.value = "";
      tgTok.placeholder = tg.has_token ? `Сохранён (${tg.bot_token_mask || "••••"})` : "123456:ABC...";
    }
    const tgCid = document.getElementById("inp-tg-chatid");
    if (tgCid) tgCid.value = tg.chat_id || "";
    const setChk = (id, v) => { const el = document.getElementById(id); if (el) el.checked = Boolean(v); };
    setChk("tg-flag-deal", tg.on_deal ?? true);
    setChk("tg-flag-delivery", tg.on_delivery ?? true);
    setChk("tg-flag-lowstock", tg.on_low_stock ?? true);
    setChk("tg-flag-msg", tg.on_message ?? false);

    renderSelectedFilterList();

    const adList = document.getElementById("ad-list");
    adList.innerHTML = "";
    (d.auto_deliveries || []).forEach((ad, idx) => {
      const row = document.createElement("div");
      row.className = "ad-rule";
      const info = ad.piece ? `Поштучно: ${(ad.goods || []).length} шт.` : `Сообщение: ${(ad.message || []).join(" ").slice(0, 40)}`;
      row.innerHTML = `<div><strong>${escapeHtml((ad.keyphrases || []).join(", "))}</strong><div class="muted-sm">${escapeHtml(info)}</div></div>`;
      const del = document.createElement("button");
      del.className = "btn btn-danger-ghost btn-xs";
      del.textContent = "Удалить";
      del.onclick = async () => {
        await api("/api/automation/auto-delivery/delete", { method: "POST", body: JSON.stringify({ index: idx }) });
        loadAutomation();
      };
      row.appendChild(del);
      adList.appendChild(row);
    });

    const cmdsList = document.getElementById("cmds-list");
    cmdsList.innerHTML = "";
    Object.entries(d.custom_commands || {}).forEach(([k, lines]) => {
      const row = document.createElement("div");
      row.className = "ad-rule";
      row.innerHTML = `<div><strong>${escapeHtml(k)}</strong><div class="muted-sm">${escapeHtml((lines || []).join(" ").slice(0, 50))}</div></div>`;
      const del = document.createElement("button");
      del.className = "btn btn-danger-ghost btn-xs";
      del.textContent = "Удалить";
      del.onclick = async () => {
        await api("/api/automation/commands/delete", { method: "POST", body: JSON.stringify({ name: k }) });
        loadAutomation();
      };
      row.appendChild(del);
      cmdsList.appendChild(row);
    });

    const fastList = document.getElementById("fast-list");
    fastList.innerHTML = "";
    (d.fast_replies || []).forEach((txt, idx) => {
      const row = document.createElement("div");
      row.className = "ad-rule";
      row.innerHTML = `<div class="muted-sm" style="color:var(--ink)">${escapeHtml(txt)}</div>`;
      const del = document.createElement("button");
      del.className = "btn btn-danger-ghost btn-xs";
      del.textContent = "Удалить";
      del.onclick = async () => {
        await api("/api/automation/fast-replies/delete", { method: "POST", body: JSON.stringify({ index: idx }) });
        loadAutomation();
      };
      row.appendChild(del);
      fastList.appendChild(row);
    });

    const evBox = document.getElementById("event-msgs-list");
    evBox.innerHTML = "";
    Object.entries(d.messages || {}).forEach(([k, val]) => {
      const card = document.createElement("div");
      card.className = "panel-inset form-stack";
      card.innerHTML = `
        <label class="row-between"><strong>${escapeHtml(k)}</strong><input type="checkbox" id="ev-chk-${escapeHtml(k)}" ${val.enabled ? "checked" : ""} /></label>
        <textarea id="ev-txt-${escapeHtml(k)}" rows="2">${escapeHtml((val.text || []).join("\n"))}</textarea>
        <button type="button" class="btn btn-secondary btn-xs">Сохранить шаблон</button>
      `;
      const chk = card.querySelector("input[type='checkbox']");
      const txtArea = card.querySelector("textarea");
      card.querySelector("button").onclick = async () => {
        try {
          await api("/api/automation/messages/update", {
            method: "POST",
            body: JSON.stringify({ key: k, enabled: chk.checked, text: txtArea.value }),
          });
          toast(`Шаблон ${k} сохранён`);
        } catch (e) {
          toast(e.message, true);
        }
      };
      evBox.appendChild(card);
    });
  } catch (e) {
    toast(e.message, true);
  }
}

window.saveEvMsg = async (key) => {
  try {
    await api("/api/automation/messages/update", {
      method: "POST",
      body: JSON.stringify({
        key,
        enabled: document.getElementById(`ev-chk-${key}`).checked,
        text: document.getElementById(`ev-txt-${key}`).value,
      }),
    });
    toast(`Шаблон ${key} сохранён`);
  } catch (e) {
    toast(e.message, true);
  }
};

async function loadProfileAndModules() {
  try {
    const [p, m] = await Promise.all([api("/api/profile"), api("/api/modules")]);
    const acc = p.account;
    const pName = PLATFORM_NAMES[p.platform || state.activePlatform] || "Площадка";
    document.getElementById("profile-details").innerHTML = `
      <div class="ad-rule"><span>Площадка / Аккаунт</span><strong>${escapeHtml(pName)} · @${escapeHtml(acc.username)} (${escapeHtml(acc.id)})</strong></div>
      <div class="ad-rule"><span>Баланс всего / На вывод</span><strong>${acc.balance.value} ₽ / ${acc.balance.withdrawable} ₽</strong></div>
      <div class="ad-rule"><span>Рейтинг</span><strong style="display:inline-flex;align-items:center;gap:5px">${icon("star")}${acc.rating} (${acc.reviews_count})</strong></div>
      <div class="ad-rule"><span>Прокси / Ключ</span><span class="mono-sm">${escapeHtml(p.proxy_mask)} • ${escapeHtml(p.cookie_mask)}</span></div>
    `;

    const mpListEl = document.getElementById("profile-mp-list");
    if (mpListEl) {
      mpListEl.innerHTML = ["playerok", "funpay", "ggsel"]
        .map((id) => {
          const info = state.marketplaces[id] || {};
          const modeTxt = info.connected ? (info.mode === "live" ? "Live" : "Демо") : "Выкл";
          const badgeCls = info.connected ? (info.mode === "live" ? "badge-ok" : "badge-demo") : "badge-warn";
          const u = info.account?.username ? `@${info.account.username}` : "не подключено";
          return `<div class="ad-rule"><span><strong>${escapeHtml(PLATFORM_NAMES[id])}</strong> <span class="muted-sm">${escapeHtml(u)}</span></span><span class="badge ${badgeCls}">${modeTxt}</span></div>`;
        })
        .join("");
    }
    if (p.network) updateNetworkBanner(p.network);
    syncMarketplaceUI();

    document.getElementById("tx-tbody").innerHTML = p.transactions
      .map(
        (t) =>
          `<tr><td class="mono-sm">${escapeHtml(t.id)}</td><td>${escapeHtml(t.operation)}</td><td>${t.value} ₽</td><td><span class="badge badge-demo">${escapeHtml(t.status)}</span></td><td class="muted-sm">${escapeHtml(t.date)}</td></tr>`
      )
      .join("");

    const mBox = document.getElementById("modules-list");
    mBox.innerHTML = "";
    if (!m.modules.length) {
      mBox.innerHTML = `<div class="muted-sm">В папке modules/ пока нет подключённых плагинов</div>`;
    } else {
      m.modules.forEach((mod) => {
        const row = document.createElement("div");
        row.className = "ad-rule";
        row.innerHTML = `<div><strong>${escapeHtml(mod.name)} v${escapeHtml(mod.version)}</strong><div class="muted-sm">${escapeHtml(mod.description || "")}</div></div>`;
        const b = document.createElement("button");
        b.className = "btn btn-secondary btn-xs";
        b.textContent = mod.enabled ? "Выключить" : "Включить";
        b.onclick = async () => {
          await api("/api/modules/action", { method: "POST", body: JSON.stringify({ uuid: mod.uuid, action: "toggle" }) });
          loadProfileAndModules();
        };
        row.appendChild(b);
        mBox.appendChild(row);
      });
    }
  } catch (e) {
    if (!e.lanAuthRequired) toast(e.message, true);
  }
}

let _keepaliveEs = null;
let _heartbeatTimer = null;

function stopKeepalive() {
  if (_keepaliveEs) {
    try {
      _keepaliveEs.close();
    } catch (e) {}
    _keepaliveEs = null;
  }
  if (_heartbeatTimer) {
    clearInterval(_heartbeatTimer);
    _heartbeatTimer = null;
  }
}

function startKeepalive() {
  if (state.lanLocked) return;
  if ((!_keepaliveEs || _keepaliveEs.readyState === 2) && typeof EventSource !== "undefined") {
    try {
      _keepaliveEs = new EventSource("/api/keepalive");
      _keepaliveEs.onerror = () => {
        if (_keepaliveEs && _keepaliveEs.readyState === 2) {
          _keepaliveEs = null;
        }
      };
    } catch (e) {}
  }
  if (!_heartbeatTimer) {
    api("/api/heartbeat", { method: "POST", body: "{}" }).catch(() => {});
    _heartbeatTimer = setInterval(() => {
      if (!state.lanLocked) {
        api("/api/heartbeat", { method: "POST", body: "{}" }).catch(() => {});
      }
    }, 5000);
  }
}

window.addEventListener("pagehide", () => {
  if (_keepaliveEs) {
    try {
      _keepaliveEs.close();
    } catch (e) {}
    _keepaliveEs = null;
  }
});

window.addEventListener("pageshow", () => {
  if (state.bootDone && !state.lanLocked) {
    startKeepalive();
    schedulePoll();
  }
});

document.addEventListener("visibilitychange", () => {
  if (!state.bootDone) return;
  if (document.visibilityState === "visible" && !state.lanLocked) {
    startKeepalive();
    if (!document.getElementById("app-shell").classList.contains("hidden")) {
      loadDashboard(state.view === "dashboard");
    }
  }
  schedulePoll();
});

document.addEventListener("DOMContentLoaded", async () => {
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  }
  try {
    const cachedPerf = localStorage.getItem("pw_perf_mode");
    applyPerfMode(cachedPerf || "auto", false);
  } catch (e) {
    applyPerfMode("auto", false);
  }

  // Delegated click handlers (no inline onclick attribute interpolation)
  document.getElementById("lan-urls-list").addEventListener("click", (ev) => {
    const btn = ev.target.closest("[data-copy-url]");
    if (btn) window.copyText(btn.dataset.copyUrl, "Ссылка скопирована");
  });
  document.getElementById("wh-shelves-grid").addEventListener("click", (ev) => {
    const delItemBtn = ev.target.closest("[data-wh-del-shelf]");
    if (delItemBtn) {
      window.delWhItem(delItemBtn.dataset.whDelShelf, Number(delItemBtn.dataset.whDelIdx));
      return;
    }
    const editBtn = ev.target.closest("[data-shelf-edit]");
    if (editBtn) {
      window.openShelfModalById(editBtn.dataset.shelfEdit);
      return;
    }
    const clearBtn = ev.target.closest("[data-shelf-clear]");
    if (clearBtn) {
      window.clearShelf(clearBtn.dataset.shelfClear);
      return;
    }
    const delBtn = ev.target.closest("[data-shelf-del]");
    if (delBtn) {
      window.delShelf(delBtn.dataset.shelfDel);
    }
  });
  document.getElementById("chat-img-preview").addEventListener("click", (ev) => {
    if (ev.target.closest("[data-clear-img]")) window.clearPendingImage();
  });
  document.getElementById("deals-tbody").addEventListener("click", (ev) => {
    const actBtn = ev.target.closest("[data-deal-action]");
    if (actBtn) {
      window.dealAction(actBtn.dataset.dealId, actBtn.dataset.dealAction);
      return;
    }
    const probBtn = ev.target.closest("[data-deal-problem]");
    if (probBtn) {
      window.openProblemModal(probBtn.dataset.dealProblem);
      return;
    }
    const chatBtn = ev.target.closest("[data-chat-jump]");
    if (chatBtn) {
      window.jumpToChat(chatBtn.dataset.chatJump);
    }
  });
  document.getElementById("items-tbody").addEventListener("click", (ev) => {
    const mktBtn = ev.target.closest("[data-item-market]");
    if (mktBtn) {
      window.openMarketCheck(mktBtn.dataset.itemMarket);
      return;
    }
    const opBtn = ev.target.closest("[data-item-op]");
    if (opBtn) {
      window.itemOp(opBtn.dataset.itemId, opBtn.dataset.itemOp);
      return;
    }
    const editBtn = ev.target.closest("[data-item-edit]");
    if (editBtn) {
      window.openItemModalById(editBtn.dataset.itemEdit);
      return;
    }
    const delBtn = ev.target.closest("[data-item-del]");
    if (delBtn) {
      window.deleteItem(delBtn.dataset.itemDel);
    }
  });
  document.getElementById("quests-list").addEventListener("click", (ev) => {
    const togBtn = ev.target.closest("[data-quest-toggle]");
    if (togBtn) {
      window.toggleQuest(togBtn.dataset.questToggle);
      return;
    }
    const launchBtn = ev.target.closest("[data-quest-launch]");
    if (launchBtn) {
      window.launchQuest(launchBtn.dataset.questLaunch);
    }
  });

  document.getElementById("modal-close").onclick = closeModal;
  document.getElementById("modal-backdrop").onclick = (ev) => {
    if (ev.target.id === "modal-backdrop") closeModal();
  };

  // LAN PIN form
  document.getElementById("lan-pin-form").onsubmit = async (ev) => {
    ev.preventDefault();
    const errEl = document.getElementById("lan-pin-error");
    const btn = document.getElementById("lan-pin-submit");
    const pin = (document.getElementById("lan-pin-input").value || "").trim();
    if (errEl) errEl.classList.add("hidden");
    try {
      await withLoading(btn, () =>
        api("/api/network/unlock", { method: "POST", body: JSON.stringify({ pin }) })
      );
      state.lanLocked = false;
      document.getElementById("lan-pin-backdrop").classList.add("hidden");
      startKeepalive();
      await initAuthScreen();
    } catch (e) {
      if (errEl) {
        errEl.textContent = e.message || "Неверный PIN-код";
        errEl.classList.remove("hidden");
      } else {
        toast(e.message, true);
      }
    }
  };

  // Mobile drawer & bottom nav
  document.getElementById("btn-mobile-menu").onclick = openDrawer;
  document.getElementById("btn-drawer-close").onclick = closeDrawer;
  document.getElementById("sidebar-backdrop").onclick = closeDrawer;
  document.getElementById("btn-mb-more").onclick = openDrawer;
  document.querySelectorAll(".mb-nav-item[data-view]").forEach((b) => {
    b.onclick = () => switchView(b.dataset.view);
  });
  document.getElementById("btn-drawer-quests").onclick = () => {
    closeDrawer();
    openQuestsModal();
  };
  document.getElementById("btn-chat-back").onclick = () => {
    document.getElementById("view-chats")?.classList.remove("chat-open");
  };

  // Multi-marketplace switchers & Connect Modal
  document.querySelectorAll(".mp-switcher--login .mp-pill").forEach((b) => {
    b.onclick = () => {
      state.loginPlatform = b.dataset.mp;
      syncMarketplaceUI();
    };
  });
  document.querySelectorAll("#mp-switcher-top .mp-pill, #sidebar-drawer .mp-pill").forEach((b) => {
    b.onclick = () => {
      closeDrawer();
      selectPlatform(b.dataset.mp);
    };
  });
  document.querySelectorAll("[data-open-mp-modal]").forEach((b) => {
    b.onclick = () => {
      closeDrawer();
      openMpModal(state.activePlatform);
    };
  });
  document.getElementById("mp-connect-close").onclick = closeMpModal;
  document.getElementById("mp-connect-backdrop").onclick = (ev) => {
    if (ev.target.id === "mp-connect-backdrop") closeMpModal();
  };
  document.querySelectorAll("#mp-modal-tabs .mp-tab").forEach((b) => {
    b.onclick = () => {
      state.mpModalTab = b.dataset.mpTab;
      renderMpModalStatus();
    };
  });
  document.getElementById("btn-mp-demo-one").onclick = async () => {
    const p = state.mpModalTab || "playerok";
    const btn = document.getElementById("btn-mp-demo-one");
    try {
      await withLoading(btn, async () => {
        const r = await api("/api/marketplaces/connect", {
          method: "POST",
          body: JSON.stringify({ platform: p, mode: "demo" }),
        });
        await api("/api/marketplaces/select", { method: "POST", body: JSON.stringify({ platform: p }) });
        updateMarketplacesState(r.marketplaces, p);
      });
      closeMpModal();
      toast(`${PLATFORM_NAMES[p]}: демо подключено`);
      await initAuthScreen();
    } catch (e) {
      toast(e.message, true);
    }
  };
  document.getElementById("btn-mp-demo-all").onclick = async () => {
    const btn = document.getElementById("btn-mp-demo-all");
    try {
      await withLoading(btn, async () => {
        const r = await api("/api/auth/login-demo", { method: "POST", body: "{}" });
        if (r.marketplaces) updateMarketplacesState(r.marketplaces, r.active_platform);
        closeMpModal();
        enterShell(r.account);
      });
      toast("Демо-режим активен для всех площадок");
    } catch (e) {
      toast(e.message, true);
    }
  };
  document.getElementById("btn-mp-disconnect").onclick = async () => {
    const p = state.mpModalTab || "playerok";
    try {
      const r = await api("/api/marketplaces/disconnect", {
        method: "POST",
        body: JSON.stringify({ platform: p }),
      });
      updateMarketplacesState(r.marketplaces, r.active_platform);
      toast(`${PLATFORM_NAMES[p]} отключена`);
      await initAuthScreen();
    } catch (e) {
      toast(e.message, true);
    }
  };
  document.getElementById("mp-connect-form").onsubmit = async (ev) => {
    ev.preventDefault();
    const p = state.mpModalTab || "playerok";
    const btn = document.getElementById("btn-mp-connect-live");
    const payload = { platform: p, mode: "live" };
    if (p === "playerok") {
      payload.cookies = document.getElementById("mp-pk-cookies").value;
      payload.proxy = document.getElementById("mp-pk-proxy").value;
      payload.user_agent = document.getElementById("mp-pk-ua").value;
    } else if (p === "funpay") {
      payload.golden_key = document.getElementById("mp-fp-key").value;
      payload.proxy = document.getElementById("mp-fp-proxy").value;
      payload.user_agent = document.getElementById("mp-fp-ua").value;
    } else if (p === "ggsel") {
      payload.seller_id = document.getElementById("mp-gg-seller").value;
      payload.api_key = document.getElementById("mp-gg-apikey").value;
      payload.proxy = document.getElementById("mp-gg-proxy").value;
    }
    try {
      await withLoading(btn, async () => {
        const r = await api("/api/marketplaces/connect", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        await api("/api/marketplaces/select", { method: "POST", body: JSON.stringify({ platform: p }) });
        updateMarketplacesState(r.marketplaces, p);
      });
      closeMpModal();
      toast(`${PLATFORM_NAMES[p]} подключена (Live)`);
      await initAuthScreen();
    } catch (e) {
      toast(e.message, true);
    }
  };

  // QR / LAN Modal bindings
  document.querySelectorAll("[data-open-qr-modal]").forEach((b) => {
    b.onclick = () => {
      closeDrawer();
      openQrModal();
    };
  });
  document.getElementById("lan-qr-close").onclick = closeQrModal;
  document.getElementById("lan-qr-backdrop").onclick = (ev) => {
    if (ev.target.id === "lan-qr-backdrop") closeQrModal();
  };
  document.getElementById("lan-toggle-enabled").onchange = async (ev) => {
    try {
      await api("/api/network/settings", {
        method: "POST",
        body: JSON.stringify({
          lan_enabled: ev.target.checked,
          require_pin: document.getElementById("lan-toggle-pin").checked,
        }),
      });
      await loadNetworkInfo();
      toast(ev.target.checked ? "Доступ с телефона включён" : "Доступ с телефона выключен");
    } catch (e) {
      toast(e.message, true);
    }
  };
  document.getElementById("lan-toggle-pin").onchange = async (ev) => {
    try {
      await api("/api/network/settings", {
        method: "POST",
        body: JSON.stringify({
          lan_enabled: document.getElementById("lan-toggle-enabled").checked,
          require_pin: ev.target.checked,
        }),
      });
      await loadNetworkInfo();
    } catch (e) {
      toast(e.message, true);
    }
  };
  document.getElementById("btn-lan-regen-pin").onclick = async () => {
    try {
      await api("/api/network/settings", {
        method: "POST",
        body: JSON.stringify({ regenerate_pin: true }),
      });
      await loadNetworkInfo();
      toast("Сгенерирован новый PIN-код");
    } catch (e) {
      toast(e.message, true);
    }
  };
  document.getElementById("btn-lan-copy-pin").onclick = () => {
    const pin = document.getElementById("lan-pin-display").textContent.trim();
    if (pin && pin !== "------") window.copyText(pin, "PIN скопирован");
  };
  const shutdownHandler = async () => {
    stopKeepalive();
    if (state.pollTimer) clearInterval(state.pollTimer);
    try {
      await api("/api/shutdown", { method: "POST", body: "{}" });
    } catch (e) {}
    toast("Сервер остановлен");
    window.close();
  };
  document.getElementById("btn-lan-shutdown").onclick = shutdownHandler;
  document.getElementById("btn-lan-modal-shutdown").onclick = shutdownHandler;

  // Performance Mode bindings
  document.querySelectorAll("[data-set-perf]").forEach((btn) => {
    btn.onclick = () => {
      applyPerfMode(btn.dataset.setPerf, true);
      toast(`Режим графики: ${btn.textContent.trim()}`);
    };
  });

  document.getElementById("btn-login-demo").onclick = async () => {
    const btn = document.getElementById("btn-login-demo");
    try {
      await withLoading(btn, async () => {
        const r = await api("/api/auth/login-demo", { method: "POST", body: "{}" });
        if (r.marketplaces) updateMarketplacesState(r.marketplaces, r.active_platform);
        enterShell(r.account);
      });
    } catch (e) {
      toast(e.message, true);
    }
  };

  document.getElementById("btn-login-saved").onclick = async () => {
    const btn = document.getElementById("btn-login-saved");
    try {
      await withLoading(btn, async () => {
        const r = await api("/api/auth/login-saved", { method: "POST", body: "{}" });
        if (r.marketplaces) updateMarketplacesState(r.marketplaces, r.active_platform);
        enterShell(r.account);
      });
    } catch (e) {
      toast(e.message, true);
    }
  };

  document.getElementById("btn-import-console").onclick = async () => {
    try {
      const r = await api("/api/auth/import-console", { method: "POST", body: "{}" });
      toast(`Импортировано файлов настроек: ${r.imported_files}`);
      initAuthScreen();
    } catch (e) {
      toast(e.message, true);
    }
  };

  document.getElementById("cookie-login-form").onsubmit = async (ev) => {
    ev.preventDefault();
    const btn = document.getElementById("btn-login-submit");
    const p = state.loginPlatform || "playerok";
    try {
      await withLoading(btn, async () => {
        if (p === "playerok") {
          const r = await api("/api/auth/login-cookie", {
            method: "POST",
            body: JSON.stringify({
              cookies: document.getElementById("input-cookie").value,
              proxy: document.getElementById("input-proxy").value,
              user_agent: document.getElementById("input-ua").value,
            }),
          });
          if (r.marketplaces) updateMarketplacesState(r.marketplaces, r.active_platform || "playerok");
          enterShell(r.account);
        } else if (p === "funpay") {
          await api("/api/marketplaces/connect", {
            method: "POST",
            body: JSON.stringify({
              platform: "funpay",
              mode: "live",
              golden_key: document.getElementById("input-fp-key").value,
              proxy: document.getElementById("input-fp-proxy").value,
              user_agent: document.getElementById("input-fp-ua").value,
            }),
          });
          await api("/api/marketplaces/select", { method: "POST", body: JSON.stringify({ platform: "funpay" }) });
          await initAuthScreen();
        } else if (p === "ggsel") {
          await api("/api/marketplaces/connect", {
            method: "POST",
            body: JSON.stringify({
              platform: "ggsel",
              mode: "live",
              seller_id: document.getElementById("input-gg-seller").value,
              api_key: document.getElementById("input-gg-apikey").value,
              proxy: document.getElementById("input-gg-proxy").value,
            }),
          });
          await api("/api/marketplaces/select", { method: "POST", body: JSON.stringify({ platform: "ggsel" }) });
          await initAuthScreen();
        }
      });
    } catch (e) {
      toast(e.message, true);
    }
  };

  document.querySelectorAll(".nav-item").forEach((b) => {
    b.onclick = () => switchView(b.dataset.view);
  });

  document.getElementById("btn-toggle-pause").onclick = async () => {
    const r = await api("/api/engine/toggle-pause", { method: "POST", body: "{}" });
    toast(r.paused ? "Автоматизация на паузе" : "Автоматизация активна");
    state.lastAccSig = "";
    loadDashboard(true);
  };

  document.getElementById("btn-bump-now").onclick = async () => {
    const btn = document.getElementById("btn-bump-now");
    try {
      await withLoading(btn, async () => {
        const r = await api("/api/items/bump-all", { method: "POST", body: "{}" });
        toast(`Поднято лотов: ${r.bumped} из ${r.total}`);
        loadDashboard(true);
      });
    } catch (e) {
      toast(e.message, true);
    }
  };

  document.getElementById("btn-restore-now").onclick = async () => {
    const btn = document.getElementById("btn-restore-now");
    try {
      await withLoading(btn, async () => {
        const r = await api("/api/items/restore-all", { method: "POST", body: "{}" });
        toast(`Восстановлено истёкших: ${r.restored}`);
        loadDashboard(true);
      });
    } catch (e) {
      toast(e.message, true);
    }
  };

  document.getElementById("chk-auto-sim").onchange = (ev) => {
    if (state.autoSimTimer) {
      clearInterval(state.autoSimTimer);
      state.autoSimTimer = null;
    }
    if (ev.target.checked) {
      simEvent("random");
      state.autoSimTimer = setInterval(() => simEvent("random"), 6000);
    }
  };

  // Warehouse bindings
  document.getElementById("btn-new-shelf").onclick = () => openShelfModal(null);
  document.getElementById("wh-search").oninput = () => {
    clearTimeout(state.whSearchTimer);
    state.whSearchTimer = setTimeout(() => loadWarehouse(), 150);
  };
  document.getElementById("btn-wh-demo-fill").onclick = () => {
    document.getElementById("wh-bulk-text").value = [
      "STEAM-9K2L-8812-PW01",
      "STEAM-7M4Q-3329-PW02",
      "brawl_pro1@mail.ru:Pass12345!",
      "brawl_pro2@mail.ru:Secret9988!",
      "https://discord.gift/demoWaveGift77",
      "ROBUX-800-DEMO-CODE-91",
    ].join("\n");
    emitQuestEvent("wh:fill");
  };
  document.getElementById("wh-bulk-text").addEventListener("input", (ev) => {
    if ((ev.target.value || "").trim().length >= 4) emitQuestEvent("wh:fill");
  });
  document.getElementById("wh-file-input").onchange = async (ev) => {
    const file = ev.target.files?.[0];
    if (!file) return;
    document.getElementById("wh-bulk-text").value = await file.text();
    emitQuestEvent("wh:fill");
    ev.target.value = "";
  };
  document.getElementById("wh-ingest-form").onsubmit = async (ev) => {
    ev.preventDefault();
    const raw = document.getElementById("wh-bulk-text").value;
    if (!raw.trim()) return;
    try {
      const r = await api("/api/warehouse/ingest", {
        method: "POST",
        body: JSON.stringify({
          raw_text: raw,
          target_shelf_id: document.getElementById("wh-target-shelf").value,
        }),
      });
      document.getElementById("wh-bulk-text").value = "";
      const parts = Object.entries(r.by_shelf || {}).map(([k, v]) => `${k}: +${v}`).join(", ");
      const summary = `Добавлено: ${r.added}, пропущено дублей: ${r.duplicates_skipped}${parts ? ` (${parts})` : ""}`;
      document.getElementById("wh-ingest-result").textContent = summary;
      toast(summary);
      if ((r.added || 0) > 0) emitQuestEvent("wh:ingest_added");
      if ((r.duplicates_skipped || 0) > 0) emitQuestEvent("wh:ingest_dupes");
      loadWarehouse();
    } catch (e) {
      toast(e.message, true);
    }
  };

  // Chats bindings + image paste/upload
  document.getElementById("btn-refresh-chats").onclick = loadChats;
  document.getElementById("btn-mark-read").onclick = async () => {
    if (!state.activeChatId) return;
    await api("/api/chats/read", { method: "POST", body: JSON.stringify({ chat_id: state.activeChatId }) });
    toast("Чат отмечен прочитанным");
    loadChats();
  };
  document.getElementById("chat-file-input").onchange = (ev) => {
    const file = ev.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => setPendingImage(reader.result, file.name);
    reader.readAsDataURL(file);
    ev.target.value = "";
  };
  document.getElementById("chat-input-text").addEventListener("paste", (ev) => {
    const items = ev.clipboardData?.items || [];
    for (const it of items) {
      if (it.type.startsWith("image/")) {
        const blob = it.getAsFile();
        if (blob) {
          const reader = new FileReader();
          reader.onload = () => setPendingImage(reader.result, "clipboard.png");
          reader.readAsDataURL(blob);
          ev.preventDefault();
        }
        break;
      }
    }
  });
  document.getElementById("chat-send-form").onsubmit = async (ev) => {
    ev.preventDefault();
    const inp = document.getElementById("chat-input-text");
    if (!state.activeChatId || (!inp.value.trim() && !state.pendingImageB64)) return;
    try {
      await api("/api/chats/send", {
        method: "POST",
        body: JSON.stringify({
          chat_id: state.activeChatId,
          text: inp.value,
          image_base64: state.pendingImageB64,
          filename: state.pendingImageName || "image.png",
        }),
      });
      inp.value = "";
      clearPendingImage();
      openChat(state.activeChatId);
    } catch (e) {
      toast(e.message, true);
    }
  };

  // Deals, Items, Reviews filters
  document.querySelectorAll("#deal-filters .pill").forEach((p) => {
    p.onclick = () => {
      document.querySelectorAll("#deal-filters .pill").forEach((x) => x.classList.remove("active"));
      p.classList.add("active");
      state.dealStatus = p.dataset.status;
      loadDeals();
    };
  });
  document.querySelectorAll("#item-filters .pill").forEach((p) => {
    p.onclick = () => {
      document.querySelectorAll("#item-filters .pill").forEach((x) => x.classList.remove("active"));
      p.classList.add("active");
      state.itemStatus = p.dataset.status;
      loadItems();
    };
  });
  document.getElementById("btn-create-item").onclick = () => openItemModal(null);
  document.querySelectorAll("#review-filters .pill").forEach((p) => {
    p.onclick = () => {
      document.querySelectorAll("#review-filters .pill").forEach((x) => x.classList.remove("active"));
      p.classList.add("active");
      state.reviewRating = Number(p.dataset.rating || 0);
      loadReviewsAndStats();
    };
  });

  // Automation bindings
  document.getElementById("wd-type").onchange = renderWithdrawFields;
  document.getElementById("fl-target").onchange = renderSelectedFilterList;

  document.getElementById("btn-save-toggles").onclick = async () => {
    try {
      await api("/api/automation/toggles", {
        method: "POST",
        body: JSON.stringify({
          auto_bump: document.getElementById("tg-auto-bump").checked,
          auto_restore_sold: document.getElementById("tg-restore-sold").checked,
          auto_restore_expired: document.getElementById("tg-restore-expired").checked,
          auto_complete: document.getElementById("tg-auto-complete").checked,
          watermark_enabled: document.getElementById("tg-watermark").checked,
          read_chat: document.getElementById("tg-read-chat").checked,
          sound_alerts: document.getElementById("tg-sound-alerts").checked,
          bump_interval: Number(document.getElementById("inp-bump-interval").value || 3600),
          watermark_value: document.getElementById("inp-wm-text").value,
        }),
      });
      toast("Настройки сохранены");
      emitQuestEvent("auto:save");
    } catch (e) {
      toast(e.message, true);
    }
  };

  document.getElementById("btn-save-withdraw").onclick = async () => {
    try {
      await api("/api/automation/toggles", {
        method: "POST",
        body: JSON.stringify({
          auto_withdrawal_enabled: document.getElementById("tg-auto-withdraw").checked,
          withdrawal_type: document.getElementById("wd-type").value,
          withdrawal_interval: Number(document.getElementById("wd-interval").value || 86400),
          sbp_phone: document.getElementById("wd-sbp-phone").value,
          sbp_bank_id: document.getElementById("wd-sbp-bank").value,
          card_id: document.getElementById("wd-card-id").value,
          usdt_address: document.getElementById("wd-usdt-addr").value,
        }),
      });
      toast("Реквизиты вывода сохранены");
    } catch (e) {
      toast(e.message, true);
    }
  };

  document.getElementById("btn-save-extras").onclick = async () => {
    try {
      await api("/api/automation/extras/save", {
        method: "POST",
        body: JSON.stringify({
          blacklist: document.getElementById("inp-blacklist").value,
          blacklist_block_auto: document.getElementById("tg-bl-block").checked,
          work_schedule: {
            enabled: document.getElementById("tg-sched-enabled").checked,
            start_hour: Number(document.getElementById("inp-sched-start").value || 9),
            end_hour: Number(document.getElementById("inp-sched-end").value || 23),
            off_hours_message: document.getElementById("inp-sched-msg").value,
          },
        }),
      });
      toast("ЧС и график работы сохранены");
    } catch (e) {
      toast(e.message, true);
    }
  };

  // v1.4.0 Smart Auto-Repricing & Telegram Alerts & Overview & Command Palette bindings
  document.getElementById("ov-platforms-grid")?.addEventListener("click", (ev) => {
    const tile = ev.target.closest("[data-ov-mp]");
    if (!tile) return;
    const mp = tile.dataset.ovMp;
    const info = state.marketplaces[mp];
    if (info && info.connected) {
      selectPlatform(mp);
    } else {
      openMpModal(mp);
    }
  });

  const runRepriceAction = async (btnEl) => {
    try {
      await withLoading(btnEl, async () => {
        const step = Number(document.getElementById("inp-reprice-step")?.value || 1);
        const floor = Number(document.getElementById("inp-reprice-min")?.value || 50);
        const r = await api("/api/automation/reprice/run", {
          method: "POST",
          body: JSON.stringify({ platform: "all", step_rub: step, min_price: floor }),
        });
        const infoEl = document.getElementById("reprice-last-info");
        if (infoEl && r.last_run) infoEl.textContent = `Последний запуск: ${r.last_run} (обновлено ${r.updated} из ${r.checked})`;
        toast(
          r.updated > 0
            ? `Автоцена: обновлено ${r.updated} лот(ов) из ${r.checked} (порог ≥ ${r.min_price} ₽)`
            : `Автоцена: проверено ${r.checked} лот(ов) — цены уже оптимальны`
        );
        loadDashboard(true);
        if (state.view === "items") loadItems();
      });
    } catch (e) {
      toast(e.message, true);
    }
  };

  const btnDashReprice = document.getElementById("btn-dash-reprice");
  if (btnDashReprice) btnDashReprice.onclick = () => runRepriceAction(btnDashReprice);
  const btnRunReprice = document.getElementById("btn-run-reprice-now");
  if (btnRunReprice) btnRunReprice.onclick = () => runRepriceAction(btnRunReprice);

  const btnSaveReprice = document.getElementById("btn-save-reprice");
  if (btnSaveReprice) {
    btnSaveReprice.onclick = async () => {
      try {
        await api("/api/automation/reprice/save", {
          method: "POST",
          body: JSON.stringify({
            enabled: Boolean(document.getElementById("tg-reprice-enabled")?.checked),
            step_rub: Number(document.getElementById("inp-reprice-step")?.value || 1),
            min_price: Number(document.getElementById("inp-reprice-min")?.value || 50),
          }),
        });
        toast("Настройки умной автоцены сохранены");
      } catch (e) {
        toast(e.message, true);
      }
    };
  }

  const btnSaveTg = document.getElementById("btn-save-telegram");
  if (btnSaveTg) {
    btnSaveTg.onclick = async () => {
      try {
        const r = await api("/api/telegram/settings", {
          method: "POST",
          body: JSON.stringify({
            enabled: Boolean(document.getElementById("tg-notify-enabled")?.checked),
            bot_token: document.getElementById("inp-tg-token")?.value || "",
            chat_id: document.getElementById("inp-tg-chatid")?.value || "",
            on_deal: Boolean(document.getElementById("tg-flag-deal")?.checked),
            on_delivery: Boolean(document.getElementById("tg-flag-delivery")?.checked),
            on_low_stock: Boolean(document.getElementById("tg-flag-lowstock")?.checked),
            on_message: Boolean(document.getElementById("tg-flag-msg")?.checked),
          }),
        });
        const tokInp = document.getElementById("inp-tg-token");
        if (tokInp && r.telegram_notify?.has_token) {
          tokInp.value = "";
          tokInp.placeholder = `Сохранён (${r.telegram_notify.bot_token_mask || "••••"})`;
        }
        toast("Настройки Telegram-уведомлений сохранены");
      } catch (e) {
        toast(e.message, true);
      }
    };
  }

  const btnTestTg = document.getElementById("btn-test-telegram");
  if (btnTestTg) {
    btnTestTg.onclick = async () => {
      try {
        await withLoading(btnTestTg, async () => {
          const r = await api("/api/telegram/test", {
            method: "POST",
            body: JSON.stringify({
              bot_token: document.getElementById("inp-tg-token")?.value || "",
              chat_id: document.getElementById("inp-tg-chatid")?.value || "",
            }),
          });
          toast(r.message || "Тест Telegram выполнен");
        });
      } catch (e) {
        toast(e.message, true);
      }
    };
  }

  const tgSnowChk = document.getElementById("tg-snow-mode");
  if (tgSnowChk) {
    try {
      const cachedSnow = localStorage.getItem("pw_snow");
      if (cachedSnow !== null) applySnowMode(cachedSnow === "1", false);
    } catch (e) {}
    tgSnowChk.onchange = () => {
      applySnowMode(tgSnowChk.checked, true);
      toast(tgSnowChk.checked ? "Новогодний снег включён" : "Снег отключён");
    };
  }

  const btnCmd = document.getElementById("btn-cmd-palette");
  if (btnCmd) btnCmd.onclick = () => openCmdPalette();
  const cmdBack = document.getElementById("cmd-palette-backdrop");
  if (cmdBack) {
    cmdBack.onclick = (ev) => {
      if (ev.target.id === "cmd-palette-backdrop") closeCmdPalette();
    };
  }
  const cmdInp = document.getElementById("cmd-palette-input");
  if (cmdInp) {
    cmdInp.oninput = () => renderCmdPalette(cmdInp.value);
    cmdInp.onkeydown = (ev) => {
      if (ev.key === "ArrowDown") {
        ev.preventDefault();
        state.cmdPaletteIdx = Math.min(state.cmdPaletteItems.length - 1, state.cmdPaletteIdx + 1);
        highlightCmdSelection();
      } else if (ev.key === "ArrowUp") {
        ev.preventDefault();
        state.cmdPaletteIdx = Math.max(0, state.cmdPaletteIdx - 1);
        highlightCmdSelection();
      } else if (ev.key === "Enter") {
        ev.preventDefault();
        const item = state.cmdPaletteItems[state.cmdPaletteIdx];
        if (item) {
          closeCmdPalette();
          item.run();
        }
      }
    };
  }
  document.getElementById("cmd-palette-list")?.addEventListener("click", (ev) => {
    const btn = ev.target.closest("[data-cmd-idx]");
    if (!btn) return;
    const item = state.cmdPaletteItems[Number(btn.dataset.cmdIdx)];
    if (item) {
      closeCmdPalette();
      item.run();
    }
  });

  document.getElementById("btn-save-filters").onclick = async () => {
    const target = document.getElementById("fl-target").value;
    const allFlag = document.getElementById("tg-fl-all").checked;
    const toggleKey = target === "auto_bump_items" ? "auto_bump_all" : target === "auto_restore_items" ? "auto_restore_all" : "auto_complete_all";
    try {
      await api("/api/automation/toggles", { method: "POST", body: JSON.stringify({ [toggleKey]: allFlag }) });
      await api("/api/automation/lists/save", {
        method: "POST",
        body: JSON.stringify({
          target,
          included: document.getElementById("fl-included").value,
          excluded: document.getElementById("fl-excluded").value,
        }),
      });
      toast("Фильтры сохранены");
      loadAutomation();
    } catch (e) {
      toast(e.message, true);
    }
  };

  document.getElementById("ad-add-form").onsubmit = async (ev) => {
    ev.preventDefault();
    const kws = document.getElementById("ad-keywords").value.split(",").map((s) => s.trim()).filter(Boolean);
    const mode = document.getElementById("ad-mode").value;
    const rawVal = document.getElementById("ad-goods").value;
    const goods = mode === "piece" ? rawVal.split(";").map((s) => s.trim()).filter(Boolean) : [];
    const message = mode === "message" ? [rawVal] : [];
    try {
      await api("/api/automation/auto-delivery/add", {
        method: "POST",
        body: JSON.stringify({ keyphrases: kws, piece: mode === "piece", goods, message }),
      });
      document.getElementById("ad-keywords").value = "";
      document.getElementById("ad-goods").value = "";
      toast("Правило автовыдачи добавлено");
      loadAutomation();
    } catch (e) {
      toast(e.message, true);
    }
  };

  document.getElementById("cmd-add-form").onsubmit = async (ev) => {
    ev.preventDefault();
    try {
      await api("/api/automation/commands/save", {
        method: "POST",
        body: JSON.stringify({
          name: document.getElementById("cmd-name").value,
          text: document.getElementById("cmd-text").value,
        }),
      });
      document.getElementById("cmd-name").value = "";
      document.getElementById("cmd-text").value = "";
      toast("Команда сохранена");
      loadAutomation();
    } catch (e) {
      toast(e.message, true);
    }
  };

  document.getElementById("fast-add-form").onsubmit = async (ev) => {
    ev.preventDefault();
    try {
      await api("/api/automation/fast-replies/add", {
        method: "POST",
        body: JSON.stringify({ text: document.getElementById("fast-text").value }),
      });
      document.getElementById("fast-text").value = "";
      toast("Быстрый ответ добавлен");
      loadAutomation();
    } catch (e) {
      toast(e.message, true);
    }
  };

  document.getElementById("btn-scan-modules").onclick = async () => {
    await api("/api/modules/action", { method: "POST", body: JSON.stringify({ uuid: "00000000-0000-0000-0000-000000000000", action: "scan" }) });
    loadProfileAndModules();
  };

  document.getElementById("btn-run-diag").onclick = async () => {
    const btn = document.getElementById("btn-run-diag");
    try {
      await withLoading(btn, async () => {
        const r = await api("/api/diagnostics");
        const box = document.getElementById("diag-results");
        box.classList.remove("hidden");
        box.innerHTML = r.checks
          .map(
            (c) =>
              `<div class="ad-rule"><span style="display:inline-flex;align-items:center;gap:8px"><span style="color:${c.ok ? "var(--green)" : "var(--red)"};display:inline-flex">${icon(c.ok ? "check" : "x")}</span><strong>${escapeHtml(c.name)}</strong></span><span class="muted-sm">${escapeHtml(c.detail)}</span></div>`
          )
          .join("");
        toast(r.ok ? "Диагностика: всё работает отлично" : "Обнаружены проблемы — см. детали", !r.ok);
        emitQuestEvent("sys:diag");
      });
    } catch (e) {
      toast(e.message, true);
    }
  };

  document.getElementById("btn-export-backup").onclick = async () => {
    try {
      const data = await api("/api/backup/export");
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "wavedesk_backup.json";
      a.click();
      URL.revokeObjectURL(url);
      toast("Резервная копия скачана (без секретных токенов)");
      emitQuestEvent("sys:backup");
    } catch (e) {
      toast(e.message, true);
    }
  };

  document.getElementById("inp-import-backup").onchange = async (ev) => {
    const f = ev.target.files?.[0];
    if (!f) return;
    try {
      const parsed = JSON.parse(await f.text());
      await api("/api/backup/import", { method: "POST", body: JSON.stringify(parsed) });
      toast("Настройки и склад восстановлены из бэкапа!");
      loadDashboard(true);
    } catch (e) {
      toast(e.message, true);
    } finally {
      ev.target.value = "";
    }
  };

  document.getElementById("btn-withdraw-now").onclick = async () => {
    try {
      const r = await api("/api/profile/withdraw", { method: "POST", body: "{}" });
      toast(`Создана заявка на вывод ${r.amount} ₽`);
      loadProfileAndModules();
    } catch (e) {
      toast(e.message, true);
    }
  };

  document.getElementById("dash-go-market").onclick = async () => {
    switchView("items");
    await loadItems();
    if (state.itemsList.length > 0) {
      openMarketCheck(state.itemsList[0].id);
    }
  };
  document.getElementById("dash-go-roi").onclick = () => switchView("reviews");
  document.getElementById("dash-go-diag").onclick = () => {
    switchView("profile");
    document.getElementById("btn-run-diag").click();
  };
  document.getElementById("dash-go-backup").onclick = () => document.getElementById("btn-export-backup").click();

  document.getElementById("btn-logout").onclick = async () => {
    endTour(false);
    closeQuestsModal();
    dismissActiveQuest();
    closeDrawer();
    if (state.pollTimer) clearInterval(state.pollTimer);
    if (state.autoSimTimer) clearInterval(state.autoSimTimer);
    document.getElementById("chk-auto-sim").checked = false;
    state.lastAccSig = "";
    state.lastLogsSig = "";
    await api("/api/auth/logout", { method: "POST", body: "{}" });
    initAuthScreen();
  };

  document.getElementById("btn-quit").onclick = async () => {
    stopKeepalive();
    if (state.pollTimer) clearInterval(state.pollTimer);
    try {
      await api("/api/shutdown", { method: "POST", body: "{}" });
    } catch (e) {}
    window.close();
  };

  // Restore cached theme immediately and bind all theme switchers
  try {
    const cachedTheme = localStorage.getItem("pw_theme");
    if (cachedTheme) applyTheme(cachedTheme, false);
  } catch (e) {}
  document.querySelectorAll("[data-set-theme]").forEach((btn) => {
    btn.onclick = () => {
      const next = btn.dataset.setTheme;
      applyTheme(next, true);
    };
  });

  // First-run welcome modal bindings
  document.getElementById("btn-open-welcome").onclick = () => openWelcome(0);
  document.getElementById("welcome-skip").onclick = () => closeWelcome(true);
  document.getElementById("welcome-back").onclick = () => renderWelcomeSlide(state.welcomeSlide - 1);
  document.getElementById("welcome-real").onclick = () => {
    closeWelcome(true);
    const inp = document.getElementById("input-cookie");
    if (inp) inp.focus();
  };
  document.getElementById("welcome-next").onclick = () => {
    const totalSlides = document.querySelectorAll("#welcome-backdrop .welcome-slide").length;
    if (state.welcomeSlide < totalSlides - 1) {
      renderWelcomeSlide(state.welcomeSlide + 1);
    } else {
      closeWelcome(true);
      document.getElementById("btn-login-demo").click();
    }
  };
  document.getElementById("welcome-backdrop").onclick = (ev) => {
    if (ev.target.id === "welcome-backdrop") closeWelcome(true);
  };

  // Optional practice quests bindings
  document.getElementById("btn-open-quests").onclick = () => openQuestsModal();
  document.getElementById("btn-profile-quests").onclick = () => {
    if (state.onboarding.quests_hidden) {
      state.onboarding.quests_hidden = false;
      persistOnboarding({ quests_hidden: false });
      renderQuestsPill();
    }
    openQuestsModal();
  };
  document.getElementById("quests-close").onclick = () => closeQuestsModal();
  document.getElementById("quests-backdrop").onclick = (ev) => {
    if (ev.target.id === "quests-backdrop") closeQuestsModal();
  };
  document.getElementById("btn-quests-reset").onclick = () => {
    state.onboarding.completed_quests = [];
    state.onboarding.quests_hidden = false;
    persistOnboarding({ reset_quests: true });
    renderQuestsPill();
    renderQuestsList();
    toast("Прогресс задачек сброшен");
  };
  document.getElementById("btn-quests-hide").onclick = () => {
    const nextHidden = !state.onboarding.quests_hidden;
    state.onboarding.quests_hidden = nextHidden;
    persistOnboarding({ quests_hidden: nextHidden });
    renderQuestsPill();
    closeQuestsModal();
    toast(nextHidden ? "Кнопка скрыта — вернуть можно в «Профиль и система → Задачки»" : "Кнопка задачек возвращена в шапку");
  };
  document.getElementById("qc-all").onclick = () => openQuestsModal();
  document.getElementById("qc-close").onclick = () => dismissActiveQuest();
  document.getElementById("qc-focus").onclick = () => focusCurrentQuestTarget();
  document.getElementById("qc-skip-step").onclick = () => {
    if (state.activeQuestFinished) {
      dismissActiveQuest();
      openQuestsModal();
      return;
    }
    advanceQuestStep();
  };

  // Interactive guided tour bindings
  document.getElementById("btn-start-tour").onclick = () => startTour(0);
  document.getElementById("tour-skip").onclick = () => endTour(true);
  document.getElementById("tour-prev").onclick = () => showTourStep(state.tourIndex - 1);
  document.getElementById("tour-next").onclick = () => {
    if (state.tourIndex < getTourSteps().length - 1) {
      showTourStep(state.tourIndex + 1);
    } else {
      endTour(true);
      switchView("dashboard");
      toast("Обучение завершено — его можно открыть снова кнопкой «Обучение»");
    }
  };

  window.addEventListener("resize", () => {
    if (state.tourIndex >= 0) positionTour();
  });

  document.addEventListener("keydown", (ev) => {
    const tag = (document.activeElement?.tagName || "").toLowerCase();
    const inField = tag === "input" || tag === "textarea" || tag === "select";

    if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === "k") {
      if (!document.getElementById("app-shell")?.classList.contains("hidden")) {
        ev.preventDefault();
        if (document.getElementById("cmd-palette-backdrop")?.classList.contains("hidden")) {
          openCmdPalette();
        } else {
          closeCmdPalette();
        }
      }
      return;
    }

    if (ev.key === "Escape") {
      if (!document.getElementById("cmd-palette-backdrop")?.classList.contains("hidden")) {
        closeCmdPalette();
        return;
      }
      if (!document.getElementById("mp-connect-backdrop").classList.contains("hidden")) {
        closeMpModal();
        return;
      }
      if (!document.getElementById("lan-qr-backdrop").classList.contains("hidden")) {
        closeQrModal();
        return;
      }
      if (document.getElementById("sidebar-drawer")?.classList.contains("drawer-open")) {
        closeDrawer();
        return;
      }
      if (!document.getElementById("modal-backdrop").classList.contains("hidden")) {
        closeModal();
        return;
      }
      if (!document.getElementById("quests-backdrop").classList.contains("hidden")) {
        closeQuestsModal();
        return;
      }
      if (!document.getElementById("welcome-backdrop").classList.contains("hidden")) {
        closeWelcome(true);
        return;
      }
      if (state.tourIndex >= 0) {
        endTour(true);
        return;
      }
    }

    if (!inField && state.tourIndex >= 0) {
      if (ev.key === "ArrowRight") {
        ev.preventDefault();
        document.getElementById("tour-next").click();
      } else if (ev.key === "ArrowLeft" && state.tourIndex > 0) {
        ev.preventDefault();
        document.getElementById("tour-prev").click();
      }
    }
  });

  await initAuthScreen();
  state.bootDone = true;
  if (!state.lanLocked) {
    startKeepalive();
  }
});

// --- SPARKLINE & FIRST-RUN WELCOME / GUIDED TOUR ---
function renderSparkline(points) {
  const line = document.getElementById("spark-line");
  const area = document.getElementById("spark-area");
  if (!line || !area || !points.length) return;
  const sig = points.join(",");
  if (state.lastSparkSig === sig) return;
  state.lastSparkSig = sig;
  const w = 220;
  const h = 52;
  const maxVal = Math.max(4, ...points);
  const stepX = points.length > 1 ? w / (points.length - 1) : w;
  const coords = points.map((v, i) => {
    const x = Math.round(i * stepX * 10) / 10;
    const y = Math.round((h - 8 - (v / maxVal) * (h - 16)) * 10) / 10;
    return [x, y];
  });
  const d = coords.map(([x, y], i) => `${i === 0 ? "M" : "L"}${x} ${y}`).join(" ");
  line.setAttribute("d", d);
  area.setAttribute("d", `${d} L${w} ${h} L0 ${h} Z`);
}

function persistOnboarding(patch) {
  state.onboarding = { ...state.onboarding, ...patch };
  api("/api/ui/onboarding", { method: "POST", body: JSON.stringify(patch) }).catch(() => {});
}

// --- OPTIONAL PRACTICE QUESTS ("Задачки по выбору") ---
function isQuestDone(qid) {
  return (state.onboarding.completed_quests || []).includes(qid);
}

function renderQuestsPill() {
  const btn = document.getElementById("btn-open-quests");
  const cnt = document.getElementById("quests-pill-count");
  const drawerCnt = document.getElementById("drawer-quests-count");
  const total = PRACTICE_QUESTS.length;
  const done = PRACTICE_QUESTS.filter((q) => isQuestDone(q.id)).length;
  const label = done >= total ? "Готово" : `${done}/${total}`;
  if (drawerCnt) drawerCnt.textContent = label;
  if (!btn || !cnt) return;
  btn.classList.toggle("hidden", Boolean(state.onboarding.quests_hidden));
  btn.classList.toggle("all-done", done >= total);
  cnt.textContent = label;
}

function openQuestsModal() {
  renderQuestsList();
  document.getElementById("quests-backdrop").classList.remove("hidden");
}

function closeQuestsModal() {
  document.getElementById("quests-backdrop").classList.add("hidden");
}

function renderQuestsList() {
  const list = document.getElementById("quests-list");
  const bar = document.getElementById("quests-progress-bar");
  const txt = document.getElementById("quests-progress-text");
  const hideBtn = document.getElementById("btn-quests-hide");
  if (!list) return;

  const total = PRACTICE_QUESTS.length;
  const doneCount = PRACTICE_QUESTS.filter((q) => isQuestDone(q.id)).length;
  const pct = Math.round((doneCount / total) * 100);
  if (bar) bar.style.width = `${pct}%`;
  if (txt) {
    txt.textContent =
      doneCount >= total
        ? `Все ${total} задач пройдены — вы ориентируетесь в приложении как рыба в воде!`
        : `Пройдено ${doneCount} из ${total} · выберите любую задачу — тренер проведёт по шагам`;
  }
  if (hideBtn) {
    hideBtn.textContent = state.onboarding.quests_hidden ? "Показать кнопку в шапке" : "Скрыть кнопку в шапке";
  }

  list.innerHTML = PRACTICE_QUESTS.map((q) => {
    const done = isQuestDone(q.id);
    const isRunning = state.activeQuestId === q.id && !state.activeQuestFinished;
    return `
      <div class="quest-item ${done ? "done" : ""}">
        <button type="button" class="quest-check" aria-label="${done ? "Снять отметку" : "Отметить выполненной"}" data-quest-toggle="${escapeHtml(q.id)}">${icon("check")}</button>
        <div class="quest-info">
          <div class="quest-title-row">
            <span class="quest-title">${escapeHtml(q.title)}</span>
            <span class="quest-tag">${escapeHtml(q.tag)}</span>
          </div>
          <span class="quest-why-preview"><strong>Зачем:</strong> ${escapeHtml(q.whySummary)}</span>
        </div>
        <button type="button" class="btn ${done ? "btn-ghost" : isRunning ? "btn-accent" : "btn-primary"} btn-xs" data-quest-launch="${escapeHtml(q.id)}">${done ? "Повторить" : isRunning ? "Идёт…" : "Начать"}</button>
      </div>
    `;
  }).join("");
}

window.toggleQuest = (qid) => {
  const cur = state.onboarding.completed_quests || [];
  if (cur.includes(qid)) {
    state.onboarding.completed_quests = cur.filter((x) => x !== qid);
    persistOnboarding({ uncomplete_quest: qid });
  } else {
    state.onboarding.completed_quests = [...cur, qid];
    persistOnboarding({ complete_quest: qid });
    if (state.activeQuestId === qid) dismissActiveQuest();
  }
  renderQuestsPill();
  renderQuestsList();
};

window.launchQuest = (qid) => {
  const q = PRACTICE_QUESTS.find((x) => x.id === qid);
  if (!q) return;
  closeQuestsModal();
  state.activeQuestId = q.id;
  state.activeQuestFinished = false;
  state.activeQuestStep = 0;

  // If Step 1 is purely "go to view X" and we are already on view X, jump straight to Step 2
  const firstStep = q.steps[0];
  if (firstStep && firstStep.trigger === `view:${state.view}` && q.steps.length > 1) {
    state.activeQuestStep = 1;
  } else if (firstStep && firstStep.view && state.view !== firstStep.view && !firstStep.trigger.startsWith("view:")) {
    switchView(firstStep.view);
  }

  renderQuestCoach();
  focusCurrentQuestTarget();
};

function renderQuestCoach() {
  const coach = document.getElementById("quest-coach");
  if (!coach) return;
  const q = PRACTICE_QUESTS.find((x) => x.id === state.activeQuestId);
  if (!q) {
    coach.classList.add("hidden");
    return;
  }

  coach.classList.remove("hidden");
  coach.classList.toggle("qc-done", Boolean(state.activeQuestFinished));
  document.getElementById("qc-task-title").textContent = q.title;

  const dots = document.getElementById("qc-steps-dots");
  dots.innerHTML = q.steps
    .map((_, i) => {
      const cls = state.activeQuestFinished || i < state.activeQuestStep ? "done" : i === state.activeQuestStep ? "active" : "";
      return `<i class="${cls}"></i>`;
    })
    .join("");

  const badge = document.getElementById("qc-step-badge");
  const focusBtn = document.getElementById("qc-focus");
  const skipBtn = document.getElementById("qc-skip-step");

  const doLabel = document.getElementById("qc-do-label");
  if (state.activeQuestFinished) {
    badge.textContent = "Задача выполнена";
    badge.className = "badge badge-ok";
    if (doLabel) doLabel.textContent = "Итог";
    document.getElementById("qc-do-text").textContent = q.doneSummary;
    document.getElementById("qc-why-text").textContent = `Вы освоили навык: ${q.whySummary}`;
    focusBtn.classList.add("hidden");
    skipBtn.textContent = "Выбрать следующую";
    return;
  }

  const step = q.steps[state.activeQuestStep];
  badge.textContent = `Шаг ${state.activeQuestStep + 1} из ${q.steps.length}`;
  badge.className = "badge badge-demo";
  if (doLabel) doLabel.textContent = "Что сделать";
  document.getElementById("qc-do-text").textContent = step.doText;
  document.getElementById("qc-why-text").textContent = step.whyText;
  focusBtn.classList.remove("hidden");
  skipBtn.textContent = state.activeQuestStep === q.steps.length - 1 ? "Завершить" : "Дальше";
}

function focusCurrentQuestTarget() {
  if (!state.activeQuestId || state.activeQuestFinished) return;
  const q = PRACTICE_QUESTS.find((x) => x.id === state.activeQuestId);
  const step = q?.steps?.[state.activeQuestStep];
  if (!step) return;

  if (step.view && !step.trigger.startsWith("view:") && state.view !== step.view) {
    switchView(step.view);
  }

  let tries = 0;
  const tryPulse = () => {
    const el = document.querySelector(step.target);
    if (!el) {
      if (++tries < 10) setTimeout(tryPulse, 120);
      return;
    }
    el.scrollIntoView({ block: "nearest", behavior: "smooth" });
    el.classList.remove("quest-pulse");
    void el.offsetWidth;
    el.classList.add("quest-pulse");
    setTimeout(() => el.classList.remove("quest-pulse"), 4800);
  };
  setTimeout(tryPulse, 120);
}

function advanceQuestStep() {
  const q = PRACTICE_QUESTS.find((x) => x.id === state.activeQuestId);
  if (!q || state.activeQuestFinished) return;

  if (state.activeQuestStep < q.steps.length - 1) {
    state.activeQuestStep += 1;
    renderQuestCoach();
    focusCurrentQuestTarget();
  } else {
    state.activeQuestFinished = true;
    completeQuest(q.id);
    renderQuestCoach();
  }
}

function emitQuestEvent(eventName) {
  if (!state.activeQuestId || state.activeQuestFinished) return;
  const q = PRACTICE_QUESTS.find((x) => x.id === state.activeQuestId);
  const step = q?.steps?.[state.activeQuestStep];
  if (!step || step.trigger !== eventName) return;
  advanceQuestStep();
}

function dismissActiveQuest() {
  state.activeQuestId = null;
  state.activeQuestStep = 0;
  state.activeQuestFinished = false;
  const coach = document.getElementById("quest-coach");
  if (coach) coach.classList.add("hidden");
}

function completeQuest(qid) {
  const q = PRACTICE_QUESTS.find((x) => x.id === qid);
  if (!q) return;
  const cur = state.onboarding.completed_quests || [];
  if (cur.includes(qid)) return;

  state.onboarding.completed_quests = [...cur, qid];
  persistOnboarding({ complete_quest: qid });
  renderQuestsPill();
  if (!document.getElementById("quests-backdrop").classList.contains("hidden")) {
    renderQuestsList();
  }
  const doneCount = PRACTICE_QUESTS.filter((x) => isQuestDone(x.id)).length;
  toast(`Задача выполнена: «${q.title}» (${doneCount}/${PRACTICE_QUESTS.length})`);
}

function openWelcome(slideIdx = 0) {
  document.getElementById("welcome-backdrop").classList.remove("hidden");
  renderWelcomeSlide(slideIdx);
}

function closeWelcome(markDone = true) {
  const el = document.getElementById("welcome-backdrop");
  if (el) el.classList.add("hidden");
  if (markDone && !state.onboarding.welcome_done) {
    persistOnboarding({ welcome_done: true });
  }
}

function renderWelcomeSlide(idx) {
  const slides = document.querySelectorAll("#welcome-backdrop .welcome-slide");
  const clamped = Math.max(0, Math.min(slides.length - 1, idx));
  state.welcomeSlide = clamped;

  slides.forEach((s, i) => {
    const show = i === clamped;
    s.classList.toggle("hidden", !show);
    if (show) {
      s.style.animation = "none";
      void s.offsetWidth;
      s.style.animation = "";
    }
  });
  document.querySelectorAll("#welcome-dots .dot").forEach((d, i) => {
    d.classList.toggle("active", i === clamped);
    d.classList.toggle("done", i < clamped);
  });

  document.getElementById("welcome-back").disabled = clamped === 0;
  const isLast = clamped === slides.length - 1;
  document.getElementById("welcome-real").classList.toggle("hidden", !isLast);
  document.getElementById("welcome-next").innerHTML = isLast
    ? `${icon("play")}Запустить демо`
    : `Далее ${icon("arrow-right")}`;
}

function getTourSteps() {
  return [
    {
      view: "dashboard",
      target: "#account-card",
      title: "Аккаунт и баланс",
      text: "Здесь показаны текущий профиль, режим работы («Демо» или реальный аккаунт) и ваш баланс с индикатором доступных к выводу средств.",
    },
    {
      view: "dashboard",
      target: "#theme-switcher-top",
      title: "4 стиля оформления",
      text: "Переключайте стиль приложения в один клик: тёмное стекло «Обсидиан», золотой «Терминал», «Светлая» студия или сетка «Изумруд».",
    },
    {
      view: "dashboard",
      target: () => (state.isDemo ? "#demo-sim-bar" : "#logs-list"),
      title: () => (state.isDemo ? "Симулятор демо-режима" : "Лента событий"),
      text: () =>
        state.isDemo
          ? "Нажмите «+ Сделка» или «+ Сообщение» — бот отработает событие локально, ничего не отправляя в Playerok."
          : "В реальном времени здесь отображаются входящие сообщения, новые сделки, автовыдачи и действия планировщика.",
    },
    {
      view: "dashboard",
      target: "#tools-card",
      title: "Быстрые инструменты",
      text: "Отсюда в один клик открываются анализ цен конкурентов, сводка по чистой прибыли и ROI, диагностика системы и экспорт резервной копии.",
    },
    {
      view: "warehouse",
      target: "#wh-ingest-card",
      title: "Умный склад и авто-расфасовка",
      text: "Вставьте ключи, аккаунты (логин:пароль) или ссылки пачкой — бот разложит их по полкам, отсеет дубли и выдаст покупателю сразу после оплаты.",
    },
    {
      view: "warehouse",
      target: "#wh-shelves-grid",
      title: "Себестоимость и шаблон выдачи",
      text: "На каждой полке нажмите «Цена и шаблон», чтобы указать себестоимость 1 шт. для расчёта ROI и задать собственный текст сообщения при выдаче.",
    },
    {
      view: "items",
      target: "#items-card",
      title: "Товары и анализ рынка",
      text: "Управляйте лотами, поднимайте позиции и нажимайте «Рынок» у любого товара — откроется сравнение с конкурентами и кнопка применения рекомендуемой цены.",
    },
    {
      view: "reviews",
      target: "#stats-card",
      title: "Отзывы, чистая прибыль и ROI",
      text: "Таблица автоматически вычитает себестоимость выданных товаров со склада из выручки и показывает чистую прибыль и ROI за сутки, неделю, месяц и всё время.",
    },
    {
      view: "automation",
      target: "#auto-main-card",
      title: "Автоматизация продаж",
      text: "Настройте автоподнятие лотов, восстановление проданных, автовывод средств, чёрный список, ночной график и пользовательские !команды.",
    },
    {
      view: "profile",
      target: "#system-panel",
      title: "Диагностика, бэкап и повтор обучения",
      text: "Проверяйте систему, сохраняйте резервную копию настроек (.json) без секретных cookie, а само обучение всегда можно открыть кнопкой «Обучение» слева.",
    },
  ];
}

function startTour(stepIdx = 0) {
  if (document.getElementById("app-shell").classList.contains("hidden")) return;
  document.getElementById("tour-layer").classList.remove("hidden");
  document.getElementById("tour-card").classList.remove("hidden");
  showTourStep(stepIdx);
}

function endTour(markDone = true) {
  state.tourIndex = -1;
  const layer = document.getElementById("tour-layer");
  const card = document.getElementById("tour-card");
  const spot = document.getElementById("tour-spot");
  if (layer) layer.classList.add("hidden");
  if (card) card.classList.add("hidden");
  if (spot) spot.style.width = "";
  if (markDone && !state.onboarding.tour_done) {
    persistOnboarding({ tour_done: true });
  }
}

function showTourStep(idx) {
  const steps = getTourSteps();
  const clamped = Math.max(0, Math.min(steps.length - 1, idx));
  state.tourIndex = clamped;
  const step = steps[clamped];

  if (state.view !== step.view) {
    switchView(step.view);
  }

  const title = typeof step.title === "function" ? step.title() : step.title;
  const text = typeof step.text === "function" ? step.text() : step.text;
  document.getElementById("tour-count").textContent = `Шаг ${clamped + 1} из ${steps.length}`;
  document.getElementById("tour-bar").style.width = `${Math.round(((clamped + 1) / steps.length) * 100)}%`;
  document.getElementById("tour-title").textContent = title;
  document.getElementById("tour-text").textContent = text;
  document.getElementById("tour-prev").disabled = clamped === 0;
  document.getElementById("tour-next").textContent = clamped === steps.length - 1 ? "Готово" : "Далее";

  const spot = document.getElementById("tour-spot");
  const card = document.getElementById("tour-card");
  const wasUnpositioned = !spot.style.width;
  if (wasUnpositioned) {
    spot.style.transition = "none";
    card.style.transition = "none";
  }
  positionTour();
  if (wasUnpositioned) {
    void spot.offsetWidth;
    spot.style.transition = "";
    card.style.transition = "";
  }
  setTimeout(() => positionTour(), 140);
  setTimeout(() => positionTour(), 360);
}

function positionTour() {
  if (state.tourIndex < 0) return;
  const steps = getTourSteps();
  const step = steps[state.tourIndex];
  if (!step) return;

  const sel = typeof step.target === "function" ? step.target() : step.target;
  const el = document.querySelector(sel);
  const spot = document.getElementById("tour-spot");
  const card = document.getElementById("tour-card");
  if (!el || !spot || !card) return;

  el.scrollIntoView({ block: "nearest", behavior: "instant" });
  const r = el.getBoundingClientRect();
  const pad = 6;
  const vw = window.innerWidth;
  const vh = window.innerHeight;

  const top = Math.max(8, r.top - pad);
  const left = Math.max(8, r.left - pad);
  const width = Math.min(vw - left - 8, r.width + pad * 2);
  const height = Math.min(vh - top - 8, Math.max(36, r.height + pad * 2));

  spot.style.top = `${top}px`;
  spot.style.left = `${left}px`;
  spot.style.width = `${width}px`;
  spot.style.height = `${height}px`;

  const cardRect = card.getBoundingClientRect();
  const cw = cardRect.width || 340;
  const ch = cardRect.height || 180;
  const gap = 14;

  let cTop;
  let cLeft;

  // Prefer placing to the right when spotlighting narrow sidebar elements
  if (left + width + gap + cw <= vw - 12 && width < vw * 0.45) {
    cLeft = left + width + gap;
    cTop = Math.max(12, Math.min(vh - ch - 12, top));
  } else if (top + height + gap + ch <= vh - 12) {
    cTop = top + height + gap;
    cLeft = Math.max(12, Math.min(vw - cw - 12, left));
  } else if (top - gap - ch >= 12) {
    cTop = top - gap - ch;
    cLeft = Math.max(12, Math.min(vw - cw - 12, left));
  } else {
    cTop = Math.max(12, vh - ch - 16);
    cLeft = Math.max(12, vw - cw - 16);
  }

  card.style.top = `${cTop}px`;
  card.style.left = `${cLeft}px`;
}


// --- v1.4.0 UNIFIED 3-MARKETPLACE OVERVIEW & COMMAND PALETTE (Ctrl+K) ---
function renderMarketplaceOverview(ov) {
  if (!ov || !Array.isArray(ov.platforms)) return;
  const sig = JSON.stringify([ov.total_balance, ov.connected_count, ov.platforms.map((p) => [p.id, p.connected, p.active, p.mode, p.balance, p.deals_new])]);
  if (state.lastOvSig === sig) return;
  state.lastOvSig = sig;

  const totalEl = document.getElementById("ov-total-balance");
  const badgeEl = document.getElementById("ov-connected-badge");
  const gridEl = document.getElementById("ov-platforms-grid");
  if (totalEl) totalEl.textContent = `${Math.round(Number(ov.total_balance || 0)).toLocaleString("ru-RU")} ₽`;
  if (badgeEl) {
    badgeEl.textContent = `${ov.connected_count || 0} из ${ov.total_platforms || 3} онлайн`;
    badgeEl.className = `badge ${(ov.connected_count || 0) > 0 ? "badge-ok" : "badge-warn"}`;
  }
  if (!gridEl) return;

  gridEl.innerHTML = ov.platforms
    .map((p) => {
      const dotMode = p.connected ? (p.mode === "live" ? "live" : "demo") : "off";
      const modeLbl = p.connected ? (p.mode === "live" ? "Live" : "Демо") : "Выкл";
      const badgeCls = p.connected ? (p.mode === "live" ? "badge-ok" : "badge-demo") : "badge-warn";
      const balTxt = p.connected ? `${Math.round(Number(p.balance || 0)).toLocaleString("ru-RU")} ₽` : "Подключить";
      const subTxt = p.connected
        ? `@${p.username || p.id} · сделок: ${p.deals_new || 0}`
        : "Нажмите для настройки";
      return `
        <button type="button" class="ov-mp-tile ${p.active ? "active" : ""}" data-ov-mp="${escapeHtml(p.id)}">
          <div class="ov-mp-top">
            <span class="ov-mp-name"><span class="mp-dot mp-dot--${dotMode}"></span>${escapeHtml(p.name)}</span>
            <span class="badge ${badgeCls}">${modeLbl}</span>
          </div>
          <div class="ov-mp-bal">${escapeHtml(balTxt)}</div>
          <div class="muted-sm">${escapeHtml(subTxt)}</div>
        </button>
      `;
    })
    .join("");
}

function getCmdPaletteCatalog() {
  return [
    { cat: "Раздел", icon: "activity", title: "Монитор продаж и автовыдачи", keys: "monitor dashboard главная", run: () => switchView("dashboard") },
    { cat: "Раздел", icon: "warehouse", title: "Умный склад и полки", keys: "warehouse склад ключи", run: () => switchView("warehouse") },
    { cat: "Раздел", icon: "message", title: "Чаты с покупателями", keys: "chats чаты сообщения", run: () => switchView("chats") },
    { cat: "Раздел", icon: "receipt", title: "Сделки и заказы", keys: "deals сделки заказы", run: () => switchView("deals") },
    { cat: "Раздел", icon: "tag", title: "Товары и Шпион рынка", keys: "items рынок товары цены", run: () => switchView("items") },
    { cat: "Раздел", icon: "star", title: "Отзывы, прибыль и ROI", keys: "reviews profit прибыль roi", run: () => switchView("reviews") },
    { cat: "Раздел", icon: "zap", title: "Автоматизация, автоцена и Telegram", keys: "automation автоцена telegram бот", run: () => switchView("automation") },
    { cat: "Раздел", icon: "user", title: "Профиль, бэкап, темы и Lite-режим", keys: "profile система бэкап lite", run: () => switchView("profile") },

    { cat: "Площадка", icon: "globe", title: "Переключиться на Playerok", keys: "playerok плеерок", run: () => selectPlatform("playerok") },
    { cat: "Площадка", icon: "globe", title: "Переключиться на FunPay", keys: "funpay фанпей", run: () => selectPlatform("funpay") },
    { cat: "Площадка", icon: "globe", title: "Переключиться на GGSel", keys: "ggsel ггсел digiseller", run: () => selectPlatform("ggsel") },
    { cat: "Площадка", icon: "plus", title: "Подключить или настроить площадки", keys: "connect площадки", run: () => openMpModal() },

    { cat: "Действие", icon: "chart", title: "Запустить умную автоцену (−1 ₽)", keys: "reprice автоцена демпинг цены", run: () => document.getElementById("btn-dash-reprice")?.click() },
    { cat: "Действие", icon: "arrow-up", title: "Поднять все активные лоты", keys: "bump поднять лоты", run: () => document.getElementById("btn-bump-now")?.click() },
    { cat: "Действие", icon: "smartphone", title: "Доступ с телефона (QR и PIN)", keys: "qr pin lan телефон android iphone", run: () => openQrModal() },
    { cat: "Действие", icon: "shield", title: "Проверить систему (Диагностика)", keys: "diagnostics диагностика проверка", run: () => { switchView("profile"); document.getElementById("btn-run-diag")?.click(); } },
    { cat: "Действие", icon: "download", title: "Скачать безопасную резервную копию", keys: "backup бэкап копия", run: () => document.getElementById("btn-export-backup")?.click() },
    { cat: "Действие", icon: "pause", title: "Пауза / Возобновить автоматизацию", keys: "pause пауза стоп", run: () => document.getElementById("btn-toggle-pause")?.click() },

    { cat: "Тема", icon: "palette", title: "Тема: Арктика (Зимнее стекло)", keys: "winter arctic арктика зима снег", run: () => { applyTheme("winter", true); toast("Тема: Арктика"); } },
    { cat: "Тема", icon: "palette", title: "Тема: Обсидиан", keys: "obsidian обсидиан", run: () => { applyTheme("obsidian", true); toast("Тема: Обсидиан"); } },
    { cat: "Тема", icon: "palette", title: "Тема: Терминал", keys: "terminal терминал золото", run: () => { applyTheme("terminal", true); toast("Тема: Терминал"); } },
    { cat: "Тема", icon: "palette", title: "Тема: Светлая студия", keys: "light светлая", run: () => { applyTheme("light", true); toast("Тема: Светлая"); } },
    { cat: "Тема", icon: "palette", title: "Тема: Изумруд", keys: "emerald изумруд", run: () => { applyTheme("emerald", true); toast("Тема: Изумруд"); } },
    { cat: "Эффекты", icon: "snowflake", title: "Включить / Выключить новогодний снег", keys: "snow снег зима", run: () => { applySnowMode(!state.snowEnabled, true); toast(state.snowEnabled ? "Новогодний снег включён" : "Снег отключён"); } },
    { cat: "Графика", icon: "cpu", title: "Включить Лёгкий режим (для слабых ПК)", keys: "lite perf лёгкий слабый", run: () => { applyPerfMode("lite", true); toast("Включён Лёгкий режим (Lite)"); } },
    { cat: "Графика", icon: "cpu", title: "Включить Полный режим анимаций", keys: "full perf полный анимации", run: () => { applyPerfMode("full", true); toast("Включён Полный режим"); } },
  ];
}

function openCmdPalette() {
  const back = document.getElementById("cmd-palette-backdrop");
  const inp = document.getElementById("cmd-palette-input");
  if (!back || !inp) return;
  back.classList.remove("hidden");
  inp.value = "";
  renderCmdPalette("");
  setTimeout(() => inp.focus(), 30);
}

function closeCmdPalette() {
  document.getElementById("cmd-palette-backdrop")?.classList.add("hidden");
}

function renderCmdPalette(query) {
  const q = String(query || "").trim().toLowerCase();
  const all = getCmdPaletteCatalog();
  const filtered = q
    ? all.filter((it) => `${it.title} ${it.cat} ${it.keys}`.toLowerCase().includes(q))
    : all;
  state.cmdPaletteItems = filtered;
  state.cmdPaletteIdx = 0;

  const box = document.getElementById("cmd-palette-list");
  if (!box) return;
  if (!filtered.length) {
    box.innerHTML = `<div class="muted-sm" style="padding:14px;text-align:center">Ничего не найдено</div>`;
    return;
  }
  box.innerHTML = filtered
    .map(
      (it, idx) => `
      <button type="button" class="cmd-item ${idx === 0 ? "selected" : ""}" data-cmd-idx="${idx}">
        <span class="cmd-item-left">${icon(it.icon)}<span>${escapeHtml(it.title)}</span></span>
        <span class="cmd-item-cat">${escapeHtml(it.cat)}</span>
      </button>
    `
    )
    .join("");
}

function highlightCmdSelection() {
  const items = document.querySelectorAll("#cmd-palette-list .cmd-item");
  items.forEach((el, idx) => {
    const sel = idx === state.cmdPaletteIdx;
    el.classList.toggle("selected", sel);
    if (sel) el.scrollIntoView({ block: "nearest" });
  });
}
