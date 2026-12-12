from __future__ import annotations

import platform
import socket
import subprocess
import sys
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
        try:
            def probe(target: int) -> str:
                # A child shell runs the probe, as an agent's command would.
                result = subprocess.run(
                    [sys.executable, "-I", str(NETJAIL), str(port), "--", "/bin/sh", "-c", f'"{sys.executable}" -c "$0" {target}', PROBE],
                    capture_output=True, text=True, timeout=30,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                return result.stdout.strip()

            self.assertEqual(probe(port), "open")
            self.assertEqual(probe(other_port), "blocked")
        finally:
            allowed.close()
            other.close()


if __name__ == "__main__":
    unittest.main()
