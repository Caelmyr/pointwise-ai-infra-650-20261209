"""Replay an arbitrary controller recording without precomputing desk decisions."""
from contextlib import ExitStack
from itertools import zip_longest
from pathlib import Path
import subprocess
import sys

from ..io import Invalid, decode, encode, lines
from .replay import PUBLIC_DESK


def numbered(path):
    with open(path, 'rb') as source:
        yield from enumerate(lines(source), 1)


def station_argument(path):
    path = Path(path)
    if not path.is_file():
        raise Invalid('station_path')
    return str(path)


class Stream:
    def __init__(self, process):
        self.process = process
        self.count = 0

    def read(self, command):
        self.process.stdin.write(command)
        if not command.endswith(b'\n'):
            self.process.stdin.write(b'\n')
        self.process.stdin.flush()
        reply = self.process.stdout.readline()
        if not reply:
            raise Invalid(f'capture_incomplete_reply:{self.count + 1}')
        parsed = decode(reply)
        if type(parsed) is not dict:
            raise Invalid(f'capture_reply_object:{self.count + 1}')
        self.count += 1
        return reply

    def finish(self):
        self.process.stdin.close()
        if self.process.stdout.read(1):
            raise Invalid('capture_extra_reply')
        if self.process.wait() != 0:
            raise Invalid('capture_station_exit')


def kill_if_open(process):
    if process.poll() is None:
        process.terminate()
        process.wait()


def playback(source, receiver=PUBLIC_DESK):
    with ExitStack() as files:
        station = station_argument(receiver)
        process = files.enter_context(subprocess.Popen([sys.executable, '-B', station, 'session'],
                                                       stdin=subprocess.PIPE, stdout=subprocess.PIPE))
        files.callback(kill_if_open, process)
        channel = Stream(process)
        for _, command in numbered(source):
            yield channel.read(command)
        channel.finish()


def verify(source, recording):
    count = successful = 0
    missing = object()
    for position, (actual, expected) in enumerate(zip_longest(playback(source), numbered(recording), fillvalue=missing), 1):
        if actual is missing:
            raise Invalid(f'capture_expected_extra:{position}')
        if expected is missing:
            raise Invalid(f'capture_expected_missing:{position}')
        count += 1
        actual_json = decode(actual)
        expected_json = decode(expected[1])
        if actual_json != expected_json:
            yield {'frame': position, 'difference': True, 'expected': expected_json, 'actual': actual_json}
        else:
            successful += 1
    yield {'verified_frames': count, 'matched_frames': successful}


def audit_cli(argv=None):
    from argparse import ArgumentParser
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('source')
    cli.add_argument('--expect')
    args = cli.parse_args(argv)
    sys.set_int_max_str_digits(0)
    try:
        if args.expect:
            for result in verify(args.source, args.expect):
                sys.stdout.write(encode(result))
        else:
            for reply in playback(args.source):
                sys.stdout.buffer.write(reply)
    except (Invalid, OSError) as error:
        cli.exit(2, f'{error}\n')
    return 0
