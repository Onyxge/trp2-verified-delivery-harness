# Building blocks for an agentic software delivery harness (as of 15 Dec 2026)

Scope: off-the-shelf and open-source parts for a harness that takes an app order, runs discovery, writes a spec ("mold"), sends stages (analyse / plan / implement / evaluate) to coding agents and models, writes a ledger row per stage run, and pushes to a per-product repo under a bot identity.

Evidence labels used below:
- **[verified]**: read on the primary source this session (Dec 2026).
- **[search-snippet]**: taken from a search summary, not a full page read.
- **[unverified / prior knowledge]**: from background knowledge, not re-checked this session. Treat as a lead to confirm.

---

## 1. Programmatic coding agents that can run headless

### Takeaway
The Claude Agent SDK (Python/TS) is the best documented option for driving an agent from code. It has a per-run USD cost field, a hard spend cap, deny rules for file paths, and an `ANTHROPIC_BASE_URL` override. Codex `codex exec --json` is the strongest second harness: it reports token usage per turn, has a real OS sandbox (read-only by default) and supports custom OpenAI-compatible providers. mini-swe-agent and Aider are lightweight fallbacks that can use any LiteLLM model.

### Cited Findings

**Claude Agent SDK / Claude Code `-p`** [verified]
- The Agent SDK is "Claude Code as a library". It ships the same tools, agent loop, hooks, permissions, sessions, subagents and MCP, for Python and TypeScript. To drive it from another language, run the CLI with `-p` and `--output-format json`. — [Agent SDK overview](https://code.claude.com/docs/en/agent-sdk/overview)
- Packages and changelogs: `anthropics/claude-agent-sdk-python` and `anthropics/claude-agent-sdk-typescript` (npm `@anthropic-ai/claude-agent-sdk`). Use is governed by Anthropic's Commercial Terms, not an OSI licence. Third-party products may not offer claude.ai login or subscription rate limits, so they must use API-key auth. — [Agent SDK overview](https://code.claude.com/docs/en/agent-sdk/overview)
- Permission modes: `default`, `dontAsk` (any call that would prompt is denied; the docs recommend it for headless agents), `acceptEdits`, `bypassPermissions`, `plan`, `auto`. From Claude Code v2.1.302, an SDK app starts in `default` mode unless told otherwise. — [Permissions](https://code.claude.com/docs/en/agent-sdk/permissions.md)
- Deny rules (`disallowed_tools`) are checked before the permission mode, so they still apply in `bypassPermissions` mode and even when a hook returned allow. `disallowed_tools=["Bash"]` removes the tool entirely. — [Permissions](https://code.claude.com/docs/en/agent-sdk/permissions.md)
- `Read(path)` and `Edit(path)` rules take path patterns: `//abs/path` for absolute paths, `/path` for paths relative to the working directory. **Caveat:** a deny rule only stops Claude's own file tools. "A script that Claude runs and that opens files itself can still write" there. To cover shell commands too, turn on Bash sandboxing and use the sandbox `denyWrite` setting. — [Permissions](https://code.claude.com/docs/en/agent-sdk/permissions.md)
- `allowed_tools` does **not** restrict `bypassPermissions`: tools that aren't listed are still approved in that mode. A `PreToolUse` hook runs for every call and can deny even in bypass mode. — [Permissions](https://code.claude.com/docs/en/agent-sdk/permissions.md)
- Cost: the result message carries `total_cost_usd`, cumulative `usage`, and `modelUsage` / `model_usage` (per-model tokens and `costUSD`, subagents included). Per-step `output_tokens` is only a placeholder, so read output tokens from the result. Cost fields are **client-side estimates** from a bundled price table, and the docs say not to bill from them. The `costBasis` field is `unknown` when a model ID isn't in that table. — [Cost tracking](https://code.claude.com/docs/en/agent-sdk/cost-tracking.md)
- Hard spend cap: `max_budget_usd` / `maxBudgetUsd` per call. It ends the run with result subtype `error_max_budget_usd`. — [Cost tracking](https://code.claude.com/docs/en/agent-sdk/cost-tracking.md)
- Custom endpoint: `ANTHROPIC_BASE_URL` points Claude Code at a gateway, and any gateway that speaks a supported API format works. Anthropic "doesn't support routing Claude Code to non-Claude models through any gateway". — [LLM gateways](https://code.claude.com/docs/en/llm-gateway.md)

**OpenAI Codex CLI `codex exec` / Codex SDK** [verified, except where marked]
- `codex exec "<prompt>"` runs without the TUI. The final message goes to stdout. `--json` turns stdout into JSONL events (`thread.started`, `turn.started`, `turn.completed`, `turn.failed`, `item.*`, `error`). `--output-schema <file>` forces the final answer to match a JSON Schema. `-o` writes the last message to a file. `--ephemeral` stops session files being saved. — [Codex non-interactive mode](https://learn.chatgpt.com/docs/non-interactive-mode) (redirected from developers.openai.com/codex/noninteractive)
- The `turn.completed` event includes `usage` with `input_tokens`, `cached_input_tokens`, `output_tokens` and `reasoning_output_tokens`. These are token counts, not USD, so you price them yourself. — [Codex non-interactive mode](https://learn.chatgpt.com/docs/non-interactive-mode)
- The sandbox is **read-only by default**. `--sandbox workspace-write` allows writes, and `danger-full-access` is for controlled environments only. `--full-auto` is no longer supported. Use `--sandbox workspace-write` or `--approve-for-me` instead. `--add-dir` adds workspace roots. — [Codex non-interactive mode](https://learn.chatgpt.com/docs/non-interactive-mode)
- Auth: set `CODEX_API_KEY` inline per run. It works with `codex exec`, `codex review` and the TypeScript SDK. The docs warn against putting it in a job-level variable in workflows that run repository code. — [Codex non-interactive mode](https://learn.chatgpt.com/docs/non-interactive-mode)
- Custom providers: define `[model_providers.<id>]` with `base_url`, `env_key` (and `wire_api`) in `~/.codex/config.toml`, then set `model_provider`. `openai`, `ollama` and `lmstudio` are reserved IDs. To change the built-in OpenAI provider's URL, use the top-level `openai_base_url`. Project-level config cannot override the provider. — [search-snippet] [Codex advanced config](https://developers.openai.com/codex/config-advanced); [LiteLLM Codex setup](https://docs.litellm.ai/docs/proxy/client_setup/codex_cli); [HF example](https://huggingface.co/docs/inference-providers/integrations/codex)

**OpenHands** [search-snippet]
- The OpenHands Software Agent SDK is MIT-licensed, and it is the core of OpenHands V1. It includes a REST and WebSocket Agent Server. Its paper was accepted at MLSys 2026. — [GitHub OpenHands/software-agent-sdk](https://github.com/OpenHands/software-agent-sdk); [arXiv 2511.03690](https://arxiv.org/abs/2511.03690v1); [MLSys 2026](https://mlsys.org/virtual/2026/oral/3749)
- CLI headless mode is meant for CI and scripting. It always runs in always-approve mode, and `--json` gives JSONL output. — [OpenHands CLI headless docs](https://docs.openhands.dev/openhands/usage/cli/headless)
- A blog claims a KVM sandbox arrived in v1.7.0 (2026-05-01). This is unverified. — [dev.to (unofficial)](https://dev.to/pickuma/openhands-review-the-open-source-autonomous-coding-agent-in-2026-5gcj)

**Aider** [verified]
- `aider --message "..."` (or `--message-file`) handles one instruction and then exits. Other useful flags are `--yes`, `--no-auto-commits`, `--dry-run` and `--commit`. There is a Python API (`Coder.create(main_model=..., fnames=...)`, `coder.run(...)`), but it is "not officially supported or documented". — [Aider scripting](https://aider.chat/docs/scripting.html)
- The scripting page doesn't cover cost reporting or base-URL settings. Third-party sources say any OpenAI-compatible endpoint works. — [search-snippet] [dev.to comparison](https://dev.to/jovan_chan_9500711396d4e6/open-source-coding-agents-2026-which-one-to-run-5g14)

**mini-swe-agent (SWE-agent team)** [search-snippet]
- It is a bash-only agent, so it works with any LLM and needs no tool-calling. It reaches models through LiteLLM and OpenRouter, has a `mini` CLI and has reached v2 (2.3.0 is on PyPI). — [GitHub SWE-agent/mini-swe-agent](https://github.com/SWE-agent/mini-swe-agent); [PyPI](https://pypi.org/project/mini-swe-agent/); [LiteLLM project page](https://docs.litellm.ai/docs/projects/mini-swe-agent.md)

**opencode, Goose, Cline CLI** [search-snippet / unverified]
- opencode reads its config from `~/.config/opencode/opencode.json` and lets you configure custom providers. — [Mittwald CLI agents guide](https://developer.mittwald.de/docs/v2/agentic-integration/cli-agents/)
- Goose is an open-source CLI and desktop agent built on extensions. I found no detail this session on its headless flags or base-URL settings. — [dev.to comparison](https://dev.to/jovan_chan_9500711396d4e6/open-source-coding-agents-2026-which-one-to-run-5g14)

### Inferences
- **Hiding checks:** permission deny rules are not a security boundary. The Claude docs say so for writes. Bash `cat` can read a file that a `Read(...)` deny rule protects unless the Bash sandbox also blocks it. The reliable design is to **never put the checks in the builder's workspace**. Keep them in a separate private repo or directory. Mount them only in the evaluate stage, and run them from harness code rather than from inside an agent. The builder's container or worktree simply doesn't contain them. Deny rules plus Codex's read-only or workspace-write sandbox are a second layer.
- **Ledger fit:** Claude SDK gives tokens plus estimated USD per run directly. Codex gives tokens only, so multiply by a price table or take cost from LiteLLM. For any harness behind a LiteLLM proxy, the proxy's cost is the single source of truth (see section 2).
- **Env var mapping for the container phase:** `SIMHOURS_MODEL_ANTHROPIC_BASE_URL` maps to `ANTHROPIC_BASE_URL` (Claude SDK). `SIMHOURS_MODEL_OPENAI_BASE_URL` maps to Codex `openai_base_url` or a `model_providers` entry, and to LiteLLM, Aider and mini-swe-agent. `SIMHOURS_MODEL_API_KEY` maps to `ANTHROPIC_API_KEY` / `CODEX_API_KEY` / `OPENAI_API_KEY`. `SIMHOURS_BUDGET_USD` maps to `max_budget_usd` per call plus a harness-level running total.
- Free tiers will mostly be non-Claude models. That makes the Claude SDK unsuitable as the *only* harness: Anthropic does not support non-Claude models through it. A LiteLLM-native agent (mini-swe-agent or Aider) is the natural free-tier implementer.

### Gaps
- I could not confirm current version numbers for the Claude Agent SDK (Python and TS), Codex CLI, opencode, Goose or Cline CLI. Check the GitHub releases pages.
- I didn't fetch details of the Codex TypeScript SDK API (`@openai/codex-sdk`, thread / run objects) this session. [unverified / prior knowledge: it exists and wraps `codex exec` JSONL]
- I didn't verify opencode's `opencode run` non-interactive flags, Goose's `goose run` recipes, or Cline CLI headless mode. [unverified / prior knowledge: opencode is MIT (sst/opencode); Goose is Apache-2.0 (block/goose); Cline is Apache-2.0]
- I didn't verify Aider's `--read` (read-only files) flag or its cost output. [prior knowledge: Aider prints tokens and cost per message, using LiteLLM pricing]

---

## 2. Model routing and cost tracking

### Takeaway
A LiteLLM proxy in front of every harness puts all providers behind one OpenAI- and Anthropic-compatible endpoint. It returns the USD cost per call in the `x-litellm-response-cost` header, writes per-request spend logs, and enforces hard budgets. OpenRouter and Gemini free tiers have tight per-day caps (OpenRouter: about 50 requests a day without credits), so a whole stage loop on free models must be frugal.

### Cited Findings
- The LiteLLM proxy returns `x-litellm-response-cost` (USD for that call) and `x-litellm-key-spend` (running total for the key). Component headers (input, cache read, cache creation, output, tool usage) add up to the total. — [LiteLLM response headers](https://docs.litellm.ai/docs/proxy/response_headers); [Spend tracking](https://docs.litellm.ai/docs/proxy/cost_tracking)
- Per-request spend (cost, model, tokens, metadata, request id) is stored in `LiteLLM_SpendLogs`, which needs Postgres. `x-litellm-call-id` is the key for matching requests to the logs. — [Pass-through cost tracking](https://docs.litellm.ai/docs/proxy/pass_through_cost_tracking); [Cursor forum (community)](https://forum.cursor.com/t/litellm-proxy-cost-per-request-tracker/158080)
- **Caveat:** a community report says the cost header is missing in streaming mode, because headers are sent before the cost is known (GitHub issue #12689; current status unverified). Agents usually stream, so read cost from spend logs or callbacks (`response_cost`) instead. — [Cursor forum](https://forum.cursor.com/t/litellm-proxy-cost-per-request-tracker/158080)
- Budgets: hard limits, soft-budget alerts, and `max_budget` / `budget_duration` set per key, user or team. — [search-snippet] [Mintlify mirror of LiteLLM docs](https://www.mintlify.com/BerriAI/litellm/proxy/budget-alerts)
- Known issue: custom per-token pricing on fine-tuned models can log `response_cost` = 0. — [GitHub issue #13790](https://github.com/BerriAI/litellm/issues/13790)
- LiteLLM has setup guides for Codex CLI as a client. — [LiteLLM Codex CLI](https://docs.litellm.ai/docs/proxy/client_setup/codex_cli)
- OpenRouter free (`:free`) models allow 20 requests/minute and **50 requests/day** with no credits, or 1,000/day after buying at least $10 of credits. The counter resets at midnight UTC. OpenRouter's own limits page showed template placeholders instead of numbers. The pricing page lists "50 requests/day" for the free plan. — [OpenRouter pricing](https://openrouter.ai/pricing); [OpenRouter limits](https://openrouter.ai/docs/api-reference/limits); [TrueFoundry (3rd-party)](https://www.truefoundry.com/blog/openrouter-rate-limits-your-free-tier-depends-on-what-youve-already-paid)
- Gemini API free tier: no spend limit, but RPM / TPM / RPD limits vary by model and are tighter for preview models. RPD resets at midnight Pacific time. The pricing page lists a paid price change from 1 Jan 2027. I didn't retrieve exact free RPM/RPD numbers. — [Gemini rate limits](https://ai.google.dev/gemini-api/docs/rate-limits)

### Inferences
- **Ledger pattern:** the harness sets a LiteLLM `metadata` / tag (`product`, `stage`, `run_id`) on each request, or issues a virtual key per run. After the stage it sums spend from LiteLLM, or from the agent's own report (Claude `total_cost_usd`, Codex `usage` times price). It then writes one ledger row. Store both the agent-reported and the proxy-reported cost, and flag any difference.
- In the container phase, `SIMHOURS_MODEL_*_BASE_URL` is probably already a gateway. The harness should work with **no** local LiteLLM, falling back to agent-reported tokens times a local price table, and enforce `SIMHOURS_BUDGET_USD` itself.
- At 50 OpenRouter requests a day, one agentic implement stage (often 30–100 model calls) could use up the day. Mix Gemini free, Groq free and OpenRouter `:free`, or put in $10 to get 1,000 requests a day.

### Gaps
- Groq free-tier limits weren't checked this session.
- I didn't confirm whether the LiteLLM streaming cost-header issue #12689 is fixed.
- LiteLLM's licence (core MIT, with an "enterprise" directory under a separate licence) is from prior knowledge, not re-checked.

---

## 3. Workflow orchestration for the stage loop

### Takeaway
For a 4-day build, a plain Python asyncio state machine with a SQLite or JSONL ledger is enough, and the easiest to get right. Heavyweight engines (Temporal, Prefect, Inngest) add infrastructure without solving the hard parts. LangGraph is the only framework worth thinking about, and only if you want checkpoint/resume built in.

### Cited Findings
- I fetched no orchestration docs this session (I prioritised the agent and repo-automation sources).
- StrongDM's Attractor spec describes a pipeline harness for non-interactive agent runs. Community implementations (for example Kilroy) express pipelines as Graphviz DOT graphs. This is evidence that a simple declarative stage graph plus a small runner is a common pattern. — [strongdm/attractor README](https://raw.githubusercontent.com/strongdm/attractor/main/README.md); [Kilroy](https://github.com/danshapiro/kilroy)

### Inferences
- Stages are short sequential subprocess or SDK calls with a checkpoint between them. A `dict` of stage, then next stage, then gate, plus "resume from last ledger row", covers it. Temporal (MIT, needs a server), Prefect (Apache-2.0, server or cloud), and Inngest (needs its dev server or cloud) all add a runtime dependency that complicates the single-container requirement. LangGraph (MIT) adds checkpointers and graph visualisation but pulls in the LangChain ecosystem. [Licences: unverified / prior knowledge]

### Gaps
- I didn't verify current versions or licence changes for LangGraph, Temporal, Prefect or Inngest as of Dec 2026.

---

## 4. Repo and issue automation under a bot identity

### Takeaway
A GitHub App is the right bot identity. It authenticates with a JWT, swaps it for a 1-hour installation token that can be narrowed to specific repos and permissions, and its API actions are attributed to the app. Git pushes use `x-access-token:<token>` over HTTPS. Commit-to-issue linking is done with commit message trailers and closing keywords. A local Gitea or Forgejo is a fallback if the remote is just a git URL from an env var.

### Cited Findings
- Installation token flow: create a JWT signed with the app's private key, find the installation ID (`GET /repos/{owner}/{repo}/installation` or webhook payload), then `POST /app/installations/{id}/access_tokens` with `Authorization: Bearer <JWT>`. — [GitHub Docs: authenticating as an installation](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/authenticating-as-a-github-app-installation)
- The token **expires after 1 hour**. Octokit.js refreshes it automatically. It can be narrowed with `repositories` / `repository_ids` (up to 500) and a `permissions` object. It can never exceed the installation's grant. — [same](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/authenticating-as-a-github-app-installation)
- Git over HTTPS needs the "Contents" permission. Clone or push with `https://x-access-token:TOKEN@github.com/owner/repo.git`. API requests made by an installation "are attributed to the app". — [same](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/authenticating-as-a-github-app-installation)

### Inferences
- **Per-product repo creation:** a GitHub App can create repos through `POST /orgs/{org}/repos` when it is installed on an **organisation** with Administration: write. On a personal account, an installation token can't create repos (prior knowledge, unverified). So create a free org for the factory, or pre-create repos. New repos must also be in the installation's repo selection: choose "All repositories", or the token can't reach them.
- **Libraries:** Python: PyGithub (`GithubIntegration` / `Auth.AppAuth`) or `githubkit`. Node: `@octokit/app` / `@octokit/auth-app`. CLI: `GH_TOKEN=<installation token> gh issue create ...` works for issues. [unverified / prior knowledge]
- **Commit identity:** to show commits as the bot, set author/committer to `<app-slug>[bot]` with email `<bot-user-id>+<app-slug>[bot]@users.noreply.github.com` (prior knowledge, unverified). The pusher then *is* the app token.
- **Trailers:** use git's standard trailer format at the end of the message, e.g. `Refs: #12` / `Fixes #12` (GitHub closing keyword), `Harness-Run: run_2026-12-15_0007`, `Stage: implement`, `Model: ...`. Check them with `git interpret-trailers --parse`. Your own trailer keys are allowed. [unverified / prior knowledge]
- **Hidden checks:** keep evaluator checks in a separate **private repo** that the builder's token or workspace never sees. Use a second, narrowed installation token (`repositories=[checks-repo]`) used only by the evaluate stage.
- **Local remote fallback:** Gitea or Forgejo (both self-hostable as a single binary or Docker image, MIT / GPL-3.0-or-later respectively per prior knowledge) give issues plus a token API. Forgejo/Gitea API tokens per bot user stand in for the GitHub App identity. In the container phase the "git remote given by env var" may be a plain URL with credentials. The harness should treat the issue tracker as a pluggable adapter (GitHub / Gitea / local-file).

### Gaps
- I didn't confirm the repo-creation permission for GitHub Apps on personal accounts versus orgs, or the exact bot commit-email format.
- Gitea and Forgejo current versions and licences weren't verified.

---

## 5. Spec-driven tooling for the "mold"

### Takeaway
GitHub spec-kit gives a reusable, agent-agnostic file layout and command sequence: constitution, specify, clarify, plan, tasks, implement. It maps almost directly onto the harness's discovery, mold, plan, implement stages. Borrow its templates and structure rather than running it wholesale.

### Cited Findings
- spec-kit's `specify` CLI installs with uv or pipx from the GitHub repo, pinned to a release tag. It has `specify self upgrade` and `specify self check`. — [spec-kit upgrade guide](https://github.github.com/spec-kit/upgrade.html)
- Core slash commands: `constitution`, `specify`, `clarify`, `plan`, `checklist`, `tasks`, `analyze`, `implement`, `converge`. The constitution lives at `.specify/memory/constitution.md` and is read live by plan, tasks and analyze. Specs go under numbered feature folders such as `specs/001-…/`. — [spec-kit reference overview](https://github.github.com/spec-kit/reference/overview.html); [Microsoft Learn module](https://learn.microsoft.com/en-us/training/modules/spec-driven-development-github-spec-kit-enterprise-developers/3-examine-github-spec-kit)
- spec-kit was introduced publicly in September 2025. — [Microsoft developer blog](https://developer.microsoft.com/blog/spec-driven-development-spec-kit/)

### Inferences
- The "mold" could be a spec-kit-shaped folder: `constitution.md` (non-negotiables), `spec.md` (user stories plus acceptance criteria from discovery Q&A), `plan.md`, `tasks.md` (each task becomes a GitHub issue). spec-kit's `clarify` step is a ready-made pattern for discovery questions.
- Acceptance criteria in the mold should be written so the hidden evaluator can turn them into tests. The builder sees the criteria but not the test code.

### Gaps
- Not researched this session: Kiro (AWS's spec-driven IDE: requirements.md / design.md / tasks.md, EARS notation), Tessl (spec-as-source framework/registry), BMAD-METHOD (MIT, multi-persona agile agent prompts). All are from prior knowledge and need verifying. spec-kit's exact latest release tag wasn't confirmed (a fork cites v0.12.x as an example format).

---

## 6. Existing "software factory" projects worth crediting or reusing

### Takeaway
StrongDM's Attractor is the best-known open "software factory" design. It is a set of natural-language specs (Apache-2.0 per secondary sources) for a pipeline runner, a coding-agent loop and a unified LLM client, not running code. Its "scenarios kept away from the builder" idea matches this harness's hidden-checks requirement. Community implementations exist to borrow from.

### Cited Findings
- `strongdm/attractor` contains three NLSpecs: `attractor-spec.md`, `coding-agent-loop-spec.md`, `unified-llm-spec.md`. You give a coding agent the repo URL and tell it to implement Attractor. — [Attractor README](https://raw.githubusercontent.com/strongdm/attractor/main/README.md)
- The README doesn't state a licence. A search summary says the specs are Apache-2.0. — [search-snippet] [StrongDM factory product page](https://factory.strongdm.ai/products/attractor); conflict noted with [README](https://raw.githubusercontent.com/strongdm/attractor/main/README.md)
- In Feb 2026 StrongDM described a non-interactive Software Factory with the charter that code is not written or reviewed by humans. Agents converge against scenarios. — [Simon Willison, 7 Feb 2026](https://simonwillison.net/2026/Feb/7/software-factory/); [factory.strongdm.ai](https://factory.strongdm.ai/products)
- Community implementations: Kilroy (local-first CLI that turns English requirements into an Attractor pipeline in Graphviz DOT), obra/attractor, mhingston/factorial. — [Kilroy](https://github.com/danshapiro/kilroy); [obra/attractor](https://github.com/obra/attractor); [factorial](https://github.com/mhingston/factorial)

### Inferences
- Credit Attractor for the stage-graph and holdout-scenario ideas. The harness's "checks kept where builder agents can't read them" is the same idea as StrongDM's scenarios held outside the codebase (based on the Willison write-up).
- The "Ralph loop" (Geoffrey Huntley's `while :; do cat PROMPT.md | claude -p; done` pattern) is a minimal fresh-context loop worth citing as the simplest form of the implement stage. [unverified / prior knowledge; source ghuntley.com/ralph not fetched]

### Gaps
- I didn't read the Attractor spec bodies (DOT node types, gates, checkpoints), so I can't confirm specific mechanisms.
- I found nothing this session on an official "OpenAI harness examples" repo. The Claude Agent SDK demos repo exists ([anthropics/claude-agent-sdk-demos](https://github.com/anthropics/claude-agent-sdk-demos), linked from the SDK overview).

---

## Implications for our harness

**Recommended minimal stack (4-day build)**
1. **Orchestrator:** plain Python 3.12 + asyncio. A stage table (`discover → mold → analyse → plan → implement → evaluate`, with retry edges). The ledger is SQLite (or append-only JSONL) with columns `product, stage, run_id, harness, model, input_tokens, output_tokens, cost_usd, cost_source, started_at, duration_s, outcome, commit_sha, issue_no`. It needs no server, so it fits the container requirement.
2. **Harness adapters:** one interface, `run(stage, workdir, prompt, model, budget) -> {outcome, tokens, cost, transcript}`.
   - `claude_sdk` adapter (`claude-agent-sdk` Python): `permission_mode="dontAsk"` or `acceptEdits`, an explicit `allowed_tools`, `disallowed_tools` for anything outside the workdir, `max_budget_usd`, and the ledger reads `ResultMessage.total_cost_usd` / `model_usage`. `ANTHROPIC_BASE_URL` comes from `SIMHOURS_MODEL_ANTHROPIC_BASE_URL`.
   - `codex_exec` adapter: subprocess `codex exec --json --sandbox workspace-write --output-schema …`. Parse `turn.completed.usage` and multiply by a price table. Provider `base_url` comes from `SIMHOURS_MODEL_OPENAI_BASE_URL`.
   - `mini_swe` or `aider` adapter for free-tier models through LiteLLM (cheap analyse/plan stages, or the free-tier implementer).
3. **Model routing:** LiteLLM (SDK or proxy) with a small routing table per stage: cheap or free model for analyse and plan, the strongest available for implement, a different model family for evaluate to avoid self-grading. Read the per-call cost from LiteLLM. Enforce `SIMHOURS_BUDGET_USD` as a harness-level running total that blocks the next stage.
4. **Bot identity:** a GitHub App installed on a dedicated free org with Contents, Issues and Administration (write) permissions. PyGithub/githubkit creates the repo and issues (one per mold task). The harness, not the agent, makes the commits, with trailers `Refs: #N`, `Harness-Run: <run_id>`, `Stage: <stage>`. Push with `x-access-token`. In the container phase, push to the env-var remote instead. Keep the tracker behind an adapter.
5. **Hidden checks:** a separate private `checks` repo or directory, never mounted in builder workdirs. The evaluate stage copies the built repo into a fresh temp dir, adds the checks, runs them from harness code and records pass/fail in the ledger. Deny rules and Codex's sandbox are defence in depth, not the main control.
6. **Mold:** spec-kit-shaped markdown (`constitution.md`, `spec.md` with numbered acceptance criteria, `plan.md`, `tasks.md`). Discovery Q&A follows spec-kit's `clarify` pattern.

**Why:** every piece is a library or CLI that runs in one container, and nothing needs a separate server. Cost data comes from two independent places (agent-reported and gateway-reported). The checks are hidden by putting them somewhere else, not by trusting the agent to obey a rule.

**Fallback stack (if Claude/Codex access or quotas fail):** use only LiteLLM. mini-swe-agent (or Aider `--message`) is the only coding harness, running on OpenRouter `:free`, Gemini free or Groq models through one OpenAI-compatible base URL. Cost is LiteLLM `response_cost` (zero on free tiers, so log tokens). The remote is a local Forgejo/Gitea in Docker (or a bare git repo plus a JSON "issues" file) if GitHub App setup blocks you. Expect free-tier daily caps (about 50 requests/day on OpenRouter without credits) to be the real limit, so cache discovery and plan outputs and keep implement loops short.

**Open risks to check on day 1:** (a) whether the `SIMHOURS_*` endpoints are Anthropic-format, OpenAI-format or both, and whether they serve Claude models (the Claude SDK needs Claude models); (b) GitHub App repo creation on an org versus a personal account; (c) the LiteLLM streaming cost-header gap; (d) current versions of each CLI.
