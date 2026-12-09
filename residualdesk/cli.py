"""CLI binding for archived evaluation residuals and publication desk."""
import argparse
import subprocess
import sys

from .dataset import Corpus, audit_view, produce
from .dataset.report import membership, reconcile
from .dataset.scope import compare_cohorts, coverage
from .exports import PUBLIC_DESK, replay
from .exports.transcript import recorded_views
from .io import Invalid, encode
from .ledger import Desk, replies
from .ledger.reconstruct import verify_history


def run(command, args, desk_type):
    if command == 'session':
        return replies(desk_type(), sys.stdin.buffer)
    if command == 'history':
        return iter((verify_history(sys.stdin.buffer),))
    if command == 'views':
        return recorded_views(sys.stdin.buffer)
    corpus = Corpus.load(args.corpus)
    if command == 'audit':
        return audit_view(corpus, sys.stdin.buffer)
    if command == 'reconcile':
        return iter((reconcile(corpus, sys.stdin.buffer),))
    if command == 'membership':
        return membership(corpus, sys.stdin.buffer)
    if command == 'compare-cohorts':
        return compare_cohorts(corpus, sys.stdin.buffer)
    if command == 'coverage':
        return coverage(corpus, sys.stdin.buffer)
    return produce(corpus, sys.stdin.buffer)


def main(desk_type=Desk):
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest='command', required=True)
    subs.add_parser('session')
    subs.add_parser('history')
    subs.add_parser('views')
    for command in ('summarize', 'audit', 'reconcile', 'membership', 'compare-cohorts', 'coverage'):
        subs.add_parser(command).add_argument('corpus')
    args = parser.parse_args()
    sys.set_int_max_str_digits(0)
    try:
        for row in run(args.command, args, desk_type):
            sys.stdout.buffer.write(encode(row).encode('utf-8'))
            sys.stdout.buffer.flush()
    except (Invalid, OSError) as error:
        parser.exit(2, f'{error}\n')
    return 0


def replay_main(receiver=PUBLIC_DESK, extra=()):
    parser = argparse.ArgumentParser(description='Replay recorded cohort exports and their real publication.')
    parser.add_argument('corpus')
    parser.add_argument('requests')
    args = parser.parse_args()
    sys.set_int_max_str_digits(0)
    try:
        for line in replay(args.corpus, args.requests, receiver, extra):
            sys.stdout.buffer.write(line)
    except (Invalid, OSError, subprocess.CalledProcessError) as error:
        parser.exit(2, f'{error}\n')
    return 0
