# CrimeScope

CrimeScope reads the evidence of a case (PDF, Word, text, photos, video), connects people, places and events, and shows the exact words behind every finding.

**Demo:** https://crimescope-beta.vercel.app/demo plays an invented case in the browser. The real app needs the backend below.

## What happens to a case

1. **Read.** Each file is identified by its content and gets a SHA-256 fingerprint. Scanned pages, photos and video frames are described by a vision model. Speech is transcribed on your own machine.
2. **Connect.** Three independent readers extract entities. Those found by at least two are kept and saved to Neo4j.
3. **Question.** Five AI expert points of view look for weak spots.
4. **Check.** Code, not a model, looks up every quote in the evidence. Contradictions are kept only when both quotes exist.
5. **Report.** A written answer with findings, timeline, gaps and next steps.

Anything that could not be read or checked is listed, and the case is marked incomplete. AI can be wrong: treat findings as leads, not proof. Evidence text and images are sent to the AI service you configure.

## Run it

Needs Docker.

```bash
cp .env.example .env   # then set JWT_SECRET, ADMIN_PASSWORD and OPENROUTER_API_KEY
docker compose up -d --build
```

Open http://localhost:3000. Set `ENVIRONMENT=production` for real use: the API then refuses to start with default passwords. Set `ALLOW_SIGNUP=true` to let people create their own accounts.

More cases at once: `docker compose up -d --scale pipeline=3 --scale media=3`.

## Develop

```bash
cd backend && pip install -e ".[dev]" && pytest -q && ruff check .
cd frontend && npm ci && npm run build && npx playwright install chromium && npx playwright test
```

Design and decisions: [docs/superpowers/plans](docs/superpowers/plans/2026-12-27-trustworthy-multi-user-crimescope.md).

## License

AGPL-3.0 — see [LICENSE](LICENSE).
