from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from fortbench.adapters import AgentResponse, HacklAdapter, MiniSweAgentAdapter, PiAdapter, build_adapter
from fortbench.core import load_suite


def _ok(*_args, **_kwargs) -> AgentResponse:
    return AgentResponse(ok=True, command=[], returncode=0, stdout="done", stderr="", duration_seconds=0.1, text="done")


LOCAL_ROW = {"provider_class": "local", "model": "flash", "local_served_model_name": "flash"}
CLOUD_ROW = {"provider_class": "cloud", "model": "gpt-6-luna"}


@patch("fortbench.adapters.collect_proxy_log", return_value={"request_count": 1})
@patch("fortbench.adapters.snapshot_proxy_log", return_value=None)
@patch("fortbench.adapters._run_command", side_effect=_ok)
class HarnessAdapterTests(unittest.TestCase):
    def stage(self, adapter, row):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "workspace").mkdir()
            adapter.stage(1, "fix it", root / "workspace", root / "run", row, 10)
            return root

    def test_hackl_local_row_talks_to_the_proxy_with_a_fresh_config(self, run: MagicMock, *_mocks) -> None:
        self.stage(HacklAdapter(), LOCAL_ROW)
        command, env = run.call_args.args[0], run.call_args.kwargs["env"]
        self.assertIn("--yes", command)
        self.assertEqual(command[command.index("--mode") + 1], "agent")
        self.assertEqual(command[command.index("--model") + 1], "flash")
        self.assertTrue(command[command.index("--endpoint") + 1].startswith("http://127.0.0.1:"))
        self.assertTrue(env["XDG_CONFIG_HOME"].startswith(env["HOME"]))
        self.assertEqual(command[-1], "fix it")

    def test_local_agents_run_behind_the_network_jail(self, run: MagicMock, *_mocks) -> None:
        for adapter in (HacklAdapter(), PiAdapter(), MiniSweAgentAdapter()):
            self.stage(adapter, LOCAL_ROW)
            command = run.call_args.args[0]
            self.assertTrue(command[2].endswith("netjail.py"), command[:4])
            self.assertTrue(command[4].endswith(".agent-tmp"), command[:6])
            self.assertEqual(command[5], "--")
        self.stage(HacklAdapter(), CLOUD_ROW)
        self.assertFalse(any(part.endswith("netjail.py") for part in run.call_args.args[0]))

    def test_hackl_cloud_row_uses_the_codex_backend(self, run: MagicMock, *_mocks) -> None:
        self.stage(HacklAdapter(), CLOUD_ROW)
        command, env = run.call_args.args[0], run.call_args.kwargs["env"]
        self.assertIn("--codex", command)
        self.assertEqual(command[command.index("--model") + 1], "gpt-6-luna")
        self.assertTrue(env["CODEX_HOME"].startswith(env["HOME"]))

    def test_pi_local_row_writes_one_provider_for_the_proxy(self, run: MagicMock, *_mocks) -> None:
        self.stage(PiAdapter(), LOCAL_ROW)
        command, env = run.call_args.args[0], run.call_args.kwargs["env"]
        models = json.loads((Path(env["PI_CODING_AGENT_DIR"]) / "models.json").read_text())
        self.assertEqual(list(models["providers"]), ["fortbench"])
        self.assertEqual(command[command.index("--provider") + 1], "fortbench")
        self.assertIn("-p", command)
        self.assertIn("--no-context-files", command)

    def test_pi_cloud_row_names_the_openai_provider(self, run: MagicMock, *_mocks) -> None:
        self.stage(PiAdapter(), CLOUD_ROW)
        command = run.call_args.args[0]
        self.assertEqual(command[command.index("--model") + 1], "openai/gpt-6-luna")

    def test_mini_runs_without_confirmation_against_the_proxy(self, run: MagicMock, *_mocks) -> None:
        self.stage(MiniSweAgentAdapter(), LOCAL_ROW)
        command = run.call_args.args[0]
        self.assertIn("-y", command)
        self.assertIn("--exit-immediately", command)
        self.assertEqual(command[command.index("-m") + 1], "openai/flash")
        self.assertTrue(any(part.startswith("model.model_kwargs.api_base=http://127.0.0.1:") for part in command))

    def test_the_new_adapters_are_registered(self, *_mocks) -> None:
        for name, cls in [("hackl", HacklAdapter), ("pi", PiAdapter), ("mini", MiniSweAgentAdapter)]:
            self.assertIsInstance(build_adapter(name), cls)


class HarnessTextTests(unittest.TestCase):
    def test_final_text_comes_from_the_json_event_streams(self) -> None:
        from fortbench.adapters import _extract_text
        hackl = '{"type":"tool_result","name":"run_command","ok":true}\n{"type":"done","content":"Fixed and tested."}\n'
        self.assertEqual(_extract_text("/usr/bin/hackl", hackl, ""), "Fixed and tested.")
        pi = '{"type":"message_end","message":{"role":"assistant","content":[{"type":"text","text":"All green."}]}}\n'
        self.assertEqual(_extract_text("/x/pi", pi, ""), "All green.")


class HarnessSuiteTests(unittest.TestCase):
    def test_harness_suites_find_the_corpus_and_expand_the_cloud_model(self) -> None:
        root = Path(__file__).resolve().parent.parent
        with patch.dict("os.environ", {"FORTBENCH_CLOUD_MODEL": "gpt-6-luna"}):
            suite, tasks = load_suite(root / "suites" / "harnesses" / "hackl-cloud.yaml")
        self.assertEqual(len(tasks), 20)
        self.assertEqual(suite["rows"][0]["model"], "gpt-6-luna")




class ProxyConfigTests(unittest.TestCase):
    def test_a_row_can_route_responses_through_chat_completions(self) -> None:
        from fortbench.litellm_proxy import _config_yaml
        row = {"local_served_model_name": "flash", "endpoint": "http://h:8090/v1", "upstream_provider": "custom_openai"}
        self.assertIn('model: "custom_openai/flash"', _config_yaml(row))
        self.assertIn('additional_drop_params: ["client_metadata"]', _config_yaml(row))
        self.assertIn('model: "openai/flash"', _config_yaml({**row, "upstream_provider": None}))


if __name__ == "__main__":
    unittest.main()


class ProxyHookTests(unittest.TestCase):
    def test_codex_namespace_tools_reach_chat_servers_as_plain_functions(self) -> None:
        import asyncio
        import os
        from fortbench.litellm_proxy import _callback_source
        namespace = {}
        with patch.dict(os.environ, {"FORTBENCH_LITELLM_LOG": os.devnull}):
            exec(compile(_callback_source(), "fortbench_callback", "exec"), namespace)
        data = {"tools": [{"type": "function", "name": "exec_command"}, {"type": "namespace", "name": "goals", "tools": [{"type": "function", "name": "get_goal"}]}]}
        result = asyncio.run(namespace["FortbenchLogger"]().async_pre_call_hook(None, None, data, "aresponses"))
        self.assertEqual([tool["name"] for tool in result["tools"]], ["exec_command", "get_goal"])
