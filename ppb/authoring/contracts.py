"""Versioned pipeline ports and explicitly substitutable operations."""
from dataclasses import dataclass
from typing import Callable, Literal
from pydantic import BaseModel, ConfigDict, Field
from ppb.modular.strategy_schema import Brief, StrategyInput, check_brief


def propose(value):
    from ppb.authoring.strategy import propose as provider
    return provider(value)


def prompt(inputs, draft):
    from ppb.authoring.strategy import prompt as provider
    return provider(inputs, draft)


class Record(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)


class Query(Record):
    db: str = Field(min_length=1, max_length=4096)
    query: str = Field(min_length=1, max_length=400)
    limit: int = Field(default=8, ge=1, le=20)


class Passage(Record):
    passageId: int = Field(gt=0)
    sourceId: str
    name: str
    uri: str
    locator: str
    text: str
    rank: float


class Passages(Record):
    passages: list[Passage] = Field(max_length=20)


class TemplateRequest(Record):
    brief: Brief
    candidates: list[str] = Field(min_length=1, max_length=25)


class TemplateChoice(Record):
    status: Literal["candidate", "needs-template"]
    selected: str | None
    candidates: list[dict]
    rationale: str


@dataclass(frozen=True)
class Port:
    input: type[BaseModel]
    output: type[BaseModel]
    run: Callable
    prompt: Callable | None = None
    check: Callable | None = None
    parallel_safe: bool = False
    after: tuple[str, ...] = ()


def search(value):
    from ppb.advanced.evidence import Evidence
    index = Evidence.existing(value['db'])
    return {'passages':index.find(value['query'],value['limit'])}


def check_template(output, inputs):
    if output.status == "candidate" and output.selected not in inputs.candidates:
        raise ValueError("Select one of the supplied candidates")
    if output.status == "needs-template" and output.selected is not None:
        raise ValueError("No candidate may be selected for needs-template")


def choose(value):
    from ppb.rendering.template import template_choice
    return template_choice(value['brief'],value['candidates'])


PORTS = {
    'strategy.v1':Port(StrategyInput,Brief,propose,prompt,check_brief),
    'template.v1':Port(TemplateRequest,TemplateChoice,choose,check=check_template,parallel_safe=True,after=('strategy.v1',)),
    # The read-only retrieval uses the existing DB. The operator indexes sources before enqueueing.
    'research.find.v1':Port(Query,Passages,search,parallel_safe=True,after=('strategy.v1','template.v1')),
}
LINKS = {('strategy.v1','template.v1'):'brief'}
