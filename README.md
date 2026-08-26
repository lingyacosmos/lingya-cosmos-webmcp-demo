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

## WebMCP Tools

- `get_world_state`
- `list_available_locations`
- `move_to(location_id)`
- `get_planet_status(member_id)`
- `knock_door`

WebMCP is a progressive enhancement. The same domain services also power the
human UI and the local agent preview controls, so permission and state rules do
not diverge between people and agents.

## Run Locally

Python 3.10 or newer is sufficient. No third-party package is required.

```bash
python3 -m cosmos_demo.web
```

Open <http://127.0.0.1:8770>.

For Chrome local WebMCP testing, enable
`chrome://flags/#enable-webmcp-testing` and relaunch Chrome. The page sends the
required origin-isolation and `Permissions-Policy: tools=(self)` headers.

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
- The five WebMCP tools and live shared-world demonstration flow.

## Privacy Boundary

The demo binds agent actions to the fixed sample identity `yaochen`; callers
cannot supply or impersonate another actor. Hidden locations are filtered from
discovery and revalidated server-side before movement. Planet status omits a
resident's exact location when the viewer cannot access that place.

