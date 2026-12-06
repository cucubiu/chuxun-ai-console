/* 本地 AI 控制台 · 前端逻辑（无框架、无构建，改完刷新即生效） */

const REFRESH_MS = 3000;
// 打包档不显示这两张卡：它们是本项目另一套自用程序，别人的机器上不存在
const SELF_ONLY_SERVICES = new Set(["workbench", "vcclient"]);
const STATUS_TEXT = { online: "在线", degraded: "无响应", offline: "离线" };
const METER_HINTS = {
  vram: {
    ok: "还有余量，但仍只建议同时开一个吃显存的大件",
    warn: "余量不多：生图前先卸本地模型，变声前先关 ComfyUI",
    danger: "已经到红线：再开一个大件，AMD 驱动会重置（Display 4101）",
  },
  ram: {
    ok: "内存不是显存：模型权重在显存，进程和缓存吃的是这里",
    warn: "内存过半：浏览器标签页和 Python 子进程是常见大头",
    danger: "内存吃紧：系统会开始把页面文件当内存用，速度掉一个量级",
  },
};

const els = {
  app: document.getElementById("app"),
  dash: document.getElementById("dash"),
  splitter: document.getElementById("splitter"),
  stage: document.getElementById("stage"),
  stageRail: document.getElementById("stage-rail"),
  stageFocus: document.getElementById("stage-focus"),
  stageLoad: document.getElementById("stage-load"),
  ctxmenu: document.getElementById("ctxmenu"),
  stageTabs: document.getElementById("stage-tabs"),
  releaseVram: document.getElementById("release-vram"),
  gameMode: document.getElementById("game-mode"),
  botTabs: document.getElementById("bot-tabs"),
  botPanel: document.getElementById("bot-panel"),
  botTitle: document.getElementById("bot-title"),
  botSub: document.getElementById("bot-sub"),
  botBadges: document.getElementById("bot-badges"),
  botModes: document.getElementById("bot-modes"),
  botChain: document.getElementById("bot-chain"),
  botLogs: document.getElementById("bot-logs"),
  botLogsPath: document.getElementById("bot-logs-path"),
  botWarm: document.getElementById("bot-warm"),
  botClear: document.getElementById("bot-clear"),
  botCloudSelect: document.getElementById("bot-cloud-select"),
  botCloudGo: document.getElementById("bot-cloud-go"),
  botModelRow: document.getElementById("bot-model-row"),
  botModelSelect: document.getElementById("bot-model-select"),
  botModelApply: document.getElementById("bot-model-apply"),
  botModelVerify: document.getElementById("bot-model-verify"),
  botModelHint: document.getElementById("bot-model-hint"),
  botModelList: document.getElementById("bot-model-list"),
  botModelsWarm: document.getElementById("bot-models-warm"),
  botModelsUnload: document.getElementById("bot-models-unload"),
  botModelsHint: document.getElementById("bot-models-hint"),
  botPlatformList: document.getElementById("bot-platform-list"),
  botPlatformHint: document.getElementById("bot-platform-hint"),
  botRefresh: document.getElementById("bot-refresh"),
  botNative: document.getElementById("bot-native"),
  envBanner: document.getElementById("env-banner"),
  setupDialog: document.getElementById("setup-dialog"),
  setupBody: document.getElementById("setup-body"),
  setupNote: document.getElementById("setup-note"),
  setupSave: document.getElementById("setup-save"),
  setupRedetect: document.getElementById("setup-redetect"),
  setupOpen: document.getElementById("setup-open"),
  addService: document.getElementById("add-service"),
  folderDialog: document.getElementById("folder-dialog"),
  folderRoots: document.getElementById("folder-roots"),
  folderPath: document.getElementById("folder-path"),
  folderList: document.getElementById("folder-list"),
  folderUp: document.getElementById("folder-up"),
  folderChoose: document.getElementById("folder-choose"),

  genPanel: document.getElementById("gen-panel"),
  genPrompt: document.getElementById("gen-prompt"),
  genSize: document.getElementById("gen-size"),
  genHires: document.getElementById("gen-hires"),
  genEngine: document.getElementById("gen-engine"),
  genCheckpoint: document.getElementById("gen-checkpoint"),
  genRun: document.getElementById("gen-run"),
  genStatus: document.getElementById("gen-status"),
  genEmpty: document.getElementById("gen-empty"),
  genImage: document.getElementById("gen-image"),
  genGallery: document.getElementById("gen-gallery"),
  genSeed: document.getElementById("gen-seed"),
  genSeedRandom: document.getElementById("gen-seed-random"),
  genReverse: document.getElementById("gen-reverse"),
  genTranslate: document.getElementById("gen-translate"),
  genTranslateOn: document.getElementById("gen-translate-on"),
  genTranslateModel: document.getElementById("gen-translate-model"),
  genTranslateHint: document.getElementById("gen-translate-hint"),
  genFile: document.getElementById("gen-file"),
  genDelete: document.getElementById("gen-delete"),
  genDownload: document.getElementById("gen-download"),
  genWorkflow: document.getElementById("gen-workflow"),
  notice: document.getElementById("notice"),
  galleryTip: document.getElementById("gallery-tip"),
  confirmDialog: document.getElementById("confirm-dialog"),
  confirmText: document.getElementById("confirm-text"),
  confirmOk: document.getElementById("confirm-ok"),
  confirmCancel: document.getElementById("confirm-cancel"),
  genFree: document.getElementById("gen-free"),
  genProgress: document.getElementById("gen-progress"),
  galleryView: document.getElementById("gallery-view"),
  gallerySelectDelete: document.getElementById("gallery-select-delete"),
  gallerySelectDownload: document.getElementById("gallery-select-download"),
  galleryModeConfirm: document.getElementById("gallery-mode-confirm"),
  galleryModeCancel: document.getElementById("gallery-mode-cancel"),
  chatNew: document.getElementById("chat-new"),
  chatList: document.getElementById("chat-list"),
  galleryMasonry: document.getElementById("gallery-masonry"),
  lightboxDialog: document.getElementById("lightbox-dialog"),
  lightboxImage: document.getElementById("lightbox-image"),
  lightboxTitle: document.getElementById("lightbox-title"),
  lightboxDelete: document.getElementById("lightbox-delete"),
  chatPanel: document.getElementById("chat-panel"),
  chatModel: document.getElementById("chat-model"),
  chatCloud: document.getElementById("chat-cloud"),
  cloudDialog: document.getElementById("cloud-dialog"),
  cloudList: document.getElementById("cloud-list"),
  cloudName: document.getElementById("cloud-name"),
  cloudBase: document.getElementById("cloud-base"),
  cloudKey: document.getElementById("cloud-key"),
  cloudModel: document.getElementById("cloud-model"),
  cloudTest: document.getElementById("cloud-test"),
  cloudSave: document.getElementById("cloud-save"),
  cloudHint: document.getElementById("cloud-hint"),
  chatModels: document.getElementById("chat-models"),
  chatClear: document.getElementById("chat-clear"),
  chatStatus: document.getElementById("chat-status"),
  chatLog: document.getElementById("chat-log"),
  chatForm: document.getElementById("chat-form"),
  chatInput: document.getElementById("chat-input"),
  chatSend: document.getElementById("chat-send"),
  chatAttach: document.getElementById("chat-attach"),
  chatFile: document.getElementById("chat-file"),
  chatFileInput: document.getElementById("chat-file-input"),
  chatRow: document.querySelector(".chat__row"),
  stageIcon: document.getElementById("stage-icon"),
  stageTitle: document.getElementById("stage-title"),
  stageSub: document.getElementById("stage-sub"),
  stageState: document.getElementById("stage-state"),
  stageReload: document.getElementById("stage-reload"),
  stageExternal: document.getElementById("stage-external"),
  stageClose: document.getElementById("stage-close"),
  stageFrame: document.getElementById("stage-frame"),
  stagePlaceholder: document.getElementById("stage-placeholder"),
  phTitle: document.getElementById("stage-ph-title"),
  phNote: document.getElementById("stage-ph-note"),
  rings: document.getElementById("rings"),
  cards: document.getElementById("cards"),
  pill: document.getElementById("summary-pill"),
  refresh: document.getElementById("refresh-btn"),
  theme: document.getElementById("theme-btn"),
  banner: document.getElementById("banner"),
  metaHost: document.getElementById("meta-host"),
  metaUpdated: document.getElementById("meta-updated"),
  metaVersion: document.getElementById("meta-version"),
  footMeta: document.getElementById("foot-meta"),
  dialog: document.getElementById("detail-dialog"),
  dlgTitle: document.getElementById("dlg-title"),
  dlgNote: document.getElementById("dlg-note"),
  dlgBody: document.getElementById("dlg-body"),
  loadDialog: document.getElementById("load-dialog"),
  pickTitle: document.getElementById("pick-title"),
  pickNote: document.getElementById("pick-note"),
  pickList: document.getElementById("pick-list"),
  pickConfirm: document.getElementById("pick-confirm"),
  pickCancel: document.getElementById("pick-cancel"),
  toasts: document.getElementById("toasts"),
};

const cardMap = new Map();
const serviceMap = new Map();
let inFlight = false;
let actionBusy = false;
let pendingTarget = null;
let deepLinkOpened = false;

/* 右侧内嵌面板 */
const STAGE_MIN = 280;
let stageKey = null;
let dragState = null;
const lastLimits = { vram_warn: 0.7, vram_danger: 0.88, mem_warn: 0.75, mem_danger: 0.9 };

/* ------------------------------------------------------------ 小工具 */
const fmtGB = (bytes) => ((bytes || 0) / 1024 ** 3).toFixed(1) + " GB";

const fmtShort = (bytes) => {
  const value = Number(bytes || 0);
  if (value >= 1024 ** 3) return (value / 1024 ** 3).toFixed(1) + "G";
  if (value >= 1024 ** 2) return Math.round(value / 1024 ** 2) + "M";
  if (value > 0) return Math.max(1, Math.round(value / 1024)) + "K";
  return "0";
};

const fmtClock = (seconds) =>
  new Date(seconds * 1000).toLocaleTimeString("zh-CN", { hour12: false });

const fmtDate = (iso) => {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleDateString("zh-CN", { year: "numeric", month: "2-digit", day: "2-digit" });
};

async function postJson(url, body) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body || {}),
    cache: "no-store",
  });
  let data = {};
  try {
    data = await response.json();
  } catch {
    data = { ok: false, message: `HTTP ${response.status}` };
  }
  if (!response.ok && !data.message) data.message = `HTTP ${response.status}`;
  return data;
}

function toast(message, tone = "ok", sticky = false) {
  const item = document.createElement("div");
  item.className = `toast toast--${tone}`;
  item.textContent = message;
  els.toasts.append(item);
  if (!sticky) {
    setTimeout(() => {
      item.classList.add("is-gone");
      setTimeout(() => item.remove(), 300);
    }, 4800);
  }
  return item;
}

function svgIcon(key) {
  const icons = {
    ollama:
      '<path d="M12 3 4 7.5v9L12 21l8-4.5v-9L12 3Z"/><path d="M4 7.5 12 12l8-4.5M12 12v9"/>',
    comfyui:
      '<rect x="3" y="4" width="18" height="16" rx="2.5"/><circle cx="9" cy="9.5" r="1.6"/><path d="m4.5 17 4.3-4.2 3 2.8 3.3-3.4 4.4 4.6"/>',
    workbench:
      '<rect x="3" y="4" width="18" height="16" rx="2.5"/><path d="m7.5 10 2.4 2.4-2.4 2.4M12.5 15h4"/>',
    astrbot:
      '<path d="M20 12.2c0 3.7-3.6 6.7-8 6.7-1 0-2-.15-2.9-.42L4.5 20l1.2-3.2C4.4 15.4 4 13.8 4 12.2 4 8.5 7.6 5.5 12 5.5s8 3 8 6.7Z"/><circle cx="9" cy="12.2" r=".9" fill="currentColor" stroke="none"/><circle cx="12" cy="12.2" r=".9" fill="currentColor" stroke="none"/><circle cx="15" cy="12.2" r=".9" fill="currentColor" stroke="none"/>',
    vcclient:
      '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v3"/>',
  };
  return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6"
    stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${
      icons[key] || '<circle cx="12" cy="12" r="7"/>'
    }</svg>`;
}

/* ------------------------------------------------------------ 服务卡片 */
let dragKey = null;
const CARD_ORDER_KEY = "console-card-order";

function cardOrder() {
  try {
    const data = JSON.parse(localStorage.getItem(CARD_ORDER_KEY) || "[]");
    return Array.isArray(data) ? data : [];
  } catch (error) {
    return [];
  }
}

function saveCardOrder(order) {
  localStorage.setItem(CARD_ORDER_KEY, JSON.stringify(order));
}

function applyCardOrder() {
  const order = cardOrder();
  if (!order.length) return;
  const rank = (key) => {
    const index = order.indexOf(key);
    return index === -1 ? 999 : index;
  };
  const cards = [...els.cards.children];
  cards.sort((a, b) => rank(a.dataset.key) - rank(b.dataset.key));
  cards.forEach((item) => els.cards.append(item));
}

function ensureCard(service) {
  const cached = cardMap.get(service.key);
  if (cached) return cached;

  const card = document.createElement("article");
  card.className = "card";
  card.dataset.key = service.key;
  card.tabIndex = 0;
  card.setAttribute("role", "button");
  card.innerHTML = `
    <div class="card__top">
      <button class="card__grip" type="button" draggable="true"
              aria-label="拖动调整顺序" title="拖动调整顺序">⠿</button>
      <span class="card__icon"></span>
      <span class="card__ident">
        <span class="card__name"></span>
        <span class="card__sub"><span class="card__role"></span></span>
      </span>
      <span class="card__tools">
        <button class="card__link" type="button" title="打开界面" aria-label="打开界面" hidden>
          <svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2"
            stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/>
          </svg>
        </button>
        <span class="card__state"><i class="dot"></i><span class="card__state-text"></span></span>
      </span>
    </div>
    <p class="card__detail"></p>
    <p class="card__fit" hidden></p>
    <div class="card__foot">
      <span class="card__usage">显存 — · 内存 —</span>
      <button class="card__unload" type="button" title="卸载这个服务占用的显存">卸载</button>
    </div>`;

  card.querySelector(".card__icon").innerHTML = svgIcon(service.key);
  card.querySelector(".card__name").textContent = service.name;
  card.querySelector(".card__role").textContent = service.role || "";

  card.addEventListener("click", () => {
    const current = serviceMap.get(card.dataset.key);
    // 不能"加载"的卡片（打包档的 ComfyUI/AstrBot、远程服务、自定义服务）
    // 点一下就开界面，不弹那个注定失败的对话框
    if (current && current.loadable === false) {
      openStage(card.dataset.key);
      return;
    }
    openLoadDialog(card.dataset.key);
  });
  card.addEventListener("keydown", (event) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      const current = serviceMap.get(card.dataset.key);
      if (current && current.loadable === false) {
        openStage(card.dataset.key);
        return;
      }
      openLoadDialog(card.dataset.key);
    }
  });

  card.querySelector(".card__unload").addEventListener("click", (event) => {
    event.stopPropagation();
    unloadOne(card.dataset.key);
  });

  // 右键菜单：停用 / 启用 / 删除（自定义卡）/ 加载 / 卸载
  card.addEventListener("contextmenu", (event) => {
    event.preventDefault();
    event.stopPropagation();
    openContextMenu(card.dataset.key, event.clientX, event.clientY);
  });

  // 拖动排序：只有手柄可拖，避免和"点卡片打开"打架
  const grip = card.querySelector(".card__grip");
  grip.addEventListener("click", (event) => event.stopPropagation());
  grip.addEventListener("dragstart", (event) => {
    dragKey = card.dataset.key;
    card.dataset.dragging = "1";
    event.dataTransfer.effectAllowed = "move";
    event.dataTransfer.setData("text/plain", dragKey);
  });
  grip.addEventListener("dragend", () => {
    card.dataset.dragging = "";
    dragKey = null;
    els.cards.querySelectorAll(".card").forEach((item) => { item.dataset.dropTarget = ""; });
  });
  card.addEventListener("dragover", (event) => {
    if (!dragKey || dragKey === card.dataset.key) return;
    event.preventDefault();
    card.dataset.dropTarget = "1";
  });
  card.addEventListener("dragleave", () => { card.dataset.dropTarget = ""; });
  card.addEventListener("drop", (event) => {
    event.preventDefault();
    card.dataset.dropTarget = "";
    const from = dragKey;
    const to = card.dataset.key;
    if (!from || from === to) return;
    const keys = [...els.cards.children]
      .map((item) => item.dataset.key)
      .filter((key) => key && key !== from);
    const at = keys.indexOf(to);
    if (at < 0) return;
    keys.splice(at, 0, from);
    saveCardOrder(keys);
    applyCardOrder();
  });

  card.querySelector(".card__link").addEventListener("click", (event) => {
    event.stopPropagation();
    const current = serviceMap.get(card.dataset.key);
    if (!current) return;
    if (current.web_ui === false) openOllamaDialog();
    else window.open(current.ui, "_blank", "noopener");
  });

  cardMap.set(service.key, card);
  els.cards.append(card);
  attachBubbles(card);
  return card;
}

function updateCard(card, service) {
  const hasWeb = service.web_ui !== false;
  const usage = service.usage || {};
  card.dataset.status = service.status;
  card.dataset.busy = card.dataset.key === pendingTarget?.key ? "1" : "0";
  card.dataset.disabled = service.disabled ? "1" : "0";
  card.style.setProperty("--accent", service.accent || "#2dd4bf");
  card.setAttribute("aria-label", service.loadable === false
    ? `打开 ${service.name} 界面`
    : `加载 ${service.name}`);

  const stateText = service.disabled_but_running
    ? "已停用 · 仍在运行"
    : service.disabled
      ? "已停用"
    : card.dataset.busy === "1"
      ? "加载中"
      : STATUS_TEXT[service.status] || service.status;
  card.querySelector(".card__state-text").textContent = stateText;
  card.querySelector(".card__detail").textContent = service.detail || "";
  card.querySelector(".card__link").hidden = !hasWeb && service.key !== "ollama";
  const iconBox = card.querySelector(".card__icon");
  const iconHtml = serviceIcon(service);
  if (iconBox && iconBox.dataset.html !== iconHtml) {
    iconBox.innerHTML = iconHtml;
    iconBox.dataset.html = iconHtml;
  }

  card.querySelector(".card__usage").textContent = usage.shared
    ? "与另一张卡共用同一进程（不重复计）"
    : `显存 ${fmtShort(usage.vram_bytes)} · 内存 ${fmtShort(usage.ram_bytes)}`;

  // 显存账：每个已加载模型到底在 GPU 还是在内存里。
  // 这是本产品最该说清楚的一件事 —— Ollama 的 /api/ps 给了 size 与 size_vram，
  // 比值低于 1 就说明有层被挤到 CPU 上，速度会掉一个数量级。
  const fitBox = card.querySelector(".card__fit");
  if (fitBox) {
    const rows = (usage.models || []).filter((m) => m.size);
    if (!rows.length) {
      fitBox.hidden = true;
      fitBox.textContent = "";
    } else {
      fitBox.hidden = false;
      fitBox.innerHTML = rows.map((m) => {
        const pct = Math.round((m.gpu_ratio || 0) * 100);
        const tone = m.state === "gpu" ? "ok" : m.state === "partial" ? "warn" : "danger";
        const gb = (m.size / 1024 ** 3).toFixed(1);
        const where = m.state === "gpu" ? "全在 GPU" : m.state === "partial" ? "部分在 CPU" : "全在内存";
        return `<span class="fit fit--${tone}" title="${escapeHtml(m.name)} · ${gb} GB · ${where}">`
          + `<i>${pct}%</i>${escapeHtml(shortName(m.name))}</span>`;
      }).join("");
    }
  }

  const unload = card.querySelector(".card__unload");
  unload.hidden = service.unloadable === false;
  unload.disabled = actionBusy;
  unload.dataset.empty = usage.vram_bytes ? "0" : "1";

  const latency = service.latency_ms == null ? "" : ` · ${service.latency_ms}ms`;
  card.title = [
    (service.host && service.host !== "127.0.0.1"
      ? `${service.host}:${service.port}`
      : `:${service.port}`) + latency,
    service.loadable === false ? "点击直接打开界面" : "",
    service.note,
    (usage.models || []).map((m) => `${m.name} ${(m.size_vram / 1024 ** 3).toFixed(1)}G`).join(" / "),
  ].filter(Boolean).join(" · ");
}

/* ------------------------------------------------------------ 互斥弹窗 */
function openLoadDialog(key) {
  if (actionBusy) return;
  const target = serviceMap.get(key);
  if (!target) return;
  pendingTarget = target;

  els.pickTitle.textContent = "先卸载哪些服务？";
  els.pickNote.textContent =
    `确定后先卸载勾选的服务，再加载「${target.name}」（预计 ${etaText(target.key)}）。没勾就只加载。`;
  els.pickList.innerHTML = "";

  for (const service of serviceMap.values()) {
    const item = document.createElement("label");
    item.className = "pick__item";
    item.dataset.key = service.key;

    const icon = document.createElement("span");
    icon.className = "pick__icon";
    icon.innerHTML = svgIcon(service.key);

    const name = document.createElement("span");
    name.className = "pick__name";
    name.textContent = service.name;

    const box = document.createElement("input");
    box.type = "checkbox";
    box.className = "pick__box";
    box.dataset.key = service.key;
    box.checked = (service.usage?.vram_bytes || 0) > 0;

    item.append(icon, name, box);
    els.pickList.append(item);
  }

  els.dialog.close?.();
  if (!els.loadDialog.open) els.loadDialog.showModal();
}

async function confirmLoad() {
  if (actionBusy || !pendingTarget) return;
  const target = pendingTarget;
  const keys = [...els.pickList.querySelectorAll("input:checked")].map((box) => box.dataset.key);
  els.loadDialog.close();

  // 立刻把右侧面板展开，别让用户盯着一个 toast 等半分钟
  openStage(target.key, true);

  actionBusy = true;
  const pending = toast(`正在加载「${target.name}」…（预计 ${etaText(target.key)}）`, "info", true);
  try {
    if (keys.length) {
      const unload = await postJson("/api/unload", { keys });
      for (const result of unload.results || []) {
        toast(result.message, result.ok ? "ok" : "error");
      }
    }
    const load = await postJson(`/api/service/${encodeURIComponent(target.key)}/load`);
    toast(load.message, load.ok ? "ok" : "error");
  } catch (error) {
    toast(`操作失败：${error.message}`, "error");
  } finally {
    pending.remove();
    actionBusy = false;
    pendingTarget = null;
    refresh();
  }
}

async function unloadOne(key) {
  if (actionBusy) return;
  const service = serviceMap.get(key);
  if (!service) return;
  actionBusy = true;
  const pending = toast(`正在卸载「${service.name}」…`, "info", true);
  try {
    const result = await postJson(`/api/service/${encodeURIComponent(key)}/unload`);
    toast(result.message, result.ok ? "ok" : "error");
  } catch (error) {
    toast(`卸载失败：${error.message}`, "error");
  } finally {
    pending.remove();
    actionBusy = false;
    refresh();
  }
}

/* ------------------------------------------------------------ 右侧内嵌面板 */
function clampDashWidth(width) {
  const max = Math.max(0, window.innerWidth - STAGE_MIN - 10);
  return Math.max(0, Math.min(width, max));
}

function setDashWidth(width, animate = true) {
  const clamped = clampDashWidth(width);
  if (!animate) els.app.dataset.noAnim = "1";
  els.dash.style.width = clamped + "px";
  if (!animate) {
    // 强制回流后再恢复，避免拖动时被 transition 拖慢
    void els.dash.offsetWidth;
    delete els.app.dataset.noAnim;
  }
  updateMode(clamped);
  return clamped;
}

function updateMode(dashWidth) {
  const mode = dashWidth >= 720 ? "full" : dashWidth >= 200 ? "compact" : "mini";
  els.app.dataset.mode = mode;
  els.rings.hidden = !(stageKey && mode === "mini");
}


function stageDefaultWidth() {
  return Math.round(Math.min(window.innerWidth * 0.48, 900));
}

let stageStartingKey = null;
let stageView = "web";
let genJobId = null;
let genBusy = false;
let currentImageName = null;
let galleryMode = null; // "delete" | "download"
let botPollTimer = null;
let botSwitching = false;
let confirmAction = null;
let lightboxName = null;
let chatSessions = [];
let activeChatId = null;
let chatBusy = false;
let chatPending = [];
const ATTACH_MAX = 6;
const CHAT_KEY = "console-chat-sessions-v1";
const LOAD_ETA = { ollama: 60, comfyui: 90, workbench: 30, astrbot: 30, vcclient: 15 };
const etaText = (key) => `约 ${LOAD_ETA[key] ?? 30} 秒`;
const CHAT_ACTIVE_KEY = "console-chat-active-v1";
let prevDashWidth = null;

function loadFrame(service, online) {
  if (online) {
    const theme = document.documentElement.dataset.theme || "light";
    const url = service.key === "workbench"
      ? `${service.ui}${service.ui.includes("?") ? "&" : "?"}theme=${theme}`
      : service.ui;
    if (els.stageFrame.dataset.url !== url) {
      els.stageFrame.src = url;
      els.stageFrame.dataset.url = url;
    }
    els.stagePlaceholder.hidden = true;
  } else {
    els.stageFrame.src = "about:blank";
    els.stageFrame.dataset.url = "";
    els.stagePlaceholder.hidden = false;
    els.phTitle.textContent = `正在启动 ${service.name}…`;
  }
}

function ensureRail() {
  if (els.stageRail.dataset.built === "1") return;
  els.stageRail.dataset.built = "1";
  for (const service of serviceMap.values()) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "rail__btn";
    button.dataset.key = service.key;
    button.title = service.name;
    button.innerHTML = `${svgIcon(service.key)}<i class="rail__dot"></i>`;
    button.addEventListener("click", () => switchStage(service.key));
    button.addEventListener("contextmenu", (event) => {
      event.preventDefault();
      openContextMenu(service.key, event.clientX, event.clientY);
    });
    els.stageRail.append(button);
  }
}

function updateRail() {
  ensureRail();
  for (const button of els.stageRail.children) {
    const service = serviceMap.get(button.dataset.key);
    if (!service) continue;
    button.classList.toggle("is-active", button.dataset.key === stageKey);
    const dot = button.querySelector(".rail__dot");
    dot.className = "rail__dot " + (service.status === "online" ? "ok"
      : service.status === "degraded" ? "warn" : "down");
    button.title = `${service.name} · ${STATUS_TEXT[service.status] || service.status}`;
  }
}

function updateStageContent(service) {
  const online = service.status === "online";
  els.stageState.textContent = online ? "在线" : STATUS_TEXT[service.status] || service.status;
  els.stageState.dataset.tone = online ? "ok" : service.status === "offline" ? "down" : "warn";

  if (service.web_ui === false) {
    els.stageFrame.src = "about:blank";
    els.stageFrame.dataset.url = "";
    els.stagePlaceholder.hidden = false;
    els.phTitle.textContent = "Ollama 没有网页界面";
    els.phNote.textContent = "它是纯 API 服务，根路径只有一行 “Ollama is running”。可以在这里查看模型清单。";
    els.stageLoad.hidden = false;
    els.stageLoad.dataset.action = "models";
    els.stageLoad.textContent = "查看模型清单";
    return;
  }

  if (online) {
    stageStartingKey = null;
    loadFrame(service, true);
    els.stageLoad.hidden = true;
  } else {
    els.stageFrame.src = "about:blank";
    els.stageFrame.dataset.url = "";
    els.stagePlaceholder.hidden = false;
    els.phTitle.textContent = `${service.name} 没有在运行`;
    els.phNote.textContent = "点下面的按钮把它拉起来，端口起来后这里会自动显示界面。";
    els.stageLoad.hidden = false;
    els.stageLoad.dataset.action = "load";
    els.stageLoad.textContent = "加载这个服务";
  }
}

function hideContextMenu() {
  els.ctxmenu.hidden = true;
}

function openContextMenu(key, x, y) {
  const service = serviceMap.get(key);
  if (!service) return;
  els.ctxmenu.innerHTML = "";

  const title = document.createElement("div");
  title.className = "ctxmenu__title";
  title.textContent = `${service.name} · ${service.disabled
    ? "已停用"
    : STATUS_TEXT[service.status] || service.status}`;

  const items = [title];

  const makeItem = (label, handler, danger = false, disabled = false) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "ctxmenu__item";
    if (danger) button.dataset.danger = "1";
    button.textContent = label;
    button.disabled = disabled;
    if (!disabled) button.addEventListener("click", handler);
    return button;
  };

  if (service.disabled && service.disabled_but_running) {
    items.push(makeItem("再停一次（它又跑起来了）", () => toggleService(key, true), true));
  }
  if (service.disabled) {
    items.push(makeItem("启用（允许加载）", () => toggleService(key, false)));
  } else if (service.manageable) {
    items.push(makeItem("停用（停掉并不再加载）", () => toggleService(key, true)));
  }

  items.push(makeItem("一键加载", () => railLoad(key), false, service.disabled || service.loadable === false));
  items.push(makeItem("卸载显存", () => railUnload(key), true));

  if (service.custom) {
    items.push(makeItem("删除这张卡片", () => deleteCustomCard(service), true));
  } else {
    items.push(makeItem("内置服务不能删除", () => {}, false, true));
  }

  els.ctxmenu.append(...items);
  els.ctxmenu.hidden = false;

  const rect = els.ctxmenu.getBoundingClientRect();
  els.ctxmenu.style.left = Math.max(8, Math.min(x, window.innerWidth - rect.width - 8)) + "px";
  els.ctxmenu.style.top = Math.max(8, Math.min(y, window.innerHeight - rect.height - 8)) + "px";
}

async function toggleService(key, disable) {
  hideContextMenu();
  const service = serviceMap.get(key);
  const pending = toast(disable ? "正在停用…" : "正在启用…", "info", true);
  try {
    const result = await postJson(`/api/service/${encodeURIComponent(key)}/${disable ? "disable" : "enable"}`, {});
    toast(result.message || (result.ok ? "好了" : "失败"), result.ok ? "ok" : "error");
  } catch (error) {
    toast(`失败：${error.message}`, "error");
  } finally {
    pending.remove();
    refresh();
  }
}

function deleteCustomCard(service) {
  hideContextMenu();
  askConfirm(
    `删除卡片「${service.name}」？\n它的地址、启动命令、健康路径会一起从 settings.json 里清掉，不留残留。\n（不会删除那个程序本身）`,
    async () => {
      const pending = toast("正在删除…", "info", true);
      try {
        const result = await postJson("/api/services/custom/delete", { name: service.name });
        toast(result.message || (result.ok ? "已删除" : "删除失败"), result.ok ? "ok" : "error");
        if (result.ok) setTimeout(() => location.reload(), 700);
      } catch (error) {
        toast(`删除失败：${error.message}`, "error");
      } finally {
        pending.remove();
      }
    },
  );
}

async function railLoad(key) {
  hideContextMenu();
  const service = serviceMap.get(key);
  if (!service) return;
  stageStartingKey = key;
  switchStage(key, true);
  const pending = toast(`正在加载「${service.name}」…`, "info", true);
  try {
    const result = await postJson(`/api/service/${encodeURIComponent(key)}/load`);
    if (!result.ok && stageStartingKey === key) stageStartingKey = null;
    toast(result.message, result.ok ? "ok" : "error");
  } catch (error) {
    if (stageStartingKey === key) stageStartingKey = null;
    toast(`加载失败：${error.message}`, "error");
  } finally {
    pending.remove();
    refresh();
  }
}

async function railUnload(key) {
  hideContextMenu();
  const service = serviceMap.get(key);
  if (!service) return;
  const pending = toast(`正在卸载「${service.name}」…`, "info", true);
  try {
    const result = await postJson(`/api/service/${encodeURIComponent(key)}/unload`);
    toast(result.message, result.ok ? "ok" : "error");
  } catch (error) {
    toast(`卸载失败：${error.message}`, "error");
  } finally {
    pending.remove();
    refresh();
  }
}

function currentChat() {
  return chatSessions.find((session) => session.id === activeChatId) || null;
}

function titleFor(messages) {
  const first = messages.find((message) => message.role === "user" && message.content.trim());
  if (!first) return "新对话";
  const text = first.content.replace(/\s+/g, " ").trim();
  return text.length > 18 ? `${text.slice(0, 18)}…` : text;
}

function newChatSession() {
  const id = `c${Date.now()}${Math.floor(Math.random() * 1000)}`;
  const now = Date.now();
  const session = { id, title: "新对话", messages: [], createdAt: now, updatedAt: now };
  chatSessions.push(session);
  activeChatId = id;
  saveChat();
  return session;
}

function saveChat() {
  try {
    let payload = JSON.stringify(chatSessions.slice(-30));
    if (payload.length > 3_500_000) {
      for (const session of chatSessions) {
        for (const message of session.messages.slice(0, -4)) delete message.formatted;
      }
      payload = JSON.stringify(chatSessions.slice(-30));
    }
    localStorage.setItem(CHAT_KEY, payload);
    localStorage.setItem(CHAT_ACTIVE_KEY, activeChatId || "");
  } catch {
    /* 存不下就算了 */
  }
}

function loadChat() {
  try {
    const saved = JSON.parse(localStorage.getItem(CHAT_KEY) || "[]");
    if (Array.isArray(saved)) {
      chatSessions = saved
        .filter((session) => session && Array.isArray(session.messages))
        .map((session) => ({
          id: String(session.id || `c${Math.random()}`),
          title: session.title || titleFor(session.messages),
          messages: session.messages.filter(
            (message) => message && (message.role === "user" || message.role === "assistant") && message.content),
          createdAt: session.createdAt || Date.now(),
          updatedAt: session.updatedAt || Date.now(),
        }));
    }
  } catch {
    chatSessions = [];
  }

  if (!chatSessions.length) {
    let legacy = [];
    try {
      legacy = JSON.parse(localStorage.getItem("console-chat-history") || "[]");
    } catch {
      legacy = [];
    }
    const session = newChatSession();
    if (Array.isArray(legacy)) {
      session.messages = legacy.filter(
        (message) => message && (message.role === "user" || message.role === "assistant") && message.content);
      session.title = titleFor(session.messages);
      session.updatedAt = Date.now();
    }
  }

  const savedActive = localStorage.getItem(CHAT_ACTIVE_KEY) || "";
  activeChatId = chatSessions.some((session) => session.id === savedActive)
    ? savedActive
    : chatSessions[0].id;
}

function formatChatTime(timestamp) {
  const date = new Date(timestamp);
  const today = new Date();
  if (date.toDateString() === today.toDateString()) {
    return `${String(date.getHours()).padStart(2, "0")}:${String(date.getMinutes()).padStart(2, "0")}`;
  }
  return `${date.getMonth() + 1}-${String(date.getDate()).padStart(2, "0")}`;
}

function renderChatSidebar() {
  els.chatList.innerHTML = "";
  const sorted = [...chatSessions].sort((a, b) => b.updatedAt - a.updatedAt);
  for (const session of sorted) {
    const item = document.createElement("div");
    item.className = `chat__item${session.id === activeChatId ? " is-active" : ""}`;
    item.tabIndex = 0;
    item.setAttribute("role", "button");

    const title = document.createElement("span");
    title.className = "chat__item-title";
    title.textContent = session.title || "新对话";

    const time = document.createElement("span");
    time.className = "chat__item-time";
    time.textContent = formatChatTime(session.updatedAt);

    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "chat__item-del";
    remove.textContent = "×";
    remove.title = "删除这段对话";
    remove.addEventListener("click", (event) => {
      event.stopPropagation();
      askConfirm(`删除「${session.title || "新对话"}」这段对话？`, () => deleteChatSession(session.id));
    });

    item.append(title, time, remove);
    item.addEventListener("click", () => {
      activeChatId = session.id;
      saveChat();
      renderChat();
      renderChatSidebar();
    });
    item.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        item.click();
      }
    });
    els.chatList.append(item);
  }
}

function deleteChatSession(id) {
  chatSessions = chatSessions.filter((session) => session.id !== id);
  if (!chatSessions.length) newChatSession();
  if (!chatSessions.some((session) => session.id === activeChatId)) {
    activeChatId = chatSessions[0].id;
  }
  saveChat();
  renderChat();
  renderChatSidebar();
}

/* 模型名去掉 :latest 和太长的组织前缀，卡片上放得下 */
function shortName(name) {
  let text = String(name || "").replace(/:latest$/, "");
  const slash = text.lastIndexOf("/");
  if (slash > 0) text = text.slice(slash + 1);
  return text.length > 22 ? `${text.slice(0, 21)}…` : text;
}

function serviceIcon(service) {
  const icon = String((service && service.icon) || "").trim();
  if (icon && icon.length <= 3) return `<span class="card__emoji">${escapeHtml(icon)}</span>`;
  return svgIcon(service ? service.key : "");
}

function escapeHtml(text) {
  return String(text)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function renderInline(text) {
  return escapeHtml(text)
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/\*([^*]+)\*/g, "<em>$1</em>")
    .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
}

function renderMarkdown(raw) {
  let text = String(raw || "");
  const codeBlocks = [];
  text = text.replace(/```[^\n`]*\n?([\s\S]*?)```/g, (match, code) => {
    codeBlocks.push(code.replace(/\n$/, ""));
    return `\n\u0000CB${codeBlocks.length - 1}\u0000\n`;
  });
  if ((text.match(/```/g) || []).length % 2 === 1) text += "\n```";

  const lines = text.split("\n");
  const out = [];
  let list = null;
  let paragraph = [];

  const flushParagraph = () => {
    if (paragraph.length) {
      out.push(`<p>${paragraph.map(renderInline).join("<br>")}</p>`);
      paragraph = [];
    }
  };
  const flushList = () => {
    if (list) {
      out.push(`</${list}>`);
      list = null;
    }
  };

  for (const line of lines) {
    const code = line.match(/^\u0000CB(\d+)\u0000$/);
    if (code) {
      flushParagraph();
      flushList();
      out.push(`<pre><code>${escapeHtml(codeBlocks[Number(code[1])] || "")}</code></pre>`);
      continue;
    }
    if (!line.trim()) {
      flushParagraph();
      flushList();
      continue;
    }
    const heading = line.match(/^(#{1,4})\s+(.*)$/);
    if (heading) {
      flushParagraph();
      flushList();
      const level = heading[1].length;
      out.push(`<h${level}>${renderInline(heading[2])}</h${level}>`);
      continue;
    }
    if (/^\s*[-*+]\s+/.test(line)) {
      flushParagraph();
      if (list !== "ul") {
        flushList();
        out.push("<ul>");
        list = "ul";
      }
      out.push(`<li>${renderInline(line.replace(/^\s*[-*+]\s+/, ""))}</li>`);
      continue;
    }
    if (/^\s*\d+\.\s+/.test(line)) {
      flushParagraph();
      if (list !== "ol") {
        flushList();
        out.push("<ol>");
        list = "ol";
      }
      out.push(`<li>${renderInline(line.replace(/^\s*\d+\.\s+/, ""))}</li>`);
      continue;
    }
    if (/^>\s?/.test(line)) {
      flushParagraph();
      flushList();
      out.push(`<blockquote>${renderInline(line.replace(/^>\s?/, ""))}</blockquote>`);
      continue;
    }
    if (/^\s*(---|\*\*\*|___)\s*$/.test(line)) {
      flushParagraph();
      flushList();
      out.push("<hr>");
      continue;
    }
    paragraph.push(line);
  }
  flushParagraph();
  flushList();
  return out.join("");
}

function renderChat() {
  const chat = currentChat();
  const messages = chat ? chat.messages : [];
  els.chatLog.innerHTML = "";
  if (!messages.length) {
    const empty = document.createElement("div");
    empty.className = "chat__empty";
    empty.textContent = "跟本地模型聊两句。\n第一次回复会加载模型（约 20~30 秒），之后会快一些。";
    els.chatLog.append(empty);
    return;
  }
  for (const message of messages) {
    const bubble = document.createElement("div");
    bubble.className = `chat__msg chat__msg--${message.role}`
      + (message.streaming ? " is-streaming" : "");
    if (message.role === "assistant") {
      bubble.innerHTML = renderMarkdown(message.content || "");
    } else {
      if (Array.isArray(message.attachments) && message.attachments.length) {
        const tray = document.createElement("div");
        tray.className = "chat__msg-attach";
        for (const attachment of message.attachments) {
          const chip = document.createElement("span");
          chip.className = "chat__chip";
          const name = document.createElement("span");
          name.className = "chat__chip-name";
          name.textContent = attachment.name;
          const size = document.createElement("span");
          size.className = "chat__chip-size";
          size.textContent = formatSize(attachment.size || 0);
          chip.append(name, size);
          tray.append(chip);
        }
        bubble.append(tray);
      }
      const body = document.createElement("div");
      body.textContent = message.display || message.content;
      bubble.append(body);
    }
    els.chatLog.append(bubble);
  }
  els.chatLog.scrollTop = els.chatLog.scrollHeight;
}

let cloudProviders = [];
let editingCloudId = null;

function selectedChatTarget() {
  const value = els.chatModel.value || "";
  const cloud = /^cloud:([^:]+):(.+)$/.exec(value);
  if (cloud) return { kind: "cloud", provider: cloud[1], model: cloud[2] };
  return { kind: "ollama", model: value.replace(/^ollama:/, "") || "gemma4:12b-it-qat" };
}

async function loadChatModels() {
  const previous = els.chatModel.value || localStorage.getItem("console-chat-model") || "";
  els.chatModel.innerHTML = "";
  let ollamaModels = [];
  try {
    const response = await fetch("/api/ollama/models", { cache: "no-store" });
    ollamaModels = (await response.json()).models || [];
  } catch {
    ollamaModels = [];
  }
  try {
    const response = await fetch("/api/cloud/providers", { cache: "no-store" });
    cloudProviders = (await response.json()).providers || [];
  } catch {
    cloudProviders = [];
  }

  if (ollamaModels.length) {
    const group = document.createElement("optgroup");
    group.label = "本机 Ollama";
    for (const model of ollamaModels) {
      const option = document.createElement("option");
      option.value = `ollama:${model.name}`;
      option.textContent = `${model.name}  ${(model.size / 1024 ** 3).toFixed(1)}G`;
      group.append(option);
    }
    els.chatModel.append(group);
  }
  if (cloudProviders.length) {
    const group = document.createElement("optgroup");
    group.label = "云端（OpenAI 兼容）";
    for (const provider of cloudProviders) {
      if (!provider.model) continue;
      const option = document.createElement("option");
      option.value = `cloud:${provider.id}:${provider.model}`;
      option.textContent = `${provider.name} · ${provider.model}`;
      group.append(option);
    }
    els.chatModel.append(group);
  }
  if (!els.chatModel.options.length) {
    const option = document.createElement("option");
    option.value = "ollama:gemma4:12b-it-qat";
    option.textContent = "gemma4:12b-it-qat";
    els.chatModel.append(option);
  }
  const values = [...els.chatModel.options].map((option) => option.value);
  const preferred = values.includes(previous) ? previous
    : (values.find((value) => value === "ollama:gemma4:12b-it-qat")
      || values.find((value) => value.startsWith("ollama:gemma4"))
      || values[0]);
  els.chatModel.value = preferred;
}

function clearCloudForm() {
  editingCloudId = null;
  els.cloudName.value = "";
  els.cloudBase.value = "";
  els.cloudKey.value = "";
  els.cloudKey.placeholder = "留空 = 无鉴权";
  els.cloudModel.value = "";
  els.cloudHint.textContent = "任何 OpenAI 兼容接口都行：DeepSeek / OpenAI / 硅基流动 / Moonshot / LM Studio / vLLM。Base URL 填到 /v1。";
}

function fillCloudForm(provider) {
  editingCloudId = provider.id;
  els.cloudName.value = provider.name || "";
  els.cloudBase.value = provider.base_url || "";
  els.cloudKey.value = "";
  els.cloudKey.placeholder = provider.has_key ? "已保存，留空不修改" : "留空 = 无鉴权";
  els.cloudModel.value = provider.model || "";
  els.cloudHint.textContent = "正在编辑已保存的配置；API Key 留空会保留原来的。";
}

function renderCloudProviders() {
  els.cloudList.innerHTML = "";
  if (!cloudProviders.length) {
    const empty = document.createElement("p");
    empty.className = "cloud-hint";
    empty.textContent = "还没有云端配置。右边填一个 OpenAI 兼容接口即可。";
    els.cloudList.append(empty);
    return;
  }
  for (const provider of cloudProviders) {
    const item = document.createElement("div");
    item.className = "cloud-item";
    item.innerHTML = `<strong>${escapeHtml(provider.name)}</strong>
      <span>${escapeHtml(provider.base_url)}</span>
      <span>${escapeHtml(provider.model)}${provider.has_key ? " · 已存 key" : " · 无鉴权"}</span>`;
    const actions = document.createElement("div");
    actions.className = "cloud-item-actions";
    const edit = document.createElement("button");
    edit.type = "button";
    edit.className = "btn btn--sm";
    edit.textContent = "编辑";
    edit.addEventListener("click", () => fillCloudForm(provider));
    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "btn btn--sm btn--danger";
    remove.textContent = "删除";
    remove.addEventListener("click", () => {
      askConfirm(`删除云端配置「${provider.name}」？`, async () => {
        const result = await postJson("/api/cloud/providers/delete", { id: provider.id });
        showNotice(result.message, result.ok ? "ok" : "error");
        await refreshCloudProviders();
        await loadChatModels();
      });
    });
    actions.append(edit, remove);
    item.append(actions);
    els.cloudList.append(item);
  }
}

async function refreshCloudProviders() {
  try {
    const response = await fetch("/api/cloud/providers", { cache: "no-store" });
    cloudProviders = (await response.json()).providers || [];
  } catch {
    cloudProviders = [];
  }
  renderCloudProviders();
}

async function openCloudDialog() {
  clearCloudForm();
  await refreshCloudProviders();
  if (!els.cloudDialog.open) els.cloudDialog.showModal();
}

async function testCloudForm() {
  const baseUrl = els.cloudBase.value.trim();
  const model = els.cloudModel.value.trim();
  if (!baseUrl) {
    els.cloudHint.textContent = "先填 Base URL";
    return;
  }
  els.cloudTest.disabled = true;
  els.cloudHint.textContent = "测试中…";
  try {
    const result = await postJson("/api/cloud/test", {
      base_url: baseUrl,
      model,
      api_key: els.cloudKey.value.trim(),
    });
    els.cloudHint.textContent = result.ok
      ? `${result.message}${result.models && result.models.length ? "；模型：" + result.models.slice(0, 8).join("、") : ""}`
      : result.message;
  } catch (error) {
    els.cloudHint.textContent = `测试失败：${error.message}`;
  } finally {
    els.cloudTest.disabled = false;
  }
}

async function saveCloudForm() {
  const payload = {
    id: editingCloudId || undefined,
    name: els.cloudName.value.trim(),
    base_url: els.cloudBase.value.trim(),
    api_key: els.cloudKey.value.trim(),
    model: els.cloudModel.value.trim(),
  };
  if (!payload.base_url || !payload.model) {
    els.cloudHint.textContent = "Base URL 和模型名都要填";
    return;
  }
  els.cloudSave.disabled = true;
  try {
    const result = await postJson("/api/cloud/providers", payload);
    showNotice(result.message, result.ok ? "ok" : "error");
    els.cloudHint.textContent = result.message;
    if (result.ok) {
      clearCloudForm();
      await refreshCloudProviders();
      await loadChatModels();
    }
  } catch (error) {
    els.cloudHint.textContent = `保存失败：${error.message}`;
  } finally {
    els.cloudSave.disabled = false;
  }
}
function formatSize(bytes) {
  const size = Number(bytes) || 0;
  if (size < 1024) return `${size} B`;
  if (size < 1024 ** 2) return `${(size / 1024).toFixed(1)} KB`;
  return `${(size / 1024 ** 2).toFixed(1)} MB`;
}

async function readAttachment(file) {
  if (file.type.startsWith("image/")) {
    if (file.size > 8 * 1024 ** 2) throw new Error("图片最大 8MB");
    return { name: file.name, size: file.size, kind: "image", data: await downscaleImage(file) };
  }
  const textLike = file.type.startsWith("text/")
    || file.type === "application/json"
    || /\.(txt|md|markdown|json|csv|log|py|js|ts|tsx|html|css|xml|yml|yaml|ini|bat|ps1|sh)$/i.test(file.name);
  if (!textLike) throw new Error("只支持图片和文本文件");
  if (file.size > 2 * 1024 ** 2) throw new Error("文本文件最大 2MB");
  const text = await file.text();
  return { name: file.name, size: file.size, kind: "text", content: text.slice(0, 20000) };
}

async function addFiles(fileList) {
  const files = [...fileList];
  if (!files.length) return;
  for (const file of files) {
    if (chatPending.length >= ATTACH_MAX) {
      toast(`最多 ${ATTACH_MAX} 个附件`, "error");
      break;
    }
    try {
      chatPending.push(await readAttachment(file));
    } catch (error) {
      toast(`${file.name}：${error.message}`, "error");
    }
  }
  renderAttachments();
}

function renderAttachments() {
  els.chatAttach.innerHTML = "";
  els.chatAttach.hidden = !chatPending.length;
  chatPending.forEach((attachment, index) => {
    const chip = document.createElement("span");
    chip.className = "chat__chip";

    const name = document.createElement("span");
    name.className = "chat__chip-name";
    name.textContent = attachment.name;
    name.title = attachment.name;

    const size = document.createElement("span");
    size.className = "chat__chip-size";
    size.textContent = formatSize(attachment.size);

    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "chat__chip-x";
    remove.textContent = "×";
    remove.title = "移除";
    remove.addEventListener("click", () => {
      chatPending.splice(index, 1);
      renderAttachments();
    });

    chip.append(name, size, remove);
    els.chatAttach.append(chip);
  });
}

async function sendChat() {
  if (chatBusy) return;
  const text = els.chatInput.value.trim();
  if (!text && !chatPending.length) return;

  const target = selectedChatTarget();
  if (target.kind === "cloud" && chatPending.length) {
    toast("云端对话暂不支持附件，请切回本机模型", "error");
    return;
  }
  const chat = currentChat() || newChatSession();
  const attachmentsMeta = chatPending.map(({ name, size, kind }) => ({ name, size, kind }));
  const payloadAttachments = chatPending;

  const userMessage = {
    role: "user",
    content: text,
    display: text,
    attachments: attachmentsMeta,
    formatted: null,
  };
  chat.messages.push(userMessage);
  chat.updatedAt = Date.now();
  chat.title = titleFor(chat.messages);

  const apiMessages = chat.messages.map((message) => ({
    role: message.role,
    content: message.formatted || message.content,
    ...(target.kind !== "cloud" && message === userMessage && payloadAttachments.length
      ? { attachments: payloadAttachments }
      : {}),
  }));

  chatPending = [];
  renderAttachments();
  els.chatInput.value = "";
  saveChat();
  renderChat();
  renderChatSidebar();

  chatBusy = true;
  els.chatSend.disabled = true;
  els.chatFile.disabled = true;
  els.chatStatus.textContent = "思考中…";
  const started = Date.now();

  const assistant = { role: "assistant", content: "", streaming: true };
  try {
    const start = target.kind === "cloud"
      ? await postJson("/api/cloud/chat/stream", {
        provider: target.provider,
        model: target.model,
        messages: apiMessages.map(({ role, content }) => ({ role, content })),
      })
      : await postJson("/api/chat/stream", {
        model: target.model,
        messages: apiMessages,
      });
    if (!start.ok) throw new Error(start.message || "提交失败");
    const statusUrl = target.kind === "cloud" ? "/api/cloud/chat/status" : "/api/chat/status";

    chat.messages.push(assistant);
    renderChat();

    for (;;) {
      await new Promise((resolve) => setTimeout(resolve, 300));
      const response = await fetch(`${statusUrl}?id=${encodeURIComponent(start.id)}`,
        { cache: "no-store" });
      const data = await response.json();
      if (!data.ok) throw new Error(data.message || "状态查询失败");
      const job = data.job;

      assistant.content = job.text || "";
      if (job.user_content) userMessage.formatted = job.user_content;
      els.chatStatus.textContent = `生成中… ${Math.round((Date.now() - started) / 1000)}s`;
      renderChat();

      if (job.state === "done") {
        assistant.streaming = false;
        if (!assistant.content.trim()) assistant.content = "（模型没有输出）";
        assistant.formatted = assistant.content;
        els.chatStatus.textContent = `${job.elapsed}s · ${job.model}`;
        break;
      }
      if (job.state === "error") throw new Error(job.message || "生成失败");
    }
  } catch (error) {
    if (assistant && !assistant.content) {
      chat.messages = chat.messages.filter((message) => message !== assistant);
    } else {
      assistant.streaming = false;
    }
    els.chatStatus.textContent = "出错了";
    toast(`聊天失败：${error.message}`, "error");
  } finally {
    for (const message of chat.messages) delete message.streaming;
    chat.updatedAt = Date.now();
    saveChat();
    renderChat();
    renderChatSidebar();
    chatBusy = false;
    els.chatSend.disabled = false;
    els.chatFile.disabled = false;
  }
}

async function refreshBotCloudOptions() {
  let providers = [];
  try {
    const response = await fetch("/api/cloud/providers", { cache: "no-store" });
    providers = (await response.json()).providers || [];
  } catch {
    providers = [];
  }
  const current = els.botCloudSelect.value;
  els.botCloudSelect.innerHTML = "";
  if (!providers.length) {
    const option = document.createElement("option");
    option.value = "";
    option.textContent = "无云端配置";
    els.botCloudSelect.append(option);
    els.botCloudGo.disabled = true;
    return;
  }
  els.botCloudGo.disabled = false;
  for (const provider of providers) {
    const option = document.createElement("option");
    option.value = provider.id;
    option.textContent = `${provider.name} · ${provider.model}`;
    els.botCloudSelect.append(option);
  }
  if ([...els.botCloudSelect.options].some((option) => option.value === current)) {
    els.botCloudSelect.value = current;
  }
}

// 打包档（portable）：不预设模式，直接把「这条 source 上真实存在的模型」列出来让用户选
async function refreshBotModelOptions(current) {
  let payload = { models: [], hint: "" };
  try {
    const response = await fetch("/api/bot/models", { cache: "no-store" });
    payload = await response.json();
  } catch (error) {
    payload = { models: [], hint: `读模型清单失败：${error.message}` };
  }
  els.botModelSelect.innerHTML = "";
  if (!payload.ok) {
    const option = document.createElement("option");
    option.value = "";
    option.textContent = "读不到模型清单";
    els.botModelSelect.append(option);
    els.botModelSelect.disabled = true;
    els.botModelApply.disabled = true;
    els.botModelHint.textContent = payload.message || payload.hint || "读不到模型清单";
    return;
  }
  els.botModelSelect.disabled = false;
  els.botModelApply.disabled = false;
  const models = payload.models || [];
  if (!models.length) {
    const option = document.createElement("option");
    option.value = "";
    option.textContent = "没有可用模型";
    els.botModelSelect.append(option);
    els.botModelHint.textContent = payload.hint || "这条 source 上没有模型";
    return;
  }
  for (const name of models) {
    const option = document.createElement("option");
    option.value = name;
    option.textContent = name;
    els.botModelSelect.append(option);
  }
  const target = current || payload.current || "";
  if (target && !models.includes(target)) {
    const option = document.createElement("option");
    option.value = target;
    option.textContent = `${target}（当前，但服务上没读到）`;
    els.botModelSelect.append(option);
  }
  els.botModelSelect.value = target || models[0];
  els.botModelHint.textContent = payload.source
    ? `来源 ${payload.source.api_base || payload.source.id} · 只改 provider 模型，不动其它配置`
    : "只改 provider 模型，不动其它配置";
}

// 本地模型清单：点方框 = 启动，再点一次 = 停用，两个方向都先弹确认。
// 只在「模型集合发生变化」时才重绘，否则每次轮询都会把勾选状态冲掉（这是旧版的 bug）。
let botModelSignature = "";
let botLoadedSignature = "";
const botModelChecked = new Set();

function renderBotModelCatalog(models) {
  const box = els.botModelList;
  if (!box) return;
  const signature = models.map((m) => `${m.name}:${m.size}`).join("|");
  if (signature === botModelSignature) return;
  botModelSignature = signature;
  box.innerHTML = "";
  if (!models.length) {
    box.textContent = "没有读到本地模型";
    return;
  }
  for (const m of models) {
    const label = document.createElement("label");
    label.style.cssText =
      "display:flex;gap:6px;align-items:center;cursor:pointer;white-space:nowrap;overflow:hidden";
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.value = m.name;
    cb.checked = botModelChecked.has(m.name);
    cb.addEventListener("change", () => onModelBoxChange(m.name, cb));
    const text = document.createElement("span");
    const gb = (m.size || 0) / 1024 ** 3;
    text.textContent = `${m.name}（${gb.toFixed(1)}G）`;
    text.title = `${m.name} · ${m.parameter_size || ""} · ${gb.toFixed(2)} GB`;
    label.append(cb, text);
    box.append(label);
  }
}

async function loadBotModelCatalog() {
  if (!els.botModelList) return;
  try {
    const response = await fetch("/api/ollama/models", { cache: "no-store" });
    const payload = await response.json();
    renderBotModelCatalog(payload.models || []);
  } catch (error) {
    els.botModelList.textContent = `读模型清单失败：${error.message}`;
  }
}

function onModelBoxChange(name, box) {
  if (!botModelChecked.has(name)) {
    box.checked = false; // 先回退，等用户确认
    askConfirm(`是否启动此模型（${name}）？\n会把它装进显存。`, async () => {
      const pending = toast(`正在启动 ${name}…`, "info", true);
      try {
        const result = await postJson("/api/ollama/warm", { model: name });
        if (result.ok) {
          botModelChecked.add(name);
          box.checked = true;
        }
        toast(result.message || (result.ok ? "已启动" : "启动失败"), result.ok ? "ok" : "error");
      } catch (error) {
        toast(`启动失败：${error.message}`, "error");
      } finally {
        pending.remove();
        refresh();
      }
    });
  } else {
    box.checked = true; // 先保持勾着，等用户确认
    askConfirm(`是否停用此模型（${name}）？\n会把它从显存里卸掉。`, async () => {
      const pending = toast(`正在停用 ${name}…`, "info", true);
      try {
        const result = await postJson("/api/ollama/unload", { models: [name] });
        if (result.ok) {
          botModelChecked.delete(name);
          box.checked = false;
        }
        toast(result.message || (result.ok ? "已停用" : "停用失败"), result.ok ? "ok" : "error");
      } catch (error) {
        toast(`停用失败：${error.message}`, "error");
      } finally {
        pending.remove();
        refresh();
      }
    });
  }
}

async function warmAllModels() {
  askConfirm(
    "一键启用全部模型？\n16G 显存放不下多个：会依次装进去，最后只有最后一个能留住。\n确定要这么干吗？",
    async () => {
      const boxes = [...(els.botModelList?.querySelectorAll("input[type=checkbox]") || [])];
      const pending = toast("正在依次启动…", "info", true);
      let last = "";
      try {
        for (const box of boxes) {
          const result = await postJson("/api/ollama/warm", { model: box.value });
          if (result.ok) {
            last = box.value;
            botModelChecked.add(box.value);
            box.checked = true;
          }
        }
        toast(last ? `已启动，最后驻留：${last}` : "没有可启动的模型", last ? "ok" : "error");
      } catch (error) {
        toast(`启动失败：${error.message}`, "error");
      } finally {
        pending.remove();
        refresh();
      }
    },
  );
}

async function unloadAllModels() {
  askConfirm("一键卸载全部模型？\n会把显存里的本地模型全部卸掉（包括机器人正在用的）。", async () => {
    const pending = toast("正在卸载全部…", "info", true);
    try {
      const result = await postJson("/api/unload", { keys: ["ollama"] });
      const line = (result.results || []).map((item) => item.message).join("；");
      toast(line || "已卸载", result.ok ? "ok" : "error");
      botModelChecked.clear();
      els.botModelList?.querySelectorAll("input[type=checkbox]").forEach((box) => {
        box.checked = false;
      });
    } catch (error) {
      toast(`卸载失败：${error.message}`, "error");
    } finally {
      pending.remove();
      refresh();
    }
  });
}

// 原生界面里创建的机器人（平台适配器）。它们共用同一条 provider，所以模型是全局的。
function renderBotPlatforms(platforms) {
  const box = els.botPlatformList;
  if (!box) return;
  const list = Array.isArray(platforms) ? platforms : [];
  if (els.botPlatformHint) {
    els.botPlatformHint.textContent = list.length
      ? `共 ${list.length} 个 · 都共用同一个对话模型`
      : "原生界面里还没有机器人";
  }
  if (!list.length) {
    box.textContent = "还没有机器人。去「原生界面」加一个平台适配器，这里会自动出现。";
    return;
  }
  box.innerHTML = "";
  for (const item of list) {
    const row = document.createElement("div");
    row.style.cssText = "display:flex;gap:8px;align-items:center";
    const dot = document.createElement("span");
    dot.textContent = item.enable ? "●" : "○";
    dot.style.color = item.enable ? "var(--ok)" : "var(--dim)";
    const name = document.createElement("span");
    name.textContent = `${item.label || item.type}（${item.id}）`;
    const state = document.createElement("span");
    state.style.color = item.enable ? "var(--ok)" : "var(--dim)";
    state.textContent = item.enable ? "已启用" : "已停用";
    row.append(dot, name, state);
    box.append(row);
  }
}

async function verifyBotModel() {
  if (!els.botModelVerify) return;
  els.botModelVerify.disabled = true;
  const pending = toast("正在用 AstrBot 的链路实测…（没加载的话会先装进显存）", "info", true);
  try {
    const result = await postJson("/api/bot/verify", {});
    toast(result.message || "验证完成", result.ok && result.same ? "ok" : "error");
    if (result.ok) {
      showNotice(result.message);
    }
  } catch (error) {
    toast(`验证失败：${error.message}`, "error");
  } finally {
    pending.remove();
    els.botModelVerify.disabled = false;
    refresh();
  }
}

function switchBotModel() {
  if (botSwitching) return;
  const model = els.botModelSelect.value;
  if (!model) {
    showNotice("先选一个模型", "error");
    return;
  }
  askConfirm(`把对话模型切到「${model}」？\n会重启 AstrBot（约 20~70 秒），本地模型还要后台加载。`, async () => {
    botSwitching = true;
    els.botModelApply.disabled = true;
    showNotice(`正在切到 ${model}…`);
    try {
      const result = await postJson("/api/bot/model", { model });
      showNotice(result.message, result.ok ? "ok" : "error");
      if (result.ok) {
        await loadBot();
        await waitForBotReady({ needLoaded: Boolean(result.local) });
      }
    } catch (error) {
      showNotice(`切换失败：${error.message}`, "error");
    } finally {
      botSwitching = false;
      els.botModelApply.disabled = false;
      loadBot();
      refresh();
    }
  });
}

function stopBotPoll() {  if (botPollTimer) {
    clearInterval(botPollTimer);
    botPollTimer = null;
  }
}

function botModeButtons(disabled) {
  for (const button of els.botModes.children) button.disabled = disabled;
}

function renderBot(bot) {
  els.botTitle.textContent = `${bot.label} · ${bot.model}`;
  els.botSub.textContent = bot.mode === "cloud"
    ? `AstrBot 在线 · 云端模式（${bot.provider.api_base || "云端"}），不占本机显存`
    : (bot.online
      ? (bot.loaded
        ? `AstrBot 在线 · 模型已在显存（${(bot.vram_bytes / 1024 ** 3).toFixed(1)}G）`
        : "AstrBot 在线 · 模型未加载（QQ 第一条消息要等约 50 秒）")
      : "AstrBot 离线 · 点右上角「加载这个服务」或原生界面启动");

  els.botBadges.innerHTML = "";
  const badge = (text, tone) => {
    const span = document.createElement("span");
    span.className = "bot__badge";
    span.dataset.tone = tone || "";
    span.textContent = text;
    els.botBadges.append(span);
  };
  badge(bot.online ? "机器人在线" : "机器人离线", bot.online ? "ok" : "down");
  if (bot.mode !== "cloud") badge(bot.loaded ? "模型已加载" : "模型未加载", bot.loaded ? "ok" : "warn");
  badge(bot.label, "");
  if (bot.cloud_provider) {
    const option = [...els.botCloudSelect.options].find((item) => item.value === bot.cloud_provider);
    if (option) els.botCloudSelect.value = bot.cloud_provider;
  }

  for (const button of els.botModes.children) {
    button.classList.toggle("is-active", button.dataset.mode === bot.mode);
    button.disabled = botSwitching;
  }

  const node = (label, value, hint) => {
    const div = document.createElement("div");
    div.className = "bot-node";
    div.innerHTML = `<span class="bot-node__label">${escapeHtml(label)}</span>
      <span class="bot-node__value">${escapeHtml(value)}</span>
      <span class="bot-node__hint">${escapeHtml(hint)}</span>`;
    return div;
  };
  const arrow = (text) => {
    const span = document.createElement("span");
    span.className = "bot-arrow";
    span.textContent = text;
    return span;
  };

  els.botChain.innerHTML = "";
  els.botChain.append(
    node("IM 入口", "QQ / AstrBot", `端口 6185 · ${bot.online ? "在线" : "离线"}`),
    arrow("→"),
    node("Provider", bot.provider.api_base || "ollama-local", "OpenAI 兼容接口"),
    arrow("→"),
    node("对话模型（配置）", bot.model, bot.loaded ? "已在显存" : "未加载"),
    arrow("+"),
    node("嵌入模型", bot.embedding || "bge-m3", "记忆 / 检索"),
  );

  // 链路第二行：显存里真正在跑的是谁。配置 ≠ 实际是常态，这里直接摊开。
  const loadedList = Array.isArray(bot.loaded_models) ? bot.loaded_models : [];
  const liveText = loadedList.length
    ? loadedList.map((m) => `${m.name}${m.context_length ? `（ctx ${m.context_length}）` : ""}`).join("、")
    : "无（显存里没有模型）";
  const configLoaded = loadedList.some((m) => m.name === bot.model);
  const mismatch = loadedList.length > 0 && !configLoaded;
  const live = document.createElement("p");
  live.className = "bot__note";
  if (mismatch) {
    live.style.fontWeight = "600";
    live.textContent =
      `⚠️ 显存里实际在跑的是：${liveText} —— 和配置的 ${bot.model} 对不上。` +
      "点「切换模型」改成一致，或者点方框把配置里那个启动起来。";
  } else {
    live.textContent = `显存实际：${liveText}`;
  }
  els.botChain.append(live);

  const note = document.createElement("p");
  note.className = "bot__note";
  note.textContent = "强相关：机器人的回复质量、上下文长度、显存占用都由这条链决定；弱绑定：换模型/换 provider 只改 AstrBot 配置，控制台这边能随时切换。";
  els.botChain.append(note);

  els.botLogsPath.textContent = bot.log_path;
}

// ------------------------------------------------------------ 首次启动引导（打包档）
function setupBadge(status) {
  if (status === "ok") return { text: "已就绪", tone: "ok" };
  if (status === "partial") return { text: "部分可用", tone: "warn" };
  return { text: "未检测到", tone: "down" };
}

function setupBlock({ name, detected, field, placeholder, link, extraText, suggestions }) {
  const wrap = document.createElement("div");
  wrap.className = "setup__row";

  const head = document.createElement("div");
  head.className = "setup__head";
  const title = document.createElement("strong");
  title.textContent = name;
  const info = setupBadge(detected?.status);
  const badge = document.createElement("span");
  badge.className = "setup__badge";
  badge.dataset.tone = info.tone;
  badge.textContent = info.text;
  head.append(title, badge);
  wrap.append(head);

  if (detected?.detail) {
    const detail = document.createElement("p");
    detail.className = "setup__detail";
    detail.textContent = detected.detail + (detected.hint ? ` · ${detected.hint}` : "");
    wrap.append(detail);
  }
  if (link) {
    // WebView 里 target=_blank 无效，统一交给本地后端用默认浏览器打开
    const anchor = document.createElement("a");
    anchor.className = "setup__link";
    anchor.href = link.url;
    anchor.textContent = `${link.name} · 下载/说明 ↗`;
    anchor.addEventListener("click", async (event) => {
      event.preventDefault();
      try {
        const result = await fetch(`/api/open-link?url=${encodeURIComponent(link.url)}`)
          .then((response) => response.json());
        showNotice(result.ok ? `已用默认浏览器打开 ${link.name}` : (result.message || "打不开这个链接"),
          result.ok ? "ok" : "error");
      } catch (error) {
        showNotice(`打开失败：${error.message}`, "error");
      }
    });
    const note = document.createElement("span");
    note.className = "setup__hint";
    note.textContent = link.note || "";
    wrap.append(anchor, note);
  }
  if (field) {
    const row = document.createElement("div");
    row.className = "setup__field";
    const input = document.createElement("input");
    input.className = "setup__input";
    input.dataset.field = field;
    input.placeholder = placeholder;
    const browse = document.createElement("button");
    browse.className = "btn btn--sm";
    browse.type = "button";
    browse.textContent = "浏览…";
    browse.addEventListener("click", () => {
      openFolderPicker((path) => { input.value = path; }, placeholder);
    });
    row.append(input, browse);
    wrap.append(row);

    for (const path of suggestions || []) {
      const chip = document.createElement("button");
      chip.className = "setup__suggest";
      chip.type = "button";
      chip.textContent = `自动找到：${path}`;
      chip.addEventListener("click", () => {
        input.value = path;
        chip.classList.add("is-active");
      });
      wrap.append(chip);
    }
  }
  if (extraText) {
    const extra = document.createElement("p");
    extra.className = "setup__hint";
    extra.textContent = extraText;
    wrap.append(extra);
  }
  return wrap;
}

function renderSetup(state) {
  const links = {};
  for (const link of state.links || []) links[link.key] = link;
  const detected = state.detected || {};
  const values = state.values || {};
  const suggestions = state.suggestions || {};
  const cloud = state.cloud || { count: 0, names: [] };

  els.setupNote.textContent = state.settings_error
    ? `配置文件有问题：${state.settings_error}`
    : "这个控制台只是个「壳」：不替你装 Ollama / ComfyUI / AstrBot，只负责发现并连接它们。缺什么按下面装好后点「重新检测」。";

  const body = document.createDocumentFragment();
  body.append(setupBlock({
    name: "Ollama（跑本地模型）",
    detected: detected.ollama,
    link: links.ollama,
    extraText: "装完先在命令行拉一个对话模型，例如：ollama pull qwen2.5:7b。不想用本地模型也行——见下面「云端模型」。",
  }));

  // 云端模型：直接在引导里配好，不用再去聊天面板找
  const cloudBox = document.createElement("div");
  cloudBox.className = "setup__row setup__row--cloud";
  const cloudHead = document.createElement("div");
  cloudHead.className = "setup__head";
  const cloudTitle = document.createElement("strong");
  cloudTitle.textContent = "云端模型（可选，不装 Ollama 也能用）";
  const cloudBadge = document.createElement("span");
  cloudBadge.className = "setup__badge";
  cloudBadge.dataset.tone = cloud.count ? "ok" : "";
  cloudBadge.textContent = cloud.count ? `已配 ${cloud.count} 个` : "未配置";
  cloudHead.append(cloudTitle, cloudBadge);
  const cloudText = document.createElement("p");
  cloudText.className = "setup__detail";
  cloudText.textContent = "支持任何 OpenAI 兼容接口（DeepSeek / 通义 / OpenAI / 本地 llama.cpp 都行）。"
    + "配好后可用于：「聊天」和「QQ 机器人」这两张卡（生图、变声不走云端）。";
  const cloudNames = document.createElement("p");
  cloudNames.className = "setup__hint";
  cloudNames.textContent = cloud.names.length
    ? `已配置：${cloud.names.join("、")}（也可以在聊天面板的「☁ 云端」里管理）`
    : "当前还没配——填下面四项点「保存」即可，随时能在聊天面板改。";
  cloudBox.append(cloudHead, cloudText, cloudNames);

  const cloudForm = document.createElement("div");
  cloudForm.className = "setup__cloud-form";
  const cloudFields = [
    ["cloud_base_url", "Base URL（例如 https://api.deepseek.com/v1）"],
    ["cloud_api_key", "API Key"],
    ["cloud_model", "模型名（例如 deepseek-chat）"],
    ["cloud_name", "名称（可选，随便起）"],
  ];
  for (const [field, placeholder] of cloudFields) {
    const input = document.createElement("input");
    input.className = "setup__input";
    input.dataset.field = field;
    input.placeholder = placeholder;
    if (field === "cloud_api_key") input.type = "password";
    cloudForm.append(input);
  }
  const cloudActions = document.createElement("div");
  cloudActions.className = "setup__field";
  const testBtn = document.createElement("button");
  testBtn.className = "btn btn--sm";
  testBtn.type = "button";
  testBtn.textContent = "测试连接";
  const saveBtn = document.createElement("button");
  saveBtn.className = "btn btn--primary btn--sm";
  saveBtn.type = "button";
  saveBtn.textContent = "保存云端配置";
  cloudActions.append(testBtn, saveBtn);
  cloudForm.append(cloudActions);
  cloudBox.append(cloudForm);

  const collectCloud = () => {
    const payload = {};
    for (const input of cloudForm.querySelectorAll(".setup__input")) {
      payload[input.dataset.field.replace("cloud_", "")] = input.value.trim();
    }
    return payload;
  };

  testBtn.addEventListener("click", async () => {
    testBtn.disabled = true;
    testBtn.textContent = "测试中…";
    try {
      const result = await postJson("/api/cloud/test", collectCloud());
      showNotice(result.message + (result.models?.length ? ` · 可用模型 ${result.models.slice(0, 3).join(", ")}` : ""),
        result.ok ? "ok" : "error");
    } catch (error) {
      showNotice(`测试失败：${error.message}`, "error");
    } finally {
      testBtn.disabled = false;
      testBtn.textContent = "测试连接";
    }
  });

  saveBtn.addEventListener("click", async () => {
    saveBtn.disabled = true;
    saveBtn.textContent = "保存中…";
    try {
      const result = await postJson("/api/cloud/providers", collectCloud());
      showNotice(result.message || (result.ok ? "已保存云端配置" : "保存失败"), result.ok ? "ok" : "error");
      if (result.ok) {
        const fresh = await fetch("/api/setup", { cache: "no-store" }).then((r) => r.json());
        renderSetup(fresh);
      }
    } catch (error) {
      showNotice(`保存失败：${error.message}`, "error");
    } finally {
      saveBtn.disabled = false;
      saveBtn.textContent = "保存云端配置";
    }
  });
  body.append(cloudBox);

  body.append(setupBlock({
    name: "ComfyUI（可选，生图）",
    detected: detected.comfyui,
    field: "comfyui_output",
    placeholder: "ComfyUI 的 output 目录，例如 D:\\ComfyUI\\output",
    link: links.comfyui,
    extraText: "工作流用的是通用 SDXL 节点图；想用自己搭的，就在面板里切「原生界面」到 ComfyUI 里玩。",
    suggestions: suggestions.comfyui_output,
  }));
  body.append(setupBlock({
    name: "AstrBot（可选，QQ 机器人）",
    detected: detected.astrbot,
    field: "astrbot_root",
    placeholder: "AstrBot 安装目录，到包含 main.py 的那一层",
    link: links.astrbot,
    suggestions: suggestions.astrbot_root,
  }));

  const advanced = document.createElement("details");
  advanced.className = "setup__advanced";
  const summary = document.createElement("summary");
  summary.textContent = "端口不是默认的？点这里改";
  advanced.append(summary);
  for (const [field, placeholder] of [["ollama_port", "Ollama 端口，默认 11434"],
                                      ["comfyui_port", "ComfyUI 端口，默认 8188"],
                                      ["astrbot_port", "AstrBot 端口，默认 6185"]]) {
    const label = document.createElement("label");
    label.className = "setup__port";
    label.textContent = placeholder.split("，")[0];
    const input = document.createElement("input");
    input.className = "setup__input";
    input.dataset.field = field;
    input.placeholder = placeholder;
    label.append(input);
    advanced.append(label);
  }
  body.append(advanced);

  const foot = document.createElement("div");
  foot.className = "setup__foot";
  const footText = document.createElement("span");
  footText.className = "setup__hint";
  footText.textContent = "配置保存在你的用户目录（第一次保存后自动生成）；想知道具体在哪，点右边直接打开。";
  const openBtn = document.createElement("button");
  openBtn.className = "btn btn--sm";
  openBtn.type = "button";
  openBtn.textContent = "打开配置目录";
  openBtn.addEventListener("click", () => {
    fetch("/api/open-folder?target=settings").then((r) => r.json()).then((result) => {
      if (!result.ok) showNotice(result.message || "打不开目录", "error");
    }).catch((error) => showNotice(`打不开目录：${error.message}`, "error"));
  });
  foot.append(footText, openBtn);
  body.append(foot);

  els.setupBody.replaceChildren(body);
  for (const input of els.setupBody.querySelectorAll(".setup__input")) {
    const field = input.dataset.field;
    if (field && values[field] !== undefined && values[field] !== "") {
      input.value = values[field];
    }
  }
}

async function openSetup() {
  let state;
  try {
    state = await fetch("/api/setup", { cache: "no-store" }).then((r) => r.json());
  } catch (error) {
    showNotice(`读不到配置状态：${error.message}`, "error");
    return;
  }
  renderSetup(state);
  if (els.setupDialog && !els.setupDialog.open) els.setupDialog.showModal();
}

async function saveSetup() {
  const payload = {};
  for (const input of els.setupBody.querySelectorAll(".setup__input")) {
    payload[input.dataset.field] = input.value.trim();
  }
  els.setupSave.disabled = true;
  try {
    const result = await postJson("/api/setup", payload);
    showNotice(result.message, result.ok ? "ok" : "error");
    if (!result.ok) return;
    for (const warning of result.warnings || []) showNotice(warning, "error");
    els.setupDialog.close();
    await loadEnv();
    loadBot();
    refresh();
    if (result.restart_required) {
      showNotice("端口改动要关掉窗口重新打开才完全生效", "error");
    }
  } catch (error) {
    showNotice(`保存失败：${error.message}`, "error");
  } finally {
    els.setupSave.disabled = false;
  }
}

async function loadSetup() {
  try {
    const state = await fetch("/api/setup", { cache: "no-store" }).then((r) => r.json());
    if (state.profile !== "portable") {
      if (els.setupOpen) els.setupOpen.hidden = true;
      return;
    }
    if (els.setupOpen) els.setupOpen.hidden = false;
    if (state.need_setup) {
      renderSetup(state);
      if (!els.setupDialog.open) els.setupDialog.showModal();
    }
  } catch {
    /* 读不到就算了，不影响主界面 */
  }
}

// ------------------------------------------------------------ 文件夹选择器（网页版，浏览器/桌面通用）
let folderPickCallback = null;
let folderCurrentPath = "";

async function openFolderPicker(onPick, title) {
  folderPickCallback = onPick || null;
  const heading = els.folderDialog?.querySelector("#folder-title");
  if (heading) heading.textContent = title || "选择文件夹";
  let roots = { roots: [], suggestions: [] };
  try {
    roots = await fetch("/api/fs/roots", { cache: "no-store" }).then((r) => r.json());
  } catch (error) {
    showNotice(`读不到磁盘列表：${error.message}`, "error");
    return;
  }
  els.folderRoots.replaceChildren();
  const chips = [...(roots.suggestions || []), ...(roots.roots || [])];
  for (const item of chips) {
    const chip = document.createElement("button");
    chip.className = "folder__chip";
    chip.type = "button";
    chip.textContent = item.name;
    chip.title = item.path;
    chip.addEventListener("click", () => loadFolder(item.path));
    els.folderRoots.append(chip);
  }
  const start = (roots.suggestions || [])[0]?.path || (roots.roots || [])[0]?.path || "";
  if (start) await loadFolder(start);
  if (els.folderDialog && !els.folderDialog.open) els.folderDialog.showModal();
}

async function loadFolder(path) {
  let data;
  try {
    data = await fetch(`/api/fs/list?path=${encodeURIComponent(path)}`, { cache: "no-store" })
      .then((r) => r.json());
  } catch (error) {
    showNotice(`打不开这个目录：${error.message}`, "error");
    return;
  }
  if (!data.ok) {
    showNotice(data.message || "打不开这个目录", "error");
    return;
  }
  folderCurrentPath = data.path;
  els.folderPath.textContent = data.path;
  els.folderUp.disabled = !data.parent;
  els.folderUp.dataset.parent = data.parent || "";
  els.folderList.replaceChildren();
  if (!data.entries.length) {
    const empty = document.createElement("p");
    empty.className = "setup__hint";
    empty.textContent = "这个目录下没有子文件夹";
    els.folderList.append(empty);
    return;
  }
  for (const entry of data.entries) {
    const row = document.createElement("button");
    row.className = "folder__item";
    row.type = "button";
    row.textContent = entry.name;
    row.title = entry.path;
    row.addEventListener("click", () => loadFolder(entry.path));
    els.folderList.append(row);
  }
}

// 生图：checkpoint 下拉 —— 现问 ComfyUI 装了哪些，不猜
async function loadImageCatalog() {
  if (!els.genCheckpoint) return;
  let data;
  try {
    data = await fetch("/api/image/models", { cache: "no-store" }).then((r) => r.json());
  } catch (error) {
    els.genCheckpoint.hidden = true;
    return;
  }
  const list = data.checkpoints || [];
  if (!data.ok || !list.length) {
    els.genCheckpoint.hidden = true;
    els.genCheckpoint.innerHTML = "";
    return;
  }
  const previous = els.genCheckpoint.value;
  els.genCheckpoint.innerHTML = "";
  for (const name of list) {
    const option = document.createElement("option");
    option.value = name;
    option.textContent = name.replace(/\.safetensors$/i, "");
    els.genCheckpoint.append(option);
  }
  const target = list.includes(previous) ? previous : (data.default || list[0]);
  els.genCheckpoint.value = target;
  els.genCheckpoint.title = `SDXL checkpoint · 输出目录 ${data.output_dir || "?"}`;
  els.genCheckpoint.hidden = false;
}

// 打包档：进来先做一次环境体检，把「缺什么、怎么补」直接摆在最上面
async function loadEnv() {  if (!els.envBanner) return;
  let env;
  try {
    env = await fetch("/api/env", { cache: "no-store" }).then((r) => r.json());
  } catch (error) {
    return;
  }
  if (env.profile !== "portable") {
    els.envBanner.hidden = true;
    return;
  }
  const items = env.items || [];
  const bad = items.filter((item) => item.status !== "ok");

  const head = document.createElement("div");
  head.className = "env-banner__head";
  const label = document.createElement("span");
  label.textContent = bad.length
    ? `环境检测：${items.length - bad.length}/${items.length} 就绪 · 缺 ${bad.length} 项`
    : `环境检测：${items.length}/${items.length} 全部就绪`;
  const again = document.createElement("button");
  again.className = "btn btn--sm";
  again.type = "button";
  again.textContent = "重新检测";
  again.addEventListener("click", loadEnv);
  head.append(label, again);

  els.envBanner.replaceChildren(head);
  if (bad.length) {
    const list = document.createElement("ul");
    list.className = "env-banner__list";
    for (const item of bad) {
      const li = document.createElement("li");
      li.innerHTML = `<strong>${escapeHtml(item.name)}</strong> · ${escapeHtml(item.detail)}`
        + (item.hint ? `<span class="env-banner__hint">${escapeHtml(item.hint)}</span>` : "");
      list.append(li);
    }
    els.envBanner.append(list);
  }
  els.envBanner.dataset.tone = bad.length ? "warn" : "ok";
  els.envBanner.hidden = false;
}

async function loadBot() {
  let infoRes;
  let logRes;
  try {
    [infoRes, logRes] = await Promise.all([
      fetch("/api/bot/info", { cache: "no-store" }).then((r) => r.json()),
      fetch("/api/bot/logs?lines=40", { cache: "no-store" }).then((r) => r.json()),
    ]);
  } catch (error) {
    els.botSub.textContent = `读取机器人状态失败：${error.message}`;
    return;
  }

  // 本地模型清单（点方框启动 / 再点停用）+ 已检测到的机器人
  // 勾选状态跟「显存里实际加载的」走，而不是跟点过的记录走
  if (infoRes.ok && infoRes.bot) {
    const liveNames = (infoRes.bot.loaded_models || []).map((m) => m.name).sort().join("|");
    if (liveNames !== botLoadedSignature) {
      botLoadedSignature = liveNames;
      botModelChecked.clear();
      (infoRes.bot.loaded_models || []).forEach((m) => botModelChecked.add(m.name));
      botModelSignature = ""; // 强制重绘，让勾选对上显存
    }
    renderBotPlatforms(infoRes.bot.platforms);
  }
  loadBotModelCatalog();

  // 模型下拉：自用档也要显示（原来只有打包档才给，自用档被模式卡挡住了）
  const portable = infoRes.profile === "portable";
  els.botModes.hidden = portable;
  els.botModelRow.hidden = false;
  // 云端是通用能力（打包档也保留）：只把「切回 9B/4B」这句自用文案换掉
  const cloudHint = document.getElementById("bot-cloud-hint");
  if (cloudHint) {
    cloudHint.textContent = portable
      ? "切到云端后 AstrBot 不再占本机显存（先在聊天面板的「☁ 云端」里加一个 provider）"
      : "切到云端后 AstrBot 不再占本机显存；切回 Gemma / 4B 会恢复本地源";
  }

  if (portable) {
    await refreshBotModelOptions(infoRes.ok ? infoRes.bot.model : "");
  } else if (!els.botCloudSelect.options.length) {
    await refreshBotCloudOptions();
  }

  if (!infoRes.ok) {
    els.botSub.textContent = infoRes.message || "读取失败";
    return;
  }

  renderBot(infoRes.bot);
  if (logRes.ok) {
    els.botLogs.textContent = logRes.lines.join("\n");
    els.botLogs.scrollTop = els.botLogs.scrollHeight;
  }
}

async function waitForBotReady({ needLoaded = true } = {}) {
  for (let i = 0; i < 45; i += 1) {
    await new Promise((resolve) => setTimeout(resolve, 2000));
    try {
      const res = await fetch("/api/bot/info", { cache: "no-store" }).then((r) => r.json());
      if (res.ok && res.bot.online && (!needLoaded || res.bot.loaded)) {
        await loadBot();
        return;
      }
    } catch {
      /* 继续等 */
    }
  }
  await loadBot();
}

function switchBotMode(mode) {
  if (botSwitching) return;
  const label = mode === "9b" ? "聊天模式 Gemma" : "游戏模式 4B";
  askConfirm(`切到「${label}」？\\n会重启 AstrBot、卸载当前模型，预计 60~90 秒（AstrBot 启动较慢）。`, async () => {
    botSwitching = true;
    botModeButtons(true);
    showNotice(`正在切到${label}…`);
    try {
      const result = await postJson("/api/bot/mode", { mode });
      showNotice(result.message, result.ok ? "ok" : "error");
      if (result.ok) {
        await loadBot();
        await waitForBotReady();
      }
    } catch (error) {
      showNotice(`切换失败：${error.message}`, "error");
    } finally {
      botSwitching = false;
      botModeButtons(false);
      loadBot();
      refresh();
    }
  });
}

function applyStageView(view) {
  stageView = view;
  els.stage.dataset.view = view;
  els.genPanel.hidden = view !== "gen";
  if (view === "gen") loadImageCatalog();
  els.chatPanel.hidden = view !== "chat";
  els.galleryView.hidden = view !== "gallery";
  els.botPanel.hidden = view !== "bot";
  for (const tab of els.stageTabs.children) {
    tab.classList.toggle("is-active", tab.dataset.view === view);
  }
  for (const tab of els.botTabs.children) {
    tab.classList.toggle("is-active", tab.dataset.view === view);
  }
  if (view === "web") {
    const service = serviceMap.get(stageKey);
    if (service) updateStageContent(service);
  }
  if (view !== "gallery" && galleryMode) setGalleryMode(null);
  if (view === "gallery") {
    setGalleryMode(null);
    loadGalleryView();
  }
  if (view === "chat") {
    loadChatModels();
    renderChatSidebar();
    renderChat();
  }
  stopBotPoll();
  if (view === "bot") {
    loadBot();
    botPollTimer = setInterval(loadBot, 6000);
  }
}

function setGenStatus(text, isError = false) {
  els.genStatus.textContent = text;
  els.genStatus.classList.toggle("is-error", isError);
}

function showGenerated(url, name = null) {
  if (!url) return;
  currentImageName = name;
  els.genEmpty.hidden = true;
  els.genImage.hidden = false;
  els.genImage.classList.add("is-visible");
  els.genImage.src = `${url}${url.includes("?") ? "&" : "?"}t=${Date.now()}`;
}

let noticeTimer = null;

function showNotice(text, tone = "ok") {
  els.notice.textContent = text;
  els.notice.dataset.tone = tone;
  els.notice.hidden = false;
  clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => { els.notice.hidden = true; }, 2600);
}

function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 5000);
}

async function downloadCurrent() {
  if (!currentImageName) {
    showNotice("现在没有显示任何图", "error");
    return;
  }
  try {
    const response = await fetch(`/api/image/file?name=${encodeURIComponent(currentImageName)}`);
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    downloadBlob(await response.blob(), currentImageName);
    showNotice("图片已开始下载");
  } catch (error) {
    showNotice(`下载失败：${error.message}`, "error");
  }
}

async function exportWorkflow() {
  try {
    const data = await postJson("/api/image/workflow", currentGenParams());
    if (!data.ok) throw new Error(data.message || "导出失败");
    const payload = { params: data.params, note: data.note, workflow: data.workflow };
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
    downloadBlob(blob, `workflow-${Date.now()}.json`);
    showNotice("工作流已导出");
  } catch (error) {
    showNotice(`导出失败：${error.message}`, "error");
  }
}

async function downloadZip(names) {
  try {
    const response = await fetch("/api/image/zip", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ names }),
    });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const disposition = response.headers.get("Content-Disposition") || "";
    const match = /filename="?([^"]+)"?/.exec(disposition);
    downloadBlob(await response.blob(), match ? match[1] : "images.zip");
    showNotice(`已下载 ${names.length} 张图`);
  } catch (error) {
    showNotice(`下载失败：${error.message}`, "error");
  }
}

function askConfirm(text, action) {
  els.confirmText.textContent = text;
  confirmAction = action;
  if (!els.confirmDialog.open) els.confirmDialog.showModal();
}

async function attachActiveJob() {
  if (genBusy) return;
  try {
    const response = await fetch("/api/image/active", { cache: "no-store" });
    const data = await response.json();
    if (!data.job || !data.job.id) return;
    genJobId = data.job.id;
    genBusy = true;
    els.genRun.disabled = true;
    els.genProgress.hidden = false;
    setGenStatus(data.job.message || "生成中…");
    pollGeneration();
  } catch {
    /* 没有正在跑的任务 */
  }
}

async function loadGalleryView() {
  els.galleryMasonry.innerHTML = '<p class="procs__empty">读取中…</p>';
  try {
    const response = await fetch("/api/gallery?limit=300", { cache: "no-store" });
    const data = await response.json();
    els.galleryMasonry.innerHTML = "";
    for (const item of data.images || []) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "gallery-item";
      button.dataset.name = item.name;
      button.title = item.name;

      const image = document.createElement("img");
      image.src = item.url;
      image.alt = item.name;
      image.loading = "lazy";

      const check = document.createElement("span");
      check.className = "gallery-item__check";
      button.append(image, check);

      button.addEventListener("click", () => {
        if (galleryMode) {
          button.classList.toggle("is-selected");
          updateGalleryConfirmLabel();
          return;
        }
        openLightbox(item);
      });
      els.galleryMasonry.append(button);
    }
    if (!(data.images || []).length) {
      els.galleryMasonry.innerHTML = '<p class="procs__empty">output 目录里还没有图</p>';
    }
    els.galleryMasonry.classList.toggle("is-selecting", Boolean(galleryMode));
  } catch (error) {
    els.galleryMasonry.innerHTML = `<p class="dialog__error">读取失败：${error.message}</p>`;
  }
}

function openLightbox(item) {
  lightboxName = item.name;
  els.lightboxTitle.textContent = item.name;
  els.lightboxImage.src = item.url;
  if (!els.lightboxDialog.open) els.lightboxDialog.showModal();
}

async function loadGallery() {
  try {
    const response = await fetch("/api/gallery?limit=12", { cache: "no-store" });
    const data = await response.json();
    els.genGallery.innerHTML = "";
    for (const item of data.images || []) {
      const thumb = document.createElement("img");
      thumb.className = "gen__thumb";
      thumb.src = item.url;
      thumb.alt = item.name;
      thumb.title = item.name;
      thumb.loading = "lazy";
      thumb.addEventListener("click", () => showGenerated(item.url, item.name));
      els.genGallery.append(thumb);
    }
    if ((data.images || []).length && !els.genImage.classList.contains("is-visible")) {
      showGenerated(data.images[0].url, data.images[0].name);
    }
  } catch {
    /* 画廊失败不影响生图 */
  }
}

function currentGenParams() {
  const size = els.genSize.querySelector(".chip.is-active");
  return {
    prompt: els.genPrompt.value.trim(),
    width: Number(size?.dataset.w || 1024),
    height: Number(size?.dataset.h || 1024),
    engine: els.genEngine.value,
    checkpoint: els.genCheckpoint && !els.genCheckpoint.hidden ? els.genCheckpoint.value : "",
    hires: els.genHires.checked,
    seed: els.genSeed.value ? Number(els.genSeed.value) : 0,
  };
}

let translateModels = [];
const TRANSLATE_MODEL_KEY = "console-translate-model-v1";

async function loadTranslateModels() {
  try {
    const response = await fetch("/api/image/translate/models", { cache: "no-store" });
    const data = await response.json();
    translateModels = data.models || [];
  } catch {
    translateModels = [];
  }
  els.genTranslateModel.innerHTML = "";
  if (!translateModels.length) {
    const option = document.createElement("option");
    option.value = "";
    option.textContent = "无可用模型";
    els.genTranslateModel.append(option);
    els.genTranslateModel.disabled = true;
    els.genTranslateHint.textContent = "本机没有翻译模型；不勾选也能直接生成";
    return;
  }
  els.genTranslateModel.disabled = false;
  for (const model of translateModels) {
    const option = document.createElement("option");
    option.value = model.name;
    const size = (model.size / 1024 ** 3).toFixed(1);
    option.textContent = `${model.name}${model.loaded ? "（已加载）" : ""} ${size}G`;
    els.genTranslateModel.append(option);
  }
  const saved = localStorage.getItem(TRANSLATE_MODEL_KEY);
  const pick = translateModels.find((m) => m.name === saved)
    || translateModels.find((m) => m.loaded)
    || translateModels[0];
  if (pick) els.genTranslateModel.value = pick.name;
  els.genTranslateHint.textContent = pick ? "勾选后中文先翻成英文" : "没有可用模型";
}

async function translateToEnglish({ silent = false } = {}) {
  const text = els.genPrompt.value.trim();
  if (!text) {
    if (!silent) showNotice("先写提示词", "error");
    return null;
  }
  if (!els.genTranslateModel.value) {
    const message = "本机没有可用的翻译模型，请手动翻译成英文";
    setGenStatus(message, true);
    if (!silent) showNotice(message, "error");
    return null;
  }
  setGenStatus("翻译中…（本机模型）");
  try {
    const result = await postJson("/api/image/translate", {
      prompt: text,
      model: els.genTranslateModel.value,
    });
    if (!result.ok) {
      setGenStatus(result.message, true);
      if (!silent) showNotice(result.message, "error");
      return null;
    }
    els.genPrompt.value = result.prompt;
    setGenStatus(`已译成英文（${result.model}），可以直接生成`);
    return result.prompt;
  } catch (error) {
    const message = `翻译失败：${error.message}`;
    setGenStatus(message, true);
    if (!silent) showNotice(message, "error");
    return null;
  }
}

async function startGeneration() {
  if (genBusy) return;
  let prompt = els.genPrompt.value.trim();
  if (!prompt) {
    setGenStatus("先写提示词（中文会自动翻译成英文）", true);
    els.genPrompt.focus();
    return;
  }

  const needsTranslate = els.genTranslateOn.checked && /[\u4e00-\u9fff]/.test(prompt);
  if (needsTranslate) {
    genBusy = true;
    els.genRun.disabled = true;
    els.genProgress.hidden = false;
    setGenStatus("中转英：正在把中文翻成英文…");
    const translated = await translateToEnglish({ silent: true });
    if (!translated) {
      genBusy = false;
      els.genRun.disabled = false;
      els.genProgress.hidden = true;
      return;
    }
    prompt = els.genPrompt.value.trim();
  }

  const params = { ...currentGenParams(), prompt };
  genBusy = true;
  els.genRun.disabled = true;
  els.genProgress.hidden = false;
  setGenStatus("提交中…");
  try {
    const result = await postJson("/api/image/generate", params);
    if (!result.ok) throw new Error(result.message || "提交失败");
    genJobId = result.id;
    pollGeneration();
  } catch (error) {
    setGenStatus(`提交失败：${error.message}`, true);
    genBusy = false;
    els.genRun.disabled = false;
    els.genProgress.hidden = true;
  }
}

async function pollGeneration() {
  if (!genJobId) return;
  try {
    const response = await fetch(`/api/image/status?id=${encodeURIComponent(genJobId)}`,
      { cache: "no-store" });
    const data = await response.json();
    if (!data.ok) throw new Error(data.message || "状态查询失败");
    const job = data.job;
    setGenStatus(job.message || "生成中…");
    if (job.state === "done") {
      genJobId = null;
      genBusy = false;
      els.genRun.disabled = false;
      els.genProgress.hidden = true;
      if (job.url) showGenerated(job.url, job.image);
      toast(job.message || "出图完成", "ok");
      loadGallery();
      refresh();
      return;
    }
    if (job.state === "error") {
      genJobId = null;
      genBusy = false;
      els.genRun.disabled = false;
      setGenStatus(job.message || "生成失败", true);
      toast(job.message || "生成失败", "error");
      els.genProgress.hidden = true;
      return;
    }
    setTimeout(pollGeneration, 1500);
  } catch (error) {
    genJobId = null;
    genBusy = false;
    els.genRun.disabled = false;
    els.genProgress.hidden = true;
    setGenStatus(`查询失败：${error.message}`, true);
  }
}

/* 反推提示词：本地缩到 1024 再交给视觉模型 */
function downscaleImage(file) {
  return new Promise((resolve, reject) => {
    const image = new Image();
    const url = URL.createObjectURL(file);
    image.onload = () => {
      const max = 1024;
      const scale = Math.min(1, max / Math.max(image.width, image.height));
      const canvas = document.createElement("canvas");
      canvas.width = Math.round(image.width * scale);
      canvas.height = Math.round(image.height * scale);
      canvas.getContext("2d").drawImage(image, 0, 0, canvas.width, canvas.height);
      URL.revokeObjectURL(url);
      resolve(canvas.toDataURL("image/jpeg", 0.85));
    };
    image.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error("这张图读不出来"));
    };
    image.src = url;
  });
}

async function reverseFromFile(file) {
  if (!file) return;
  els.genReverse.disabled = true;
  try {
    setGenStatus("正在压缩图片…");
    const dataUrl = await downscaleImage(file);
    setGenStatus("视觉模型看图并写提示词（会先让 ComfyUI 让出显存，约 20~60 秒）…");
    const result = await postJson("/api/image/describe", { image: dataUrl });
    if (!result.ok) throw new Error(result.message || "反推失败");
    els.genPrompt.value = result.prompt;
    setGenStatus(`反推完成（${result.model || "视觉模型"}），可以直接点生成`);
    toast("提示词已填回", "ok");
  } catch (error) {
    setGenStatus(`反推失败：${error.message}`, true);
    toast(`反推失败：${error.message}`, "error");
  } finally {
    els.genReverse.disabled = false;
    els.genFile.value = "";
  }
}

function setGalleryMode(mode) {
  galleryMode = mode;
  const active = Boolean(mode);
  els.galleryMasonry.classList.toggle("is-selecting", active);
  els.gallerySelectDelete.hidden = active;
  els.gallerySelectDownload.hidden = active;
  els.galleryModeConfirm.hidden = !active;
  els.galleryModeCancel.hidden = !active;
  els.galleryTip.textContent = !active
    ? "点「删除」或「下载」后可以多选"
    : mode === "delete"
      ? "点图片选择，可多选，选好后点「确定删除」"
      : "点图片选择，可多选，选好后点「确定下载」";
  if (!active) {
    for (const item of els.galleryMasonry.querySelectorAll(".gallery-item.is-selected")) {
      item.classList.remove("is-selected");
    }
  }
  updateGalleryConfirmLabel();
}

function updateGalleryConfirmLabel() {
  const count = els.galleryMasonry.querySelectorAll(".gallery-item.is-selected").length;
  const verb = galleryMode === "delete" ? "确定删除" : "确定下载";
  els.galleryModeConfirm.textContent = count ? `${verb} (${count})` : verb;
  els.galleryModeConfirm.disabled = count === 0;
  els.galleryModeConfirm.classList.toggle("btn--danger", galleryMode === "delete");
}

async function deleteImages(names) {
  if (!names.length) return;
  const result = await postJson("/api/image/delete", { names });
  if (!result.ok) {
    showNotice(result.message || "删除失败", "error");
    return;
  }
  showNotice("所删除内容已进Windows回收站");
  if (currentImageName && names.includes(currentImageName)) {
    currentImageName = null;
    els.genImage.classList.remove("is-visible");
    els.genImage.hidden = true;
    els.genImage.src = "";
    els.genEmpty.hidden = false;
  }
  loadGallery();
  if (stageView === "gallery") {
    setGalleryMode(null);
    loadGalleryView();
  }
}
function switchStage(key, starting = false) {
  const service = serviceMap.get(key);
  if (!service) return;
  stageKey = key;
  els.stageIcon.innerHTML = svgIcon(key);
  els.stageTitle.textContent = service.name;
  els.stageSub.textContent = service.ui.replace(/^https?:\/\//, "");

  const isComfy = key === "comfyui";
  const isOllama = key === "ollama";
  const isAstrbot = key === "astrbot";
  els.stageTabs.hidden = !isComfy;
  els.botTabs.hidden = !isAstrbot;
  if (isComfy) {
    applyStageView("gen");
    loadTranslateModels();
    loadGallery();
    attachActiveJob();
  } else if (isOllama) {
    applyStageView("chat");
  } else if (isAstrbot) {
    applyStageView("bot");
  } else {
    delete els.stage.dataset.view;
  }

  if (starting) {
    els.stageState.textContent = "启动中";
    els.stageState.dataset.tone = "warn";
    els.stageFrame.src = "about:blank";
    els.stageFrame.dataset.url = "";
    els.stagePlaceholder.hidden = false;
    els.phTitle.textContent = `正在启动 ${service.name}…（预计 ${etaText(key)}）`;
    els.phNote.textContent = "起来后这里会自动显示界面；若一直空白，点右上角「外部打开」。";
    els.stageLoad.hidden = true;
  } else {
    updateStageContent(service);
  }

  updateRail();
}

function openStage(key, starting = false) {
  const service = serviceMap.get(key);
  if (!service) return;
  els.stage.hidden = false;
  els.splitter.hidden = false;
  els.app.dataset.stage = "open";

  const stored = localStorage.getItem("console-stage-width");
  const forced = new URLSearchParams(location.search).get("dash");
  const width = forced !== null ? Number(forced)
    : stored !== null ? Number(stored) : stageDefaultWidth();
  const clamped = setDashWidth(width);

  switchStage(key, starting);
  updateMode(clamped);
}

function closeStage() {
  stageKey = null;
  delete els.stage.dataset.view;
  els.stageTabs.hidden = true;
  els.genPanel.hidden = true;
  els.chatPanel.hidden = true;
  els.galleryView.hidden = true;
  els.botPanel.hidden = true;
  stopBotPoll();
  els.stage.hidden = true;
  els.splitter.hidden = true;
  els.app.dataset.stage = "closed";
  els.stageFrame.src = "about:blank";
  els.stageFrame.dataset.url = "";
  els.dash.style.width = "100%";
  els.app.dataset.mode = "full";
  els.rings.hidden = true;
}

function toggleFocus() {
  const width = els.dash.getBoundingClientRect().width;
  if (width > 1) {
    prevDashWidth = width;
    setDashWidth(0);
    localStorage.setItem("console-stage-width", "0");
    els.stageFocus.textContent = "退出全屏";
  } else {
    const restore = prevDashWidth || stageDefaultWidth();
    setDashWidth(restore);
    localStorage.setItem("console-stage-width", String(Math.round(restore)));
    els.stageFocus.textContent = "全屏";
  }
}

async function loadStagedService() {
  const action = els.stageLoad.dataset.action;
  if (action === "models") { openOllamaDialog(); return; }
  const key = stageKey;
  const service = serviceMap.get(key);
  if (!service) return;

  stageStartingKey = key;
  els.stageLoad.disabled = true;
  els.stageLoad.textContent = "启动中…";
  els.phTitle.textContent = `正在启动 ${service.name}…（预计 ${etaText(key)}）`;
  els.phNote.textContent = "起来后这里会自动显示界面；若一直空白，点右上角「外部打开」。";

  const pending = toast(`正在加载「${service.name}」…（预计 ${etaText(key)}）`, "info", true);
  try {
    const result = await postJson(`/api/service/${encodeURIComponent(key)}/load`);
    toast(result.message, result.ok ? "ok" : "error");
  } catch (error) {
    toast(`加载失败：${error.message}`, "error");
  } finally {
    pending.remove();
    els.stageLoad.disabled = false;
    els.stageLoad.textContent = "加载这个服务";
    refresh();
  }
}

function reloadStage() {
  const service = serviceMap.get(stageKey);
  if (!service) return;
  els.stageFrame.src = "about:blank";
  els.stageFrame.dataset.url = "";
  setTimeout(() => loadFrame(service, service.status === "online"), 80);
}

/* 拖动边界 */
els.splitter.addEventListener("pointerdown", (event) => {
  if (els.stage.hidden) return;
  dragState = {
    startX: event.clientX,
    startWidth: els.dash.getBoundingClientRect().width,
  };
  els.app.dataset.dragging = "1";
  els.splitter.classList.add("is-active");
  els.splitter.setPointerCapture(event.pointerId);
  event.preventDefault();
});

els.splitter.addEventListener("pointermove", (event) => {
  if (!dragState) return;
  setDashWidth(dragState.startWidth + (event.clientX - dragState.startX));
});

function endDrag() {
  if (!dragState) return;
  dragState = null;
  els.app.dataset.dragging = "0";
  els.splitter.classList.remove("is-active");
  const width = els.dash.getBoundingClientRect().width;
  if (width < 200) {
    setDashWidth(0);                       // 拖到底：全给服务界面
    localStorage.setItem("console-stage-width", "0");
  } else if (window.innerWidth - width < 220) {
    closeStage();                          // 拖过头：收回服务界面
  } else {
    localStorage.setItem("console-stage-width", String(Math.round(width)));
  }
}

els.splitter.addEventListener("pointerup", endDrag);
els.splitter.addEventListener("pointercancel", endDrag);

els.splitter.addEventListener("keydown", (event) => {
  if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
  event.preventDefault();
  const delta = event.key === "ArrowLeft" ? -40 : 40;
  setDashWidth(els.dash.getBoundingClientRect().width + delta);
  localStorage.setItem("console-stage-width", String(Math.round(els.dash.getBoundingClientRect().width)));
});

window.addEventListener("resize", () => {
  if (!stageKey) return;
  setDashWidth(els.dash.getBoundingClientRect().width);
});

els.stageClose.addEventListener("click", closeStage);
for (const tab of els.stageTabs.children) {
  tab.addEventListener("click", () => applyStageView(tab.dataset.view));
}
for (const tab of els.botTabs.children) {
  tab.addEventListener("click", () => applyStageView(tab.dataset.view));
}
els.botModes.addEventListener("click", (event) => {
  const button = event.target.closest(".bot-mode");
  if (!button || button.disabled) return;
  switchBotMode(button.dataset.mode);
});
els.botWarm.addEventListener("click", async () => {
  els.botWarm.disabled = true;
  showNotice("正在把机器人模型压进显存（约 30~60 秒）…");
  try {
    const result = await postJson("/api/bot/warm");
    showNotice(result.message, result.ok ? "ok" : "error");
  } catch (error) {
    showNotice(`预热失败：${error.message}`, "error");
  } finally {
    els.botWarm.disabled = false;
    loadBot();
    refresh();
  }
});
els.botRefresh.addEventListener("click", loadBot);
els.botModelApply.addEventListener("click", switchBotModel);
if (els.botModelVerify) els.botModelVerify.addEventListener("click", verifyBotModel);
if (els.botModelsWarm) els.botModelsWarm.addEventListener("click", warmAllModels);
if (els.botModelsUnload) els.botModelsUnload.addEventListener("click", unloadAllModels);
els.setupOpen?.addEventListener("click", openSetup);
els.addService?.addEventListener("click", openAddService);
els.setupRedetect?.addEventListener("click", openSetup);
els.setupSave?.addEventListener("click", saveSetup);
els.folderChoose?.addEventListener("click", () => {
  const callback = folderPickCallback;
  const path = folderCurrentPath;
  folderPickCallback = null;
  if (els.folderDialog?.open) els.folderDialog.close();
  if (callback && path) callback(path);
});
els.folderUp?.addEventListener("click", () => {
  const parent = els.folderUp.dataset.parent;
  if (parent) loadFolder(parent);
});
els.botCloudGo.addEventListener("click", () => {
  const providerId = els.botCloudSelect.value;
  if (!providerId) {
    showNotice("没有云端配置，先在聊天面板添加", "error");
    return;
  }
  const label = els.botCloudSelect.selectedOptions[0]?.textContent || "云端";
  askConfirm(`切到云端模式「${label}」？\n会重启 AstrBot（约 20~70 秒），之后不再占本机显存。`, async () => {
    botSwitching = true;
    els.botCloudGo.disabled = true;
    showNotice("正在切到云端模式…");
    try {
      const result = await postJson("/api/bot/cloud", { provider: providerId });
      showNotice(result.message, result.ok ? "ok" : "error");
      if (result.ok) {
        await loadBot();
        await waitForBotReady({ needLoaded: false });
      }
    } catch (error) {
      showNotice(`切换失败：${error.message}`, "error");
    } finally {
      botSwitching = false;
      els.botCloudGo.disabled = false;
      loadBot();
      refresh();
    }
  });
});
els.botClear.addEventListener("click", () => {
  askConfirm("清空所有 QQ 对话/消息记忆？\n会先停止 AstrBot、备份数据库、删除对话和原始消息，然后重启（约 30~60 秒）。", async () => {
    els.botClear.disabled = true;
    showNotice("正在清空机器人记忆…");
    try {
      const result = await postJson("/api/bot/clear");
      showNotice(result.message, result.ok ? "ok" : "error");
      if (result.ok) {
        await loadBot();
        await waitForBotReady();
      }
    } catch (error) {
      showNotice(`清空失败：${error.message}`, "error");
    } finally {
      els.botClear.disabled = false;
      loadBot();
      refresh();
    }
  });
});
els.botNative.addEventListener("click", () => applyStageView("web"));
els.genSize.addEventListener("click", (event) => {
  const chip = event.target.closest(".chip");
  if (!chip) return;
  for (const item of els.genSize.children) item.classList.toggle("is-active", item === chip);
});
els.genRun.addEventListener("click", startGeneration);
els.genSeedRandom.addEventListener("click", () => {
  els.genSeed.value = String(Math.floor(Math.random() * 2147483647));
});
els.genReverse.addEventListener("click", () => els.genFile.click());
els.genTranslate.addEventListener("click", () => translateToEnglish());
els.genTranslateOn.addEventListener("change", () => {
  localStorage.setItem("console-translate-on", els.genTranslateOn.checked ? "1" : "0");
});
els.genTranslateModel.addEventListener("change", () => {
  localStorage.setItem(TRANSLATE_MODEL_KEY, els.genTranslateModel.value);
});
els.genFile.addEventListener("change", () => reverseFromFile(els.genFile.files[0]));

els.chatFile.addEventListener("click", () => els.chatFileInput.click());
els.chatFileInput.addEventListener("change", () => {
  addFiles(els.chatFileInput.files);
  els.chatFileInput.value = "";
});

for (const dragType of ["dragenter", "dragover"]) {
  els.chatPanel.addEventListener(dragType, (event) => {
    event.preventDefault();
    els.chatPanel.classList.add("drag-over");
  });
}
els.chatPanel.addEventListener("dragleave", (event) => {
  if (!els.chatPanel.contains(event.relatedTarget)) {
    els.chatPanel.classList.remove("drag-over");
  }
});
els.chatPanel.addEventListener("drop", (event) => {
  event.preventDefault();
  els.chatPanel.classList.remove("drag-over");
  addFiles(event.dataTransfer.files);
});
document.addEventListener("dragover", (event) => event.preventDefault());
document.addEventListener("drop", (event) => event.preventDefault());

els.chatForm.addEventListener("submit", (event) => {
  event.preventDefault();
  sendChat();
});
els.chatInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    sendChat();
  }
});
els.chatModels.addEventListener("click", openOllamaDialog);
els.chatCloud.addEventListener("click", openCloudDialog);
els.chatModel.addEventListener("change", () => {
  localStorage.setItem("console-chat-model", els.chatModel.value);
});
els.cloudTest.addEventListener("click", testCloudForm);
els.cloudSave.addEventListener("click", saveCloudForm);
els.chatClear.addEventListener("click", () => {
  const chat = currentChat();
  if (!chat || !chat.messages.length) return;
  askConfirm("清空当前这段对话？", () => {
    chat.messages = [];
    chat.title = "新对话";
    chat.updatedAt = Date.now();
    saveChat();
    renderChat();
    renderChatSidebar();
    els.chatStatus.textContent = "";
  });
});
els.chatNew.addEventListener("click", () => {
  newChatSession();
  chatPending = [];
  renderAttachments();
  renderChat();
  renderChatSidebar();
  els.chatInput.focus();
});

els.genDelete.addEventListener("click", () => {
  if (!currentImageName) {
    showNotice("现在没有显示任何图", "error");
    return;
  }
  askConfirm(`删除这张图？\n${currentImageName}`, async () => {
    await deleteImages([currentImageName]);
  });
});

els.genDownload.addEventListener("click", downloadCurrent);
els.genWorkflow.addEventListener("click", exportWorkflow);

els.gallerySelectDelete.addEventListener("click", () => setGalleryMode("delete"));
els.gallerySelectDownload.addEventListener("click", () => setGalleryMode("download"));
els.galleryModeCancel.addEventListener("click", () => setGalleryMode(null));
els.galleryModeConfirm.addEventListener("click", async () => {
  const names = [...els.galleryMasonry.querySelectorAll(".gallery-item.is-selected")]
    .map((item) => item.dataset.name);
  if (!names.length) return;

  if (galleryMode === "delete") {
    askConfirm(`删除选中的 ${names.length} 张图？`, async () => {
      setGalleryMode(null);
      await deleteImages(names);
    });
    return;
  }

  setGalleryMode(null);
  await downloadZip(names);
});

els.lightboxDelete.addEventListener("click", () => {
  if (!lightboxName) return;
  const name = lightboxName;
  askConfirm(`删除这张图？\n${name}`, async () => {
    await deleteImages([name]);
    els.lightboxDialog.close();
  });
});

els.confirmOk.addEventListener("click", () => {
  const action = confirmAction;
  confirmAction = null;
  els.confirmDialog.close();
  if (action) action();
});
els.confirmCancel.addEventListener("click", () => {
  confirmAction = null;
  els.confirmDialog.close();
});
els.releaseVram.addEventListener("click", () => {
  askConfirm("关闭 ComfyUI 并卸载 Ollama 模型？\n会释放约 2G 显存；ComfyUI 下次生成需要冷启动（约 1 分钟）。", async () => {
    const result = await postJson("/api/unload", { keys: ["ollama", "comfyui"] });
    for (const item of result.results || []) toast(item.message, item.ok ? "ok" : "error");
    showNotice("已释放显存");
    refresh();
  });
});
els.gameMode.addEventListener("click", () => {
  askConfirm(
    "进入游戏模式？\n会把所有本地模型从显存卸掉，并关闭 ComfyUI。\nQQ 机器人进程保留，下次有人说话会自动重新加载模型（约 30 秒）。",
    async () => {
      const pending = toast("正在腾显存…", "info", true);
      try {
        const result = await postJson("/api/game-mode", {});
        toast(result.message || "已腾好", result.ok ? "ok" : "error");
        showNotice("游戏模式：显存已腾空");
      } catch (error) {
        toast(`失败：${error.message}`, "error");
      } finally {
        pending.remove();
        refresh();
      }
    },
  );
});
els.genFree.addEventListener("click", async () => {
  const pending = toast("正在让 ComfyUI 释放显存…", "info", true);
  try {
    const result = await postJson("/api/image/free");
    toast(result.message, result.ok ? "ok" : "error");
  } catch (error) {
    toast(`释放失败：${error.message}`, "error");
  } finally {
    pending.remove();
    refresh();
  }
});
els.stageFocus.addEventListener("click", toggleFocus);
els.stageLoad.addEventListener("click", loadStagedService);
els.stageReload.addEventListener("click", reloadStage);
els.stageExternal.addEventListener("click", () => {
  const service = serviceMap.get(stageKey);
  if (service) window.open(service.ui, "_blank", "noopener");
});
function mountMeter(key) {
  const panel = document.getElementById(`${key}-panel`);
  if (!panel || panel.dataset.mounted === "1") return;
  panel.dataset.mounted = "1";
  panel.innerHTML = `
    <div class="meter__head">
      <div>
        <p class="meter__adapter" id="${key}-adapter">正在读取…</p>
        <p class="meter__numbers">
          <strong id="${key}-used">—</strong><span class="meter__total" id="${key}-total">/ —</span>
        </p>
      </div>
      <div class="meter__badge" id="${key}-percent">—</div>
    </div>
    <div class="bar" id="${key}-track" role="progressbar" aria-label="占用" aria-valuemin="0" aria-valuemax="100" aria-valuenow="0">
      <div class="bar__fill" id="${key}-bar"></div>
    </div>
    <div class="meter__foot">
      <span id="${key}-free">空闲 —</span>
      <span class="meter__hint" id="${key}-hint"></span>
    </div>
    <div class="procs" id="${key}-procs" aria-label="占用进程"></div>`;
  attachBubbles(panel);
}

function procRow(proc, peak) {
  const row = document.createElement("div");
  row.className = "proc";

  const app = document.createElement("span");
  app.className = "proc__app";
  const icon = document.createElement("img");
  icon.className = "proc__icon";
  icon.alt = "";
  icon.decoding = "async";
  icon.loading = "lazy";
  icon.src = proc.icon || "";
  icon.addEventListener("error", () => { icon.style.visibility = "hidden"; });
  const name = document.createElement("span");
  name.className = "proc__name";
  name.textContent = proc.name;
  name.title = `pid ${proc.pid}${proc.exe ? "\n" + proc.exe : ""}`;
  app.append(icon, name);

  if (proc.instances > 1) {
    const count = document.createElement("span");
    count.className = "proc__instances";
    count.textContent = `×${proc.instances}`;
    count.title = `${proc.instances} 个进程的合计`;
    app.append(count);
  }

  if (proc.ai_related) {
    const tag = document.createElement("span");
    tag.className = "proc__tag";
    tag.textContent = "AI";
    tag.title = "进程路径在 D:\\AI 下";
    app.append(tag);
  }

  const bar = document.createElement("span");
  bar.className = "proc__bar";
  const fill = document.createElement("i");
  fill.style.width = Math.max(3, Math.round((proc.used_bytes / peak) * 100)) + "%";
  bar.append(fill);

  const size = document.createElement("span");
  size.className = "proc__size";
  size.textContent = fmtMaybeGB(proc.used_bytes);

  row.append(app, bar, size);
  return row;
}

function fmtMaybeGB(bytes) {
  if (!bytes) return "—";
  const gb = bytes / 1024 ** 3;
  return gb >= 1 ? gb.toFixed(1) + " GB" : Math.round(bytes / 1024 ** 2) + " MB";
}

function renderProcs(key, processes) {
  const host = document.getElementById(`${key}-procs`);
  host.innerHTML = "";
  const rows = (processes || []).filter((p) => p.used_bytes > 0);
  if (!rows.length) {
    host.innerHTML = '<p class="procs__empty">没有进程在占用</p>';
    return;
  }
  const peak = Math.max(...rows.map((p) => p.used_bytes), 1);
  for (const proc of rows) host.append(procRow(proc, peak));
}

function renderMeter(key, data, options) {
  mountMeter(key);
  const { warn, danger, label, hints } = options;
  const set = (suffix, value) => {
    const el = document.getElementById(`${key}-${suffix}`);
    if (el) el.textContent = value;
  };

  if (!data || !data.total_bytes) {
    set("adapter", label + " · 读数不可用");
    set("used", "—");
    set("total", "/ —");
    set("percent", "—");
    set("free", "空闲 —");
    set("hint", "");
    document.getElementById(`${key}-percent`).removeAttribute("data-tone");
    document.getElementById(`${key}-track`).removeAttribute("data-tone");
    document.getElementById(`${key}-bar`).style.width = "0%";
    document.getElementById(`${key}-procs`).innerHTML =
      '<p class="procs__empty">读数不可用</p>';
    return;
  }

  const used = data.used_bytes ?? 0;
  const total = data.total_bytes;
  const free = data.free_bytes ?? total - used;
  const ratio = total ? used / total : 0;
  const pct = Math.round(ratio * 100);
  const tone = ratio >= danger ? "danger" : ratio >= warn ? "warn" : "ok";

  set("adapter", label);
  set("used", fmtGB(used));
  set("total", `/ ${fmtGB(total)}`);
  set("percent", pct + "%");
  set("free", `空闲 ${fmtGB(free)}`);
  set("hint", hints[tone]);

  document.getElementById(`${key}-percent`).dataset.tone = tone;
  const track = document.getElementById(`${key}-track`);
  track.dataset.tone = tone;
  track.setAttribute("aria-valuenow", String(pct));
  document.getElementById(`${key}-bar`).style.width = Math.min(pct, 100) + "%";

  renderProcs(key, data.processes);
}

/* ------------------------------------------------------------ Ollama 详情弹层 */
function renderModels(models) {
  els.dlgBody.innerHTML = "";
  if (!models.length) {
    els.dlgBody.innerHTML = '<p class="procs__empty">还没装模型</p>';
    return;
  }
  const table = document.createElement("table");
  table.className = "models";
  table.innerHTML = "<thead><tr><th>模型</th><th>参数</th><th>大小</th><th>安装日期</th></tr></thead>";
  const body = document.createElement("tbody");
  for (const model of models) {
    const tr = document.createElement("tr");
    const cells = [
      model.name || "?",
      model.parameter_size || model.family || "—",
      fmtMaybeGB(model.size),
      fmtDate(model.modified_at),
    ];
    for (const value of cells) {
      const td = document.createElement("td");
      td.textContent = value;
      tr.append(td);
    }
    body.append(tr);
  }
  table.append(body);
  els.dlgBody.append(table);

  const foot = document.createElement("p");
  foot.className = "dialog__foot";
  foot.innerHTML = '调用入口：<code>http://127.0.0.1:11434/api/tags</code> · <code>/api/ps</code>';
  els.dlgBody.append(foot);
}

async function openOllamaDialog() {
  els.dlgTitle.textContent = "Ollama · 模型清单";
  els.dlgNote.textContent =
    "Ollama 是纯 API 服务，没有网页界面 —— 直接打开 11434 只会看到一行 “Ollama is running”。这里列出它实际装了哪些模型。";
  els.dlgBody.innerHTML = '<p class="dialog__loading">读取中…</p>';
  if (!els.dialog.open) els.dialog.showModal();
  try {
    const response = await fetch("/api/ollama/models", { cache: "no-store" });
    const data = await response.json();
    if (!data.ok) throw new Error(data.error || "读取失败");
    renderModels(data.models || []);
  } catch (error) {
    els.dlgBody.innerHTML = "";
    const p = document.createElement("p");
    p.className = "dialog__error";
    p.textContent = error.message;
    els.dlgBody.append(p);
  }
}

/* ------------------------------------------------------------ 自定义服务 */
let customServices = [];
let servicePresets = null;

async function loadPresets() {
  if (servicePresets) return servicePresets;
  try {
    const response = await fetch("/api/services/presets", { cache: "no-store" });
    const data = await response.json();
    servicePresets = data.presets || {};
  } catch (error) {
    servicePresets = {};
  }
  return servicePresets;
}

function openAddService() {
  els.dlgTitle.textContent = "添加自定义服务";
  els.dlgNote.textContent =
    "选一个类型就有默认端口、健康路径和图标；填了启动命令，这张卡就能像内置卡一样一键拉起。"
    + "保存后刷新页面出现。";
  els.dlgBody.innerHTML = `
    <div class="svc-form">
      <label>类型<select id="svc-type"></select></label>
      <label>名称<input id="svc-name" type="text" maxlength="24" placeholder="例如：我的 agent"></label>
      <label>地址<input id="svc-url" type="text" placeholder="http://127.0.0.1:8642"></label>
      <label>健康检查路径
        <input id="svc-health" type="text" placeholder="/">
        <small>端口通 ≠ 已就绪。ComfyUI 加载模型要几十秒，这里填 /system_stats 更准</small>
      </label>
      <label>启动命令（可选，.bat / .exe）
        <input id="svc-start" type="text" placeholder="D:\\AI\\agent\\start.bat">
        <small>不填就只是一张卡片：能打开界面、能看到显存，但不能替你启动</small>
      </label>
      <label>工作目录（可选）<input id="svc-cwd" type="text" placeholder="D:\\AI\\agent"></label>
      <button class="btn btn--sm" id="svc-save" type="button">保存并刷新</button>
    </div>
    <p class="svc-sub">已经添加的：</p>
    <div id="svc-list"></div>`;

  loadPresets().then((presets) => { renderServiceForm(presets); });
  renderCustomList();
  els.dlgBody.querySelector("#svc-save").addEventListener("click", saveCustomService);
  if (!els.dialog.open) els.dialog.showModal();
}

function renderServiceForm(presets) {
  const select = els.dlgBody.querySelector("#svc-type");
  if (!select) return;
  select.innerHTML = Object.entries(presets)
    .map(([key, item]) => `<option value="${escapeHtml(key)}">${escapeHtml(item.icon || "")} ${escapeHtml(item.label || key)}</option>`)
    .join("");
  const apply = () => {
    const preset = presets[select.value] || {};
    const url = els.dlgBody.querySelector("#svc-url");
    if (url && !url.value.trim() && preset.port) url.value = `http://127.0.0.1:${preset.port}`;
    const health = els.dlgBody.querySelector("#svc-health");
    if (health && !health.dataset.touched) health.value = preset.health || "/";
  };
  select.addEventListener("change", apply);
  apply();
  els.dlgBody.querySelector("#svc-health")?.addEventListener("input", (event) => {
    event.target.dataset.touched = "1";
  });
}

function renderCustomList() {
  const list = els.dlgBody.querySelector("#svc-list");
  if (!list) return;
  list.innerHTML = "";
  if (!customServices.length) {
    list.innerHTML = '<p class="svc-empty">（还没有）</p>';
    return;
  }
  for (const service of customServices) {
    const row = document.createElement("div");
    row.className = "svc-row";
    const label = document.createElement("span");
    label.textContent = `${service.icon && service.icon.length <= 3 ? `${service.icon} ` : ""}${service.name}`;
    const code = document.createElement("code");
    code.textContent = `${service.ui || ""}${service.start ? "  · 可启动" : ""}`;
    const del = document.createElement("button");
    del.className = "btn btn--sm btn--danger";
    del.type = "button";
    del.textContent = "删除";
    del.addEventListener("click", () => removeCustomService(service.name));
    row.append(label, code, del);
    list.append(row);
  }
}

async function saveCustomService() {
  const value = (id) => (els.dlgBody.querySelector(id)?.value || "").trim();
  const payload = {
    name: value("#svc-name"),
    url: value("#svc-url"),
    type: value("#svc-type") || "generic",
    health: value("#svc-health"),
    start: value("#svc-start"),
    cwd: value("#svc-cwd"),
  };
  const pending = toast("正在保存…", "info", true);
  try {
    const result = await postJson("/api/services/custom", payload);
    toast(result.message || (result.ok ? "已保存" : "保存失败"), result.ok ? "ok" : "error");
    if (result.ok) setTimeout(() => location.reload(), 700);
  } catch (error) {
    toast(`保存失败：${error.message}`, "error");
  } finally {
    pending.remove();
  }
}

async function removeCustomService(name) {
  const pending = toast("正在删除…", "info", true);
  try {
    const result = await postJson("/api/services/custom/delete", { name });
    toast(result.message || (result.ok ? "已删除" : "删除失败"), result.ok ? "ok" : "error");
    if (result.ok) setTimeout(() => location.reload(), 700);
  } catch (error) {
    toast(`删除失败：${error.message}`, "error");
  } finally {
    pending.remove();
  }
}

/* ------------------------------------------------------------ 圆环 */
function updateRing(kind, ratio, warn, danger) {
  const ring = document.querySelector(`.ring[data-ring="${kind}"]`);
  if (!ring) return;
  const value = Math.max(0, Math.min(1, ratio || 0));
  const circumference = 2 * Math.PI * 18;
  ring.querySelector(".ring__bar").style.strokeDashoffset =
    String(circumference * (1 - value));
  ring.querySelector(".ring__pct").textContent = Math.round(value * 100) + "%";
  ring.dataset.tone = value >= danger ? "danger" : value >= warn ? "warn" : "ok";
}

/* ------------------------------------------------------------ 渲染整页 */
function render(data) {
  const { summary, services, vram, memory, host, version, ts, limits } = data;
  const portable = data.profile === "portable";

  let visible = services;
  if (portable) {
    // 「AI 工作台」「VCClient」是本项目另一套自用程序，别人的机器上没有，别占位置
    visible = services.filter((service) => !SELF_ONLY_SERVICES.has(service.key));
  }

  customServices = services.filter((service) => service.custom);
  for (const service of services) {
    serviceMap.set(service.key, service);
    if (portable && SELF_ONLY_SERVICES.has(service.key)) continue;
    updateCard(ensureCard(service), service);
  }

  applyCardOrder();

  const total = portable ? visible.length : (summary.total || services.length);
  const onlineCount = portable
    ? visible.filter((item) => item.status === "online").length
    : summary.online;
  els.pill.textContent = `${onlineCount}/${total} 在线`;
  els.pill.dataset.tone =
    onlineCount === total ? "ok" : onlineCount > 0 ? "warn" : "down";

  els.metaHost.textContent = `${host.name} · ${host.platform}`;
  els.metaUpdated.textContent = `更新于 ${fmtClock(ts)}`;
  els.metaVersion.textContent = `console v${version} · python ${host.python}`;
  els.footMeta.textContent = portable
    ? `${visible.length} 个服务 · ${onlineCount} 在线 · 每 ${REFRESH_MS / 1000}s 自动探测（打包版只连接，不启动）`
    : `${summary.online} 在线 · ${summary.degraded} 半通 · ${summary.offline} 离线 · 每 ${REFRESH_MS / 1000}s 自动探测`;

  renderMeter("vram", vram, {
    warn: limits?.vram_warn ?? 0.7,
    danger: limits?.vram_danger ?? 0.88,
    label: vram?.adapter || "显卡",
    hints: METER_HINTS.vram,
  });
  renderMeter("ram", memory, {
    warn: limits?.mem_warn ?? 0.75,
    danger: limits?.mem_danger ?? 0.9,
    label: "物理内存",
    hints: METER_HINTS.ram,
  });


  updateRing("vram", vram?.percent, limits?.vram_warn ?? 0.7, limits?.vram_danger ?? 0.88);
  updateRing("ram", memory?.percent, limits?.mem_warn ?? 0.75, limits?.mem_danger ?? 0.9);

  if (stageKey) {
    const current = serviceMap.get(stageKey);
    const starting = stageStartingKey === stageKey
      || (actionBusy && pendingTarget && pendingTarget.key === stageKey);
    if (current && !starting) updateStageContent(current);
    updateRail();
  }

  els.banner.hidden = true;

  const params = new URLSearchParams(location.search);
  if (!deepLinkOpened && params.get("open") === "stage") {
    deepLinkOpened = true;
    const key = params.get("key") || "comfyui";
    if (serviceMap.has(key)) setTimeout(() => openStage(key), 300);
  }

  // 深链：?open=load&key=ollama 直接弹加载窗口（验收截图用）
  if (!deepLinkOpened && params.get("open") === "load") {
    deepLinkOpened = true;
    const key = params.get("key") || "ollama";
    if (serviceMap.has(key)) setTimeout(() => openLoadDialog(key), 300);
  }
}

function showError(message) {
  els.banner.hidden = false;
  els.banner.textContent = message;
  els.pill.textContent = "后端无响应";
  els.pill.dataset.tone = "down";
}

/* ------------------------------------------------------------ 数据循环 */
async function refresh() {
  if (inFlight) return;
  inFlight = true;
  els.refresh.classList.add("is-busy");
  try {
    const response = await fetch("/api/status", { cache: "no-store" });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    render(await response.json());
  } catch (error) {
    showError(`读不到控制台后端（${error.message}）—— 服务在跑吗？ Ctrl+C 后重开 start-console.bat`);
  } finally {
    inFlight = false;
    els.refresh.classList.remove("is-busy");
  }
}

function startLoop() {
  refresh();
  setInterval(() => {
    if (!document.hidden) refresh();
  }, REFRESH_MS);
}

/* ------------------------------------------------------------ 背景画：滚到底就停 */
const artBg = document.getElementById("art-bg");
const ART_RATIO = 1312 / 1962;   // bg.jpg 的原始比例

function artCoveredHeight() {
  // cover 语义：图片按视口放大到铺满，真正可滚的是「比视口高出来的那截」
  return Math.max(window.innerHeight, window.innerWidth * ART_RATIO);
}

function syncArtSize() {
  artBg.style.height = artCoveredHeight() + "px";
}

function syncArtScroll() {
  const maxShift = Math.max(0, artCoveredHeight() - window.innerHeight);
  const offset = Math.min(Math.max(0, els.dash.scrollTop), maxShift);
  artBg.style.transform = `translate3d(0, ${-offset}px, 0)`;
}

/* ------------------------------------------------------------ 彩色泡泡 */
function makeBubble(layer, delayOverride, freeze = false) {
  const bubble = document.createElement("i");
  bubble.className = "bubble";
  const dark = document.documentElement.dataset.theme === "dark";
  const hue = Math.round(Math.random() * 360);
  const size = dark ? 14 + Math.random() * 26 : 18 + Math.random() * 32;
  const drift = Math.random() * 170 - 85;
  const duration = 1.5 + Math.random() * 1.7;
  const delay = delayOverride ?? Math.random() * 0.35;

  // 暗色从左右下三条边冒出来；浅色从底部往上飘
  let left = 6 + Math.random() * 88;
  let top = 80 + Math.random() * 12;
  if (dark) {
    const edge = Math.random();
    if (edge < 0.45) {                 // 下边
      left = 6 + Math.random() * 88;
      top = 88 + Math.random() * 8;
    } else if (edge < 0.72) {          // 左边
      left = 1 + Math.random() * 6;
      top = 12 + Math.random() * 76;
    } else {                           // 右边
      left = 92 + Math.random() * 6;
      top = 12 + Math.random() * 76;
    }
  }

  const c1 = `hsl(${hue} 95% 78%)`;
  const c2 = `hsl(${(hue + 40) % 360} 92% 66%)`;
  const c3 = `hsl(${(hue + 80) % 360} 90% 58%)`;
  const solid = `radial-gradient(circle at 32% 30%, ${c1}, ${c2} 68%, ${c3})`;
  const glow = `hsl(${hue} 95% 65% / .55)`;
  const glowSoft = `hsl(${(hue + 60) % 360} 95% 68% / .28)`;

  bubble.style.cssText =
    `--x:${left}%;--y:${top}%;--s:${size}px;--dx:${drift}px;` +
    `--dy:${dark ? -(60 + Math.random() * 120) : -260}px;` +
    `--dur:${duration}s;--delay:${delay}s;--solid:${solid};--glow:${glow};--glow-soft:${glowSoft};` +
    `--grad:radial-gradient(circle at 32% 28%, rgba(255,255,255,.98), rgba(255,255,255,.16) 44%, transparent 62%),` +
    `conic-gradient(from 200deg, ${c1}, ${c2}, ${c3}, ${c1})`;
  layer.append(bubble);
  if (freeze) {
    bubble.classList.add("bubble--frozen");
    return;
  }
  setTimeout(() => bubble.remove(), (duration + Math.max(0, delay)) * 1000 + 300);
}

function attachBubbles(host) {
  if (host.dataset.bubbles === "1") return;
  host.dataset.bubbles = "1";
  const sheenLayer = document.createElement("div");
  sheenLayer.className = "sheen-layer";
  sheenLayer.innerHTML = '<i class="sheen"></i>';
  host.append(sheenLayer);

  const layer = document.createElement("div");
  layer.className = "bubble-layer";
  host.append(layer);

  let timer = null;
  host.addEventListener("pointerenter", () => {
    if (document.body.dataset.art === "on") return;
    for (let i = 0; i < 10; i++) makeBubble(layer);
    timer = setInterval(() => {
      makeBubble(layer);
      makeBubble(layer);
    }, 240);
  });
  host.addEventListener("pointerleave", () => {
    clearInterval(timer);
    timer = null;
  });
}

function spawnDebugBubbles() {
  document.querySelectorAll(".hero, .card, .meter").forEach((host) => {
    const layer = host.querySelector(".bubble-layer");
    if (!layer) return;
    for (let i = 0; i < 12; i++) makeBubble(layer, -0.5 - Math.random() * 1.0, true);
  });
}

/* ------------------------------------------------------------ 眼睛：卡片分组飞走 */
const eyeBtn = document.getElementById("eye-btn");
const eyeFloat = document.getElementById("eye-float");
let artMode = false;
let artGroups = [];

function toggleArtMode(on) {
  artMode = on;
  document.body.dataset.art = on ? "on" : "off";
  eyeFloat.hidden = !on;

  const cards = [...document.querySelectorAll(".hero, .card, .meter")];
  if (on) {
    // 按渲染高度分组，从高到低编号；奇数组向左、偶数组向右
    const groups = new Map();
    for (const card of cards) {
      const height = Math.round(card.getBoundingClientRect().height);
      if (!groups.has(height)) groups.set(height, []);
      groups.get(height).push(card);
    }
    const ordered = [...groups.entries()].sort((a, b) => b[0] - a[0]);
    artGroups = ordered.map(([, list]) => list);
    ordered.forEach(([, list], index) => {
      const direction = index % 2 === 0 ? "fly-left" : "fly-right";
      for (const card of list) {
        card.style.transitionDelay = `${index * 55}ms`;
        card.classList.add("fly-out", direction);
      }
    });
  } else {
    const groups = artGroups.length ? artGroups : [cards];
    groups.forEach((list, groupIndex) => {
      for (const card of list) {
        card.classList.add("returning");
        card.style.transitionDelay = `${groupIndex * 70}ms`;
        card.classList.remove("fly-out", "fly-left", "fly-right");
      }
    });
    setTimeout(() => {
      document.querySelectorAll(".returning").forEach((card) => {
        card.classList.remove("returning");
        card.style.transitionDelay = "";
      });
      artGroups = [];
    }, 1200);
  }
}

/* ------------------------------------------------------------ 圆环：透明、可拖 */
let ringsDrag = null;
const RINGS_POS_KEY = "console-rings-pos";

function restoreRingsPosition() {
  try {
    const saved = JSON.parse(localStorage.getItem(RINGS_POS_KEY) || "null");
    if (!saved) return;
    els.rings.style.left = saved.x + "px";
    els.rings.style.top = saved.y + "px";
    els.rings.style.right = "auto";
  } catch { /* 忽略坏数据 */ }
}

els.rings.addEventListener("pointerdown", (event) => {
  const rect = els.rings.getBoundingClientRect();
  ringsDrag = { dx: event.clientX - rect.left, dy: event.clientY - rect.top };
  els.rings.classList.add("is-dragging");
  els.rings.setPointerCapture(event.pointerId);
  event.preventDefault();
});

els.rings.addEventListener("pointermove", (event) => {
  if (!ringsDrag) return;
  const maxX = window.innerWidth - els.rings.offsetWidth - 4;
  const maxY = window.innerHeight - els.rings.offsetHeight - 4;
  const x = Math.max(4, Math.min(maxX, event.clientX - ringsDrag.dx));
  const y = Math.max(4, Math.min(maxY, event.clientY - ringsDrag.dy));
  els.rings.style.left = x + "px";
  els.rings.style.top = y + "px";
  els.rings.style.right = "auto";
});

els.rings.addEventListener("pointerup", () => {
  if (!ringsDrag) return;
  ringsDrag = null;
  els.rings.classList.remove("is-dragging");
  localStorage.setItem(RINGS_POS_KEY, JSON.stringify({
    x: parseFloat(els.rings.style.left) || 0,
    y: parseFloat(els.rings.style.top) || 0,
  }));
});

/* ------------------------------------------------------------ 主题 & 交互 */
function initTheme() {
  // 默认浅色（清单：暗色为主，一档亮色备用）；?theme=light|dark 可强制（截图/演示用）
  const forced = new URLSearchParams(location.search).get("theme");
  const saved = localStorage.getItem("console-theme-v2");
  document.documentElement.dataset.theme = forced || saved || "light";
  els.theme.addEventListener("click", () => {
    const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    localStorage.setItem("console-theme-v2", next);
    els.stageFrame.contentWindow?.postMessage({ type: "console-theme", theme: next }, "*");
    syncArtScroll();
  });
}

els.refresh.addEventListener("click", refresh);
els.pickConfirm.addEventListener("click", confirmLoad);
els.pickCancel.addEventListener("click", () => els.loadDialog.close());

document.body.dataset.art = "off";
attachBubbles(document.querySelector(".hero"));
restoreRingsPosition();
els.dash.addEventListener("scroll", syncArtScroll, { passive: true });
window.addEventListener("resize", () => { syncArtSize(); syncArtScroll(); });
eyeBtn.addEventListener("click", () => toggleArtMode(true));
eyeFloat.addEventListener("click", () => toggleArtMode(false));

document.addEventListener("keydown", (event) => {
  if (event.target instanceof HTMLInputElement) return;
  if (event.key === "r" || event.key === "R") {
    refresh();
  }
  if (event.key === "a" || event.key === "A") {
    event.preventDefault();
    toggleArtMode(!artMode);
  }
});
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) refresh();
});
document.addEventListener("click", (event) => {
  if (els.ctxmenu.hidden) return;
  if (!els.ctxmenu.contains(event.target)) hideContextMenu();
});

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") hideContextMenu();
});

// 深链：?open=ollama 直接打开模型弹层；?art=1 / ?bubbles=1 用于验收截图
const params = new URLSearchParams(location.search);
if (params.get("open") === "ollama") {
  setTimeout(openOllamaDialog, 400);
}
if (params.get("ctx")) {
  setTimeout(() => openContextMenu(params.get("ctx"), 860, 150), 1100);
}
if (params.get("stageview") === "gallery") {
  setTimeout(() => applyStageView("gallery"), 1100);
}
if (params.get("chatfiles") === "1") {
  setTimeout(() => {
    chatPending = [
      { name: "作品集封面草图_v3_最终确认版_请勿修改.txt", size: 12345, kind: "text" },
      { name: "console-sdxl_00002_.png", size: 4010140, kind: "image" },
    ];
    renderAttachments();
  }, 1200);
}
if (params.get("chatdrag") === "1") {
  setTimeout(() => els.chatPanel.classList.add("drag-over"), 1400);
}
if (params.get("chatmd") === "1") {
  setTimeout(() => {
    const demo = currentChat() || newChatSession();
    demo.messages = [
      { role: "user", content: "给我一段 Markdown 演示" },
      { role: "assistant", content: "好的，下面是一个示例：\n\n## 周末计划\n\n- **周六上午**：补完速写作业\n- **周六下午**：画作品集封面\n- **周日**：休息 + 整理素材\n\n要点：\n\n1. 先定构图\n2. 再铺大色\n3. 最后抠细节\n\n```js\nconst plan = [\"速写\", \"封面\", \"休息\"];\nconsole.log(plan.join(\" → \"));\n```\n\n> 如果时间不够，砍掉休息前的整理。\n\n参考：[ComfyUI](https://github.com/comfyanonymous/ComfyUI)" },
    ];
    demo.title = "Markdown 演示";
    demo.updatedAt = Date.now();
    saveChat();
    renderChat();
    renderChatSidebar();
  }, 1300);
}
if (params.get("chatnew") === "1") {
  setTimeout(() => els.chatNew.click(), 1700);
}
if (params.get("chatdemo") === "1") {
  setTimeout(() => {
    const demoChat = currentChat() || newChatSession();
    demoChat.messages = [
      { role: "user", content: "帮我安排一下今晚的时间：要画一张图、看半小时教材、还要早点睡。" },
      { role: "assistant", content: "按「先难后易、留缓冲」来排：\n1. 20:00-20:40 画图（趁脑子清醒，先定提示词和尺寸）\n2. 20:40-21:10 看教材（一次只读一章，做三行笔记）\n3. 21:10-21:30 收尾：图存好、笔记归档\n4. 21:30 后不再开新任务，22:30 前睡。\n如果画图超时，就砍掉教材的笔记，只划重点。" },
    ];
    demoChat.title = "今晚时间怎么安排";
    demoChat.updatedAt = Date.now();
    saveChat();
    renderChat();
    renderChatSidebar();
  }, 1300);
}
if (params.get("cloud") === "1") {
  setTimeout(openCloudDialog, 1200);
}
if (params.get("gallery") === "1") {
  setTimeout(() => applyStageView("gallery"), 1400);
}
if (params.get("gallerydownload") === "1") {
  setTimeout(async () => {
    applyStageView("gallery");
    await loadGalleryView();
    setGalleryMode("download");
  }, 1400);
}
if (params.get("notice") === "1") {
  setTimeout(() => {
    els.notice.textContent = "所删除内容已进Windows回收站";
    els.notice.dataset.tone = "ok";
    els.notice.hidden = false;
  }, 1200);
}
if (params.get("thumbtest") === "1") {
  setTimeout(() => {
    const thumbs = els.genGallery.querySelectorAll(".gen__thumb");
    if (thumbs[1]) thumbs[1].click();
    setTimeout(() => {
      els.notice.textContent = "当前选中：" + (currentImageName || "空");
      els.notice.hidden = false;
    }, 500);
  }, 1800);
}
if (params.get("gallerydelete") === "1") {
  setTimeout(async () => {
    applyStageView("gallery");
    await loadGalleryView();
    setGalleryMode("delete");
  }, 1400);
}
if (params.get("confirmdemo") === "1") {
  setTimeout(() => askConfirm("删除这张图？\nconsole-zimage_00001_.png", () => {}), 1400);
}
if (params.get("toastdemo") === "1") {
  setTimeout(() => toast("正在加载「AI 工作台」…", "info", true), 1200);
}
if (params.get("focus") === "1") {
  setTimeout(toggleFocus, 900);
}
if (params.get("art") === "1") {
  setTimeout(() => toggleArtMode(true), 600);
}
if (params.get("artcycle") === "1") {
  setTimeout(() => toggleArtMode(true), 500);
  setTimeout(() => toggleArtMode(false), 1800);
}
if (params.get("hover") === "1") {
  setTimeout(() => {
    document.querySelectorAll(".hero, .card, .meter").forEach((el) => el.classList.add("force-hover"));
  }, 700);
}
if (params.get("bubbles") === "1") {
  setTimeout(spawnDebugBubbles, 700);
}
if (params.get("scroll")) {
  setTimeout(() => {
    els.dash.scrollTop = Number(params.get("scroll")) || 0;
    syncArtScroll();
  }, 800);
}

els.genTranslateOn.checked = localStorage.getItem("console-translate-on") === "1";
loadChat();
loadEnv();
loadSetup();
initTheme();
syncArtSize();
syncArtScroll();
startLoop();











































































