from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

from residualdesk.dataset import Summary
from residualdesk.exports import replay
from residualdesk.exports.protocol import Exchange, dialogue, snapshots, verify_receipt
from residualdesk.exports.transcript import compare, recorded_views
from residualdesk.io import Invalid


ROOT = Path(__file__).resolve().parents[1]


def item(name, members=('a','b','c'), scope='one', total=5):
    return {'snapshot':scope,'name':name,'members':list(members),'total':total}


def wire(*records):
    return BytesIO(''.join(json.dumps(row) + '\n' for row in records).encode())


class TestExports(TestCase):
    def setUp(self):
        self.rows = tuple(map(Summary.from_json, [item('north'),item('south'),item('central')]))

    def cli(self, command, *args, source=None):
        return subprocess.run([sys.executable, '-B', str(ROOT/'pilot/desk.py'), command, *map(str,args)],
                              input=source, capture_output=True, check=True, timeout=8)

    def test_round_trip_real_replay(self):
        replies = [json.loads(row) for row in replay(ROOT/'cases/corpus.json', ROOT/'cases/replay.ndjson')]
        self.assertEqual(len(replies), 4)
        self.assertEqual(replies[0], {'staged':'eval','count':2})
        self.assertEqual(replies[1]['published']['name'],'slice')
        self.assertEqual(replies[-1], {'snapshot':'eval', 'public':[replies[1]['published'],
                         *(row['published'] for row in replies[2]['receipts'] if 'published' in row)]})

    def test_odd_membership_complete(self):
        # TRAP-33: preserve the whole odd-width view across pipe replay.
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        members = [f'resid-{i:04d}' for i in range(513)]
        values = {name:i-200 for i,name in enumerate(members)}
        corpus = root/'corpus'
        requests = root/'requests'
        corpus.write_text(json.dumps({'one':values}))
        a = {'snapshot':'one', 'name':'odd','members':members}
        b = {'snapshot':'one', 'name':'prefix','members':members[:3]}
        c = {'snapshot':'one', 'name':'ending','members':members[-3:]}
        requests.write_bytes(wire(a,b,c).read())
        rows = [json.loads(reply) for reply in replay(corpus,requests)][-1]['public']
        wide, = [row for row in rows if row['name']=='odd']
        self.assertEqual(wide['members'],members)
        self.assertEqual(wide['total'],sum(values.values()))

    def test_replay_rejects_noncontiguous_snapshot(self):
        middle = tuple(Summary.from_json(item(row.name,scope='two')) for row in self.rows)
        all_snapshots = [*self.rows,*middle,*self.rows]
        with self.assertRaisesRegex(Invalid,'noncontiguous_replay_snapshot'):
            list(snapshots(all_snapshots))

    def test_replay_rejects_wrong_group_width(self):
        with self.assertRaisesRegex(Invalid,'replay_expected_three_cohorts'):
            list(snapshots(self.rows[:2]))
        with self.assertRaisesRegex(Invalid,'replay_expected_three_cohorts'):
            list(snapshots(self.rows[:1]*3))

    def test_request_sequence_keeps_peer_after_stage(self):
        stage, direct, release, readback = dialogue('one',self.rows)
        self.assertEqual(stage['summaries'],[row.as_dict() for row in self.rows[:2]])
        self.assertEqual(direct,{'op':'publish','summary':self.rows[2].as_dict()})
        self.assertEqual(release,{'op':'release','job':'one'})
        self.assertEqual(readback,{'op':'show','snapshot':'one'})

    def test_held_rows_validate_without_total(self):
        self.assertFalse(verify_receipt({'held':'north','reason':'policy'},self.rows[0]))
        with self.assertRaisesRegex(Invalid,'receipt_fields'):
            verify_receipt({'held':'north','reason':'policy','total':5},self.rows[0])

    def test_foreign_receipt_rejected(self):
        exchange = Exchange('one',self.rows)
        exchange.staged({'staged':'one','count':2})
        exchange.direct({'published':self.rows[2].as_dict()})
        with self.assertRaisesRegex(Invalid,'receipt_identity'):
            exchange.released({'released':'one','receipts':[{'held':'unknown','reason':'policy'},
                                                           {'published':self.rows[1].as_dict()}]})

    def test_replay_ignores_holds_in_view_comparison(self):
        exchange = Exchange('one',self.rows)
        north, south, centre = self.rows
        exchange.direct({'published':centre.as_dict()})
        exchange.released({'released':'one','receipts':[{'held':north.name,'reason':'policy'}, {'published':south.as_dict()}]})
        exchange.shown({'snapshot':'one','public':[centre.as_dict(),south.as_dict()]})
        with self.assertRaisesRegex(Invalid,'incomplete_readback'):
            exchange.shown({'snapshot':'one','public':[centre.as_dict()]})

    def test_copy_views_and_cli_audit(self):
        replayed = b''.join(replay(ROOT/'cases/corpus.json',ROOT/'cases/replay.ndjson'))
        result = self.cli('views',source=replayed)
        [view] = list(recorded_views(BytesIO(result.stdout)))
        audited = self.cli('audit', ROOT/'cases/corpus.json',source=result.stdout)
        self.assertEqual(json.loads(audited.stdout), {'snapshot':'eval','published_count':len(view['public']),'mismatches':[]})
        history = self.cli('history', source=replayed)
        self.assertEqual(json.loads(history.stdout),{'checked_views':1,'issued_rows':len(view['public']),
                                                     'held_rows':3-len(view['public'])})

    def test_views_reject_wrong_scope_and_repeat(self):
        options = ([item('m',scope='wrong')],[item('m'),item('m')])
        for selection,error in zip(options,('view_snapshot','view_names')):
            with self.subTest(selection=selection), self.assertRaisesRegex(Invalid,error):
                list(recorded_views(wire({'snapshot':'one','public':selection})))

    def test_transcript_comparison(self):
        expected = wire({'x':1,'y':2},{'x':3},{'x':4})
        actual = wire({'y':2,'x':1},{'x':5})
        self.assertEqual(list(compare(expected,actual)),[{'line':2,'kind':'different_reply','expected':{'x':3},'actual':{'x':5}},
                                                         {'line':3,'kind':'missing_reply','expected':{'x':4}}])
        self.assertEqual(list(compare(wire(),wire({'x':7}))),[{'line':1,'kind':'extra_reply','actual':{'x':7}}])

    def test_repeat_captured_session_with_errors(self):
        from residualdesk.exports.capture import playback, verify
        with TemporaryDirectory() as directory:
            source = Path(directory)/'source.ndjson'
            expected = Path(directory)/'expected.ndjson'
            commands = (ROOT/'cases/wide.ndjson').read_bytes()
            source.write_bytes(b'bad row\n\n' + commands + b'{"op":"show","snapshot":"eval"}')
            output = list(playback(source))
            self.assertEqual(len(output),6)
            self.assertEqual(json.loads(output[0]),{'error':'invalid_json'})
            self.assertEqual(output[4],output[5])
            expected.write_bytes(b''.join(output))
            self.assertEqual(list(verify(source,expected)),[{'verified_frames':6,'matched_frames':6}])
            expected.write_bytes(b''.join(output[:-1]))
            with self.assertRaisesRegex(Invalid,'capture_expected_missing:6'):
                list(verify(source,expected))
            expected.write_bytes(b''.join([*output,output[-1]]))
            with self.assertRaisesRegex(Invalid,'capture_expected_extra:7'):
                list(verify(source,expected))

    def test_replay_identifies_exact_mismatched_frame(self):
        from residualdesk.exports.capture import playback, verify
        with TemporaryDirectory() as directory:
            source = Path(directory)/'commands'
            expected = Path(directory)/'stdout'
            source.write_bytes((ROOT/'cases/wide.ndjson').read_bytes())
            output = list(playback(source))
            bad = {'snapshot':'eval','public':[]}
            expected.write_bytes(b''.join([*output[:3],wire(bad).read()]))
            difference, stats = list(verify(source,expected))
            self.assertEqual(difference['frame'],4)
            self.assertEqual(difference['expected'],bad)
            self.assertEqual(len(difference['actual']['public']),3)
            self.assertEqual(stats,{'verified_frames':4,'matched_frames':3})
