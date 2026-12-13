from __future__ import annotations

import os
import platform
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

NETJAIL = Path(__file__).resolve().parents[1] / "fortbench" / "netjail.py"
PROBE = "import socket,sys\ntry:\n    socket.create_connection(('127.0.0.1', int(sys.argv[1])), timeout=3).close()\n    print('open')\nexcept OSError:\n    print('blocked')\n"


def _listener() -> socket.socket:
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen()
    threading.Thread(target=lambda: [server.accept()[0].close() for _ in iter(int, 1)], daemon=True).start()
    return server


@unittest.skipUnless(platform.system() in ("Linux", "Darwin"), "network jail needs Landlock or Seatbelt")
class NetjailTests(unittest.TestCase):
    def test_only_the_allowed_port_is_reachable_also_from_child_processes(self) -> None:
        allowed, other = _listener(), _listener()
        port, other_port = allowed.getsockname()[1], other.getsockname()[1]
        tmp = tempfile.mkdtemp(dir=Path.home())
        try:
            def probe(target: int) -> str:
                # A child shell runs the probe, as an agent's command would.
                result = subprocess.run(
                    [sys.executable, "-I", str(NETJAIL), str(port), tmp, "--", "/bin/sh", "-c", f'"{sys.executable}" -c "$0" {target}', PROBE],
                    capture_output=True, text=True, timeout=30,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                return result.stdout.strip()

            self.assertEqual(probe(port), "open")
            self.assertEqual(probe(other_port), "blocked")
        finally:
            allowed.close()
            other.close()
            os.rmdir(tmp)

    def test_the_command_sees_its_own_tmp_and_not_the_hosts(self) -> None:
        with tempfile.NamedTemporaryFile(dir="/tmp", suffix=".diff") as left_over, \
                tempfile.TemporaryDirectory(dir=Path.home()) as tmp:
            script = f'test -e {left_over.name} && echo seen || echo hidden; echo x > /tmp/scratch && echo wrote'
            result = subprocess.run(
                [sys.executable, "-I", str(NETJAIL), "1", tmp, "--", "/bin/sh", "-c", script],
                capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            if platform.system() == "Linux":
                self.assertEqual(result.stdout.split(), ["hidden", "wrote"])
                self.assertTrue((Path(tmp) / "scratch").exists())
            else:
                self.assertEqual(result.stdout.split()[0], "hidden")


if __name__ == "__main__":
    unittest.main()
