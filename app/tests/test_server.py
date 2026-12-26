from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen

APP_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP_DIR))
import server  # noqa: E402


class ConfigValidationTests(unittest.TestCase):
    def test_defaults_are_valid_and_complete(self) -> None:
        self.assertEqual(server.validate_config({}), server.DEFAULT_CONFIG)

    def test_unknown_fields_are_rejected(self) -> None:
        with self.assertRaises(server.RequestError):
            server.validate_config({"hospital_name": "not-supported"})

    def test_boolean_is_not_accepted_as_integer(self) -> None:
        with self.assertRaises(server.RequestError):
            server.validate_config({"horizon_hours": True})

    def test_invalid_acuity_mix_is_rejected(self) -> None:
        with self.assertRaises(server.RequestError):
            server.validate_config({
                "critical_share": 0.4,
                "urgent_share": 0.4,
                "standard_share": 0.4,
            })

    def test_non_finite_arrival_rate_is_rejected(self) -> None:
        with self.assertRaises(server.RequestError):
            server.validate_config({"arrivals_per_hour": float("nan")})

    def test_seed_bounds_are_enforced(self) -> None:
        with self.assertRaises(server.RequestError):
            server.validate_config({"seed": 4294967296})

    def test_replication_bounds_are_enforced(self) -> None:
        for value in (0, 1001, True, 1.5):
            with self.subTest(value=value):
                with self.assertRaises(server.RequestError):
                    server.validate_replications(value)

    def test_duplicate_json_keys_are_rejected(self) -> None:
        with self.assertRaises(server.RequestError):
            server._json_object_without_duplicate_keys([("horizon_hours", 2), ("horizon_hours", 3)])


@unittest.skipUnless(os.environ.get("HECS_BINARY"), "HECS_BINARY is supplied by the CI integration job.")
class DashboardHTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.service = server.SimulatorService(Path(os.environ["HECS_BINARY"]), timeout_seconds=30)
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.make_handler(cls.service))
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()
        cls.base_url = f"http://127.0.0.1:{cls.httpd.server_address[1]}"

    @classmethod
    def tearDownClass(cls) -> None:
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.thread.join(timeout=2)

    def request_json(self, path: str, payload: dict | None = None, headers: dict | None = None):
        body = None if payload is None else json.dumps(payload).encode("utf-8")
        request_headers = {"Host": f"127.0.0.1:{self.httpd.server_address[1]}"}
        if payload is not None:
            request_headers["Content-Type"] = "application/json"
        if headers:
            request_headers.update(headers)
        request = Request(self.base_url + path, data=body, headers=request_headers)
        with urlopen(request, timeout=35) as response:
            return response.status, response.headers, json.loads(response.read().decode("utf-8"))

    def test_health_endpoint_reports_local_engine(self) -> None:
        status, _, payload = self.request_json("/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["mode"], "local-only")

    def test_home_page_has_security_headers(self) -> None:
        request = Request(self.base_url + "/", headers={"Host": f"127.0.0.1:{self.httpd.server_address[1]}"})
        with urlopen(request, timeout=5) as response:
            page = response.read().decode("utf-8")
            self.assertEqual(response.status, 200)
            self.assertIn("Emergency Capacity Studio", page)
            self.assertEqual(response.headers.get("X-Content-Type-Options"), "nosniff")
            self.assertIn("frame-ancestors 'none'", response.headers.get("Content-Security-Policy", ""))

    def test_single_run_returns_json_metrics_and_timeline(self) -> None:
        config = dict(server.DEFAULT_CONFIG)
        config.update({"horizon_hours": 2, "arrivals_per_hour": 0.0, "seed": 123})
        status, _, result = self.request_json("/api/run", {"config": config, "replications": 1})
        self.assertEqual(status, 200)
        self.assertEqual(result["schema_version"], 1)
        self.assertEqual(result["mode"], "single")
        self.assertEqual(result["summary"]["total_arrivals"], 0)
        self.assertGreater(len(result["timeline"]), 0)

    def test_monte_carlo_returns_estimates_and_first_run_timeline(self) -> None:
        config = dict(server.DEFAULT_CONFIG)
        config.update({"horizon_hours": 2, "arrivals_per_hour": 3.0, "seed": 900})
        status, _, result = self.request_json("/api/run", {"config": config, "replications": 3})
        self.assertEqual(status, 200)
        self.assertEqual(result["mode"], "monte_carlo")
        self.assertEqual(result["monte_carlo"]["replications"], 3)
        self.assertEqual(result["monte_carlo"]["first_seed"], 900)
        self.assertIn("total_arrivals", result["monte_carlo"]["metrics"])
        self.assertGreater(len(result["timeline"]), 0)

    def test_scenario_comparison_adjusts_one_parameter(self) -> None:
        config = dict(server.DEFAULT_CONFIG)
        config.update({"horizon_hours": 2, "arrivals_per_hour": 4.0, "seed": 77})
        status, _, result = self.request_json("/api/compare", {
            "config": config,
            "replications": 1,
            "parameter": "arrivals_per_hour",
            "change_percent": 25,
        })
        self.assertEqual(status, 200)
        self.assertEqual(result["baseline"]["result"]["scenario"]["arrivals_per_hour"], 4.0)
        self.assertEqual(result["variant"]["result"]["scenario"]["arrivals_per_hour"], 5.0)
        self.assertEqual(result["baseline"]["result"]["scenario"]["seed"], result["variant"]["result"]["scenario"]["seed"])

    def test_invalid_scenario_returns_json_400(self) -> None:
        config = dict(server.DEFAULT_CONFIG)
        config["critical_share"] = 0.9
        request = Request(
            self.base_url + "/api/run",
            data=json.dumps({"config": config, "replications": 1}).encode("utf-8"),
            headers={
                "Host": f"127.0.0.1:{self.httpd.server_address[1]}",
                "Content-Type": "application/json",
            },
        )
        with self.assertRaises(HTTPError) as context:
            urlopen(request, timeout=5)
        self.assertEqual(context.exception.code, 400)
        payload = json.loads(context.exception.read().decode("utf-8"))
        self.assertIn("sum to 1.0", payload["error"])

    def test_non_loopback_host_is_rejected(self) -> None:
        request = Request(self.base_url + "/api/health", headers={"Host": "untrusted.example"})
        with self.assertRaises(HTTPError) as context:
            urlopen(request, timeout=5)
        self.assertEqual(context.exception.code, 403)

    def test_cross_origin_post_is_rejected(self) -> None:
        request = Request(
            self.base_url + "/api/run",
            data=b'{"config":{},"replications":1}',
            headers={
                "Host": f"127.0.0.1:{self.httpd.server_address[1]}",
                "Origin": "https://untrusted.example",
                "Content-Type": "application/json",
            },
        )
        with self.assertRaises(HTTPError) as context:
            urlopen(request, timeout=5)
        self.assertEqual(context.exception.code, 403)

    def test_unknown_path_does_not_expose_source_files(self) -> None:
        request = Request(self.base_url + "/server.py", headers={"Host": f"127.0.0.1:{self.httpd.server_address[1]}"})
        with self.assertRaises(HTTPError) as context:
            urlopen(request, timeout=5)
        self.assertEqual(context.exception.code, 404)


if __name__ == "__main__":
    unittest.main()
