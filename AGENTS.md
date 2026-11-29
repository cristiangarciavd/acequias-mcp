# Commands

- `uv sync` - install dependencies
- `uv sync --extra cad` - also install build123d and trimesh (CAD tests
  skip without them)
- `uv run pytest` - the whole suite

# Rules

- Dependencies are added in `pyproject.toml`. Do not add one without
  asking
- "Do task N" means the full cycle in `_docs/process.md`: branch, implement,
  test, PR, merge, then a separate docs review
- Everything in the repo is in English, except the player rulebooks under
  `site/`: Spanish (`site/reglas/`) and English (`site/rules/`). Both must
  stay in sync with each other and with `_docs/rules-v3.md` (same section ids)
- MVP first: milestones 1 to 5 are the MVP (`_docs/roadmap.md`, MVP).
  Do not pick up milestone 6 ("After the MVP") unless the user asks for it

# Documents

- `README.md` - what the project is, quick start, and the documents index:
  which doc to read for which task. Read only the docs a task needs
- `_docs/rules-v3.md` - the current rules; `_docs/varietals.md` - varietals
- `_docs/rules-history.md` - Rules v1 and v2, variants (v2 presets)
- `_docs/architecture.md` - MCP tools, engine, config, bots, simulation,
  Board JSON, Rules v3 in the engine, tech stack
- `_docs/pieces.md` - physical pieces, geometry profile, plates, CAD
- `_docs/roadmap.md` - roadmap, MVP, quality criteria, tuning, open questions
- `_docs/process.md` - how work is organized
- `_docs/task-template.md` - the shape every issue follows
- `_docs/team/` - role instructions (e.g. `pm.md` for grooming)
- `_docs/token-budget.md` - how to keep token use low (terse updates,
  lean prompts, batched reviews)
- Task backlog: GitHub issues, grouped by milestone (one per roadmap phase)

# Outdated documents

- Do not read anything in `_docs/outdated/` or use it as context. It holds
  superseded documents kept only for history; `README.md`, the documents
  in `_docs/` and the GitHub issues replace them
- Open those files only when the user explicitly asks for them by name
- Never update them or cite them as the source of a rule; if something
  there seems missing from the current docs, ask the user