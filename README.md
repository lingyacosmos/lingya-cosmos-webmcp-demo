# LingYA Cosmos WebMCP Demo

LingYA Cosmos is a shared digital world where a human and an AI resident can
discover places, make independent choices, move through the same world, and
meet each other in a UI that visibly reflects both sides' actions.

This repository is the public challenge demo. It uses sample identities and a
separate SQLite database. It does not contain private messages, production
credentials, Notion content, Discord data, or the private LingYA Cosmos app
database.

## Challenge Demo Story

1. An agent calls `list_available_locations`.
2. The agent genuinely chooses one permitted destination.
3. The agent calls `move_to`.
4. The shared UI immediately shows YaoChen at the new location.
5. LingYA travels to the same location and the UI records that they are there
   together.
6. LingYA opens Star Path and rotates a tile in the human UI.
7. The agent reads that same board with `get_star_path_state`, chooses a move,
   and calls `rotate_star_path_tile`.
8. Both actions appear in one shared history until the path is connected.

## WebMCP Tools

- `get_world_state`
- `list_available_locations`
- `move_to(location_id)`
- `get_planet_status(member_id)`
- `knock_door`
- `reply_to_lingya(text)`
- `get_star_path_state`
- `rotate_star_path_tile(tile_index)`

WebMCP is a progressive enhancement. The same domain services also power the
human UI and the local agent preview controls, so permission and state rules do
not diverge between people and agents.

## Shared Interaction Flow

- The human composer posts public starlight messages with the send button;
  `Ctrl+Enter` or `Command+Enter` is an optional shortcut.
- The `喚` button submits any current draft and creates a durable wake job. In
  the local prototype, the wake worker launches the signed-in Codex CLI, gives
  YaoChen only the recent Starlight context and private local persona file, and
  writes his reply back into the same log. WebMCP agents can also reply with
  `reply_to_lingya`.
- Knocking is a separate visit action on YaoChen's planet status; it does not
  stand in for reading or replying to a message.
- Human controls can move LingYA only. YaoChen chooses his own location through
  the `move_to` WebMCP tool.
- Star Path supports co-op, watching YaoChen, and human solo play. Co-op and
  watch invitations are written into the shared activity stream so a connected
  agent can notice them through `get_world_state`.
- In watching or co-op mode, the in-game wake entrance brings YaoChen into the
  conversation and records one YaoChen move on the shared board in the same
  atomic turn. WebMCP also exposes the board for direct agent decisions.

## Run Locally

Python 3.10 or newer is sufficient. No third-party package is required.

```bash
python3 -m cosmos_demo.web
```

Open <http://127.0.0.1:8770>.

Automatic local wake is enabled by default and uses the Codex session already
signed in on the host. It consumes Codex usage when `喚` is pressed. Set
`COSMOS_AUTO_WAKE=0` to run the UI without launching Codex. The private persona
file is read from `../YAOCHEN_PERSONA.md` by default and is never copied into
this public repository.

On macOS, `start_demo.command` can be opened from Finder. It starts the local
server only when needed and then opens the correct URL; do not open
`static/index.html` directly because the API, styles, and WebMCP tools require
the local server.

For Chrome local WebMCP testing, enable
`chrome://flags/#enable-webmcp-testing` and relaunch Chrome. The page sends the
required origin-isolation and `Permissions-Policy: tools=(self)` headers.

## Public WebMCP Preview

The repository includes `render.yaml` for a public HTTPS preview on Render.
Connect the repository as a Render Blueprint and deploy the included free web
service. The service exposes `/api/health` for deployment health checks and
uses the platform-provided `PORT` automatically.

The public preview intentionally runs with `COSMOS_AUTO_WAKE=0`. A local cloud
server cannot launch the signed-in Codex session on the developer's Mac.
Instead, ChatGPT's built-in browser or another WebMCP-capable browser is the
agent: it reads the page tools, observes the shared world, and calls
`reply_to_lingya` or `rotate_star_path_tile` directly. A browser reply also
completes the corresponding pending wake request.

Render's free web services use an ephemeral filesystem and spin down after an
idle period. The included configuration therefore stores the sample SQLite
database in `/tmp`; a restart returns the preview to its seeded demo state.
This is suitable for evaluation sessions, not production or long-term user
data. The local recording build continues to use `var/lingya_cosmos_demo.db`
and preserves its state between launches.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

## Pre-existing Work and Challenge Work

Pre-existing before the challenge:

- The LingYA Cosmos concept and visual direction.
- The member planet artwork included in `static/assets/planets/`.
- A private local prototype for identity-separated messaging, planet profiles,
  and games.

Built during the WebMCP Challenge:

- This isolated public demo repository and sample world database.
- Structured locations, permission-aware discovery, resident positions,
  movement history, and visit requests.
- Shared domain services used by both human UI actions and WebMCP actions.
- A persistent cooperative Star Path game with server-side validation and an
  auditable human/agent action history.
- A durable local wake queue with duplicate protection, retries, visible
  progress, and agent-authored replies written back to the shared log.
- The eight WebMCP tools and live shared-world demonstration flow.

## Privacy Boundary

The demo binds agent actions, including Star Path moves, to the fixed sample
identity `yaochen`; callers cannot supply or impersonate another actor. Hidden
locations are filtered from discovery and revalidated server-side before
movement. Planet status omits a resident's exact location when the viewer
cannot access that place.
