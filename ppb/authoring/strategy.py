"""Plan a macro argument before research; approval belongs to the operator."""
import json
from ppb.modular.strategy_schema import (
    Brief, Model, SectionPlan, StrategyInput, check_brief,
)

ROUTES = {
    'trust': ('Alliance building','Procedural fairness','constructive, candid'),
    'complexity': ('Intellectual clarity','Discovery','precise, explanatory'),
    'direction': ('Vision','Mental contrasting','concrete, forward-looking'),
    'definition': ('Reframing','Discovery','curious, non-accusatory'),
    'risk': ('Risk resolution','Procedural fairness','calm, conditional'),
    'delay': ('Cost of inaction','Contrast','measured, never alarmist'),
    'proof': ('Demonstration','First visible win','practical, evidence-led'),
    'ownership': ('Psychological ownership','Coalition building','collaborative, explicit'),
    'options': ('Strategic choice architecture','Contrast','neutral, comparative'),
    'identity': ('Alliance building','Endowment effect','respectful, forward-looking'),
}


def propose(value):
    x = StrategyInput.model_validate(value)
    route, support, tone = ROUTES[x.barrier]
    first, middle, last = {
        'trust': ('What the audience already knows','How the evidence was tested','What we can do together'),
        'complexity': ('Define the decision','Expose the dependencies','Resolve the binding constraint'),
        'direction': ('Where we are','Contrast future and obstacles','Commit to the first milestone'),
        'definition': ('Test the current explanation','Compare explanations','Decide using the better frame'),
        'risk': ('Acknowledge the downside','Compare controls and residual exposure','Set the stop or go conditions'),
        'delay': ('Define the status quo','Compare acting now with waiting','Set a justified deadline'),
        'proof': ('Define a representative test','Show results and limits','Verify a first visible win'),
        'ownership': ('Elicit implementation constraints','Compare ways to share ownership','Confirm commitments'),
        'options': ('Define the choices and criteria','Compare the alternatives','Choose or run a decision test'),
        'identity': ('Name what should be preserved','Test old and new stewardship','Agree on measurable behavior'),
    }[x.barrier]
    role = lambda preferred: preferred if preferred in x.availableRoles else x.availableRoles[0]
    return Brief(route=route, supportingRoute=support, tone=tone,
                 overallRationale=f'Frame {x.topic} for {x.audience}. Use {route.lower()} to address {x.barrier}; '
                 f'use {support.lower()} only where it supports the same argument. Close on {x.decision} and state what would disconfirm the recommendation.',
                 sections=[SectionPlan(name=first, rationale='Establish what the audience accepts and define the decision boundary.',
                                       evidenceNeeded='Baseline, stakeholder constraints and their source dates.', slideRole=role('Slide')),
                           SectionPlan(name=middle,rationale='Make the central inference inspectable; distinguish facts, assumptions and competing explanations.',
                                       evidenceNeeded='Comparable observations with units and dates, material counterevidence and limitations.',slideRole=role('SlideCompare')),
                           SectionPlan(name=last,rationale='Converge on a decision that follows from the evidence and is possible to execute.',
                                       evidenceNeeded='Decision threshold, owner, verification criteria and stop condition.',slideRole=role('Slide'))],
                 decision=x.decision, success=x.success).model_dump()


def template_choice(brief, candidates):
    """Compatibility alias for v0.7 caller imports."""
    from ppb.rendering.template import template_choice as choose
    return choose(brief, candidates)


def prompt(inputs, current):
    return ('Propose an ethical, macro-first presentation strategy (not research or slides). Distinguish slide evidence '
            'from spoken delivery. Start with the audience barrier, define the overall and section rationales, tone, '
            'slide roles and evidence requirements. Converge on a decision; preserve audience agency, alternatives and '
            'uncertainty. Do not score absent routes, infer unsupplied facts or approve your own proposal. '
            'Return the requested response envelope, with result using the same keys as this draft.\n'
            + json.dumps({'input':inputs,'draft':current},ensure_ascii=False))
