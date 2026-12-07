import json
import subprocess
import os
import sys
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "recovery"))

with patch.dict(os.environ, {
    "CONTAINER": "test-bridge",
    "HA_URL": "http://192.0.2.10:8123",
    "WEBHOOK_ID": "synthetic-test-webhook",
}):
    import watchdog


class RecoveryHealthTests(unittest.TestCase):

    def test_healthy_without_optional_audio(self):
        data = {
            "status": "healthy",
            "audio_required": False,
            "video": {"healthy": True},
            "audio": {"healthy": False},
            "heartbeat": {"healthy": True},
        }

        with patch.object(
            watchdog, "docker",
            return_value=json.dumps(data),
        ):
            self.assertTrue(watchdog.healthy())

    def test_degraded_camera(self):
        with patch.object(
            watchdog, "docker",
            return_value='{"status": "degraded"}',
        ):
            self.assertFalse(watchdog.healthy())

    def test_invalid_health_response(self):
        with patch.object(
            watchdog, "docker",
            return_value="invalid json",
        ):
            self.assertFalse(watchdog.healthy())



    def probe_error(self, output, code=1):
        error = subprocess.CalledProcessError(
            code, ["docker", "exec"], output=output
        )

        with patch.object(
            watchdog, "docker", side_effect=error
        ):
            return watchdog.probe_status()

    def test_explicit_offline_response(self):
        self.assertEqual(
            self.probe_error('HTTP 503\n{"status": "offline"}'),
            "offline",
        )

    def test_explicit_degraded_response(self):
        self.assertEqual(
            self.probe_error('HTTP 503\n{"status": "degraded"}'),
            "degraded",
        )

    def test_unauthorized_response(self):
        self.assertEqual(
            self.probe_error('HTTP 401\n{"error": "Unauthorized"}'),
            "unknown",
        )

    def test_invalid_503_response(self):
        self.assertEqual(
            self.probe_error("HTTP 503\ninvalid json"),
            "unknown",
        )

    def test_docker_exec_failure(self):
        self.assertEqual(
            self.probe_error("Container is not running"),
            "unknown",
        )

    def test_api_timeout(self):
        with patch.object(
            watchdog, "docker",
            side_effect=subprocess.TimeoutExpired("docker", 10),
        ):
            self.assertEqual(watchdog.probe_status(), "unknown")


class RecoveryTests(unittest.TestCase):

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)

        self.state_path = Path(directory.name) / "state.json"
        self.now = 10000

        self.mock("STATE", new=self.state_path)
        self.mock("time.time", return_value=self.now)
        self.mock("time.sleep")
        self.docker = self.mock("docker")
        self.running = self.mock("running", return_value=True)
        self.status = self.mock("probe_status", return_value="offline")
        self.wait = self.mock("wait_healthy")
        self.power_cycle = self.mock("power_cycle")

    def mock(self, name, **kwargs):
        target = patch(f"watchdog.{name}", **kwargs)
        result = target.start()
        self.addCleanup(target.stop)
        return result

    def state(self, **changes):
        data = {
            "bad_since": 0,
            "next_attempt": 0,
            "hard_recoveries": [],
            "pending_start": False,
        }

        data.update(changes)
        watchdog.save_state(data)

    def prolonged_failure(self, **changes):
        self.state(**{
            "bad_since": self.now - 181,
            **changes,
        })

    def test_first_failure_only_monitors(self):
        watchdog.main()

        self.assertEqual(
            watchdog.load_state()["bad_since"],
            self.now,
        )

        self.docker.assert_not_called()
        self.power_cycle.assert_not_called()

    def test_short_outage_does_not_restart(self):
        self.state(bad_since=self.now - 60)

        watchdog.main()

        self.docker.assert_not_called()
        self.power_cycle.assert_not_called()

    def test_camera_recovers_without_intervention(self):
        self.state(bad_since=self.now - 30)
        self.status.return_value = "healthy"

        watchdog.main()

        self.assertEqual(
            watchdog.load_state()["bad_since"], 0
        )

        self.docker.assert_not_called()
        self.power_cycle.assert_not_called()

    def test_manual_container_shutdown_respected(self):
        self.prolonged_failure()
        self.running.return_value = False

        watchdog.main()

        self.docker.assert_not_called()
        self.power_cycle.assert_not_called()

    def test_successful_soft_recovery(self):
        self.prolonged_failure()
        self.wait.return_value = True

        watchdog.main()

        self.docker.assert_called_once_with(
            "restart", "--time", "15",
            watchdog.CONTAINER,
            timeout=45,
        )

        self.power_cycle.assert_not_called()

        self.assertEqual(
            watchdog.load_state()["bad_since"], 0
        )

    def test_hard_recovery_after_failed_soft_recovery(self):
        self.prolonged_failure()
        self.wait.side_effect = [False, True]

        watchdog.main()

        operations = [
            call.args[0]
            for call in self.docker.call_args_list
        ]

        self.assertEqual(
            operations,
            ["restart", "stop", "start"],
        )

        self.power_cycle.assert_called_once()

        state = watchdog.load_state()

        self.assertFalse(state["pending_start"])
        self.assertEqual(state["bad_since"], 0)
        self.assertEqual(len(state["hard_recoveries"]), 1)

    def test_recovery_cooldown(self):
        self.prolonged_failure(
            next_attempt=self.now + 600
        )

        watchdog.main()

        self.docker.assert_not_called()
        self.power_cycle.assert_not_called()

    def test_hourly_hard_recovery_limit(self):
        self.prolonged_failure(
            hard_recoveries=[
                self.now - 3000,
                self.now - 2000,
                self.now - 1000,
            ]
        )

        self.wait.return_value = False

        watchdog.main()

        self.power_cycle.assert_not_called()

        self.assertEqual(self.docker.call_count, 1)

    def test_interrupted_recovery(self):
        self.state(pending_start=True)

        watchdog.main()

        self.docker.assert_called_once_with(
            "start", watchdog.CONTAINER
        )

        self.assertFalse(
            watchdog.load_state()["pending_start"]
        )

    def test_failed_bridge_start_preserves_recovery_state(self):
        self.prolonged_failure()
        self.wait.return_value = False

        def docker_command(*args, **kwargs):
            if args[0] == "start":
                raise RuntimeError("Simulated start failure")

        self.docker.side_effect = docker_command

        with self.assertRaises(RuntimeError):
            watchdog.main()

        self.assertTrue(
            watchdog.load_state()["pending_start"]
        )



    def test_unknown_status_skips_recovery(self):
        self.prolonged_failure()
        self.status.return_value = "unknown"

        watchdog.main()

        self.docker.assert_not_called()
        self.power_cycle.assert_not_called()

        self.assertEqual(
            watchdog.load_state()["bad_since"], 0
        )

    def test_unknown_status_after_soft_recovery(self):
        self.prolonged_failure()
        self.status.side_effect = ["offline", "unknown"]
        self.wait.return_value = False

        watchdog.main()

        self.assertEqual(self.docker.call_count, 1)
        self.power_cycle.assert_not_called()

    def test_soft_restart_failure_skips_hard_recovery(self):
        self.prolonged_failure()
        self.docker.side_effect = subprocess.CalledProcessError(
            1, ["docker", "restart"]
        )

        watchdog.main()

        self.assertEqual(self.docker.call_count, 1)
        self.power_cycle.assert_not_called()

    def test_camera_recovers_before_hard_recovery(self):
        self.prolonged_failure()
        self.status.side_effect = ["offline", "healthy"]
        self.wait.return_value = False

        watchdog.main()

        self.assertEqual(self.docker.call_count, 1)
        self.power_cycle.assert_not_called()


if __name__ == "__main__":
    unittest.main()
