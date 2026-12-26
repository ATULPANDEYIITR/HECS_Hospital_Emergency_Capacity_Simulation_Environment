#!/usr/bin/env python3
"""Local-only HTTP dashboard for the HECS C++ simulation engine."""

from __future__ import annotations

import argparse
import json
import math
import mimetypes
import os
from pathlib import Path
import subprocess
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urlsplit

APP_VERSION = "1.5.0"
MAX_REQUEST_BYTES = 32 * 1024
DEFAULT_CONFIG: dict[str, Any] = {
    "horizon_hours": 24,
    "step_minutes": 5,
    "arrivals_per_hour": 8.0,
    "arrival_profile": "flat",
    "ed_bays": 12,
    "nurses": 8,
    "physicians": 4,
    "inpatient_beds": 30,
    "seed": 42,
    "critical_share": 0.10,
    "urgent_share": 0.30,
    "standard_share": 0.60,
    "critical_admission_probability": 0.75,
    "urgent_admission_probability": 0.35,
    "standard_admission_probability": 0.10,
}
INTEGER_RANGES = {
    "horizon_hours": (1, 720),
    "step_minutes": (1, 60),
    "ed_bays": (1, 10000),
    "nurses": (1, 10000),
    "physicians": (1, 10000),
    "inpatient_beds": (0, 100000),
    "seed": (0, 4294967295),
}
PROBABILITY_FIELDS = (
    "critical_share",
    "urgent_share",
    "standard_share",
    "critical_admission_probability",
    "urgent_admission_probability",
    "standard_admission_probability",
)
CLI_FLAGS = {
    "horizon_hours": "--hours",
    "step_minutes": "--step-minutes",
    "arrivals_per_hour": "--arrival-rate",
    "arrival_profile": "--arrival-profile",
    "ed_bays": "--ed-bays",
    "nurses": "--nurses",
    "physicians": "--physicians",
    "inpatient_beds": "--ward-beds",
    "seed": "--seed",
    "critical_share": "--critical-share",
    "urgent_share": "--urgent-share",
    "standard_share": "--standard-share",
    "critical_admission_probability": "--critical-admission-probability",
    "urgent_admission_probability": "--urgent-admission-probability",
    "standard_admission_probability": "--standard-admission-probability",
}
SENSITIVITY_FIELDS = {
    "arrivals_per_hour": (0.0, 10000.0),
    "ed_bays": (1, 10000),
    "nurses": (1, 10000),
    "physicians": (1, 10000),
    "inpatient_beds": (0, 100000),
}
STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/static/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/static/app.js": ("app.js", "text/javascript; charset=utf-8"),
}
APP_ROOT = Path(__file__).resolve().parent
STATIC_ROOT = APP_ROOT / "static"


class RequestError(ValueError):
    """An invalid or unsafe browser request."""


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def validate_config(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise RequestError("The scenario configuration must be a JSON object.")

    unknown = sorted(set(payload) - set(DEFAULT_CONFIG))
    if unknown:
        raise RequestError("Unknown scenario field(s): " + ", ".join(unknown))

    config = dict(DEFAULT_CONFIG)
    config.update(payload)

    for name, (minimum, maximum) in INTEGER_RANGES.items():
        value = config[name]
        if isinstance(value, bool) or not isinstance(value, int):
            raise RequestError(f"{name} must be an integer.")
        if not minimum <= value <= maximum:
            raise RequestError(f"{name} must be between {minimum} and {maximum}.")

    rate = config["arrivals_per_hour"]
    if not _is_number(rate) or not math.isfinite(float(rate)) or not 0 <= rate <= 10000:
        raise RequestError("arrivals_per_hour must be a finite number between 0 and 10000.")
    config["arrivals_per_hour"] = float(rate)

    if config["arrival_profile"] not in ("flat", "diurnal"):
        raise RequestError("arrival_profile must be 'flat' or 'diurnal'.")

    for name in PROBABILITY_FIELDS:
        value = config[name]
        if not _is_number(value) or not math.isfinite(float(value)) or not 0 <= value <= 1:
            raise RequestError(f"{name} must be a finite number between 0 and 1.")
        config[name] = float(value)

    acuity_total = sum(config[name] for name in PROBABILITY_FIELDS[:3])
    if abs(acuity_total - 1.0) > 1e-9:
        raise RequestError("critical_share, urgent_share and standard_share must sum to 1.0.")

    return config


def validate_replications(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 1000:
        raise RequestError("replications must be an integer between 1 and 1000.")
    return value


def _format_number(value: Any) -> str:
    if isinstance(value, float):
        return format(value, ".12g")
    return str(value)


class SimulatorService:
    def __init__(self, binary: Path, timeout_seconds: int = 120) -> None:
        self.binary = binary.resolve(strict=True)
        if not self.binary.is_file():
            raise FileNotFoundError(f"Simulator executable not found: {self.binary}")
        if os.name != "nt" and not os.access(self.binary, os.X_OK):
            raise PermissionError(f"Simulator is not executable: {self.binary}")
        if not 1 <= timeout_seconds <= 600:
            raise ValueError("timeout_seconds must be between 1 and 600.")
        self.timeout_seconds = timeout_seconds

    def run(self, raw_config: Any, raw_replications: Any = 1) -> dict[str, Any]:
        config = validate_config(raw_config)
        replications = validate_replications(raw_replications)

        with tempfile.TemporaryDirectory(prefix="hecs-run-") as temp_dir:
            output_path = Path(temp_dir) / "result.json"
            command = [str(self.binary)]
            for field, flag in CLI_FLAGS.items():
                command.extend((flag, _format_number(config[field])))
            if replications > 1:
                command.extend(("--replications", str(replications)))
            command.extend(("--json", str(output_path)))

            try:
                completed = subprocess.run(
                    command,
                    cwd=str(self.binary.parent),
                    shell=False,
                    check=False,
                    capture_output=True,
                    text=True,
                    timeout=self.timeout_seconds,
                )
            except subprocess.TimeoutExpired as exc:
                raise TimeoutError(
                    f"The simulation exceeded the {self.timeout_seconds}-second time limit."
                ) from exc
            except OSError as exc:
                raise RuntimeError("The HECS simulator could not be started.") from exc

            if completed.returncode != 0:
                detail = completed.stderr.strip().splitlines()
                reason = detail[-1][:240] if detail else "The simulator returned an error."
                raise RuntimeError(reason)

            if not output_path.is_file():
                raise RuntimeError("The simulator did not create its structured result.")
            try:
                with output_path.open("r", encoding="utf-8") as stream:
                    result = json.load(stream)
            except (OSError, json.JSONDecodeError) as exc:
                raise RuntimeError("The simulator produced an unreadable JSON result.") from exc

        if not isinstance(result, dict) or result.get("schema_version") != 1:
            raise RuntimeError("The simulator returned an unsupported result schema.")
        if result.get("mode") not in ("single", "monte_carlo"):
            raise RuntimeError("The simulator returned an unsupported execution mode.")
        if not isinstance(result.get("timeline"), list):
            raise RuntimeError("The simulator result does not contain a timeline.")
        return result

    def compare(
        self,
        raw_config: Any,
        raw_replications: Any,
        raw_parameter: Any,
        raw_change_percent: Any,
    ) -> dict[str, Any]:
        config = validate_config(raw_config)
        replications = validate_replications(raw_replications)

        if not isinstance(raw_parameter, str) or raw_parameter not in SENSITIVITY_FIELDS:
            raise RequestError("parameter must be arrivals_per_hour, ed_bays, nurses, physicians or inpatient_beds.")
        if (
            not _is_number(raw_change_percent)
            or not math.isfinite(float(raw_change_percent))
            or not -80 <= float(raw_change_percent) <= 200
        ):
            raise RequestError("change_percent must be between -80 and 200.")
        change_percent = float(raw_change_percent)

        lower, upper = SENSITIVITY_FIELDS[raw_parameter]
        changed = dict(config)
        adjusted = float(config[raw_parameter]) * (1.0 + change_percent / 100.0)
        if raw_parameter == "arrivals_per_hour":
            changed[raw_parameter] = round(min(upper, max(lower, adjusted)), 6)
        else:
            changed[raw_parameter] = min(upper, max(lower, int(round(adjusted))))
        changed = validate_config(changed)

        baseline_result = self.run(config, replications)
        changed_result = self.run(changed, replications)
        return {
            "parameter": raw_parameter,
            "change_percent_requested": change_percent,
            "baseline": {"name": "Baseline", "result": baseline_result},
            "variant": {"name": "Adjusted scenario", "result": changed_result},
            "note": "Both runs use the same starting seed and replication count. Results remain stochastic model outputs.",
        }


def _host_is_loopback(host_header: str) -> bool:
    if not host_header or len(host_header) > 255 or any(ch in host_header for ch in "\r\n"):
        return False
    parsed = urlsplit("//" + host_header)
    return parsed.hostname in ("localhost", "127.0.0.1", "::1")


def _json_object_without_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise RequestError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def make_handler(service: SimulatorService):
    class HECSRequestHandler(BaseHTTPRequestHandler):
        server_version = "HECSLocal/1.5.0"
        sys_version = ""

        def _security_headers(self) -> None:
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; script-src 'self'; style-src 'self'; "
                "img-src 'self' data:; connect-src 'self'; object-src 'none'; "
                "base-uri 'none'; frame-ancestors 'none'",
            )

        def _send_bytes(self, status: int, body: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self._security_headers()
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def _send_json(self, status: int, payload: dict[str, Any]) -> None:
            body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            self._send_bytes(status, body, "application/json; charset=utf-8")

        def _check_host(self) -> bool:
            if not _host_is_loopback(self.headers.get("Host", "")):
                self._send_json(403, {"error": "The HECS dashboard accepts loopback Host headers only."})
                return False
            return True

        def _check_origin(self) -> bool:
            origin = self.headers.get("Origin")
            if origin is None:
                return True
            parsed = urlsplit(origin)
            host = self.headers.get("Host", "")
            if parsed.scheme not in ("http", "https") or parsed.netloc.lower() != host.lower():
                self._send_json(403, {"error": "Cross-origin requests are not accepted."})
                return False
            return True

        def _read_json(self) -> dict[str, Any]:
            if self.headers.get("Transfer-Encoding"):
                raise RequestError("Transfer-Encoding requests are not supported.")
            content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
            if content_type != "application/json":
                raise RequestError("Content-Type must be application/json.")
            length_text = self.headers.get("Content-Length")
            if length_text is None:
                raise RequestError("Content-Length is required.")
            try:
                length = int(length_text)
            except ValueError as exc:
                raise RequestError("Content-Length must be an integer.") from exc
            if length < 1 or length > MAX_REQUEST_BYTES:
                raise RequestError(f"Request body must be between 1 and {MAX_REQUEST_BYTES} bytes.")
            raw = self.rfile.read(length)
            if len(raw) != length:
                raise RequestError("Request body was incomplete.")
            try:
                data = json.loads(raw.decode("utf-8"), object_pairs_hook=_json_object_without_duplicate_keys)
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise RequestError("Request body must contain valid UTF-8 JSON.") from exc
            if not isinstance(data, dict):
                raise RequestError("Request body must be a JSON object.")
            return data

        def do_GET(self) -> None:
            if not self._check_host():
                return
            path = urlsplit(self.path).path
            if path == "/api/health":
                self._send_json(200, {
                    "status": "ok",
                    "application": "HECS Hospital Emergency Capacity Simulation Environment",
                    "version": APP_VERSION,
                    "simulator": "available",
                    "mode": "local-only",
                })
                return
            asset = STATIC_FILES.get(path)
            if asset is None:
                self._send_json(404, {"error": "Resource not found."})
                return
            filename, content_type = asset
            try:
                body = (STATIC_ROOT / filename).read_bytes()
            except OSError:
                self._send_json(500, {"error": "Dashboard asset could not be read."})
                return
            self._send_bytes(200, body, content_type)

        def do_POST(self) -> None:
            if not self._check_host() or not self._check_origin():
                return
            path = urlsplit(self.path).path
            if path not in ("/api/run", "/api/compare"):
                self._send_json(404, {"error": "API route not found."})
                return
            try:
                payload = self._read_json()
                if path == "/api/run":
                    result = service.run(payload.get("config"), payload.get("replications", 1))
                else:
                    result = service.compare(
                        payload.get("config"),
                        payload.get("replications", 1),
                        payload.get("parameter"),
                        payload.get("change_percent"),
                    )
                self._send_json(200, result)
            except RequestError as exc:
                self._send_json(400, {"error": str(exc)})
            except TimeoutError as exc:
                self._send_json(504, {"error": str(exc)})
            except RuntimeError as exc:
                self._send_json(502, {"error": str(exc)})
            except Exception:
                self._send_json(500, {"error": "The dashboard encountered an unexpected error."})

        def log_message(self, format_string: str, *args: Any) -> None:
            # Avoid logging request bodies or simulation scenario details.
            super().log_message(format_string, *args)

    return HECSRequestHandler


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the HECS local browser dashboard.")
    parser.add_argument("--binary", default=os.environ.get("HECS_SIMULATOR"), help="Path to the hecs_sim executable (or set HECS_SIMULATOR).")
    parser.add_argument("--host", default="127.0.0.1", help="Bind address. Defaults to loopback only.")
    parser.add_argument("--port", type=int, default=8080, help="HTTP port (default: 8080).")
    parser.add_argument("--timeout", type=int, default=120, help="Maximum seconds allowed for a simulation (1-600).")
    args = parser.parse_args()

    if not args.binary:
        parser.error("provide --binary or set HECS_SIMULATOR")
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")

    try:
        service = SimulatorService(Path(args.binary), args.timeout)
        server = ThreadingHTTPServer((args.host, args.port), make_handler(service))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    print(f"HECS {APP_VERSION} dashboard available at http://127.0.0.1:{args.port}")
    print("Local-only dashboard. Do not expose this unauthenticated service to untrusted networks.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping HECS dashboard.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
