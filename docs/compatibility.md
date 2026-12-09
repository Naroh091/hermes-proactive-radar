# Radar: compatibility

## Hosts

| Hermes | Status |
|---|---|
| 1.0.x | Tested. Runs the author's daily setup. Supported floor (`requires_hermes: ">=1.0.0"`). |
| 0.23.x and earlier | Not supported from Radar 0.4.0. Hermes 1.0 replaced the session store class Radar used (`hermes_state.SessionDB`) with a storage interface and moved several modules; Radar 0.3.x is the last line for those hosts. |

## Host surfaces used

- **Plugin context:** `register(ctx)`, `ctx.register_tool`, `ctx.register_hook`, `ctx.register_command`, `ctx.register_cli_command`, `ctx.register_platform_handler` (on Telegram, a PTB `CallbackQueryHandler` scoped to Radar's own callback prefixes; on every other platform, only the adapter's `send`, `edit_message` and `send_document`), `ctx.dispatch_tool`, `ctx.spawn_task`, `ctx.llm` with plugin-owned auxiliary slots, `ctx.get_config` / `ctx.set_config`, `ctx.on_unload`.
- **Hooks:** `on_session_start`, `post_llm_call`, `subagent_stop`, `post_compaction`, `pre_gateway_dispatch`, `pre_llm_call`, `pre_tool_call`.
- **Host tools, dispatched through the plugin context:** `session_search` (past sessions) and `cronjob_manage` (create and list scheduled jobs).
- **Public modules:** `hermes_constants`, `hermes_cli.config`, `persistence_assembly` and `persistence.conversation` (the session store: the safety-net poller reads it, and a finished job's session is archived through it), `agent.secret_scope`, `gateway.session_context.get_session_env`.
- **Host CLI used by delegated jobs:** `hermes chat --query-file - --oneshot --format stream-json --max-turns N [--in DIR] [-t ...] [-s ...] [-m ...]`.
- **Gateway contracts:** events of the `webhook` platform reach `pre_gateway_dispatch` with `source.user_id == "webhook:<route>"` and the payload as `raw_message`; `{"action": "skip"}` avoids the agent turn. `MessageEvent.reply_to_message_id` identifies replies to notices.

## Outside the public list

- `plugins.memory.load_memory_provider`, to ask the host's active memory provider a question from background work. There is no public seam for this yet; the call is defensive and recall simply returns nothing when it fails.
- `session_retention.emit_session_deleted`, so the open session lists drop a job's session the moment it is archived. Defensive: without it the session is still archived and leaves the lists at their next refresh.
- `tools.mcp.manager.register_mcp_servers`, so `hermes radar` commands run outside the gateway can reach the configured MCP servers. Defensive: without it the existing host connections are used.
- The session store file (`state.db`) is also read directly, read-only, for two things the public API does not offer: the lineage of older compactions and whether a conversation has a turn in progress.

## How it is checked

- `tests/unit`: the pipeline with a simulated model, the store (scope isolation, leases, migrations), delivery, replies, jobs, the tool barrier, native operations, sources and connectors.
- `tests/contract`: run under the host's own interpreter with `HERMES_AGENT_DIR` set (command in the README), so a host upgrade that moves a surface fails there and not in production: MCP tool naming, `pre_tool_call` arguments and veto, hook names, the fail-closed timeout, the host's tool names, the secret scope.
- `hermes plugins validate .`: the catalog's admission checks.
- `scenarios/`: situations run through the real pipeline with the real model (`hermes radar simulate`).
