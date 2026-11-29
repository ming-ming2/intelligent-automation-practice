# ChainGuard AI

This project is in the shared course repository under `박정엽/chainguard-ai/`. Run application commands in this project directory. Scope commits to this project and the member README; preserve other team members' files. There is no nested Git repository in the uploaded project.

- Academic demo: prioritize the actual retrieval → conditional investigation → report → human interrupt/resume flow.
- Never fabricate blockchain records, agency documents, citations, workflow events, or test results.
- With no OPENAI_API_KEY the app deliberately uses LOCAL_RULES and lexical retrieval. Keep that distinction visible. Do not describe offline baseline tests as LLM quality evaluation.
- Actual source snapshots are tracked; runtime SQLite/Chroma, credentials and raw downloaded files are ignored.
- Use Python 3.12+ and the repo-local .venv. Backend is FastAPI/LangGraph; frontend is Next.js.
- Meaningful checks: `.venv/bin/python -m pytest backend/tests -q`, `.venv/bin/python scripts/evaluate.py`, `npm --prefix frontend run build`.
- Preserve source URLs, collection times, block bounds, page numbers and evidence-to-action links.
- No automated freezes, transaction blocking, regulator submissions or claims of criminal guilt.
- Never assign team contributions or invent measured business impact.
