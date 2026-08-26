const AGENT_ID = "yaochen";
const HUMAN_ID = "lingya";

const elements = {
  activityList: document.querySelector("#activityList"),
  agentDestination: document.querySelector("#agentDestination"),
  locationGrid: document.querySelector("#locationGrid"),
  moveAgent: document.querySelector("#moveAgent"),
  resetDemo: document.querySelector("#resetDemo"),
  residentList: document.querySelector("#residentList"),
  revisionLabel: document.querySelector("#revisionLabel"),
  toast: document.querySelector("#toast"),
  webmcpStatus: document.querySelector("#webmcpStatus"),
};

let state = null;
let refreshTimer = null;
let toastTimer = null;

async function api(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
  });
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error || "The world did not respond.");
  return payload;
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

function residentChip(memberId) {
  const member = memberById(memberId);
  const chip = document.createElement("span");
  chip.className = `resident-chip ${memberId}`;
  chip.textContent = memberId === HUMAN_ID ? "L" : "Y";
  chip.title = member?.display_name || memberId;
  return chip;
}

function renderLocations() {
  elements.locationGrid.replaceChildren();
  for (const location of state.locations) {
    const card = document.createElement("article");
    card.className = `location-card accent-${location.accent}`;
    card.dataset.locationId = location.location_id;

    const visual = document.createElement("div");
    visual.className = "location-visual";
    const image = document.createElement("img");
    image.src = `/assets/planets/${location.artwork}`;
    image.alt = "";
    visual.append(image);

    const residents = document.createElement("div");
    residents.className = "location-residents";
    for (const [memberId, locationId] of Object.entries(state.positions)) {
      if (locationId === location.location_id) residents.append(residentChip(memberId));
    }
    visual.append(residents);

    const copy = document.createElement("div");
    copy.className = "location-copy";
    const heading = document.createElement("h3");
    heading.textContent = location.name;
    const description = document.createElement("p");
    description.textContent = location.description;
    copy.append(heading, description);

    const actions = document.createElement("div");
    actions.className = "location-actions";
    const humanHere = state.positions[HUMAN_ID] === location.location_id;
    const agentHere = state.positions[AGENT_ID] === location.location_id;
    const travel = document.createElement("button");
    travel.type = "button";
    travel.className = "secondary-button";
    travel.textContent = humanHere ? "You are here" : "Travel here";
    travel.disabled = humanHere;
    travel.addEventListener("click", () => moveHuman(location.location_id));
    actions.append(travel);
    if (agentHere && humanHere) {
      const meeting = document.createElement("span");
      meeting.className = "meeting-label";
      meeting.textContent = "Together";
      actions.append(meeting);
    }

    card.append(visual, copy, actions);
    elements.locationGrid.append(card);
  }
}

function renderResidents() {
  elements.residentList.replaceChildren();
  for (const member of state.members) {
    const row = document.createElement("article");
    row.className = "resident-row";
    row.append(residentChip(member.member_id));
    const copy = document.createElement("div");
    const name = document.createElement("strong");
    name.textContent = member.display_name;
    const location = document.createElement("span");
    location.textContent = locationById(state.positions[member.member_id])?.name || "Private location";
    copy.append(name, location);
    const presence = document.createElement("span");
    presence.className = `presence ${member.presence_state}`;
    presence.textContent = member.presence_state === "home" ? "At home" : "Exploring";
    row.append(copy, presence);
    elements.residentList.append(row);
  }
}

function renderActivity() {
  elements.activityList.replaceChildren();
  for (const event of state.activity) {
    const item = document.createElement("li");
    const mark = document.createElement("span");
    mark.className = `activity-mark ${event.actor_member_id}`;
    const copy = document.createElement("div");
    const summary = document.createElement("span");
    summary.textContent = event.summary;
    const time = document.createElement("time");
    time.dateTime = event.created_at;
    time.textContent = new Intl.DateTimeFormat("en", { hour: "2-digit", minute: "2-digit" }).format(new Date(event.created_at));
    copy.append(summary, time);
    item.append(mark, copy);
    elements.activityList.append(item);
  }
}

async function renderAgentDestinations() {
  const { locations } = await api("/api/agent/locations");
  const current = state.positions[AGENT_ID];
  elements.agentDestination.replaceChildren();
  for (const location of locations) {
    const option = document.createElement("option");
    option.value = location.location_id;
    option.textContent = `${location.name}${location.location_id === current ? " (current)" : ""}`;
    elements.agentDestination.append(option);
  }
}

async function refresh({ force = false } = {}) {
  const next = await api("/api/state");
  if (!force && state?.revision === next.revision) return;
  state = next;
  renderLocations();
  renderResidents();
  renderActivity();
  await renderAgentDestinations();
  elements.revisionLabel.textContent = `Revision ${state.revision}`;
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
  return performAction(() => api("/api/agent/move", {
    method: "POST",
    body: JSON.stringify({ location_id: locationId }),
  }));
}

async function moveHuman(locationId) {
  return performAction(() => api("/api/human/move", {
    method: "POST",
    body: JSON.stringify({ location_id: locationId }),
  }));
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
        properties: {
          location_id: { type: "string", description: "A location_id returned by list_available_locations." },
        },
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
      execute: async () => toolResult(await performAction(() => api("/api/knock", {
        method: "POST",
        body: JSON.stringify({ owner_id: AGENT_ID }),
      }))),
    },
  ];

  for (const tool of tools) await document.modelContext.registerTool(tool);
  elements.webmcpStatus.classList.add("active");
  elements.webmcpStatus.lastChild.textContent = `${tools.length} WebMCP tools live`;
}

elements.moveAgent.addEventListener("click", () => moveAgent(elements.agentDestination.value));
elements.resetDemo.addEventListener("click", async () => {
  await api("/api/reset", { method: "POST", body: "{}" });
  await refresh({ force: true });
  showToast("Demo world reset.");
});

async function start() {
  await refresh({ force: true });
  await registerWebMCPTools();
  refreshTimer = window.setInterval(() => refresh().catch(() => {}), 1200);
}

window.addEventListener("beforeunload", () => window.clearInterval(refreshTimer));
start().catch((error) => showToast(error.message));

