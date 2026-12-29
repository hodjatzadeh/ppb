"""Prepare the two-slide in-slide animation acceptance fixture."""
import json
from pathlib import Path
import sys
from ppb.serialization.readers import read


def fixture():
    data = read('examples/basic.xml').to_dict()
    p = data['presentation']
    p['title'] = 'Body-slot rehearsal'
    p['heading'] = 'One slide, several states'
    sec = p['sections'][0]
    sec['title'], sec['heading'] = 'Playback checks', 'Manual and narration clocks'
    manual, timed = sec['slides']
    manual['title'], manual['heading'] = 'Manual Next', 'Three presses reveal and restore'
    manual['content'] = [{'id':'body_manual','type':'paragraph','title':'Original content',
                          'text':'Press Next once to open the terminal, again to show the second command, and again to restore this text.'}]
    timed['title'], timed['heading'] = 'Narration clock', 'Watch without pressing Next'
    timed['content'] = [{'id':'body_timed','type':'paragraph','title':'Original content',
                         'text':'At 0.60 s the board opens. At 1.30 s its text updates. At 2.10 s this content returns.'}]
    manual['attributes'] = {'nativeShow':{'schemaVersion':2,'mode':'next','plugin':'terminal','title':'Quality check',
                                          'frames':[{'lines':['load-review-data']},{'lines':['load-review-data','compare-with-baseline']}]}}
    timed['attributes'] = {'nativeShow':{'schemaVersion':2,'mode':'narration','plugin':'blackboard','title':'Two checks',
                                         'frames':[{'atMs':600,'lines':['Measure the baseline']},
                                                   {'atMs':1300,'lines':['Measure the baseline','Review the evidence']}], 'restoreMs':2100}}
    return data, timed['id']


if __name__ == '__main__':
    value, key = fixture()
    Path(sys.argv[1]).write_text(json.dumps(value,indent=2),encoding='utf-8')
    print(key)
