"""Drive the actual producer and session in fresh child processes."""
from pathlib import Path
import subprocess
import sys

from ..dataset import Summary
from ..io import Invalid, decode, encode
from .protocol import Exchange, dialogue, snapshots


PUBLIC_DESK = Path(__file__).resolve().parents[2] / 'pilot/desk.py'


def read_summaries(corpus, request_file):
    args = [sys.executable, '-B', str(PUBLIC_DESK), 'summarize', str(corpus)]
    with open(request_file, 'rb') as requests:
        process = subprocess.run(args, stdin=requests, stdout=subprocess.PIPE, check=True)
    for line in process.stdout.splitlines():
        yield Summary.from_json(decode(line))


def replay(corpus, requests, receiver=PUBLIC_DESK, extra=()):
    source = read_summaries(corpus, requests)
    args = [sys.executable, '-B', str(receiver), *extra, 'session']
    with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as session:
        try:
            for scope, rows in snapshots(source):
                exchange = Exchange(scope, rows)
                checks = (exchange.staged, exchange.direct, exchange.released, exchange.shown)
                for request, verify in zip(dialogue(scope, rows), checks, strict=True):
                    session.stdin.write(encode(request).encode('utf-8'))
                    session.stdin.flush()
                    answer = session.stdout.readline()
                    if not answer:
                        raise Invalid('desk_ended_before_readback')
                    verify(decode(answer))
                    yield answer
            session.stdin.close()
            if session.wait() != 0:
                raise Invalid('desk_exit')
        finally:
            if session.poll() is None:
                session.terminate()
                session.wait()
