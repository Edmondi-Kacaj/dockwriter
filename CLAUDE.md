# CLAUDE.md

Guidance for Claude Code in this repository. The project instructions shared
by every coding agent are in AGENTS.md and are imported here:

@AGENTS.md

## Claude Code specifics

- Work step by step: for anything bigger than a small fix, say the plan
  first and stop after each step so the maintainer can review it.
- Never commit or push unless asked in this session. When asked, follow
  COMMIT_GUIDELINES.md and add no `Co-Authored-By` or other trailers.
- After editing, run the checks from "Setup and commands" and report the
  real results; re-run only failing tests while fixing them.
- Prefer reading `docs/architecture.md` and the relevant `docs/guide/*.md`
  over guessing how a feature works; keep them in sync with the code.
- Put personal or machine-specific notes in `CLAUDE.local.md` (git-ignored),
  not here.
