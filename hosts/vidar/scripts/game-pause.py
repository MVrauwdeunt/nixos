import json
import os
import pathlib
import re
import subprocess
import sys
import time

UID = os.getuid()
BASE = pathlib.Path('/run/vidar-game-pause')
HELD = BASE / 'held.json'

PATTERN = re.compile(r'app-steam-app([0-9]+)-[0-9]+\.scope')
PREFIX = f'/user.slice/user-{UID}.slice/user@{UID}.service/'
DELAY = int(os.environ.get('VIDAR_PAUSE_DELAY', '30'))

os.environ['XDG_RUNTIME_DIR'] = f'/run/user/{UID}'
os.environ['DBUS_SESSION_BUS_ADDRESS'] = f'unix:path=/run/user/{UID}/bus'


def ctl(*args):
    try:
        return subprocess.run(
            ['systemctl', '--user', *args],
            capture_output=True,
            text=True,
            timeout=5
        )
    except (OSError, subprocess.TimeoutExpired):
        return None


def info(name):
    result = ctl(
        'show', name,
        '-p', 'LoadState',
        '-p', 'ActiveState',
        '-p', 'FreezerState',
        '-p', 'ControlGroup',
        '-p', 'InvocationID'
    )

    if result is None:
        return None

    props = dict(
        line.split('=', 1)
        for line in result.stdout.splitlines()
        if '=' in line
    )

    if result.returncode == 0 or props.get('LoadState') == 'not-found':
        return props

    return None


def read_state(name, age):
    try:
        path = pathlib.Path(name)

        if not 0 <= time.time() - path.stat().st_mtime <= age:
            return None

        data = json.loads(path.read_text())
        return data if isinstance(data, dict) else None

    except (OSError, ValueError):
        return None


def stream():
    state = read_state('/run/vidar-session/state.json', 8)

    if state is None:
        return None

    status = info('sunshine.service')
    count = state.get('active_sessions')
    invocation = state.get('invocation_id')

    if (
        status is None
        or status.get('ActiveState') != 'active'
        or not invocation
        or status.get('InvocationID') != invocation
        or type(count) is not int
        or count < 0
        or state.get('streaming') is not (count > 0)
    ):
        return None

    return invocation, count


def identity(name, props):
    if not PATTERN.fullmatch(name) or not props:
        return None

    cg = props.get('ControlGroup', '')
    inv = props.get('InvocationID', '')

    if (
        props.get('ActiveState') != 'active'
        or not cg.startswith(PREFIX)
        or cg.rsplit('/', 1)[-1] != name
        or not re.fullmatch(r'[0-9a-f]{32}', inv)
        or int(inv, 16) == 0
    ):
        return None

    return {
        'name': name,
        'cgroup': cg,
        'invocation_id': inv
    }


def game_scopes():
    state = read_state('/run/vidar-games/state.json', 20)

    if state is None or state.get('game_active') is None:
        return None

    scopes = {}

    for game in state.get('games') or []:
        for process in game.get('processes') or []:
            try:
                pid = int(process['pid'])

                lines = pathlib.Path(
                    f'/proc/{pid}/cgroup'
                ).read_text().splitlines()

                cg = next(
                    (line[3:] for line in lines if line.startswith('0::')),
                    ''
                )

                name = cg.rsplit('/', 1)[-1]
                match = PATTERN.fullmatch(name)

                if (
                    not match
                    or match[1] != str(game['app_id'])
                    or name in scopes
                ):
                    continue

                token = identity(name, info(name))

                if token and token['cgroup'] == cg:
                    scopes[name] = token

            except (OSError, ValueError, KeyError, TypeError):
                continue

    return list(scopes.values())


def held():
    try:
        return json.loads(HELD.read_text())
    except FileNotFoundError:
        return []


def save(records):
    tmp = HELD.with_suffix('.tmp')
    tmp.write_text(json.dumps(records) + '\n')
    tmp.replace(HELD)


def recover():
    records = held()

    if not records:
        return True

    remaining = []

    for record in records:
        name = record['name']

        if not PATTERN.fullmatch(name):
            continue

        props = info(name)

        if props is None:
            remaining.append(record)
            continue

        if identity(name, props) != record:
            continue

        ctl('thaw', name)
        after = info(name)

        if after is not None and (
            identity(name, after) != record
            or after.get('FreezerState') == 'running'
        ):
            print('THAW', name, flush=True)
        else:
            remaining.append(record)

    save(remaining)
    return not remaining


def freeze(record):
    name = record['name']
    props = info(name)

    if (
        identity(name, props) != record
        or props.get('FreezerState') != 'running'
    ):
        return False

    save(held() + [record])

    result = ctl('freeze', name)
    after = info(name)

    if (
        result is None
        or result.returncode != 0
        or after is None
        or identity(name, after) != record
        or after.get('FreezerState') != 'frozen'
    ):
        recover()
        return False

    print('FREEZE', name, flush=True)
    return True


def main():
    recover()

    invocation = None
    armed = False
    pending = None
    paused_for = None

    while True:
        current = stream()

        if current is None:
            recover()
            invocation, armed, pending, paused_for = None, False, None, None

        else:
            inv, count = current

            if inv != invocation:
                recover()
                invocation, armed, pending, paused_for = inv, False, None, None

            if count > 0:
                recover()
                armed, pending, paused_for = True, None, None

            elif armed:
                if pending is None:
                    targets = game_scopes()

                    if targets:
                        pending = (time.monotonic() + DELAY, targets)
                        print(
                            f'Last client disconnected; waiting {DELAY}s',
                            flush=True
                        )
                    else:
                        armed = False

                elif time.monotonic() >= pending[0]:
                    targets = game_scopes() or []

                    if not held() and stream() == (inv, 0):
                        for target in pending[1]:
                            if target in targets and stream() == (inv, 0):
                                if freeze(target):
                                    paused_for = inv
                                else:
                                    recover()
                                    paused_for = None
                                    break

                    armed, pending = False, None

            elif held():
                targets = game_scopes()

                if (
                    paused_for != inv
                    or not targets
                    or any(record not in targets for record in held())
                ):
                    recover()
                    paused_for = None

        time.sleep(2)


if __name__ == '__main__':
    if '--recover' in sys.argv:
        sys.exit(0 if recover() else 1)

    main()
