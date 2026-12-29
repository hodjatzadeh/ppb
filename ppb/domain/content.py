"""Shared text representation and limits for slides with a visual."""
from ppb.domain.model import ListBlock, Paragraph

MAX_VISUAL_BODY = 420


def body_text(blocks):
    rows = []
    for block in blocks:
        if isinstance(block, Paragraph):
            rows.append(f'{block.title}\n{block.text}')
        elif isinstance(block, ListBlock):
            items = (f'{i}. {item}' if block.ordered else f'• {item}' for i, item in enumerate(block.items, 1))
            rows.append(block.title + '\n' + '\n'.join(items))
    return '\n\n'.join(rows)


def fits_visual_body(blocks):
    text = body_text(blocks)
    return len(text) <= MAX_VISUAL_BODY and len(text.splitlines()) <= 7
