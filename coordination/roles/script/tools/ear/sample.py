r"""The sample before the next video: one topic, three texts by the program, no new search, no voice.

  ...\.venv\Scripts\python.exe sample.py --check      free: only the checks, nothing is sent
  ...\.venv\Scripts\python.exe sample.py --rehearse   free: the whole run with made-up replies, own spend record, no key
  ...\.venv\Scripts\python.exe sample.py --paid       PAID, at most $0.70. Only after the owner's sentence in the Script chat.

Run it with the .venv of work\script, through the waiting line (tools\pc_turn.py script -- ...).
The pages are the saved ones of test video 2, read only.
"""
import datetime as dt, json, os, subprocess, sys, tempfile
from pathlib import Path

REPO = Path('E:/content-engine/work/script')
RUN, LIMIT = 'ear-sample-1', 70
OUT = Path('E:/content-engine/runs') / RUN
APPROVALS = Path('E:/content-engine/coordination/approvals')
KEYS = Path('E:/content-engine/keys/keys.env')
SAVED = Path('E:/content-engine/runs/test-video-2/20261231-142758/objects/tenant_default')
LUNA, SOL = 'openai/gpt-6-luna', 'openai/gpt-6.2-sol'
# name: speaking style, writing model, the most cents it may still cost before it starts
TEXTS = {'friend_cheap': ('friend', LUNA, 16), 'teacher_cheap': ('teacher', LUNA, 16), 'friend_better': ('friend', SOL, 34)}
BRIEF = {'topic': 'the impact of AI on society', 'topic_en': 'the impact of AI on society', 'title': 'the impact of AI on society', 'language': 'ur',
         'script_style': 'explainer', 'audience_region': 'Pakistan', 'time_sensitive': False, 'target_duration_s': 60, 'presenter': 'off'}
os.chdir(REPO); sys.path[:0] = [str(REPO), str(REPO / 'src')]


def key() -> str:
    lines = [l for l in KEYS.read_text(encoding='utf-8-sig').splitlines() if l.strip().startswith('OPENROUTER_API_KEY=')]
    return lines[-1].split('=', 1)[1].strip().strip('"\'') if lines else ''


def research() -> tuple[dict, dict[str, bytes]]:
    """The saved search of test video 2 and the text of its pages."""
    for file in sorted(SAVED.glob('art_*')):
        try: data = json.loads(file.read_bytes())
        except ValueError: continue
        if isinstance(data, dict) and data.get('sources'):
            refs = [s['excerpt_ref'] for s in data['sources'] if (s.get('excerpt_ref') or {}).get('artifact_id')]
            return data, {r['artifact_id']: (SAVED.parent / r['object_key']).read_bytes() for r in refs}
    raise SystemExit('STOP: the saved search is not there')


def problems() -> list[str]:
    git = lambda *a: subprocess.run(['git', *a], capture_output=True, text=True).stdout.strip()
    from vp.ledger import shared
    found = []
    if git('status', '--porcelain'): found.append('the working copy has changes')
    if not key().startswith('sk-or-'): found.append('no usable OpenRouter key')
    if OUT.exists(): found.append(f'{OUT} exists already: this run was started before')
    day = shared.status(400, 300)
    print(f"day {day['day_utc']} (UTC): {day['total_minor']} cents spent, {day['left_minor']} left")
    if day['kill_switch']: found.append('the kill switch is on')
    if day['left_minor'] < LIMIT: found.append(f"only {day['left_minor']} cents left today; the new day starts at 05:00 Pakistan time")
    file = APPROVALS / f'{RUN}.json'
    if not file.is_file(): return [*found, f'no approval file {file}']
    a = json.loads(file.read_text(encoding='utf-8'))
    if a.get('provider') != 'openrouter' or a.get('max_budget_minor') != LIMIT: found.append(f'the approval is not for openrouter and {LIMIT} cents')
    if a.get('consumed') or a.get('finished'): found.append('the approval is used up')
    if not a.get('expires_at') or dt.datetime.fromisoformat(a['expires_at']) < dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=1): found.append('the approval ends in less than an hour')
    return found


def go(out: Path, transport=None) -> dict:
    from tests.script_eval import real_scripts as rs
    from vp.contracts.capabilities import BriefNormalizationRequest
    from vp.failures import PipelineFailure
    from vp.ledger import shared
    from vp.scripting.adapters import ScriptStagePlan
    from vp.scripting.spoken import spoken_counts
    os.environ.update(VP_M1_PROVIDER='openrouter', VP_M1_MODEL=LUNA, VP_NETWORK_POLICY='allow_listed')
    # The notes are asked for once and shared, so that only the writing differs between the texts.
    from vp.scripting.adapters import CountedModel
    plain, notes = CountedModel.ask, {}
    def ask(self, step, system, user):
        if step != 'cards': return plain(self, step, system, user)
        if (self.model, system, user) not in notes: notes[self.model, system, user] = plain(self, step, system, user)
        return notes[self.model, system, user]
    CountedModel.ask = ask
    out.mkdir(parents=True)
    ctx = rs._MemoryContext(RUN, transport)
    found, pages = research(); ctx.saved.update(pages)
    research_ref = rs._saved(ctx, found)
    params = {'request': BRIEF['topic'], 'chars_per_second': rs.rate('ur'), 'time_sensitive': False}
    start = shared.status(400, 300)['total_minor']
    scripts, log = {}, {'cents': {}, 'failed': {}}
    used = lambda: shared.status(400, 300)['total_minor'] - start
    def save():
        log['cents_together'] = used()
        for name, data in (('scripts.json', scripts), ('log.json', log)): (out / name).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
        for name, data in ctx.saved.items(): (out / f'{name}.txt').write_bytes(data)
    plan = ScriptStagePlan(ctx).execute(BriefNormalizationRequest(raw_brief_ref=rs._saved(ctx, BRIEF), params=params, **rs.IDS))
    params['plan_artifact_id'] = plan['artifacts'][0].artifact_id
    save()
    for name, (style, model, worst) in TEXTS.items():
        before = used()
        if before + worst > LIMIT: log['failed'][name] = f'not started: {before} of {LIMIT} cents used'; save(); continue
        try:
            made = rs.write_new(ctx, {'brief': rs._saved(ctx, {**BRIEF, 'speaking_style': style}), 'research': research_ref, 'params': params}, model)
            scripts[name] = {**made, 'counts': spoken_counts([s['text'] for s in made['segments']], 'ur')}
        except PipelineFailure as failure: log['failed'][name] = f'{failure.failure_type.value}: {failure.message}'
        log['cents'][name] = used() - before; save()
    for name, s in scripts.items():
        print(name, s['spoken_seconds'], 's |', s['counts']['words_per_sentence'], 'words a sentence | still marked', len(s['for_readers']), '| refused', len(s['refused']))
    print(json.dumps(log, ensure_ascii=True, indent=1))
    return log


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
    saved = json.loads((SAVED / 'art_8ce6871cfbc4.bin').read_bytes())['cards']  # the notes of test video 2: their quotes stand on the saved pages
    count = {}
    def answer(request):
        body = json.loads(request.content); system, user = (m['content'] for m in body['messages'][:2])
        count[body['model']] = count.get(body['model'], 0) + 1
        if system.startswith('Read the saved pages'):  # quotes that really stand on the saved pages
            cards = [{'fact': c['fact'], 'quote': c['quote'], 'source_id': c['source_id'], 'said': ['میتھس']} for c in saved]
            reply = {'cards': cards}
        else:
            reply = connected._reply(system, user)
            for row in reply.get('sentences', []): row['cards'] = [c if c in ('w1', 'w2') else 'w1' for c in row['cards']]
            if system.startswith('You are a strict'):
                for row in reply['items']: row.update(verdict='no_fact', cards=[])
        return httpx.Response(200, json={'model': body['model'], 'choices': [{'message': {'content': json.dumps(reply, ensure_ascii=False)}}], 'usage': {'cost': 0.03 if body['model'] == SOL else 0.004}})
    connected.SPOKEN = [('یہ پرانا گھڑا دیکھیے، جو باورچی خانے کے کونے میں رکھا ہے۔', []), ('اس میں ننھے سوراخ ہیں، اور پانی ان سے باہر آتا ہے۔', ['w1']), ('آپ کے گھر میں کون سا گھڑا رکھا ہے؟', [])]
    log = go(folder / 'out', httpx.MockTransport(answer))
    assert (real.stat().st_mtime_ns if real.exists() else 0) == before, 'the real spend record was touched'
    print('REHEARSAL', folder, '| paid calls', count)
    return 1 if log['failed'] else 0


if __name__ == '__main__':
    mode = sys.argv[1] if len(sys.argv) == 2 else ''
    if mode == '--rehearse': raise SystemExit(rehearse())
    if mode not in ('--check', '--paid'): raise SystemExit(__doc__)
    found = problems()
    print('\n'.join('STOP: ' + f for f in found) or 'Ready.')
    if found or mode == '--check': raise SystemExit(2 if found else 0)
    os.environ.update(VP_RUN_APPROVALS_DIR=str(APPROVALS), OPENROUTER_API_KEY=key())
    raise SystemExit(1 if go(OUT)['failed'] else 0)
