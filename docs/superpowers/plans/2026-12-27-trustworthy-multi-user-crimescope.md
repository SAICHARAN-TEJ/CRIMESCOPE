# CrimeScope 5: trustworthy, multi-user, secure

## Why
CrimeScope is a public showcase that should also work for real. Today a run can say
"complete" after losing most of the evidence, one Redis hiccup blocks sign-in, there is one
shared account, and the interface looks generated.

**Anti-goals:** never show a result the evidence does not support, never hide a failure,
never keep a feature on screen that does nothing.

## Confirmed faults (reproduced or traced)
| # | Fault | Fix |
|---|---|---|
| 1 | Only 27% of a long document reached the model (`text[:4000]` per 3 chunks) | Pack whole chunks into batches; cap per case is explicit and reported |
| 2 | PDFs read as raw bytes in Docker (PyMuPDF not a dependency) | One parser module on pypdf |
| 3 | All model calls fail, entity step still succeeds with 0 entities | Failure is failure; partial failure marks the case partial |
| 4 | Model-made ids collide, one person overwrites another | Ids derived from type + name |
| 5 | Near-identical names and plates merged; one reader could vote twice | Exact normalised match, one vote per reader |
| 6 | "alarm system:" blanked out of evidence | Evidence is never rewritten; it is fenced and declared as data |
| 7 | Live view connects before the case exists, no replay | Per-case Redis stream, resume by last id |
| 8 | One failed publish disables Redis (and sign-in) until restart | Keep the pool, let it reconnect |
| 9 | Work runs inside the web process and dies with it | Celery `pipeline` queue, late ack, attempt fence |
| 10 | Default reasoning model does not exist on OpenRouter | Valid defaults, configurable, clear error text |
| 11 | "integrity verified", "metadata extracted" were never done | Real SHA-256, real ffprobe metadata |
| 12 | Failed dispatch silently drops a file | Reported as a failed file |
| 13 | Rate limit counts everyone behind the proxy as one person | Per-user limits, trusted proxy header |
| 14 | Graph reads scan every case in the database | Shared `:Entity` label indexed by case |

## Approaches considered
1. **Fix in place, replace the weak parts (chosen).** Keep FastAPI, Celery, Neo4j, Postgres,
   Redis, MinIO, Vue. Delete code that never ran.
2. Rewrite on a managed platform. Less to run, but throws away working parts and local-first use.
3. Patch only the bugs. Fast, but leaves one account and work inside the web process.

## Research that shaped it
- Redis pub/sub cannot replay. Streams with "read after id" can, so reconnects lose nothing.
- Presigned PUT cannot limit size. A POST policy with `content-length-range` can.
- FFmpeg's protocol whitelist alone does not stop malicious playlists. File signatures are
  checked first, demuxers are whitelisted, and it runs in an unprivileged container.
- Check quotes by code, not by another model. A missing quote counts as "not verified".
- A browser only sees WebSocket close codes after the socket is accepted.

## Work
1. **Evidence** `engine/extract.py`, `engine/tasks.py`: sniff type by content; PDF, Word, text,
   photos (vision model), video (ffprobe, frames, faster-whisper speech); SHA-256; limits.
2. **Model access** `engine/llm.py`: one client with retry, limits, clear errors.
3. **Analysis** `consensus`, `entity`, `persona`, `verify` (new), `report`: faults 1, 3-6, 10;
   a written answer to the investigator's question; contradictions with both quotes checked.
4. **Queue and progress** `engine/runner.py`, `redis_client`, `websocket`: faults 7-9, 12.
5. **Accounts and security** `api/auth.py`, `core/security.py`: sign-up switch, httpOnly
   session, 15 minute access tokens, change password, limits per person, production start-up
   gate, single-use size-limited uploads, case list and deletion.
6. **Frontend**: one light and dark design system on system fonts, new landing page, one
   workspace shared by the app and the demo, case history, report, people, what-if.
7. **Operations**: one pipeline worker and one media worker, infrastructure ports bound to
   localhost, CI with tests and audits, honest README.

## Done when
- Backend and frontend tests, lint, types and both dependency audits pass.
- A throwaway Docker stack runs a real case end to end against a stub model server:
  sign up, upload, live progress, report, chat, what-if, delete, worker killed mid-run.
- 200 simultaneous live viewers and 50 signed-in users under load with no server errors.

## Result (27 December 2026)
Tested on real Postgres, Redis, Neo4j and MinIO with a stub model server: whole cases, 50 people
with 200 live viewers, an empty AI account, a busy AI, a Redis outage and a killed worker.

Running it for real found faults no unit test had: migrations could never start with the async
driver, two API processes raced to create the graph schema, and the worker logged evidence text.
All are fixed.

Later the same day, on the built Docker images with nginx and real AI models: 4 browser tests, the
smoke test and mixed PDF, Word, photo and video cases passed. That run found a withdrawn storage
image, a start-up deadlock, AI calls that never end, and answers that judged people. All are fixed.
The default AI can now be a local model from Hugging Face, chosen by measurement.

**Not tested:** the paid default models, because the AI account has no credit.
