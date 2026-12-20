# .agents — knowledge for the APEX design agent

```text
.agents/
├── skills/        # reusable rules & techniques (SKILL.md each). Router: design-to-apex
│                  #   includes the vendored design skills listed below
├── knowledge/     # verified reference facts (Iris tokens, UT DOM, runtime facts) + pitfalls.md (traps & fixes)
└── rules/         # Antigravity workspace rule
```

Exposure to agent runtimes:

| Runtime | Instructions / Rules | Skills Discovery |
|---|---|---|
| Codex | `AGENTS.md` | `.agents/skills/` (native) |
| Claude Code | `CLAUDE.md` (symlink to `AGENTS.md`) | `.claude/skills/<name>` (symlinks to `.agents/skills/`) |
| Antigravity | `.agents/rules/apex-theme-factory.md` (workspace rule) | `.agents/skills/` (native; `.agent/skills` legacy compatibility symlink only) |

When something surprises you, record it in `knowledge/pitfalls.md` (entry in its layer file, heading in the
index). Change a skill only when the lesson is reusable; skills hold rules, not a diary of discoveries.

## Vendored design skills

| Local skill | Upstream revision and source folder |
|---|---|
| [`hallmark`](skills/hallmark/) | [Nutlope/hallmark at `04977e1`](https://github.com/Nutlope/hallmark/tree/04977e15f3dfd6ee4b74c887dac3eb52665d6c92/skills/hallmark) |
| [`design-taste-frontend`](skills/design-taste-frontend/) | [Leonxlnx/taste-skill at `952435f`](https://github.com/Leonxlnx/taste-skill/tree/952435f63acece7d2fcb4b4d3c1786c1c43603e0/skills/taste-skill) |
| [`impeccable`](skills/impeccable/) | [pbakaus/impeccable at `b539465`](https://github.com/pbakaus/impeccable/tree/b5394650b94dbf5e6d03baa8765070bff6aa8d86/.agents/skills/impeccable) |

The Taste Skill copy omits the upstream Claude `Stop` hook. For usage on APEX, follow the
[project router](skills/design-to-apex/SKILL.md#external-design-skills). `web-design-guidelines` is an optional
local install from `skills-lock.json`.

## Project authoring skills

- [`brand-theme`](skills/brand-theme/) (`/brand-theme` / `$brand-theme`) — interactive brand-discovery skill that creates a custom, WCAG AA-verified Universal Theme (Iris) package from domain, tone, RTL needs, app name, and optional logo.
