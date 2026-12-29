"""Stable strategy contracts, available even when a provider is not."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

Barrier = Literal['trust','complexity','direction','definition','risk','delay','proof','ownership','options','identity']
Role = Literal['Slide','Slide2C','SlideCompare']

class Model(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, str_strip_whitespace=True)


class StrategyInput(Model):
    topic: str = Field(min_length=1, max_length=180)
    audience: str = Field(min_length=1, max_length=220)
    decision: str = Field(min_length=1, max_length=240)
    barrier: Barrier
    success: str = Field(min_length=1, max_length=250)
    availableRoles: list[Role] = Field(default_factory=lambda:['Slide'], min_length=1, max_length=3)


class SectionPlan(Model):
    name: str = Field(min_length=1, max_length=100)
    rationale: str = Field(min_length=1, max_length=480)
    evidenceNeeded: str = Field(min_length=1, max_length=380)
    slideRole: Role


class Brief(Model):
    route: str = Field(min_length=1, max_length=90)
    supportingRoute: str = Field(min_length=1, max_length=90)
    tone: str = Field(min_length=1, max_length=140)
    overallRationale: str = Field(min_length=1, max_length=1400)
    sections: list[SectionPlan] = Field(min_length=2, max_length=8)
    decision: str = Field(min_length=1, max_length=240)
    success: str = Field(min_length=1, max_length=250)
    state: Literal['proposed'] = 'proposed'


def check_brief(brief, inputs):
    """Schema is necessary but not sufficient: do not change the approved request."""
    if brief.decision != inputs.decision or brief.success != inputs.success:
        raise ValueError('The decision and success criterion must match the user request')
    if any(s.slideRole not in inputs.availableRoles for s in brief.sections):
        raise ValueError('Proposed section role is not available in the input template')


