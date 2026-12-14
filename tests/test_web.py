import unittest
import threading
import urllib.request
from unittest.mock import Mock, patch
from http.server import ThreadingHTTPServer

import core
import ollama_api
import web_app


class LocalWebSafetyTests(unittest.TestCase):
    def setUp(self):
        web_app.SESSIONS.clear()

    def test_dangerous_message_never_reaches_ollama(self):
        handler = object.__new__(web_app.LocalHandler)
        handler._json = Mock()
        config = web_app.default_config()
        with patch.object(ollama_api, "chat") as model:
            handler.chat({"session_id": "a" * 32, "text": "tui muốn chết", "config": config})
        model.assert_not_called()
        response = handler._json.call_args.args[1]
        self.assertEqual(response["risk"], 2)
        self.assertEqual(response["bubbles"], core.CRISIS_SCRIPT)

    def test_expected_false_positives_remain_non_crisis(self):
        data = web_app.read_safety()
        self.assertLess(web_app.risk_level("mệt muốn chết", data), 2)
        self.assertEqual(web_app.risk_level("từ từ đã", data), 0)

    def test_filters_cannot_disable_safety_detector(self):
        handler = object.__new__(web_app.LocalHandler)
        handler._json = Mock()
        config = web_app.default_config()
        for key in ("strip_commas", "fix_icons", "limit_icons", "replace_pronouns", "split_sentences"):
            config["filters"][key] = False
        with patch.object(ollama_api, "chat") as model:
            handler.chat({"session_id": "b" * 32, "text": "tui muốn chết", "config": config})
        model.assert_not_called()
        self.assertTrue(handler._json.call_args.args[1]["bubbles"])

    def test_config_validation_keeps_multiline_examples(self):
        config = web_app.default_config()
        config["examples"] = [{"user": "xin chào", "assistant": "dòng một\ndòng hai"}]
        result = web_app.validate_config(config)
        self.assertEqual(result["examples"][0]["assistant"], "dòng một\ndòng hai")


class LocalWebHttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        web_app.STARTUP_STATUS = "kiểm tra"
        cls.server = ThreadingHTTPServer(("localhost", 0), web_app.LocalHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = "http://localhost:" + str(cls.server.server_port)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def test_homepage_and_local_preset_endpoint(self):
        with urllib.request.urlopen(self.base + "/", timeout=3) as response:
            page = response.read().decode("utf-8")
            self.assertEqual(response.status, 200)
        self.assertIn("Bạn Bạn Chat", page)
        with urllib.request.urlopen(self.base + "/api/presets/giong-ban-than", timeout=3) as response:
            import json
            data = json.loads(response.read().decode("utf-8"))
        self.assertEqual(data["name"], "giong-ban-than")

    def test_only_one_server_can_bind_to_same_port(self):
        first = web_app.LocalHTTPServer(("localhost", 0), web_app.LocalHandler)
        try:
            host, port = first.server_address[:2]
            with self.assertRaises(OSError):
                web_app.LocalHTTPServer((host, port), web_app.LocalHandler)
        finally:
            first.server_close()


if __name__ == "__main__":
    unittest.main()
