import json
import os
import pathlib
import pwd
import re
import select
import subprocess
import time

path = pathlib.Path('/run/vidar-session/state.json')
count = None
invocation = None
previous = None
last_write = 0.0


def publish():
    global previous, last_write
    state = {
        'active_sessions': count,
        'streaming': None if count is None else count > 0,
        'invocation_id': invocation,
    }

    now = time.monotonic()

    if state == previous and now - last_write < 2:
        return

    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(state) + '\n')
    tmp.replace(path)

    if state != previous:
        print(json.dumps(state), flush=True)

    previous, last_write = state, now


def process(entry):
    global count, invocation

    current = entry.get('_SYSTEMD_INVOCATION_ID')

    if isinstance(current, str) and current != invocation:
        invocation, count = current, None

    msg = entry.get('MESSAGE')

    if not isinstance(msg, str):
        return

    match = re.search(
        r'New streaming session started.*active sessions: (\d+)',
        msg
    )

    if 'Sunshine version:' in msg:
        count = 0
    elif match:
        count = int(match.group(1))
    elif 'CLIENT DISCONNECTED' in msg:
        count = count - 1 if count is not None and count > 0 else None


def main():
    global count

    publish()

    uid = pwd.getpwnam('gaming').pw_uid

    journal = subprocess.Popen([
        'journalctl', '-b', '-f', '-n', 'all',
        '-o', 'json', '--no-pager',
        f'_UID={uid}',
        '_SYSTEMD_USER_UNIT=sunshine.service',
    ], stdout=subprocess.PIPE)

    pending = b''

    try:
        while True:
            if select.select([journal.stdout], [], [], 2)[0]:
                chunk = os.read(journal.stdout.fileno(), 65536)

                if not chunk:
                    raise SystemExit(1)

                *lines, pending = (pending + chunk).split(b'\n')

                for line in lines:
                    try:
                        process(json.loads(line))
                    except (ValueError, TypeError):
                        count = None

            publish()

    finally:
        journal.terminate()
        journal.wait()


if __name__ == '__main__':
    main()
