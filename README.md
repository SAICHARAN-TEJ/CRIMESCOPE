# CrimeScope

CrimeScope reads the evidence of a case (PDF, Word, text, photos, video), connects people, places and events, and shows the exact words behind every finding.

**Demo:** https://crimescope-beta.vercel.app/demo plays an invented case in the browser. The real app needs the backend below.

## What happens to a case

1. **Read.** Each file is identified by its content and gets a SHA-256 fingerprint. Scanned pages, photos and video frames are described by a vision model. Speech is transcribed on your own machine.
2. **Connect.** Three independent readers extract entities. Those found by at least two are kept and saved to Neo4j.
3. **Question.** Five AI expert points of view look for weak spots.
4. **Check.** Code, not a model, looks up every quote in the evidence. Contradictions are kept only when both quotes exist.
5. **Report.** A written answer with findings, timeline, gaps and next steps.

Anything that could not be read or checked is listed, and the case is marked incomplete. AI can be wrong: treat findings as leads, not proof. Evidence text and images are sent to the AI service you configure, or nowhere with [local AI](#local-ai).

## Run it

Needs Docker.

```bash
cp .env.example .env   # then set JWT_SECRET, DATA_KEY, ADMIN_PASSWORD and OPENROUTER_API_KEY
docker compose up -d --build
```

Open http://localhost:3000. Set `ENVIRONMENT=production` for real use: the API then refuses to start with default passwords. Everybody signs in with two steps: a passkey, or a password and an authenticator app. Administrators add people under "People" and hand over a link that works once. With an e-mail server in `.env`, `ALLOW_SIGNUP=true` lets people sign up themselves. Details: [security design](docs/SECURITY.md), [how many people it can carry](docs/SCALING.md).

More cases at once: `docker compose up -d --scale pipeline=3 --scale media=3`.

## On a real server

`scripts/install.sh --address evidence.example.com --admin ana.berger --ai local` makes random passwords, turns on HTTPS and leaves one door open: port 443. With `--ai local`, the containers that hold evidence have no route to the internet. `scripts/backup.sh` saves and restores everything. `scripts/offline_package.sh` makes a folder for servers without internet.

## Plans

| | Community | Team | Enterprise |
|---|---|---|---|
| People | 3 | as licensed | as agreed |
| Full analysis, local AI, all security features | yes | yes | yes |
| Shared cases, Word reports | | yes | yes |
| Activity log that shows later changes, offline package | | | yes |

A licence is a signed text in `LICENCE_KEY`. The server checks it by itself and sends nothing. When it ends, paid features work for 30 more days; nobody is locked out and nothing is deleted. The seller makes licences with `scripts/licence.py`.

## Local AI

Run the AI on your own computer and the evidence never leaves it. Needs an NVIDIA card with 8 GB and [Ollama](https://ollama.com).

```bash
ollama create crimescope -f models/Modelfile   # downloads Qwen3.5-9B from Hugging Face, 6.6 GB
```

Then use the "run the AI on this computer" lines in [.env.example](.env.example). Measured on an RTX 4060 laptop, using made-up cases with known answers: a case with two documents, a photo and a short video takes about 7 minutes; 6 of 6 planted contradictions were found, with 10 weak extra ones in 12 runs (an earlier run: 5 of 6 and 4). A large paid model is faster and reasons better, so check a local model's free-text answers against the quotes with extra care.

`python scripts/evaluate_models.py` scores any other model on the same cases.

## Product website

`frontend` holds the app and the website. `npm run build:site` writes every public page as finished HTML with a sitemap (Vercel uses it). `VITE_SITE=off npm run build` makes only the app, as in the Docker image. Set `VITE_SITE_URL` and `VITE_SALES_EMAIL` when building the site, and `VITE_GOOGLE_SITE_VERIFICATION` for Search Console. The product name is in `frontend/src/brand.ts` and `PRODUCT_NAME`.

## Develop

```bash
cd backend && pip install -e ".[dev]" && pytest -q && ruff check .
cd frontend && npm ci && npm run build && npx playwright install chromium && npx playwright test
```

Design and decisions: [docs/superpowers/plans](docs/superpowers/plans/2026-12-27-trustworthy-multi-user-crimescope.md).

## License

AGPL-3.0 — see [LICENSE](LICENSE).
