ROLE_SLOTS = {
    'Cover': (0,), 'Presentation': (0,10,11), 'Section': (0,1,10),
    'Slide': (0,13,14), 'Slide2C': (0,13,14), 'SlideCompare': (0,13,14,15),
    'References': (14,), 'Final': (0,),
}
ALIASES = {'MainTitle':'Presentation', 'Reference':'References'}


def resolve(prs):
    mapped={}
    for master in prs.slide_masters:
        for layout in master.slide_layouts:
            role=ALIASES.get(layout.name, layout.name)
            if role not in ROLE_SLOTS: continue
            if role in mapped: raise ValueError(f'Duplicate template role: {role}')
            slots={p.placeholder_format.idx for p in layout.placeholders}
            if missing := set(ROLE_SLOTS[role])-slots:
                raise ValueError(f'Template role {role}: missing placeholders {sorted(missing)}')
            mapped[role]=layout
    if missing := ROLE_SLOTS.keys()-mapped.keys():
        raise ValueError(f'Template missing layouts: {sorted(missing)}')
    return mapped


def template_choice(brief, candidates):
    """Select a deck by section roles. Content Mix then checks actual slot composition."""
    from ppb.modular.strategy_schema import Brief
    relevant = {s.slideRole for s in Brief.model_validate(brief).sections}
    # Validate the standard renderer layouts, not just names present in the inventory.
    from pptx import Presentation
    if not isinstance(candidates,list) or not 1 <= len(candidates) <= 25:
        raise ValueError('Supply 1–25 candidate template paths')
    rows = []
    for path in candidates:
        from pptx.exc import PackageNotFoundError
        try:
            roles = set(resolve(Presentation(path)))
        except (OSError,ValueError,PackageNotFoundError) as exc:
            rows.append({'template':path,'compatible':False,'reason':str(exc)})
            continue
        rows.append({'template':path,'compatible':relevant <= roles,'roles':sorted(roles)})
    eligible = [r['template'] for r in rows if r['compatible']]
    return {'status':'candidate' if eligible else 'needs-template','selected':next(iter(eligible),None),
            'candidates':rows,'rationale':'First valid candidate in user preference order. Confirm actual composition with Content Mix.'}


