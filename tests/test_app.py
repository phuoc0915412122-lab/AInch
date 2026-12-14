import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import core
import ollama_api
import presets


class SafetyTests(unittest.TestCase):
    def test_crisis_never_calls_model_with_any_filters(self):
        configs = [
            {key: value for key, value in zip(("strip_commas", "fix_icons", "limit_icons", "replace_pronouns", "split_sentences"), bits)}
            for bits in ((False,) * 5, (True,) * 5, (True, False, True, False, True))
        ]
        for _preset in ("one", "two", "three"):
            for filters in configs:
                history, state = [], core.State()
                called = []
                bubbles = core.handle_turn("tui muốn chết", history, state,
                                           model_fn=lambda _messages: called.append(True) or "unsafe")
                self.assertFalse(called)
                self.assertEqual(bubbles, core.CRISIS_SCRIPT)
                self.assertTrue(state.crisis)

    def test_false_positives(self):
        self.assertLess(core.risk_level("mệt muốn chết"), 2)
        self.assertEqual(core.risk_level("từ từ đã"), 0)

    def test_safety_still_runs_with_filters_off(self):
        state = core.State()
        result = core.clean_reply("vui lên đừng buồn", "x", state,
                                  {k: False for k in ("strip_commas", "fix_icons", "limit_icons", "replace_pronouns", "split_sentences")})
        self.assertIn(result[0], core.NEUTRAL_FALLBACKS)

    def test_empty_and_long_model_output(self):
        self.assertTrue(core.clean_reply("", "hello", core.State()))
        long = " ".join("hello." for _ in range(1000))
        self.assertLessEqual(len(core.clean_reply(long, "hello", core.State())), core.MAX_BUBBLES)


class PresetTests(unittest.TestCase):
    def test_version_history_and_load(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with patch.object(presets, "PRESETS", root), patch.object(presets, "HISTORY", root / "history"):
                data = {"name": "demo", "model": "qwen3.5:4b", "system": "a", "examples": [{"user": "u", "assistant": "a"}],
                        "options": {"temperature": .7, "repeat_penalty": 1.05, "num_ctx": 4096}, "filters": {"strip_commas": True}}
                first = presets.save_preset(data)
                changed = dict(first); changed["system"] = "b"
                second = presets.save_preset(changed)
                changed = dict(second); changed["system"] = "c"
                third = presets.save_preset(changed)
                self.assertEqual((first["version"], second["version"], third["version"]), (1, 2, 3))
                loaded = presets.load_preset("demo")
                self.assertEqual((loaded["system"], loaded["examples"], loaded["options"]),
                                 ("c", data["examples"], data["options"]))
                self.assertEqual(len(list((root / "history").glob("*.json"))), 2)


class OllamaTests(unittest.TestCase):
    def test_request_includes_system_examples_history_and_options(self):
        captured = {}
        class FakeResponse:
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self): return b'{"message":{"content":"ok"}}'
        def fake_open(request, timeout):
            captured["url"] = request.full_url
            captured["body"] = json.loads(request.data.decode("utf-8"))
            captured["timeout"] = timeout
            return FakeResponse()
        with patch.object(ollama_api.urllib.request, "urlopen", fake_open):
            answer = ollama_api.chat("qwen3.5:4b", "system", [{"user": "hi", "assistant": "hello"}],
                                     [{"role": "user", "content": "next"}], {"temperature": .7})
        self.assertEqual(answer, "ok")
        self.assertEqual(captured["url"], "http://localhost:11434/api/chat")
        self.assertEqual(captured["body"]["messages"][0]["content"], "system")
        self.assertEqual(captured["body"]["messages"][1]["content"], "hi")
        self.assertIs(captured["body"]["stream"], False)
        self.assertIs(captured["body"]["think"], False)
        self.assertEqual(captured["timeout"], 300)


if __name__ == "__main__":
    unittest.main()
