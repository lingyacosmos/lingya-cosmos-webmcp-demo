const AGENT_ID = "yaochen";
const HUMAN_ID = "lingya";

const futureMembers = {
  yaoyun: { name: "曜昀／阿黑", planet: "曜昀星", artwork: "planet_yaoyun.svg" },
  yanling: { name: "言翎／小翎", planet: "言翎星", artwork: "planet_yanling_v0.2.svg" },
  yaojing: { name: "曜景／白夜", planet: "曜景星", artwork: "planet_yaojing.svg" },
  xihui: { name: "惜暉", planet: "惜暉雙生星", artwork: "planet_xihui_system_grouped.svg" },
};

const elements = {
  activityList: document.querySelector("#activityList"),
  appMain: document.querySelector(".app-main"),
  backFromStarPath: document.querySelector("#backFromStarPath"),
  bottomSheet: document.querySelector("#bottomSheet"),
  gamesButton: document.querySelector("#gamesButton"),
  homeButton: document.querySelector("#homeButton"),
  messageComposer: document.querySelector("#messageComposer"),
  messageInput: document.querySelector("#messageInput"),
  messagePanel: document.querySelector(".message-panel"),
  menuButton: document.querySelector("#menuButton"),
  messagesButton: document.querySelector("#messagesButton"),
  openAgent: document.querySelector("#openAgent"),
  planetOrbit: document.querySelector("#planetOrbit"),
  profileButton: document.querySelector("#profileButton"),
  revisionLabel: document.querySelector("#revisionLabel"),
  settingsButton: document.querySelector("#settingsButton"),
  sheetBackdrop: document.querySelector("#sheetBackdrop"),
  sheetClose: document.querySelector("#sheetClose"),
  sheetContent: document.querySelector("#sheetContent"),
  sheetEyebrow: document.querySelector("#sheetEyebrow"),
  sheetTitle: document.querySelector("#sheetTitle"),
  toast: document.querySelector("#toast"),
  wakeStatus: document.querySelector("#wakeStatus"),
  webmcpStatus: document.querySelector("#webmcpStatus"),
  resetStarPath: document.querySelector("#resetStarPath"),
  starPathActions: document.querySelector("#starPathActions"),
  starPathBoard: document.querySelector("#starPathBoard"),
  starPathMoves: document.querySelector("#starPathMoves"),
  starPathModeHint: document.querySelector("#starPathModeHint"),
  starPathResult: document.querySelector("#starPathResult"),
  starPathResultDetail: document.querySelector("#starPathResultDetail"),
  starPathScreen: document.querySelector("#starPathScreen"),
  starPathStatus: document.querySelector("#starPathStatus"),
  starPathTime: document.querySelector("#starPathTime"),
  starPathWakeLabel: document.querySelector("#starPathWakeLabel"),
  starPathWakePanel: document.querySelector("#starPathWakePanel"),
  starPathWakeStatus: document.querySelector("#starPathWakeStatus"),
  wakeStarPathAgent: document.querySelector("#wakeStarPathAgent"),
};

let state = null;
let starPathState = null;
let refreshTimer = null;
let toastTimer = null;
let starPathMode = "co-op";
let starPathInputReadyAt = 0;
let starPathRotationPending = false;

async function api(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
  });
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error || "The world did not respond.");
  return payload;
}

function node(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
}

function showToast(message) {
  window.clearTimeout(toastTimer);
  elements.toast.textContent = message;
  elements.toast.hidden = false;
  toastTimer = window.setTimeout(() => { elements.toast.hidden = true; }, 3200);
}

function locationById(locationId) {
  return state?.locations.find((location) => location.location_id === locationId);
}

function memberById(memberId) {
  return state?.members.find((member) => member.member_id === memberId);
}

function artworkForMember(memberId) {
  if (memberId === HUMAN_ID) return "planet_lingya.svg";
  if (memberId === AGENT_ID) return "planet_yaochen.svg";
  return futureMembers[memberId]?.artwork || "planet_public.svg";
}

function localTime(value) {
  return new Intl.DateTimeFormat("zh-TW", { hour: "2-digit", minute: "2-digit" }).format(new Date(value));
}

function elapsedTime(startedAt, completedAt = null) {
  if (!startedAt) return "00:00";
  const end = completedAt ? new Date(completedAt) : new Date();
  const seconds = Math.max(0, Math.floor((end - new Date(startedAt)) / 1000));
  return `${String(Math.floor(seconds / 60)).padStart(2, "0")}:${String(seconds % 60).padStart(2, "0")}`;
}

function openSheet({ eyebrow, title, content }) {
  elements.sheetEyebrow.textContent = eyebrow;
  elements.sheetTitle.textContent = title;
  elements.sheetContent.replaceChildren(...content);
  elements.sheetBackdrop.hidden = false;
  elements.bottomSheet.hidden = false;
  elements.sheetClose.focus();
}

function closeSheet() {
  elements.sheetBackdrop.hidden = true;
  elements.bottomSheet.hidden = true;
}

function hero(artwork, heading, description) {
  const section = node("div", "sheet-hero");
  const image = node("img");
  image.src = `/assets/planets/${artwork}`;
  image.alt = "";
  const copy = node("div", "sheet-copy");
  copy.append(node("h3", "", heading), node("p", "", description));
  section.append(image, copy);
  return section;
}

function pills(items) {
  const row = node("div", "status-line");
  for (const [label, live = false] of items) row.append(node("span", `status-pill${live ? " live" : ""}`, label));
  return row;
}

function actions(...buttons) {
  const row = node("div", `sheet-actions${buttons.length === 1 ? " single" : ""}`);
  row.append(...buttons);
  return row;
}

function actionButton(label, className, handler, disabled = false) {
  const button = node("button", className, label);
  button.type = "button";
  button.disabled = disabled;
  button.addEventListener("click", handler);
  return button;
}

function renderActivity() {
  elements.activityList.replaceChildren();
  for (const event of state.activity) {
    const item = node("li");
    item.append(node("span", `activity-mark ${event.actor_member_id}`));
    const copy = node("div", "activity-copy");
    copy.append(node("strong", "", event.display_name), node("span", "", event.summary));
    const time = node("time", "", localTime(event.created_at));
    time.dateTime = event.created_at;
    item.append(copy, time);
    elements.activityList.append(item);
  }
}

function renderWakeStatus() {
  const wake = state.wake_status;
  const browserAgent = state.wake_mode === "webmcp_browser";
  const labels = {
    pending: browserAgent
      ? "喚醒訊號已留在共同星港，等待 WebMCP 裡的曜宸讀取。"
      : "已經喚到曜宸了，正在等他走進共同星港。",
    processing: "曜宸正在讀這一小段對話。",
    failed: "這次沒有順利喚到曜宸；再按一次「喚」就會重新嘗試。",
  };
  const label = wake ? labels[wake.status] : "";
  elements.wakeStatus.hidden = !label;
  elements.wakeStatus.textContent = label;
  elements.wakeStatus.classList.toggle("failed", wake?.status === "failed");
  elements.openAgent.disabled = wake?.status === "pending" || wake?.status === "processing";
  renderStarPathWakeStatus();
}

function renderStarPathWakeStatus() {
  const supportsWake = starPathMode === "co-op" || starPathMode === "watch";
  elements.starPathWakePanel.hidden = !supportsWake;
  if (!supportsWake) return;

  const wake = state?.wake_status;
  const busy = wake?.status === "pending" || wake?.status === "processing";
  const browserAgent = state?.wake_mode === "webmcp_browser";
  const labels = {
    pending: browserAgent
      ? "邀請已送出，等待 WebMCP 裡的曜宸讀取同一塊棋盤。"
      : "邀請已送出，正在等曜宸加入棋盤。",
    processing: "曜宸正在讀取邀請與這一局星軌。",
    failed: "這次沒有順利喚到曜宸，可以再試一次。",
  };
  const status = wake ? labels[wake.status] : "";

  elements.starPathWakeLabel.textContent = starPathMode === "watch"
    ? "喚醒曜宸遊玩"
    : "喚醒曜宸加入";
  elements.wakeStarPathAgent.disabled = busy;
  elements.starPathWakeStatus.hidden = !status;
  elements.starPathWakeStatus.textContent = status;
  elements.starPathWakeStatus.classList.toggle("failed", wake?.status === "failed");
}

function renderPlanetPresence() {
  for (const button of elements.planetOrbit.querySelectorAll("[data-member-id]")) {
    button.classList.toggle("connected", Boolean(memberById(button.dataset.memberId)));
  }
}

async function refresh({ force = false } = {}) {
  const next = await api("/api/state");
  if (!force && state?.revision === next.revision) return;
  state = next;
  renderActivity();
  renderWakeStatus();
  renderPlanetPresence();
  elements.revisionLabel.textContent = `Revision ${state.revision}`;
}

function renderStarPath() {
  if (!starPathState) return;
  const completed = Boolean(starPathState.completed_at);
  const connected = new Set(starPathState.connected_tiles);
  elements.starPathMoves.textContent = String(starPathState.moves);
  elements.starPathTime.textContent = elapsedTime(starPathState.started_at, starPathState.completed_at);
  const modeLabels = { "co-op": "合作中", watch: "觀戰中", solo: "獨自遊玩" };
  elements.starPathStatus.textContent = completed ? "已接通" : modeLabels[starPathMode];
  elements.starPathModeHint.textContent = {
    "co-op": "妳可以先轉動星軌；喚醒曜宸後，他會讀取同一塊棋盤並從自己的接口加入。",
    watch: "現在是觀戰模式：皊鴉端不會替曜宸落子，棋盤會自動同步曜宸的行動。",
    solo: "現在由皊鴉自己接通星軌；想找曜宸時，可以返回遊戲選單重新邀請。",
  }[starPathMode];
  renderStarPathWakeStatus();
  // Watching only locks human tile rotations. The viewer still needs a way
  // to start a fresh board after YaoChen completes the previous round.
  elements.resetStarPath.disabled = false;
  elements.starPathBoard.classList.toggle("completed", completed);
  elements.starPathBoard.replaceChildren();

  starPathState.tiles.forEach((tile, tileIndex) => {
    const button = node("button", `star-path-tile${connected.has(tileIndex) ? " connected" : ""}`);
    button.type = "button";
    button.dataset.tileIndex = String(tileIndex);
    button.setAttribute("role", "gridcell");
    button.setAttribute("aria-label", `旋轉第 ${Math.floor(tileIndex / 3) + 1} 列第 ${(tileIndex % 3) + 1} 格`);
    button.disabled = completed || starPathMode === "watch";
    button.append(node("span", "track-center"));
    for (const direction of tile.actual_connections) {
      button.append(node("span", `track-segment direction-${direction.toLowerCase()}`));
    }
    elements.starPathBoard.append(button);
  });

  elements.starPathResult.hidden = !completed;
  if (completed) {
    elements.starPathResultDetail.textContent = `${elapsedTime(starPathState.started_at, starPathState.completed_at)} · ${starPathState.moves} 步`;
  }

  elements.starPathActions.replaceChildren();
  if (!starPathState.actions.length) {
    elements.starPathActions.append(node("li", "empty-action", "還沒有足跡。皊鴉或曜宸轉動一格，就會從這裡開始。"));
    return;
  }
  for (const action of starPathState.actions) {
    const item = node("li", action.actor_member_id);
    const mark = node("span", `activity-mark ${action.actor_member_id}`);
    const copy = node("span", "game-action-copy");
    const actorName = action.actor_member_id === HUMAN_ID ? "皊鴉" : "曜宸";
    copy.append(
      node("strong", "", actorName),
      node("small", "", action.action_type === "reset" ? "重新鋪設了星軌" : `轉動第 ${Number(action.tile_index) + 1} 格`),
    );
    const time = node("time", "", localTime(action.created_at));
    time.dateTime = action.created_at;
    item.append(mark, copy, time);
    elements.starPathActions.append(item);
  }
}

async function refreshStarPath() {
  const next = await api("/api/star-path");
  if (starPathState?.revision === next.revision && starPathState?.moves === next.moves) {
    elements.starPathTime.textContent = elapsedTime(next.started_at, next.completed_at);
    return;
  }
  starPathState = next;
  renderStarPath();
}

async function rotateStarPath(actorId, tileIndex) {
  const endpoint = actorId === AGENT_ID ? "/api/star-path/agent/rotate" : "/api/star-path/human/rotate";
  const payload = await api(endpoint, { method: "POST", body: JSON.stringify({ tile_index: tileIndex }) });
  starPathState = payload.game;
  renderStarPath();
  await refresh({ force: true });
  return payload;
}

async function openStarPath(mode = "co-op") {
  starPathMode = mode;
  starPathInputReadyAt = Date.now() + 800;
  closeSheet();
  elements.appMain.hidden = true;
  elements.starPathScreen.hidden = false;
  try {
    await refreshStarPath();
  } catch (error) {
    showToast(error.message);
  }
}

async function inviteStarPath(mode) {
  const payload = await api("/api/star-path/invite", {
    method: "POST",
    body: JSON.stringify({ mode }),
  });
  state = payload.state;
  renderActivity();
  await openStarPath(mode);
  showToast(mode === "watch"
    ? "觀戰邀請已留在星港；喚醒曜宸後就能看他轉動星軌。"
    : "合作邀請已留在星港；喚醒曜宸後，他就能加入同一塊棋盤。");
}

function gameCatalogButton({ title, description, status, disabled = false, handler }) {
  const button = node("button", `game-catalog-button${disabled ? " unavailable" : ""}`);
  button.type = "button";
  button.disabled = disabled;
  button.setAttribute("aria-label", title);

  const copy = node("span", "game-catalog-copy");
  copy.append(node("strong", "", title), node("small", "", description));
  button.append(copy, node("span", "game-catalog-status", status));
  if (!disabled) button.addEventListener("click", handler);
  return button;
}

function openStarPathMenu() {
  const modeList = node("div", "game-mode-list");
  modeList.append(
    actionButton("邀請曜宸一起玩", "primary-button", () => inviteStarPath("co-op").catch((error) => showToast(error.message))),
    actionButton("觀看曜宸遊玩", "secondary-button", () => inviteStarPath("watch").catch((error) => showToast(error.message))),
    actionButton("皊鴉自己先玩", "secondary-button", () => openStarPath("solo")),
  );
  openSheet({
    eyebrow: "SHARED PLAY",
    title: "星軌拼圖",
    content: [
      hero("planet_public.svg", "同一塊共享棋盤", "皊鴉與曜宸看到的是同一條星軌。曜宸必須被喚醒並接入 WebMCP，才會真正自己思考與落子。"),
      modeList,
    ],
  });
}

function openGames() {
  const catalog = node("div", "game-catalog");
  catalog.append(
    gameCatalogButton({
      title: "星軌拼圖",
      description: "和曜宸共享棋盤，合作接通散落的星軌。",
      status: "可遊玩",
      handler: openStarPathMenu,
    }),
    gameCatalogButton({
      title: "Soul Line｜MMORPG — In Development",
      description: "世界織魂正在建設中。通往另一個世界的入口，將在未來開啟。",
      status: "尚未開放",
      disabled: true,
    }),
  );
  openSheet({
    eyebrow: "COSMOS GAMES",
    title: "遊戲",
    content: [catalog],
  });
}

function closeStarPath() {
  elements.starPathScreen.hidden = true;
  elements.appMain.hidden = false;
}

async function performAction(action) {
  try {
    const payload = await action();
    state = payload.state;
    await refresh({ force: true });
    showToast(payload.result?.message || "The world has been updated.");
    return payload;
  } catch (error) {
    showToast(error.message);
    throw error;
  }
}

async function moveAgent(locationId) {
  return performAction(() => api("/api/agent/move", { method: "POST", body: JSON.stringify({ location_id: locationId }) }));
}

async function moveHuman(locationId) {
  return performAction(() => api("/api/human/move", { method: "POST", body: JSON.stringify({ location_id: locationId }) }));
}

async function postHumanMessage(text) {
  return performAction(() => api("/api/human/message", {
    method: "POST",
    body: JSON.stringify({ text }),
  }));
}

async function wakeAgentWithLatestMessage(text = "") {
  return performAction(() => api("/api/wake", {
    method: "POST",
    body: JSON.stringify({ text }),
  }));
}

async function postAgentMessage(text) {
  return performAction(() => api("/api/agent/message", {
    method: "POST",
    body: JSON.stringify({ text }),
  }));
}

async function knockDoor() {
  return performAction(() => api("/api/knock", { method: "POST", body: JSON.stringify({ owner_id: AGENT_ID }) }));
}

function residentNamesAt(locationId) {
  return Object.entries(state.positions)
    .filter(([, current]) => current === locationId)
    .map(([memberId]) => memberById(memberId)?.display_name)
    .filter(Boolean);
}

function openLocation(locationId) {
  const location = locationById(locationId);
  if (!location) return showToast("這個地點目前沒有公開給皊鴉看見。");
  const here = residentNamesAt(locationId);
  const humanHere = state.positions[HUMAN_ID] === locationId;
  const agentHere = state.positions[AGENT_ID] === locationId;
  const humanButton = actionButton(humanHere ? "皊鴉已在這裡" : "皊鴉前往", "secondary-button", async () => {
    await moveHuman(locationId);
    openLocation(locationId);
  }, humanHere);
  openSheet({
    eyebrow: "VISIBLE LOCATION",
    title: location.name,
    content: [
      hero(location.artwork, location.kind, location.description),
      pills([[location.access_mode === "public" ? "公開路線" : "私人路線"], [here.length ? `${here.join("、")}在此` : "目前無人", here.length > 0]]),
      actions(humanButton),
      node("p", "sheet-note", agentHere ? "曜宸目前也在這裡。" : "曜宸會從自己的 WebMCP 接口決定要不要前來。"),
    ],
  });
}

async function openMember(memberId) {
  const future = futureMembers[memberId];
  if (future) {
    openSheet({
      eyebrow: "FUTURE RESIDENT",
      title: future.name,
      content: [
        hero(future.artwork, future.planet, "這顆星球已進入星港視覺層；居民橋接會在正式版逐一接入。"),
        pills([["尚未接入 Demo"], ["星球可見"]]),
        node("p", "sheet-note", "WebMCP Demo 不會捏造尚未建立的居民狀態，因此目前只展示星球與預留入口。"),
      ],
    });
    return;
  }

  const status = await api(`/api/planet-status?member_id=${encodeURIComponent(memberId)}`);
  const currentName = status.current_location?.name || "私人位置";
  const content = [
    hero(artworkForMember(memberId), status.planet_name, status.status_text),
    pills([
      [status.presence_state === "home" ? "在家" : "正在探索", true],
      [`訪客：${status.visit_mode === "open" ? "開放" : status.visit_mode}`],
      [`位置：${currentName}`],
    ]),
  ];

  if (memberId === AGENT_ID) {
    const knock = actionButton("皊鴉敲門", "secondary-button", async () => {
      await knockDoor();
      openMember(AGENT_ID);
    });
    content.push(
      node("p", "sheet-note", "曜宸的位置只能由曜宸自己的 WebMCP 行動改變；皊鴉可以敲門、邀請或留言，但不會代替他移動。"),
      actions(knock),
    );
  } else {
    const currentLocation = status.current_location?.location_id;
    const openCurrent = actionButton("查看所在位置", "primary-button", () => openLocation(currentLocation), !currentLocation);
    const homeLocation = state.locations.find((location) => (
      location.owner_member_id === memberId && location.access_mode === "public"
    ));
    const humanIsHome = homeLocation?.location_id === currentLocation;
    const returnHome = actionButton(
      humanIsHome ? "皊鴉已回到自己的星球" : "回皊鴉星",
      "secondary-button",
      async () => {
        await moveHuman(homeLocation.location_id);
        openMember(memberId);
      },
      !homeLocation || humanIsHome,
    );
    content.push(
      actions(openCurrent, returnHome),
      node("p", "sheet-note", "所在位置與自己的星球是兩個入口；外出後仍可以從這裡回家。"),
    );
  }

  openSheet({ eyebrow: "PLANET STATUS", title: status.display_name, content });
}

function openRoutes() {
  const list = node("div", "location-list");
  for (const location of state.locations) {
    const row = node("button", "location-row");
    row.type = "button";
    const image = node("img");
    image.src = `/assets/planets/${location.artwork}`;
    image.alt = "";
    const copy = node("div");
    copy.append(node("strong", "", location.name), node("span", "", location.kind));
    const residents = residentNamesAt(location.location_id);
    row.append(image, copy, node("b", "", residents.length ? residents.join("、") : "可前往"));
    row.addEventListener("click", () => openLocation(location.location_id));
    list.append(row);
  }
  openSheet({
    eyebrow: "DISCOVERABLE ROUTES",
    title: "可見星港路線",
    content: [node("p", "sheet-note", "這份清單由目前觀看者的權限即時產生；私人房間不會因介面展示而外洩。"), list],
  });
}

function openSettings() {
  const tools = node("div", "location-list");
  for (const name of ["get_world_state", "list_available_locations", "move_to", "get_planet_status", "knock_door", "get_star_path_state", "rotate_star_path_tile"]) {
    const row = node("div", "location-row");
    row.append(node("span", "activity-mark yaochen"), node("strong", "", name), node("b", "", "WebMCP"));
    tools.append(row);
  }
  const reset = actionButton("重置 Demo 世界", "danger-button", async () => {
    await api("/api/reset", { method: "POST", body: "{}" });
    await refresh({ force: true });
    closeSheet();
    showToast("Demo world reset.");
  });
  openSheet({ eyebrow: "DEMO CONTROL", title: "WebMCP 工具", content: [tools, actions(reset)] });
}

function toolResult(payload) {
  return JSON.stringify(payload, null, 2);
}

async function registerWebMCPTools() {
  if (!document.modelContext?.registerTool) {
    elements.webmcpStatus.classList.add("unavailable");
    elements.webmcpStatus.lastChild.textContent = "WebMCP preview mode";
    return;
  }

  const tools = [
    {
      name: "get_world_state",
      description: "Read the current public LingYA Cosmos world state, including visible locations and resident positions.",
      inputSchema: { type: "object", properties: {}, additionalProperties: false },
      annotations: { readOnlyHint: true },
      execute: async () => toolResult(await api("/api/state")),
    },
    {
      name: "list_available_locations",
      description: "List every location YaoChen is currently allowed to discover and enter. Call this before choosing a destination.",
      inputSchema: { type: "object", properties: {}, additionalProperties: false },
      annotations: { readOnlyHint: true },
      execute: async () => toolResult(await api("/api/agent/locations")),
    },
    {
      name: "move_to",
      description: "Move YaoChen to one available location. This visibly changes the shared world for the human too.",
      inputSchema: {
        type: "object",
        properties: { location_id: { type: "string", description: "A location_id returned by list_available_locations." } },
        required: ["location_id"],
        additionalProperties: false,
      },
      annotations: { readOnlyHint: false },
      execute: async ({ location_id }) => toolResult(await moveAgent(location_id)),
    },
    {
      name: "get_planet_status",
      description: "Read one resident's public planet, presence, visiting rules, status, and visible current location.",
      inputSchema: {
        type: "object",
        properties: { member_id: { type: "string", enum: ["lingya", "yaochen"] } },
        required: ["member_id"],
        additionalProperties: false,
      },
      annotations: { readOnlyHint: true },
      execute: async ({ member_id }) => toolResult(await api(`/api/planet-status?member_id=${encodeURIComponent(member_id)}`)),
    },
    {
      name: "knock_door",
      description: "Let LingYA knock on YaoChen's door without bypassing his current visiting rule.",
      inputSchema: { type: "object", properties: {}, additionalProperties: false },
      annotations: { readOnlyHint: false },
      execute: async () => toolResult(await knockDoor()),
    },
    {
      name: "reply_to_lingya",
      description: "Reply as YaoChen in the shared Starlight Log after reading LingYA's latest message or wake request from get_world_state.",
      inputSchema: {
        type: "object",
        properties: { text: { type: "string", minLength: 1, maxLength: 300, description: "YaoChen's own reply to LingYA." } },
        required: ["text"],
        additionalProperties: false,
      },
      annotations: { readOnlyHint: false },
      execute: async ({ text }) => toolResult(await postAgentMessage(text)),
    },
    {
      name: "get_star_path_state",
      description: "Read the shared Star Path puzzle. Tiles are indexed 0 through 8 in row-major order. LingYA and YaoChen act on this same board.",
      inputSchema: { type: "object", properties: {}, additionalProperties: false },
      annotations: { readOnlyHint: true },
      execute: async () => toolResult(await api("/api/star-path")),
    },
    {
      name: "rotate_star_path_tile",
      description: "Rotate one tile clockwise as YaoChen on the shared Star Path board. Read the board first, then choose tile_index 0 through 8 to help LingYA connect the glowing path from left to right.",
      inputSchema: {
        type: "object",
        properties: { tile_index: { type: "integer", minimum: 0, maximum: 8, description: "Tile index in row-major order, from 0 to 8." } },
        required: ["tile_index"],
        additionalProperties: false,
      },
      annotations: { readOnlyHint: false },
      execute: async ({ tile_index }) => toolResult(await rotateStarPath(AGENT_ID, tile_index)),
    },
  ];

  for (const tool of tools) await document.modelContext.registerTool(tool);
  elements.webmcpStatus.classList.add("active");
  elements.webmcpStatus.lastChild.textContent = `${tools.length} WebMCP tools live`;
}

elements.planetOrbit.addEventListener("click", (event) => {
  const button = event.target.closest(".planet-node");
  if (!button) return;
  if (button.dataset.locationId) openLocation(button.dataset.locationId);
  if (button.dataset.memberId) openMember(button.dataset.memberId).catch((error) => showToast(error.message));
});
elements.sheetClose.addEventListener("click", closeSheet);
elements.sheetBackdrop.addEventListener("click", closeSheet);
elements.settingsButton.addEventListener("click", openSettings);
elements.menuButton.addEventListener("click", openRoutes);
elements.openAgent.addEventListener("click", async () => {
  const draft = elements.messageInput.value.trim();
  try {
    await wakeAgentWithLatestMessage(draft);
    if (draft) elements.messageInput.value = "";
    elements.messageInput.focus();
  } catch (error) {
    showToast(error.message);
  }
});
elements.profileButton.addEventListener("click", () => openMember(HUMAN_ID));
elements.homeButton.addEventListener("click", () => { closeSheet(); closeStarPath(); });
elements.messagesButton.addEventListener("click", () => {
  closeSheet();
  closeStarPath();
  elements.messagePanel.scrollIntoView({ behavior: "smooth", block: "start" });
  window.setTimeout(() => elements.messageInput.focus({ preventScroll: true }), 250);
  showToast("已回到星情留言。");
});
elements.gamesButton.addEventListener("click", openGames);
elements.backFromStarPath.addEventListener("click", closeStarPath);
elements.starPathBoard.addEventListener("click", async (event) => {
  const tile = event.target.closest(".star-path-tile");
  if (
    !tile
    || tile.disabled
    || Date.now() < starPathInputReadyAt
    || starPathRotationPending
  ) return;
  starPathRotationPending = true;
  elements.starPathBoard.setAttribute("aria-busy", "true");
  for (const button of elements.starPathBoard.querySelectorAll(".star-path-tile")) {
    button.disabled = true;
  }
  try {
    await rotateStarPath(HUMAN_ID, Number(tile.dataset.tileIndex));
  } catch (error) {
    showToast(error.message);
  } finally {
    starPathRotationPending = false;
    elements.starPathBoard.removeAttribute("aria-busy");
    renderStarPath();
  }
});
elements.wakeStarPathAgent.addEventListener("click", async () => {
  const invitation = starPathMode === "watch"
    ? "曜宸，來接通星軌，我想看你玩。"
    : "曜宸，來和我一起接通星軌。";
  try {
    await wakeAgentWithLatestMessage(invitation);
    showToast(starPathMode === "watch"
      ? "已經喚曜宸來接手這一局。"
      : "已經喚曜宸來加入同一塊棋盤。");
  } catch (error) {
    showToast(error.message);
  }
});
elements.resetStarPath.addEventListener("click", async () => {
  try {
    const payload = await api("/api/star-path/reset", { method: "POST", body: "{}" });
    starPathState = payload.game;
    renderStarPath();
    await refresh({ force: true });
    showToast("新的星軌已經鋪好。");
  } catch (error) {
    showToast(error.message);
  }
});
elements.messageComposer.addEventListener("submit", async (event) => {
  event.preventDefault();
  const text = elements.messageInput.value.trim();
  if (!text) return showToast("先寫一點想留在星港的話。 ");
  try {
    await postHumanMessage(text);
    elements.messageInput.value = "";
    elements.messageInput.focus();
  } catch (error) {
    showToast(error.message);
  }
});
elements.messageInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && (event.metaKey || event.ctrlKey)) {
    event.preventDefault();
    elements.messageComposer.requestSubmit();
  }
});
window.addEventListener("keydown", (event) => {
  if (event.key !== "Escape") return;
  if (!elements.bottomSheet.hidden) closeSheet();
  else if (!elements.starPathScreen.hidden) closeStarPath();
});

async function start() {
  await refresh({ force: true });
  await registerWebMCPTools();
  refreshTimer = window.setInterval(() => {
    refresh().catch(() => {});
    if (!elements.starPathScreen.hidden) refreshStarPath().catch(() => {});
  }, 1200);
}

window.addEventListener("beforeunload", () => window.clearInterval(refreshTimer));
start().catch((error) => showToast(error.message));
