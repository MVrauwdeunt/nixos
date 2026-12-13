#!/usr/bin/env python3
"""Send a build manifest to the local unprivileged cache publisher."""

import json
import socket
import sys
from pathlib import Path

MAX_BYTES = 1024 * 1024
SOCKET_PATH = "/run/sextant-publisher.sock"


def main():
    body = Path(sys.argv[1]).read_bytes()

    if not body or len(body) > MAX_BYTES:
        raise ValueError("Invalid manifest size")

    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
        conn.settimeout(4 * 60 * 60)
        conn.connect(SOCKET_PATH)
        conn.sendall(body)
        conn.shutdown(socket.SHUT_WR)

        with conn.makefile("rb") as stream:
            reply = stream.read(MAX_BYTES + 1)

    if len(reply) > MAX_BYTES:
        raise ValueError("Publisher response too large")

    result = json.loads(reply)

    if not isinstance(result, dict) or result.get("status") != "published":
        raise RuntimeError("Publisher did not verify release")

    manifest = json.loads(body)

    expected = {
        host: data["closure"]
        for host, data in manifest["systems"].items()
    }

    if (
        result.get("revision") != manifest["revision"]
        or result.get("systems") != expected
    ):
        raise RuntimeError(
            "Publisher response does not match the requested release"
        )

    print(json.dumps(expected))


if __name__ == "__main__":
    main()
