from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
from unittest import TestCase


ROOT = Path(__file__).resolve().parents[1]


class TestIntegration(TestCase):
    def desk(self, data):
        completed = subprocess.run([sys.executable,'-B',str(ROOT/'pilot/desk.py'),'session'],
                                   input=data,capture_output=True,timeout=8,check=True)
        self.assertFalse(completed.stderr)
        return [json.loads(line) for line in completed.stdout.splitlines()]

    def test_public_case_contract(self):
        for fixture, peer in (('conflict','slice'),('wide','wide')):
            with self.subTest(fixture=fixture):
                data = (ROOT/f'cases/{fixture}.ndjson').read_bytes()
                stage, direct, release, final = self.desk(data)
                self.assertEqual(stage,{'staged':'export','count':2})
                self.assertEqual(direct['published']['name'],peer)
                issued = [row['published'] for row in release['receipts'] if 'published' in row]
                self.assertEqual(final['public'],[direct['published'],*issued])
                for receipt in release['receipts']:
                    if 'held' in receipt:
                        self.assertEqual(set(receipt),{'held','reason'})
                        self.assertNotIn('total',receipt)
                if fixture=='wide':
                    self.assertEqual(len(issued),2)
                else:
                    self.assertEqual(len(issued),1)
                    self.assertEqual(release['receipts'],
                        [{'published':issued[0]},
                         {'held':'right','reason':'sample_reconstruction'}])
                    # Public rows alone must not solve for any single residual.
                    view = final['public']
                    self.assertEqual(len(view),2)
                    self.assertNotIn('right',[row['name'] for row in view])

    def test_conflict_views_cannot_reconstruct_any_sample(self):
        from residualdesk.ledger.privacy import exposed_samples
        data = (ROOT/'cases/conflict.ndjson').read_bytes()
        *_, final = self.desk(data)
        self.assertEqual(exposed_samples(row['members'] for row in final['public']), set())

    def test_live_guarantees_flush_and_recovery(self):
        commands = (ROOT/'cases/wide.ndjson').read_bytes().splitlines(keepends=True)
        with subprocess.Popen([sys.executable,'-B',str(ROOT/'pilot/desk.py'),'session'],
                              stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE) as process:
            try:
                stream = (commands[0],b'{invalid\n',*commands[1:])
                replies = []
                for row in stream:
                    process.stdin.write(row)
                    process.stdin.flush()
                    replies.append(json.loads(process.stdout.readline()))
                self.assertEqual(replies[1],{'error':'invalid_json'})
                self.assertEqual(len(replies[-1]['public']),3)
                process.stdin.close()
                self.assertEqual(process.wait(8),0)
                self.assertFalse(process.stderr.read())
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()

    def test_unbounded_integer_wire_through_cli(self):
        digit = '9'*4400
        template = ('{"op":"publish","summary":{"snapshot":"s","name":"huge",'
                    '"members":["a","b","c"],"total":'+digit+'}}\n{"op":"show","snapshot":"s"}\n').encode()
        process = subprocess.run([sys.executable,'-B',str(ROOT/'pilot/desk.py'),'session'], input=template,
                                 capture_output=True,timeout=8,check=True)
        self.assertEqual(process.stdout.count(digit.encode()),2)
        self.assertFalse(process.stderr)

    def test_counter_client_can_publish_between_stage_and_release(self):
        rows = (ROOT/'cases/conflict.ndjson').read_bytes().splitlines()
        show = json.dumps({'op':'show','snapshot':'eval'}).encode()
        inspect_before = b'\n'.join([rows[0],show,rows[1],show,rows[2],show])+b'\n'
        staged, empty, published, direct, released, full = self.desk(inspect_before)
        self.assertEqual(staged['count'],2)
        self.assertEqual(empty['public'],[])
        self.assertEqual(direct['public'],[published['published']])
        self.assertEqual(full['public'],[*direct['public'],*(r['published'] for r in released['receipts'] if 'published' in r)])
        repeated = self.desk(inspect_before+rows[2]+b'\n'+show+b'\n')
        self.assertEqual(repeated[-2],{'error':'unknown_job'})
        self.assertEqual(repeated[-1],full)

    def test_long_mixed_session_other_snapshot_is_independent(self):
        originals = [json.loads(line) for line in (ROOT/'cases/wide.ndjson').read_bytes().splitlines()]
        requests = []
        for index in range(12):
            key = f'snapshot-{index}'
            stage, direct, release, show = [dict(item) for item in originals]
            stage = {**stage, 'job':key, 'summaries':[{**item,'snapshot':key} for item in stage['summaries']]}
            direct = {**direct, 'summary':{**direct['summary'],'snapshot':key}}
            release = {**release,'job':key}
            show = {**show,'snapshot':key}
            repeated = {'op':'publish','summary':dict(direct['summary'],total=9999)}
            malformed = {'op':'show','wrong_snapshot_field':key}
            requests.extend((stage,direct,malformed,release,show,repeated,show))
        data = b''.join(json.dumps(row).encode()+b'\n' for row in requests)
        replies = self.desk(data)
        self.assertEqual(len(replies),len(requests))
        for index in range(12):
            stage,direct,error,release,show,duplicate,after = replies[index*7:index*7+7]
            self.assertEqual(stage['staged'],f'snapshot-{index}')
            self.assertEqual(error,{'error':'invalid_fields'})
            self.assertEqual(duplicate,{'held':'wide','reason':'duplicate_name'})
            self.assertEqual(show,after)
            self.assertEqual(len(show['public']),3)
            self.assertEqual(len(release['receipts']),2)
            self.assertEqual(direct['published']['total'],14)

    def test_audit_view_reads_large_wire_and_preserves_signed_delta(self):
        line = {'snapshot':'eval','public':[{'snapshot':'eval','name':'left','members':['a','b','e'],'total':2**100}]}
        raw = json.dumps(line).encode()+b'\n'
        arguments = [sys.executable,'-B',str(ROOT/'pilot/desk.py'),'audit',str(ROOT/'cases/corpus.json')]
        result = subprocess.run(arguments,input=raw,capture_output=True,check=True,timeout=8)
        self.assertEqual(json.loads(result.stdout),{'snapshot':'eval','published_count':1,
                         'mismatches':[{'name':'left','published':2**100,'expected':15}]})
        self.assertFalse(result.stderr)
