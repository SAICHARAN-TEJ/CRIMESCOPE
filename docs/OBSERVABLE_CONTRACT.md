# Live progress of a case

The backend and the website both follow this document.

## Transport

Every event is stored in the Redis stream `crimescope:events:{case id}` (at most 3000 events, kept for 6 hours).

1. The browser opens `/ws/analysis/{case id}` and sends `{"type": "auth", "token": "...", "after": "0"}`. The token never goes in the address.
2. The server sends `CONNECTED`, then `{"event": "BATCH_UPDATE", "id": "...", "data": {"events": [...]}}`: first everything after `after`, then new events as they happen.
3. After a dropped connection the browser sends the last `id` it received as `after`.
4. After `PIPELINE_COMPLETE` the server closes with 1000 and the browser loads the result from `GET /api/v1/analysis/{case id}`.

Close codes: `4401` sign in again, `4404` no such case, `4029` too many windows, `1008` site not allowed, `1011` or `1013` try again.

## Events

| Event | Data |
|---|---|
| `STAGE_UPDATE` | `stage`, `state`, `label`, `detail`, `agents`, `item_count`, `started_at`, `completed_at` |
| `DECOMP_UPDATE` | `evidence_id`, `filename`, `step`, `state` (`active`, `done`, `failed`), `detail`, `progress` (`current`, `total`) |
| `ACTIVITY` | `actor`, `stage`, `text` (at most 120 characters), `level` |
| `AGENT_START`, `AGENT_COMPLETE`, `AGENT_ERROR` | details of one agent |
| `GRAPH_NODE_ADD`, `GRAPH_EDGE_ADD` | an entity or link that was saved |
| `PIPELINE_COMPLETE` | `status`: `completed`, `partial` or `failed` |

Stages in order: `ingest`, `triage`, `extract`, `understand`, `connect`, `challenge`, `verify`, `report`.
Stage states: `ACTIVE`, `COMPLETED`, `FAILED`, `SKIPPED`.

File steps: `verify` (fingerprint), then `text` for documents, `metadata` and `describe` for photos, `metadata`, `frames` and `speech` for video.

## Rule

Report only work that happened. Counts come from real loops, a skipped stage says why, and a failed one says `FAILED`.
