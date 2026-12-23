"""Integration tests for the NECRO-DOS HTTP + JSON web server."""

from __future__ import annotations

import json
import threading
import unittest
from urllib.request import Request, urlopen

from necro_dos.web_server import create_server


class TestWebServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = create_server(host="127.0.0.1", port=0, seed=7)
        cls.port = cls.server.server_address[1]
        cls.base_url = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def _get(self, path: str) -> tuple[int, str]:
        with urlopen(f"{self.base_url}{path}") as resp:
            return resp.status, resp.read().decode("utf-8")

    def _post_json(self, path: str, payload: dict) -> tuple[int, dict]:
        data = json.dumps(payload).encode("utf-8")
        req = Request(
            f"{self.base_url}{path}",
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(req) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))

    def test_static_assets_served(self) -> None:
        status, html = self._get("/")
        self.assertEqual(status, 200)
        self.assertIn("NECRO-DOS v0.94", html)

        status_css, css = self._get("/static/style.css")
        self.assertEqual(status_css, 200)
        self.assertIn("crt-scanlines", css)

        status_js, js = self._get("/static/app.js")
        self.assertEqual(status_js, 200)
        self.assertIn("SoundEngine", js)

    def test_api_state_exec_tick_complete_and_reset(self) -> None:
        status, state_raw = self._get("/api/state")
        self.assertEqual(status, 200)
        state = json.loads(state_raw)
        self.assertEqual(state["integrity"], 92)
        self.assertEqual(state["active_anchors"], 3)

        _, comp = self._post_json("/api/complete", {"partial": "cat READ"})
        self.assertEqual(comp["matches"], ["README.txt"])

        _, exec_res = self._post_json("/api/exec", {"command": "mail 1"})
        self.assertIn("op04@blacksite07.local", exec_res["output"])
        self.assertTrue(exec_res["state"]["mails"][0]["read"])

        _, tick_res = self._post_json("/api/tick", {})
        self.assertIn("processes", tick_res["state"])

        _, reset_res = self._post_json("/api/reset", {})
        self.assertFalse(reset_res["state"]["mails"][0]["read"])


if __name__ == "__main__":
    unittest.main()
