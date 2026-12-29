"""Generate strategy-independent sample input; no narration or claimed research."""
import json
from pathlib import Path

from ppb.serialization.readers import read


def document():
    doc = read(Path(__file__).with_name('basic.xml')).to_dict()
    section = doc['presentation']['sections'][0]
    examples = [
        ('PROCESS', 'Deployment steps', 'Plan and deliver', [('Review', 'Confirm scope and audience.'), ('Design', 'Choose layouts and evidence.'), ('Build', 'Assemble and check the deck.'), ('Release', 'Export and verify the files.')]),
        ('TIMELINE', 'Release timeline', 'Sequence the milestones', [('Draft', 'Write the first specification.'), ('Pilot', 'Test the full workflow.'), ('Launch', 'Publish the first release.'), ('Improve', 'Review user feedback.')]),
        ('GENERAL', 'Quality criteria', 'Check readiness', [('Clarity', 'One clear point per slide.'), ('Evidence', 'Sources support the claims.'), ('Delivery', 'Speaker notes are separate.')]),
    ]
    section['slides'] = []
    for i, (category, title, heading, pairs) in enumerate(examples, 1):
        items = [dict(title=t, body=b, **({'year': str(2023+n)} if category == 'TIMELINE' else {})) for n, (t,b) in enumerate(pairs)]
        section['slides'].append(dict(id=f'curated_{i}', title=title, heading=heading,
                                      content=[dict(id=f'visual_{i}', type='curated', title=title, category=category, items=items)]))
    return doc


if __name__ == '__main__':
    print(json.dumps(document(), indent=2))
