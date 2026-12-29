"""Stable callable adapters for automation and desktop; no shell bridge."""
from ppb.authoring.pipeline import Pipeline


def mix_inventory(source, output):
    from ppb.authoring.content_mix import write_xml
    return write_xml(source, output)


def strategy_propose(value):
    from ppb.authoring.strategy import propose
    return propose(value)


def strategy_template(brief, candidates):
    from ppb.rendering.template import template_choice
    return template_choice(brief, candidates)


def mix_fit(source, units):
    from ppb.authoring import content_mix
    return content_mix.match(content_mix.inspect(source), units)


def mix_prompt(source, units):
    from ppb.authoring import content_mix
    return {'prompt':content_mix.fit_prompt(source, units)}


def research_collect(db, source, uri='', ocr=False):
    from ppb.authoring.research import Research
    return Research(db).collect(source, uri, ocr)


def research_search(db, query, limit=8):
    from ppb.authoring.research import Research
    return Research(db).find(query, limit)


def research_note(db, note):
    from ppb.authoring.research import Research
    return Research(db).add_note(note)


def research_notes(db, limit=30):
    from ppb.authoring.research import Research
    return Research(db).notes(limit)


def pipeline_enqueue(db, plan):
    return Pipeline(db).enqueue(plan)


def pipeline_status(db, job=None):
    return Pipeline(db).status(job)


def pipeline_run(db, stages=12):
    """Drain a bounded number of FIFO stages or stop at an operator checkpoint."""
    if type(stages) is not int or not 1 <= stages <= 32:
        raise ValueError('Run 1–32 stages per call')
    engine = Pipeline(db)
    for _ in range(stages):
        row = engine.tick()
        if row['status'] not in ('queued','done','failed'):
            return row
    return row


def pipeline_submit(db, job, response):
    return Pipeline(db).submit(job, response)


def pipeline_review(db, job, approve):
    return Pipeline(db).review(job, approve)


def pipeline_recover(db, job, confirmed_stopped=False):
    return Pipeline(db).recover(job, confirmed_stopped)


def pipeline_resolve(db, job, request_id, action, response=None, path=None):
    return Pipeline(db).resolve(job, request_id, action, response, path)


def pipeline_diagnostics(db, job):
    return Pipeline(db).diagnostics(job)


OPERATIONS = {
    'mix-inventory':mix_inventory,'mix-fit':mix_fit,'mix-prompt':mix_prompt,
    'strategy-propose':strategy_propose,'strategy-template':strategy_template,
    'research-collect':research_collect,'research-search':research_search,
    'research-note':research_note,'research-notes':research_notes,
    'pipeline-diagnostics':pipeline_diagnostics, 'pipeline-resolve':pipeline_resolve, 'pipeline-enqueue':pipeline_enqueue,'pipeline-status':pipeline_status,'pipeline-run':pipeline_run,
    'pipeline-submit':pipeline_submit,'pipeline-review':pipeline_review,'pipeline-recover':pipeline_recover,
}
