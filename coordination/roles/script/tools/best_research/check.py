r"""One real research and script for the topic of test video 3. No voice, no pictures, no film.

  ...\.venv\Scripts\python.exe check.py --check      free: only the checks, nothing is sent
  ...\.venv\Scripts\python.exe check.py --rehearse   free: the whole way with made-up replies, own spend record, no key
  ...  --hand before any of the three: no writing, only the real checks of hand_text.json, at most $0.15, own yes
  ...  --write before any of the three: only a third text from the notes of best-script-2, at most $0.35, own yes
  ...  --again before any of the three: a second text from the pages that best-research-1 has paid already, at most $0.40, own yes
  ...\.venv\Scripts\python.exe check.py --paid       PAID, at most $0.60. Only after the owner's sentence in the Script chat.

If the text is good, video 3 can use exactly this script: ready_script.json, see src\vp\scripting\ready.py.
Run it with the .venv of work\script, through the waiting line (tools\pc_turn.py script --alone -- ...).
It goes the way of the pipeline step by step and saves every reply, so that a second try can be explained and nothing is lost.
"""
import datetime as dt, json, os, subprocess, sys, tempfile
from pathlib import Path

REPO = Path('E:/content-engine/work/script-note')  # branch feat/ready-script; uses the .venv of work\script
HAND = '--hand' in sys.argv  # no writing: hand_text.json goes through the real fact check, listener, thread reader and picture notes
HAND_TEXT = Path(__file__).with_name('hand_text.json')
WRITE = HAND or '--write' in sys.argv  # only the writing, from the notes that best-script-2 has paid
AGAIN = '--again' in sys.argv or WRITE
PAID_PAGES = Path('E:/content-engine/runs/best-research-1')
PAID_NOTES = Path('E:/content-engine/runs/best-script-2/art_24.txt')
RUN, LIMIT = ('best-script-hand', 15) if HAND else ('best-script-3', 35) if WRITE else ('best-script-2', 40) if AGAIN else ('best-research-1', 60)
OUT = Path('E:/content-engine/runs') / RUN
APPROVALS = Path('E:/content-engine/coordination/approvals')
KEYS = Path('E:/content-engine/keys/keys.env')
LUNA = 'openai/gpt-6-luna'
TOPIC = Path('E:/content-engine/coordination/first_video/video3_topic.txt')
# name of a step: the most cents it may still cost before it starts
WORST = {'plan': 2, 'search 1': 8, 'gaps': 8, 'search 2': 8, 'script': 14 if HAND else 32 if AGAIN else 34}
os.chdir(REPO); sys.path[:0] = [str(REPO), str(REPO / 'src')]


def key() -> str:
    lines = [l for l in KEYS.read_text(encoding='utf-8-sig').splitlines() if l.strip().startswith('OPENROUTER_API_KEY=')]
    return lines[-1].split('=', 1)[1].strip().strip('"\'') if lines else ''


def problems() -> list[str]:
    from vp.ledger import shared
    found = []
    if subprocess.run(['git', 'status', '--porcelain'], capture_output=True, text=True).stdout.strip(): found.append('the working copy has changes')
    if not key().startswith('sk-or-'): found.append('no usable OpenRouter key')
    if OUT.exists(): found.append(f'{OUT} exists already: this run was started before')
    day = shared.status(400, 300)
    print(f"day {day['day_utc']} (UTC): {day['total_minor']} cents spent, {day['left_minor']} left")
    if day['kill_switch']: found.append('the kill switch is on')
    if day['left_minor'] < LIMIT: found.append(f"only {day['left_minor']} cents left")
    file = APPROVALS / f'{RUN}.json'
    if not file.is_file(): return [*found, f'no approval file {file}']
    a = json.loads(file.read_text(encoding='utf-8'))
    if a.get('provider') != 'openrouter' or a.get('max_budget_minor') != LIMIT: found.append(f'the approval is not for openrouter and {LIMIT} cents')
    if a.get('consumed') or a.get('finished'): found.append('the approval is used up')
    if not a.get('expires_at') or dt.datetime.fromisoformat(a['expires_at']) < dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=1): found.append('the approval ends in less than an hour')
    return found


def go(out: Path, transport=None) -> dict:
    from tests.script_eval import real_scripts as rs
    from vp.contracts.capabilities import BriefNormalizationRequest, ResearchRequest
    from vp.failures import FailureType, PipelineFailure
    from vp.ledger import shared
    from vp.providers.ollama import OllamaCloudResearch, joined_research
    from vp.scripting.adapters import CountedModel, ScriptStageGaps, ScriptStagePlan
    from vp.scripting.ready import write_ready
    from vp.scripting.research import FIRST_PAGES, MORE_PAGES
    from vp.scripting.spoken import spoken_counts
    os.environ.update(VP_M1_PROVIDER='openrouter', VP_M1_MODEL=LUNA, VP_NETWORK_POLICY='allow_listed')
    topic = TOPIC.read_text(encoding='utf-8-sig').strip()
    brief = {'topic': topic, 'title': topic, 'language': 'ur', 'script_style': 'explainer', 'speaking_style': 'teacher', 'audience_region': 'Pakistan',
             'time_sensitive': False, 'target_duration_s': 60, 'presenter': 'off'}
    out.mkdir(parents=True)
    plain, working = CountedModel.ask, ['']
    def ask(self, step, system, user):
        text = by_hand(step, user) if HAND and step in BY_HAND else plain(self, step, system, user)
        with (out / 'replies.jsonl').open('a', encoding='utf-8') as f: f.write(json.dumps({'at': working[0], 'step': step, 'model': self.model, 'system': system, 'user': user, 'reply': text}, ensure_ascii=False) + '\n')
        return text
    CountedModel.ask = ask
    BY_HAND = ('openings', 'pick', 'write', 'write_again', 'read_aloud', 'repair', 'missing')
    def by_hand(step, user):
        """Nobody rewrites this text. A refused sentence ends the run, and the reasons are shown."""
        text = json.loads(HAND_TEXT.read_text(encoding='utf-8'))
        if step == 'repair': raise PipelineFailure(FailureType.POLICY_BLOCKED, 'A sentence of the hand text was refused: ' + user.split('Refused:\n')[-1], {})
        return json.dumps({'openings': {'openings': [{'title': text['title'], 'spoken_line': text['sentences'][0]['text'], 'first_picture': text['first_picture'], 'screen_text': text['screen_text'], 'shape': 'story'}]}, 'pick': {'choice': 1, 'why': 'by hand'}, 'read_aloud': {'items': []}, 'missing': {'sentences': []}}.get(step, {'sentences': text['sentences']}), ensure_ascii=False)
    ctx = rs._MemoryContext(RUN, transport)
    start = shared.status(400, 300)['total_minor']
    used = lambda: shared.status(400, 300)['total_minor'] - start
    log = {'cents': {}, 'failed': {}}

    def save():
        log['cents_together'] = used()
        (out / 'log.json').write_text(json.dumps(log, ensure_ascii=False, indent=2), encoding='utf-8')
        for name, data in ctx.saved.items(): (out / f'{name}.txt').write_bytes(data)

    def step(name, work):
        before, working[0] = used(), name
        if before + WORST[name] > LIMIT: log['failed'][name] = f'not started: {before} of {LIMIT} cents used'; save(); raise SystemExit(json.dumps(log))
        try: return work()
        except PipelineFailure as failure:
            log['failed'][name] = f'{failure.failure_type.value}: {failure.message} {failure.detail}'; raise SystemExit(json.dumps(log)) from failure
        finally: log['cents'][name] = used() - before; save()

    ref = rs._saved(ctx, brief)
    params = {'request': topic, 'chars_per_second': rs.rate('ur'), 'time_sensitive': False}
    ask_plan = lambda cls, more: cls(ctx).execute(BriefNormalizationRequest(raw_brief_ref=ref, params={**params, **more}, **rs.IDS))['artifacts'][0].artifact_id
    params['plan_artifact_id'] = ctx.write_artifact((PAID_PAGES / 'art_2.txt').read_bytes()).artifact_id if AGAIN else step('plan', lambda: ask_plan(ScriptStagePlan, {}))
    plan = json.loads(ctx.read_bytes(params['plan_artifact_id']))
    policy = {k: v for k, v in brief.items() if k not in ('topic', 'title', 'target_duration_s')}
    def search(queries, **more):
        made = OllamaCloudResearch(ctx).execute(ResearchRequest(topic=topic, format_policy={**policy, **more}, queries=tuple(queries), **rs.IDS))
        return made['artifacts'][0]
    def paid_pages():
        data = json.loads((PAID_PAGES / 'ready_script.json').read_text(encoding='utf-8'))
        for s in data['research']['sources']: s['excerpt_ref'] = json.loads(ctx.write_artifact(data['pages'][s['identifier']].encode('utf-8')).model_dump_json())
        return rs._saved(ctx, data['research'])
    research = paid_pages() if AGAIN else step('search 1', lambda: search(plan['searches'], read_pages=FIRST_PAGES))
    params['notes_artifact_id'] = ctx.write_artifact(PAID_NOTES.read_bytes()).artifact_id if WRITE else step('gaps', lambda: ask_plan(ScriptStageGaps, {'research_artifact_id': research.artifact_id}))
    notes = json.loads(ctx.read_bytes(params['notes_artifact_id']))
    if notes['searches'] and not AGAIN:
        first = json.loads(ctx.read_bytes(research.artifact_id))
        second = step('search 2', lambda: search(notes['searches'], read_pages=MORE_PAGES, known_urls=[s['url'] for s in first['sources']]))
        research = rs._saved(ctx, joined_research(first, json.loads(ctx.read_bytes(second.artifact_id))))
    made = step('script', lambda: rs.write_new(ctx, {'brief': ref, 'research': research, 'params': params}, LUNA))
    found = json.loads(ctx.read_bytes(research.artifact_id))
    texts = {s['identifier']: ctx.read_bytes(s['excerpt_ref']['artifact_id']).decode('utf-8') for s in found['sources']}
    write_ready(out / 'ready_script.json', brief, found, texts, {k: v for k, v in made.items() if k != 'refused'})
    made['counts'] = spoken_counts([s['text'] for s in made['segments']], 'ur')
    (out / 'script.json').write_text(json.dumps(made, ensure_ascii=False, indent=2), encoding='utf-8')
    pages = {s['identifier']: s for s in json.loads(ctx.read_bytes(research.artifact_id))['sources']}
    lines = ['SEARCHES 1', *plan['searches'], '', 'THINGS', *notes['things'], '', 'MISSING', *notes['missing'], '', 'SEARCHES 2', *notes['searches'], '', 'PAGES', *(s['url'] for s in pages.values()), '',
             'SCRIPT ' + made['title'], *(f"{line['text']}   <- {', '.join(pages[i]['url'] for i in line['source_ids'])}" for part in made['segments'] for line in part['sentences']), '',
             'FOR A PERSON', *(f"{m['text']} | {m['reason']}" for m in made['for_readers']), 'REFUSED', *made['refused']]
    (out / 'read_me.txt').write_text('\n'.join(lines), encoding='utf-8')
    print(made['spoken_seconds'], 's |', made['counts'], '| pages', len(pages), '| for a person', len(made['for_readers']), '| refused', len(made['refused']))
    print(json.dumps(log, indent=1))
    return log


def fits_video_3(file: Path) -> None:
    """The order of the first try of video 3 (only read) must be able to take over this very file."""
    import yaml
    from vp.brief import validate_brief
    from vp.scripting.ready import _wishes
    from vp.source_gate import quote_is_in_source
    given = yaml.safe_load(Path('E:/content-engine/runs/test-video-3/20270101-020745/brief.yaml').read_text(encoding='utf-8'))
    order = {**given, **validate_brief(given).fields()}
    data = json.loads(file.read_text(encoding='utf-8'))
    other = {k: (v, data['wishes'][k]) for k, v in _wishes(order).items() if v != data['wishes'][k]}
    assert not other, f'video 3 would refuse the script: {other}'
    assert data['script']['verdicts'] and all(quote_is_in_source(c['quote'], [{'content': data['pages'][c['source_id']]}]) for c in data['script']['cards'] if c['kind'] == 'world')
    print('FITS the order of video 3')


def rehearse() -> int:
    """The same way. Only the network, the spend record, the approval and the key are stand-ins."""
    import httpx
    from tests import test_script_stage_connected as connected
    from vp.ledger import shared
    real = shared.SPEND_DB_PATH; before = real.stat().st_mtime_ns if real.exists() else 0
    folder = Path(tempfile.mkdtemp(prefix='rehearsal_'))
    shared.SPEND_DB_PATH = folder / 'spend.db'; shared.init(by='rehearsal')
    (folder / f'{RUN}.json').write_text(json.dumps({'provider': 'openrouter', 'max_budget_minor': LIMIT, 'currency': 'USD', 'purpose': 'rehearsal', 'approved_by': 'nobody, rehearsal', 'expires_at': '2099-01-01T00:00:00+00:00'}))
    os.environ.update(VP_RUN_APPROVALS_DIR=str(folder), OPENROUTER_API_KEY='sk-or-rehearsal')
    sites, count = {}, {}
    for n in range(24): sites[f'https://site{n}.example.com/page'] = ' '.join(f'On site{n} woman{n}x{k} from town{n}x{k} told{n} reporter{n}x{k} how{n} she{n} sells{n} drawing{n}x{k} to people{n} abroad{n}.' for k in range(12))
    searched = [0]
    def answer(request):
        if request.method == 'GET': return httpx.Response(200, headers={'content-type': 'text/html'}, text=f'<html><body><p>{sites[str(request.url)]}</p></body></html>')
        body = json.loads(request.content)
        if 'messages' not in body:
            count['search'] = count.get('search', 0) + 1
            urls = list(sites)[searched[0]:searched[0] + 14]; searched[0] += 10
            out = [{'type': 'openrouter:web_search', 'action': {'query': f'q{n}', 'sources': [{'type': 'url', 'url': u} for u in urls[n::6]]}} for n in range(6)]
            cited = [{'type': 'url_citation', 'url': u, 'title': 't'} for u in urls]
            return httpx.Response(200, json={'model': LUNA, 'output': [*out, {'type': 'message', 'content': [{'type': 'output_text', 'text': 'x', 'annotations': cited}]}], 'usage': {'input_tokens': 10, 'output_tokens': 10, 'cost': 0.045}})
        system, user = (m['content'] for m in body['messages'][:2])
        count[body['model']] = count.get(body['model'], 0) + 1
        if system.startswith('A client asks'): reply = {**connected._reply(system, user), 'searches': [f'search {n}' for n in range(6)]}
        elif system.startswith('Read the saved pages'):
            ids = [l.split(']')[0][1:] for l in user.splitlines() if l.startswith('[src_')]
            texts = {i: user.split(f'[{i}]', 1)[1] for i in ids}
            reply = {'pages': [{'source_id': i, 'kind': 'news'} for i in ids], 'cards': [{'fact': 'A woman sells drawings to people abroad', 'source_id': i, 'role': 'person', 'about': 'drawing', 'said': [], 'quote': ' '.join(texts[i].split('\n', 3)[3].split()[:12]) if AGAIN else 'On site' + texts[i].split('On site', 1)[1].split('.', 1)[0] + '.'} for i in ids]}
        elif system.startswith('You are the editor of a short video'): reply = {'things': ['drawing'], 'missing': ['figure'], 'searches': [f'more {n}' for n in range(6)]}
        else:
            reply = connected._reply(system, user)
            if system.startswith('You are a strict'):
                for row in reply['items']: row.update(verdict='no_fact', cards=[])
        return httpx.Response(200, json={'model': body['model'], 'choices': [{'message': {'content': json.dumps(reply, ensure_ascii=False)}}], 'usage': {'cost': 0.008}})
    connected.SPOKEN = [('یہ پرانا گھڑا دیکھیے، جو باورچی خانے کے کونے میں رکھا ہے۔', []), ('اس میں ننھے سوراخ ہیں، اور پانی ان سے باہر آتا ہے۔', ['w1']), ('آپ کے گھر میں کون سا گھڑا رکھا ہے؟', ['w2'])]
    log = go(folder / 'out', httpx.MockTransport(answer))
    if not log['failed']: fits_video_3(folder / 'out' / 'ready_script.json')
    assert (real.stat().st_mtime_ns if real.exists() else 0) == before, 'the real spend record was touched'
    print('REHEARSAL', folder, '| paid calls', count)
    return 1 if log['failed'] else 0


if __name__ == '__main__':
    mode = ' '.join(a for a in sys.argv[1:] if a not in ('--again', '--write', '--hand'))
    if mode == '--rehearse': raise SystemExit(rehearse())
    if mode not in ('--check', '--paid'): raise SystemExit(__doc__)
    found = problems()
    print('\n'.join('STOP: ' + f for f in found) or 'Ready.')
    if found or mode == '--check': raise SystemExit(2 if found else 0)
    os.environ.update(VP_RUN_APPROVALS_DIR=str(APPROVALS), OPENROUTER_API_KEY=key())
    raise SystemExit(1 if go(OUT)['failed'] else 0)
