import unittest
from types import SimpleNamespace
from unittest.mock import patch

import app as jarvis_app


class TestCommandMatching(unittest.TestCase):
    def test_exact_match(self):
        self.assertEqual(jarvis_app.find_best_match("cpu usage", jarvis_app.COMMAND_ALIASES), "cpu")

    def test_substring_with_filler_words(self):
        matched = jarvis_app.find_best_match("hey jarvis please open chrome right now", jarvis_app.COMMAND_ALIASES)
        self.assertEqual(matched, "chrome")

    def test_fuzzy_typo_match(self):
        matched = jarvis_app.find_best_match("systm info", jarvis_app.COMMAND_ALIASES)
        self.assertEqual(matched, "systeminfo")

    def test_empty_and_unknown_input(self):
        self.assertIsNone(jarvis_app.find_best_match("", jarvis_app.COMMAND_ALIASES))
        self.assertIsNone(jarvis_app.find_best_match("quantum flux capacitor", jarvis_app.COMMAND_ALIASES))


class TestFlaskEndpoints(unittest.TestCase):
    def setUp(self):
        self.client = jarvis_app.app.test_client()

    def test_index_route(self):
        with self.client.get("/") as res:
            self.assertEqual(res.status_code, 200)
            self.assertIn(b"Jarvis AI", res.data)

    def test_static_assets_served(self):
        for asset in ("/static/style.css", "/static/script.js"):
            with self.client.get(asset) as res:
                self.assertEqual(res.status_code, 200)

    def test_health_endpoint(self):
        res = self.client.get("/api/health")
        self.assertEqual(res.status_code, 200)
        payload = res.get_json()
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["commands"], len(jarvis_app.COMMAND_ALIASES))

    def test_non_string_and_whitespace_command(self):
        non_str = self.client.post("/api/command", json={"command": 12345})
        self.assertEqual(non_str.status_code, 400)

        padded = self.client.post("/api/command", json={"command": "   HELP   "})
        self.assertEqual(padded.status_code, 200)
        self.assertIn("SYSTEM INFO:", padded.get_json()["response"])

    def test_empty_command_returns_400(self):
        res = self.client.post("/api/command", json={})
        self.assertEqual(res.status_code, 400)
        self.assertIn("Please enter a command", res.get_json()["response"])

    def test_malformed_json_returns_400(self):
        res = self.client.post("/api/command", data="not-json", content_type="application/json")
        self.assertEqual(res.status_code, 400)

    def test_time_command(self):
        res = self.client.post("/api/command", json={"command": "what time is it"})
        self.assertEqual(res.status_code, 200)
        self.assertIn("The current time is", res.get_json()["response"])

    def test_date_command(self):
        res = self.client.post("/api/command", json={"command": "today date"})
        self.assertEqual(res.status_code, 200)
        self.assertIn("Today's date is", res.get_json()["response"])

    @patch("app.platform.processor", return_value="arm64")
    @patch("app.platform.release", return_value="23.0")
    @patch("app.platform.system", return_value="Darwin")
    def test_systeminfo_command_mocked(self, _sys, _rel, _proc):
        res = self.client.post("/api/command", json={"command": "system info"})
        self.assertEqual(res.status_code, 200)
        self.assertIn("System: Darwin 23.0", res.get_json()["response"])

    @patch("app.psutil.cpu_percent", return_value=25.0)
    def test_cpu_command_mocked(self, mock_cpu):
        res = self.client.post("/api/command", json={"command": "cpu usage"})
        self.assertEqual(res.status_code, 200)
        self.assertIn("25.0%", res.get_json()["response"])
        mock_cpu.assert_called_once_with(interval=1)

    @patch("app.psutil.virtual_memory")
    def test_memory_command_mocked(self, mock_mem):
        mock_mem.return_value = SimpleNamespace(
            percent=50.0,
            used=8 * 1024**3,
            total=16 * 1024**3,
        )
        res = self.client.post("/api/command", json={"command": "ram usage"})
        self.assertEqual(res.status_code, 200)
        body = res.get_json()["response"]
        self.assertIn("50.0%", body)
        self.assertIn("8GB / Total: 16GB", body)

    @patch("app.psutil.disk_usage")
    def test_disk_command_mocked(self, mock_disk):
        mock_disk.return_value = SimpleNamespace(
            percent=40.0,
            used=100 * 1024**3,
            total=250 * 1024**3,
        )
        res = self.client.post("/api/command", json={"command": "disk usage"})
        self.assertEqual(res.status_code, 200)
        self.assertIn("40.0%", res.get_json()["response"])

    @patch("app.psutil.sensors_battery")
    def test_battery_command_mocked_and_missing(self, mock_battery):
        mock_battery.return_value = SimpleNamespace(percent=85, power_plugged=True)
        res = self.client.post("/api/command", json={"command": "battery status"})
        self.assertEqual(res.status_code, 200)
        self.assertIn("85%", res.get_json()["response"])
        self.assertIn("Charging", res.get_json()["response"])

        mock_battery.return_value = None
        missing_res = self.client.post("/api/command", json={"command": "battery info"})
        self.assertEqual(missing_res.status_code, 200)
        self.assertIn("not available", missing_res.get_json()["response"])

    @patch("app.socket.gethostbyname", return_value="192.168.1.42")
    @patch("app.socket.gethostname", return_value="jarvis-host")
    def test_ip_command_mocked(self, _host, _ip):
        res = self.client.post("/api/command", json={"command": "my ip"})
        self.assertEqual(res.status_code, 200)
        body = res.get_json()["response"]
        self.assertIn("192.168.1.42", body)
        self.assertIn("jarvis-host", body)

    @patch("app.platform.system", return_value="Darwin")
    def test_wifi_command_non_windows(self, _sys):
        res = self.client.post("/api/command", json={"command": "wifi status"})
        self.assertEqual(res.status_code, 200)
        self.assertIn("online", res.get_json()["response"])

    @patch("app.webbrowser.open")
    def test_open_youtube_mocked(self, mock_open):
        res = self.client.post("/api/command", json={"command": "open youtube"})
        self.assertEqual(res.status_code, 200)
        self.assertIn("Opening YouTube", res.get_json()["response"])
        mock_open.assert_called_once_with("https://www.youtube.com")

    def test_help_and_unknown_commands(self):
        help_res = self.client.post("/api/command", json={"command": "help"})
        self.assertEqual(help_res.status_code, 200)
        self.assertIn("SYSTEM INFO:", help_res.get_json()["response"])

        unknown_res = self.client.post("/api/command", json={"command": "xyzzy plugh"})
        self.assertEqual(unknown_res.status_code, 200)
        self.assertIn("didn't quite understand", unknown_res.get_json()["response"])


if __name__ == "__main__":
    unittest.main()
