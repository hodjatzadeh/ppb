"""Durable FIFO with explicit human review and versioned module substitution."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
from pathlib import Path
import sqlite3
from uuid import uuid4

from ppb.authoring.contracts import LINKS, PORTS
from ppb.modular.recovery import MAX_RESPONSE, read_response, ticket as recovery_ticket


def _dump(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False)


class Pipeline:
    """One FIFO writer per database. Waiting head blocks the queue by design."""
    def __init__(self, database, ports=None, links=None):
        self.path = Path(database)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.ports = PORTS if ports is None else ports
        self.links = LINKS if links is None else links
        with self._db() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS pipeline_job (
                id INTEGER PRIMARY KEY AUTOINCREMENT, status TEXT NOT NULL,
                position INTEGER NOT NULL, plan TEXT NOT NULL, results TEXT NOT NULL,
                ticket TEXT, error TEXT)''')
            db.execute('''CREATE TABLE IF NOT EXISTS pipeline_diagnostic (
                sequence INTEGER PRIMARY KEY, job_id INTEGER NOT NULL, event TEXT NOT NULL)''')

    @contextmanager
    def _db(self, write=False):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        try:
            with db:
                if write:
                    db.execute('BEGIN IMMEDIATE')
                yield db
        finally:
            db.close()

    def enqueue(self, plan):
        if not isinstance(plan,list) or not 1 <= len(plan) <= 12:
            raise ValueError('Supply 1–12 ordered stages; a parallel stage is a list of 2–4 steps')
        normalized, seen = [], set()
        for group in plan:
            steps = group if isinstance(group,list) else [group]
            if not 1 <= len(steps) <= 4:
                raise ValueError('Parallel work is bounded to four operations')
            stage = []
            for step in steps:
                if not isinstance(step,dict) or set(step)-{'port','args','mode'}:
                    raise ValueError('Each step must have port, args and optional mode')
                name = step.get('port')
                args = step.get('args')
                mode = step.get('mode','local')
                if not isinstance(name,str) or name not in self.ports or not isinstance(args,dict):
                    raise ValueError('Unknown port or missing args object')
                if mode not in ('local','ai'):
                    raise ValueError('Use local or ai mode')
                port = self.ports[name]
                if mode == 'ai' and not port.prompt:
                    raise ValueError(f'{name} cannot be delegated to AI')
                if len(steps)>1 and (not port.parallel_safe or mode!='local'):
                    raise ValueError(f'{name} cannot run in a parallel stage')
                if port.after and not any(dep in seen for dep in port.after):
                    raise ValueError(f'{name} needs an earlier stage: {", ".join(port.after)}')
                example = dict(args)
                injected = set()
                for (prior, current), field in self.links.items():
                    if current == name and prior in seen:
                        if field in example:
                            raise ValueError(f'{field} comes from {prior}; do not supply it twice')
                        if self.ports[prior].output is not port.input.model_fields[field].annotation:
                            raise ValueError(f'Incompatible contracts {prior} → {name}')
                        # Validate all supplied args and the automatic field's type at execution.
                        example[field] = None
                        injected.add(field)
                try:
                    port.input.model_validate(example)
                except ValueError as exc:
                    if any(len(e['loc']) != 1 or e['loc'][0] not in injected for e in exc.errors()):
                        raise
                stage.append({'port':name,'args':args,'mode':mode})
            names = {x['port'] for x in stage}
            if len(names) != len(stage) or seen & names:
                raise ValueError('Use each versioned port at most once per plan')
            normalized.append(stage)
            seen.update(names)
        with self._db(write=True) as db:
            row = db.execute('INSERT INTO pipeline_job(status,position,plan,results) VALUES (?,?,?,?)',
                             ('queued',0,_dump(normalized),'{}'))
            return {'jobId':row.lastrowid, 'status':'queued'}

    def status(self, job=None):
        with self._db() as db:
            if job is None:
                return [dict(x) for x in db.execute('SELECT id,status,position,error FROM pipeline_job ORDER BY id DESC LIMIT 100')]
            row = db.execute('SELECT * FROM pipeline_job WHERE id=?',(job,)).fetchone()
            if row is None:
                raise ValueError(f'Unknown job {job}')
            return {k:(json.loads(row[k]) if row[k] is not None and k in ('plan','results','ticket') else row[k]) for k in row.keys()}

    def _input(self, step, results):
        args = dict(step['args'])
        for (prior, current), name in self.links.items():
            if current == step['port'] and prior in results:
                args[name] = results[prior]
        return self.ports[step['port']].input.model_validate(args)

    def _result(self, step, results):
        port = self.ports[step['port']]
        inputs = self._input(step, results)
        output = port.output.model_validate(port.run(inputs.model_dump()))
        if port.check:
            port.check(output, inputs)
        return output.model_dump()

    def tick(self):
        """Run at most one stage; stage claims are atomic across independent clients."""
        with self._db(write=True) as db:
            row = db.execute("SELECT * FROM pipeline_job WHERE status NOT IN ('done','failed','cancelled') ORDER BY id LIMIT 1").fetchone()
            if row is None:
                return {'status':'idle'}
            key, status, index = row['id'], row['status'], row['position']
            if status != 'queued':
                return {'jobId':key,'status':status}
            plan, results = json.loads(row['plan']), json.loads(row['results'])
            db.execute("UPDATE pipeline_job SET status='running' WHERE id=?",(key,))
        stage = plan[index]
        # A partial stage may have one or more explicitly supplied results.
        pending = [step for step in stage if step['port'] not in results]

        def attempt(step):
            try:
                return self._result(step, results), None
            except Exception as exc:
                return None, exc

        try:
            if len(pending) > 1:
                with ThreadPoolExecutor(max_workers=len(pending), thread_name_prefix='ppb-read') as workers:
                    attempts = list(workers.map(attempt, pending))
            else:
                attempts = [attempt(step) for step in pending]
            for step, (_, exc) in zip(pending, attempts):
                if exc is not None:
                    ticket = recovery_ticket(key, index, step['port'], self.ports[step['port']], exc)
                    self._save(key, 'running', 'waiting_module', ticket=ticket)
                    return self.status(key)
            additions = {step['port']: value for step, (value, _) in zip(pending, attempts)}
            step = stage[0]
            if step['mode']=='ai' or step['port']=='strategy.v1':
                if step['mode']=='ai':
                    draft = additions[step['port']]
                    ticket = {'jobId':key,'step':index,'port':step['port'],'requestId':uuid4().hex}
                    try:
                        ticket['prompt'] = self.ports[step['port']].prompt(self._input(step,results).model_dump(),draft)
                    except Exception as exc:
                        ticket = recovery_ticket(key, index, step['port'], self.ports[step['port']], exc)
                        self._save(key, 'running', 'waiting_module', ticket=ticket)
                        return self.status(key)
                    ticket['responseEnvelope'] = {k:v for k,v in ticket.items() if k!='prompt'} | {'result':draft}
                    newstate = 'waiting_ai'
                else:
                    ticket = {'proposal':additions[step['port']]}
                    newstate = 'waiting_review'
                self._save(key, 'running', newstate, ticket=ticket)
            else:
                results.update(additions)
                self._save(key, 'running', 'done' if index+1==len(plan) else 'queued', position=index+1, results=results)
        except Exception as exc:
            # Recovery is explicit; do not let a late worker overwrite a changed job.
            self._save(key, 'running', 'failed', error=f'PPB_PIPELINE_FAILURE: {type(exc).__name__}')
        return self.status(key)

    def _save(self, key, previous, state, *, position=None, results=None, ticket=None, error=None, request_ticket=None):
        with self._db(write=True) as db:
            updated = db.execute('''UPDATE pipeline_job SET status=?,position=COALESCE(?,position),
                results=COALESCE(?,results),ticket=?,error=? WHERE id=? AND status=?
                AND (? IS NULL OR ticket=?)''',
                (state,position,None if results is None else _dump(results),
                 None if ticket is None else _dump(ticket),error,key,previous,
                 None if request_ticket is None else _dump(request_ticket),
                 None if request_ticket is None else _dump(request_ticket)))
            if updated.rowcount != 1:
                raise ValueError('Job state changed; inspect it before retrying')
            if state == 'waiting_module':
                db.execute('INSERT INTO pipeline_diagnostic(job_id,event) VALUES (?,?)',
                           (key, _dump(ticket['diagnostic'])))

    def submit(self, job, response):
        row = self.status(job)
        if row['status'] != 'waiting_ai':
            raise ValueError('Job is not waiting for an AI result')
        ticket = row['ticket']
        fields = ('jobId','step','port','requestId')
        if (not isinstance(response,dict) or set(response)!=set(fields)|{'result'} or
                any(response[k]!=ticket[k] for k in fields)):
            raise ValueError('Response is for a different request or has incorrect envelope keys')
        step = row['plan'][row['position']][0]
        port = self.ports[step['port']]
        output = port.output.model_validate(response['result'])
        if port.check:
            port.check(output,self._input(step,row['results']))
        self._save(job,'waiting_ai','waiting_review',ticket={'proposal':output.model_dump()})
        return self.status(job)

    def review(self, job, approve):
        row = self.status(job)
        if row['status']!='waiting_review' or type(approve) is not bool:
            raise ValueError('Job needs a review and approve must be a boolean')
        if not approve:
            self._save(job,'waiting_review','cancelled')
        else:
            pos = row['position']
            results = row['results'] | {row['plan'][pos][0]['port']:row['ticket']['proposal']}
            self._save(job,'waiting_review','done' if pos+1==len(row['plan']) else 'queued',position=pos+1,results=results)
        return self.status(job)

    def recover(self, job, confirmed_stopped=False):
        """Requeue a stage only after the operator confirms the old worker is gone."""
        if confirmed_stopped is not True:
            raise ValueError('Confirm the old process stopped before recovering its claim')
        self._save(job,'running','queued')
        return self.status(job)

    def resolve(self, job, request_id, action, response=None, path=None):
        """Retry, cancel, or explicitly submit one result for the blocked port."""
        row = self.status(job)
        if row['status'] != 'waiting_module' or row['ticket']['requestId'] != request_id:
            raise ValueError('This recovery request is not active')
        ticket = row['ticket']
        if action in ('retry', 'cancel'):
            if response is not None or path is not None:
                raise ValueError('Retry and cancel do not take a replacement')
            self._save(job, 'waiting_module', 'queued' if action == 'retry' else 'cancelled',
                       request_ticket=ticket)
            return self.status(job)
        if action == 'submit_file' and response is None and path is not None:
            response = read_response(path)
        elif action != 'submit_result' or path is not None:
            raise ValueError('Use submit_result with a JSON object or submit_file with a local path')
        expected = ticket['responseEnvelope']
        if (not isinstance(response, dict) or set(response) != set(expected) or
                any(type(response[k]) is not type(v) or response[k] != v
                    for k, v in expected.items() if k != 'result')):
            raise ValueError('Replacement does not match the recovery request envelope')
        if len(_dump(response).encode('utf-8')) > MAX_RESPONSE:
            raise ValueError('Recovery response exceeds 512,000 bytes')
        position = row['position']
        step = next(s for s in row['plan'][position] if s['port'] == ticket['port'])
        port = self.ports[step['port']]
        value = port.output.model_validate(response['result'])
        if port.check:
            port.check(value, self._input(step, row['results']))
        if step['port'] == 'strategy.v1':
            self._save(job, 'waiting_module', 'waiting_review',
                       ticket={'proposal': value.model_dump()}, request_ticket=ticket)
        else:
            linked = row['results'] | {step['port']: value.model_dump()}
            self._save(job, 'waiting_module', 'queued', results=linked, request_ticket=ticket)
        return self.status(job)

    def diagnostics(self, job):
        """Read recent structured recovery events, including ones already resolved."""
        self.status(job)
        with self._db() as db:
            return [json.loads(row[0]) for row in db.execute(
                'SELECT event FROM pipeline_diagnostic WHERE job_id=? ORDER BY sequence DESC LIMIT 100', (job,))]
