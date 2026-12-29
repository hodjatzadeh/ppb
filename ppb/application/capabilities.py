"""Author-facing subset of renderer features, with schema-derived field limits."""
from ppb.domain.visuals import VISUAL_MODELS


def _fields(model):
    schema = model.model_json_schema()
    fields = {name: rule for name, rule in schema['properties'].items() if name not in ('id', 'type')}
    if '$defs' in schema:
        fields['items'] = {**fields['items'], 'items': schema['$defs']['CuratedItem']}
    return fields


CAPABILITIES = {
    'paragraph': {'fields': ['title', 'text']},
    'list': {'fields': ['title', 'items', 'ordered'], 'nested': False},
    **{kind: {'fields': _fields(model)} for kind, model in VISUAL_MODELS.items()},
}
CAPABILITIES['chart']['rules'] = 'One series. Use unique categories and one finite value per category, abs(value) <= 10^12. Bar or line only. Use sourced data.'
CAPABILITIES['photo']['rules'] = 'Local PNG/JPEG basename only. User supplies the actual file, max 15 MiB and 16 megapixels. No fetch or invented assets.'
CAPABILITIES['process']['rules'] = '2–6 ordered steps, at most 24 characters each; editable vertical shape cards, not SmartArt.'
VISUAL_RULES = 'One visual per single-column slide only. When keeping body text alongside a visual, use at most 420 characters (including titles, bullets and newlines) and 7 lines. No calculated or placeholder data.'
UNAVAILABLE = ['SmartArt', 'arbitrary diagrams', 'visuals in two-column or comparison layouts']

CAPABILITIES['curated']['rules'] = 'Only when local curated assets are installed: PROCESS 4, TIMELINE 4, GENERAL 3. Each item uses a short title (20 chars) and body (70 chars), TIMELINE also needs ascending four-digit years as strings. No other body on that slide; no percent or count reduction.'
