# Agents

FortBench ships nine adapter classes (`fortbench/adapters.py`):

- **Codex** -- cloud (gpt-5.4 family) and local profiles (`-p local` via
  llama.cpp Responses API). Used for both cloud baselines and most
  local rows.
- **Claude** -- cloud, Anthropic models. The Haiku row in the 20-task
  cloud comparison runs through this adapter.
- **OpenCode** -- local, open-weight models via llama.cpp.
- **Qwen Code** -- local, Qwen Code CLI.
- **Vibe** -- local, Mistral Vibe CLI for Devstral models.
- **aider** -- local or cloud.
- **Hackl** -- the [Hackl](https://github.com/computor-org/hackl) CLI in agent
  mode (sandboxed commands, auto-approved with `--yes`); local rows use the
  proxy endpoint, cloud rows Hackl's Codex backend.
- **pi** -- the pi coding agent in print mode; local rows get a one-provider
  `models.json`, cloud rows use pi's OpenAI login.
- **mini** -- mini-swe-agent, bash only, LiteLLM against the proxy.

Every task names its upstream pull request, so an agent with network access can
fetch the fix (Codex did, with `curl`). Every local row therefore runs behind
`fortbench/netjail.py`: the agent and every command it starts may open TCP
connections only to the proxy port. Linux enforces this with Landlock (kernel
6.7 or later), macOS with Seatbelt, and a host with neither does not run the
row. Hackl's `HACKL_SANDBOX_NETWORK=0` and Codex's `network_access=false` stay
on as a second layer.

`suites/harnesses/` holds one suite per harness and model, and
`scripts/run-harness-matrix.sh smoke|full OUTPUT_DIR` runs them side by side so
all harnesses share an endpoint under the same load.

The 20-task corpus comparisons in the published matrix exercise
**Codex**, **Claude**, and **OpenCode**; the other three remain
available but are not part of the current published matrix.

Local serving uses the [krystophny/llama.cpp](https://github.com/krystophny/llama.cpp)
fork with Responses API compliance fixes
([PR #21174](https://github.com/ggml-org/llama.cpp/pull/21174)).
