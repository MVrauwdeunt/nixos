#!/usr/bin/env python3
"""Local IPC contract tests without real keys or a Nix store."""

import contextlib
import importlib.util
import io
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent

SPEC = importlib.util.spec_from_file_location(
    "client", HERE / "sextant-publish-client.py"
)

client = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(client)

REV = "a" * 40

MANIFEST = {
    "schema": 1,
    "revision": REV,
    "status": "built",
    "systems": {
        "mimir": {
            "derivation": "/nix/store/example.drv",
            "closure": "/nix/store/example",
        }
    },
    "sources": ["/nix/store/source"],
}


class PublisherTest(unittest.TestCase):
    def run_exchange(self, mode):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            path = tmp / "publisher.sock"

            manifest = tmp / "manifest.json"
            manifest.write_text(json.dumps(MANIFEST))

            mock = tmp / "mock.sh"

            mock.write_text('''#!/usr/bin/env bash
set -euo pipefail
[[ "$ASGARD_TEST_MODE" != fail ]] || exit 1
mkdir -p "$5"
jq '.status="published"' "$4" > "$5/$1.json"
if [[ "$ASGARD_TEST_MODE" == mismatch ]]; then
  jq '.systems.mimir.closure="/nix/store/wrong"' "$5/$1.json" > "$5/out"
  mv "$5/out" "$5/$1.json"
fi
''')

            env = dict(
                os.environ,
                STATE_DIRECTORY=str(tmp),
                ASGARD_PUBLISH_CACHE=str(mock),
                ASGARD_CACHE_KNOWN_HOSTS="mock",
                ASGARD_CACHE_PUBLIC_KEY="mock",
                ASGARD_TEST_MODE=mode,
            )

            with socket.socket(
                socket.AF_UNIX, socket.SOCK_STREAM
            ) as listener:
                listener.bind(str(path))
                listener.listen(1)
                listener.settimeout(3)

                errors = []

                def serve():
                    try:
                        conn, _ = listener.accept()

                        with conn:
                            proc = subprocess.run(
                                [
                                    "bash",
                                    str(HERE / "sextant-publish-socket.sh"),
                                ],
                                stdin=conn,
                                stdout=conn,
                                stderr=subprocess.PIPE,
                                env=env,
                                timeout=5,
                            )

                            if mode != "fail" and proc.returncode != 0:
                                errors.append(proc.stderr.decode())

                    except Exception as exc:
                        errors.append(str(exc))

                thread = threading.Thread(target=serve)
                thread.start()

                try:
                    with (
                        patch.object(client, "SOCKET_PATH", str(path)),
                        patch.object(
                            sys, "argv", ["client", str(manifest)]
                        ),
                        contextlib.redirect_stdout(io.StringIO()) as output,
                    ):
                        if mode == "ok":
                            client.main()

                            self.assertEqual(
                                json.loads(output.getvalue()),
                                {"mimir": "/nix/store/example"},
                            )
                        else:
                            with self.assertRaises((ValueError, RuntimeError)):
                                client.main()

                            self.assertEqual(output.getvalue(), "")

                finally:
                    thread.join(6)

                self.assertFalse(thread.is_alive())
                self.assertEqual(errors, [])

    def test_verified_publication(self):
        self.run_exchange("ok")

    def test_failed_publication(self):
        self.run_exchange("fail")

    def test_wrong_closure(self):
        self.run_exchange("mismatch")


if __name__ == "__main__":
    unittest.main()
