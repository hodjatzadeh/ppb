"""Build a sourced 15-page demo with local Kokoro and timed visual examples."""
import argparse
import json
from pathlib import Path

from ppb.advanced.service import Workbench
from ppb.advanced.movie import roles
from ppb.serialization.readers import from_dict

HERE = Path(__file__).resolve().parent
BIS = 'https://www.bis.org/publ/arpdf/ar2025e3.htm'
FSB = 'https://www.fsb.org/uploads/R070923-1.pdf'


def text_show(title, *lines):
    return {'title': title, 'cues': [{'atMs': i*1100, 'text': text} for i, text in enumerate(lines)]}


# Claims are limited to cited structural facts; all pilot measures are proposals.
ROWS = [
 ('What survives?', 'Separate use from speculation', ['Payment rails compete on reliability.', 'Investment value is a different question.'],
  'The future of crypto is not one story. Separate what people might buy as an investment from what businesses could use to settle a payment.', 'BIS', None),
 ('Stablecoins', 'Check the redemption promise', ['A peg is a promise, not a guarantee.', 'Inspect reserves, legal claims and access.'],
  'To judge a stablecoin, look past the peg. Ask who can redeem, what backs the claim, and how quickly cash can be delivered under stress.', 'BIS',
  ('terminal', text_show('Redemption checklist', 'inspect reserves', 'check redemption terms', 'simulate a liquidity shock'))),
 ('Tokenised assets', 'Make settlement conditional', ['Link the payment and delivery legs.', 'Legal finality still has to be established.'],
  'Tokenisation can link delivery and payment so one depends on the other. The platform can enforce a rule, but legal finality still depends on the arrangement.', 'BIS',
  ('chart-zoom', {'labels':['Trade','Deliver','Settle'], 'focus':2, 'explanation':'The cash and asset legs should not settle independently.'})),
 ('Payment corridors', 'Measure the entire route', ['Compare the same origin and destination.', 'Include FX, cash-out and exceptions.'],
  'For a cross border pilot, choose one real corridor. Trace the path all the way to cash out, including currency conversion, checks, and failed payments.', 'BIS',
  ('globe', {'earth':'earth.jpg','region':'lakes.jpg','label':'Great Lakes · illustrative corridor'})),
 ('Custody', 'Assign responsibility early', ['Name the custody and recovery owners.', 'Verify incident reporting before launch.'],
  'Custody is more than keeping credentials safe. Assign responsibility for approvals, recovery, and incident reporting before any real customer funds move.', 'FSB',
  ('blackboard', text_show('Operating responsibilities','Approvals: named owner','Recovery: tested process','Incidents: escalation path'))),
 ('Regulation', 'Compare obligations by activity', ['Do not mistake global guidance for local law.', 'Confirm licensing and oversight locally.'],
  'The international policy guidance follows the activity and its risk. It is not a local licence. Confirm the rules separately for each market and service.', 'FSB',
  ('tv', text_show('Policy briefing','Same activity, same risk','Check each local rulebook'))),
 ('Downside case', 'Define stress before launch', ['Run an outage and a redemption surge.', 'Stop if the exit route does not work.'],
  'A persuasive demo is not a stress test. Run a provider outage and a redemption surge, then prove that customers can still exit safely.', 'FSB',
  ('turntable', text_show('Stress test sequence','Can users exit?','Can funds be reconciled?','Can operations recover?'))),
 ('Evidence to keep', 'Record more than speed', ['Retain receipts, exception logs and decisions.', 'Keep the citation and test conditions.'],
  'Capture the evidence that another team can verify. That means receipts, failed attempts, and operating conditions, not just a screenshot of a fast transfer.', None,
  ('album', {'photos':[{'asset':'earth.jpg','caption':'One defined route. Not a global adoption claim.'},{'asset':'lakes.jpg','caption':'Keep local legal, cost and operating evidence.'}]})),
 ('Pilot scorecard', 'Set comparable thresholds', ['Chart values are test inputs, not observations.', 'Measure end-to-end time for each route.'],
  'These numbers are invented examples, not market results. Replace them with comparable end to end measurements before drawing a conclusion.', None,
  ('chart-zoom', {'labels':['Bank rail','Token rail','Fallback'], 'values':[18,12,24], 'units':'Illustrative minutes','focus':1,'explanation':'Replace every input with measured pilot data.'})),
 ('Go or no go', 'Fund only a capped test', ['Use synthetic funds first.', 'Advance only if cost, control and exit improve.'],
  'The decision is a capped comparison, not a commitment to crypto. Proceed only if the route improves the agreed outcomes without sacrificing control or exit.', None, None),
]
SPECIAL = {
 '@cover':'The future of crypto is a question about usefulness, not a prediction about prices.',
 '@index':'We will separate promising use cases from control risks, then decide whether to run a pilot.',
 '@section:uses':'Start with the uses where a new settlement rail might earn its place.',
 '@section:checks':'Now test whether the controls and evidence support a limited deployment.',
 '@references':'The policy and monetary system references are listed here. The pilot numbers are illustrative.',
}


def payload():
    slides, speech = [], dict(SPECIAL)
    for i, (title, heading, bullets, script, ref, show) in enumerate(ROWS, 1):
        key = f'crypto_{i:02}'
        speech[key] = script
        item = {'id':key,'title':title,'heading':heading,'presenterScript':script,'referenceIds':[ref] if ref else [],
                'content':[{'id':f'body_{i:02}','type':'list','title':'Decision points','items':bullets}]}
        if i in (1, 10):
            item['content'].append({'id':f'process_{i:02}','type':'process','title':'Decision sequence',
                                    'steps':['Define the use','Compare the baseline','Review the controls'] if i==1 else ['Set limits','Run in parallel','Decide with evidence']})
        if show:
            kind, data = show
            item['attributes'] = {'temporaryShows':{'schemaVersion':1,'events':[
                {'plugin':kind,'startMs':1350,'endMs':4900,'transition':'wipe' if kind=='terminal' else 'fade','data':data}]}}
            if kind == 'terminal':
                item['attributes']['temporaryShows']['events'].append({'plugin':'blackboard','startMs':5450,'endMs':7000,
                    'data':text_show('Redemption is operational','Can eligible users actually get cash?')})
        slides.append(item)
    return {'format':'ppb.presentation','schemaVersion':'1.0.0','documentStatus':'final',
            'presentation':{'id':'future_crypto','title':'Future of Crypto','heading':'A disciplined test','sections':[
                {'id':'uses','title':'Where it helps','heading':'Use cases and constraints','slides':slides[:4]},
                {'id':'checks','title':'What to test','heading':'Controls and decision gates','slides':slides[4:]}]},
            'closing':{'enabled':False}, 'references':{'items':[
                {'id':'BIS','title':'Next-generation monetary and financial system','authors':['BIS'],'year':2025,'url':BIS},
                {'id':'FSB','title':'Synthesis Paper: Policies for Crypto-Assets','authors':['IMF and FSB'],'year':2023,'url':FSB}]}}, speech


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', default='output/v06')
    parser.add_argument('--template', default='templates/Template.pptx')
    parser.add_argument('--model-dir')
    parser.add_argument('--voice-only', action='store_true')
    parser.add_argument('--media-only', action='store_true')
    args = parser.parse_args()
    out = Path(args.output)
    voices = out/'voices'
    voices.mkdir(parents=True, exist_ok=True)
    data, speech = payload()
    source = out/'Future_of_Crypto.input.json'
    source.write_text(json.dumps(data, indent=2), encoding='utf-8')
    (out/'Future_of_Crypto.speech.json').write_text(json.dumps(speech, indent=2), encoding='utf-8')
    deck = from_dict(data)
    wb = Workbench(args.model_dir)
    try:
        special = {}
        for i, (key, slide) in enumerate(roles(deck)):
            filename = f'special_{i:02}.mp3' if slide is None else f'{key}.mp3'
            destination = voices/filename
            if not args.media_only:
                result = wb.voice(destination, voice=('af_heart','bm_fable','am_michael','bf_emma')[i%4], text=speech[key])
                print(key, result['durationMs'], flush=True)
            if slide is None:
                special[key] = str(destination)
        if not args.voice_only:
            print(json.dumps(wb.render(source, args.template, HERE/'assets', pptx=out/'Future_of_Crypto.pptx',
                            mp4=out/'Future_of_Crypto.mp4', pdf=out/'Future_of_Crypto.pdf', voice_dir=voices,
                            special_voice=special, width=960, fps=24), indent=2))
    finally:
        wb.close()


if __name__ == '__main__':
    main()
