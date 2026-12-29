"""Exercise replacement at the boundary without requiring a rewritten provider."""
from dataclasses import replace
import json
import subprocess
import sys

import pytest

from ppb.authoring.contracts import PORTS
from ppb.authoring.pipeline import Pipeline
from ppb.authoring.strategy import propose
from ppb.modular.registry import MODULES, inventory

INPUT = {'topic':'Pilot','audience':'Owners','decision':'Run pilot','barrier':'risk',
         'success':'Record decision','availableRoles':['Slide']}


def unavailable(_):
    raise ModuleNotFoundError('private path must not leak')


def test_missing_provider_roundtrip(tmp_path):
    db = tmp_path/'queue.sqlite'; ports = PORTS | {'strategy.v1':replace(PORTS['strategy.v1'], run=unavailable)}
    q = Pipeline(db, ports=ports)
    key = q.enqueue([{'port':'strategy.v1','args':INPUT},
                     {'port':'template.v1','args':{'candidates':['templates/Template.pptx']}}])['jobId']
    blocked = q.tick(); ticket = blocked['ticket']; token = ticket['requestId']
    assert blocked['status']=='waiting_module' and 'private path' not in json.dumps(blocked)
    assert q.diagnostics(key)[0]['code']=='PPB_MODULE_UNAVAILABLE'
    assert q.tick()['status']=='waiting_module'
    result = propose(INPUT)
    envelope = ticket['responseEnvelope'] | {'result': result}
    with pytest.raises(ValueError, match='not active'):
        q.resolve(key,'wrong','submit_result',envelope)
    with pytest.raises(ValueError, match='decision'):
        q.resolve(key,token,'submit_result',envelope | {'result':result | {'decision':'changed'}})
    assert q.status(key)['status']=='waiting_module'
    response = tmp_path/'response.json'; response.write_text(json.dumps(envelope),encoding='utf-8')
    reopened = Pipeline(db, ports=ports)
    assert reopened.resolve(key,token,'submit_file',path=response)['status']=='waiting_review'
    assert reopened.review(key, True)['status']=='queued'
    assert reopened.tick()['results']['template.v1']['status']=='candidate'
    assert len(reopened.diagnostics(key))==1


def test_parallel_replacement_skips_only_the_substituted_port(tmp_path):
    ports = PORTS | {'research.find.v1':replace(PORTS['research.find.v1'],run=unavailable)}
    q = Pipeline(tmp_path/'queue.sqlite',ports=ports)
    key = q.enqueue([{'port':'strategy.v1','args':INPUT}, [
        {'port':'template.v1','args':{'candidates':['templates/Template.pptx']}},
        {'port':'research.find.v1','args':{'query':'baseline','db':'missing.sqlite'}}]])['jobId']
    q.tick(); q.review(key,True)
    ticket = q.tick()['ticket']
    args = (key,ticket['requestId'])
    assert q.resolve(*args,'retry')['status']=='queued'
    fresh = q.tick()['ticket']
    with pytest.raises(ValueError,match='not active'):
        q.resolve(*args,'cancel')
    response = fresh['responseEnvelope'] | {'result':{'passages':[]}}
    q.resolve(key,fresh['requestId'],'submit_result',response)
    out = q.tick()
    assert out['status']=='done' and out['results']['research.find.v1']=={'passages':[]}
    assert out['results']['template.v1']['status']=='candidate'


def test_real_absent_module_still_allows_recovery_from_command_line(tmp_path):
    """Force an actual import failure with unmodified production port adapters."""
    code = '''
import json, sys
from ppb.authoring.pipeline import Pipeline
sys.modules['ppb.authoring.strategy'] = None
q=Pipeline(sys.argv[1]); args=json.loads(sys.argv[2]); q.enqueue([{'port':'strategy.v1','args':args}, {'port':'template.v1','args':{'candidates':['templates/Template.pptx']}}]); row=q.tick(); assert row['status']=='waiting_module'; t=row['ticket']; q.resolve(1,t['requestId'],'submit_result',t['responseEnvelope'] | {'result':json.loads(sys.argv[3])}); q.review(1,True); print(q.tick()['status'])
'''
    state = subprocess.check_output([sys.executable,'-c',code,str(tmp_path/'q.sqlite'),json.dumps(INPUT),json.dumps(propose(INPUT))],text=True)
    assert state.strip()=='done'


def test_module_surfaces_only_offer_registered_actions():
    payload = inventory()['modules']
    from ppb.advanced.service import Workbench
    wb=Workbench()
    try:
        assert set(payload)==set(MODULES)
        for module in payload.values():
            assert set(module['actions']) <= set(wb.operations)
            assert 'availableUpdate' in module
    finally:
        wb.close()
