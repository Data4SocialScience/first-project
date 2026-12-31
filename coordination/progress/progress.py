"""One progress list for all agents. `tasks.json` is the list, `progress.html` is the page.

  uv run --no-project python E:/content-engine/coordination/progress/progress.py set V3 working --by voice            (todo, working, check, owner, done)
  uv run --no-project python E:/content-engine/coordination/progress/progress.py set V3 done --by voice --note "..."
  uv run --no-project python E:/content-engine/coordination/progress/progress.py add 3.3 "New task" --by voice
  uv run --no-project python E:/content-engine/coordination/progress/progress.py drop V9 --by voice --note "why"
  uv run --no-project python E:/content-engine/coordination/progress/progress.py show voice

Each agent changes only its own tasks. The coordinator may change all of them.
"""
import argparse, contextlib, html, json, os, re, sys, time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA, PAGE, LOCK = HERE / "tasks.json", HERE / "progress.html", HERE / ".lock"
STATUS = {"done": "Completed", "working": "Working on it", "check": "Being checked",
          "owner": "Waiting for you", "todo": "Not started"}
AGENTS = {"script": "Script", "visuals": "Visuals", "voice": "Voice", "editing": "Editing",
          "presenter": "Presenter", "platform": "Platform", "coordinator": "Coordinator",
          "owner": "You"}
LETTER = {"script": "S", "visuals": "P", "voice": "V", "editing": "E", "presenter": "L",
          "platform": "M", "coordinator": "C", "owner": "R"}


@contextlib.contextmanager
def locked():
    for _ in range(100):
        try:
            os.close(os.open(LOCK, os.O_CREAT | os.O_EXCL))
            break
        except (FileExistsError, PermissionError):
            time.sleep(0.1)
    else:
        sys.exit(f"Another agent is writing. If nobody is, delete {LOCK}")
    try:
        yield
    finally:
        LOCK.unlink(missing_ok=True)


def write(path, text):
    new = path.with_suffix(path.suffix + ".new")
    new.write_text(text, encoding="utf-8")
    os.replace(new, path)


def sprints(data):
    return [s for m in data["milestones"] for s in m["sprints"]]


def tasks(data):
    return [t for s in sprints(data) for t in s["tasks"]]


def bar(items):
    n = len(items) or 1
    part = lambda *st: 100 * sum(t["status"] in st for t in items) / n
    return (f'<div class="bar"><i class="done" style="width:{part("done"):.2f}%"></i>'
            f'<i class="check" style="width:{part("check"):.2f}%"></i>'
            f'<i class="working" style="width:{part("working"):.2f}%"></i></div>')


def count(items):
    return f'{sum(t["status"] == "done" for t in items)} of {len(items)}'


def row(t):
    e = html.escape
    note = f'<small>{e(t["note"])}</small>' if t.get("note") else ""
    return (f'<li class="task {t["status"]}" data-agent="{t["agent"]}"><b class="dot"></b>'
            f'<span class="what">{e(t["text"])}{note}</span>'
            f'<span class="who">{AGENTS[t["agent"]]}</span>'
            f'<span class="state">{STATUS[t["status"]]}</span></li>')


def page(data):
    e, every = html.escape, tasks(data)
    now = next((m for m in data["milestones"]
                if any(t["status"] in ("working", "owner") for s in m["sprints"] for t in s["tasks"])), data["milestones"][-1])
    needs = [t for t in every if t["status"] == "owner"]
    cards = []
    for a, name in AGENTS.items():
        own = [t for t in every if t["agent"] == a]
        if a == "owner" or not own:
            continue
        busy = [t["text"] for t in own if t["status"] == "working"]
        rest = [t["text"] for t in own if t["status"] in ("todo", "owner")]
        checked = [t["text"] for t in own if t["status"] == "check"]
        line = (("Now: " + busy[0]) if busy else ("Being checked: " + checked[0]) if checked
                else ("Next: " + rest[0]) if rest else "All completed")
        cards.append(f'<button class="card" data-pick="{a}"><strong>{name}</strong>'
                     f'<em>{count(own)}</em>{bar(own)}<span>{e(line)}</span></button>')
    blocks = []
    for m in data["milestones"]:
        items = [t for s in m["sprints"] for t in s["tasks"]]
        inner = "".join(
            f'<section class="sprint"><h3>Sprint {s["id"]}: {e(s["title"])}'
            f'<em>{count(s["tasks"])}</em></h3><ul>{"".join(map(row, s["tasks"]))}</ul></section>'
            for s in m["sprints"])
        tag = ('<span class="tag ok">Completed</span>' if all(t["status"] == "done" for t in items)
               else '<span class="tag now">We are here</span>' if m is now else "")
        blocks.append(f'<details class="mile" id="m{m["id"]}"{" open" if m is now else ""}><summary>'
                      f'<h2>Milestone {m["id"]}: {e(m["title"])} {tag}</h2><p>{e(m["goal"])}</p>'
                      f'{bar(items)}<em>{count(items)} tasks completed</em></summary>{inner}</details>')
    recent = "".join(f'<li><time>{e(h["at"])}</time> {AGENTS[h["by"]]}: {e(h["text"])}</li>'
                     for h in data["history"][-8:][::-1])
    wait = ("".join(f'<li>{e(t["text"])}' + (f'<small>{e(t["note"])}</small>' if t.get("note") else "")
                    + "</li>" for t in needs)) or "<li>Nothing right now.</li>"
    share = round(100 * sum(t["status"] == "done" for t in every) / (len(every) or 1))
    key = "".join(f'<span class="{s}"><b class="dot"></b>{n}</span>' for s, n in STATUS.items())
    return (TEMPLATE.replace("@@SHARE", str(share)).replace("@@COUNT", count(every))
            .replace("@@BAR", bar(every)).replace("@@WAIT", wait).replace("@@CARDS", "".join(cards))
            .replace("@@KEY", key).replace("@@MILES", "".join(blocks))
            .replace("@@RECENT", recent or "<li>No changes yet.</li>")
            .replace("@@TIME", e(data["updated"])))


TEMPLATE = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Progress: content engine</title>
<style>
:root{--ink:#1d2a33;--soft:#5b6b76;--line:#dce3e7;--bg:#f4f6f7;--box:#fff;--done:#23805a;--check:#7b62c9;
--working:#2873b8;--owner:#b85c00;--todo:#a9b5bc}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 "Segoe UI",system-ui,sans-serif}
main{max-width:1080px;margin:auto;padding:28px 20px 60px}h1{font-size:28px;margin:0}h2{font-size:19px;margin:0}
h3{font-size:16px;margin:0 0 6px;display:flex;justify-content:space-between;gap:12px}
em{font-style:normal;color:var(--soft);font-size:14px;font-weight:400}h3 em,.card em{white-space:nowrap}small{display:block;color:var(--soft);font-size:14px}
.top{display:flex;justify-content:space-between;align-items:end;gap:20px;flex-wrap:wrap}.top strong{font-size:40px;line-height:1}
.bar{height:10px;background:#e3e9ec;border-radius:5px;overflow:hidden;display:flex;margin:8px 0}.bar i{display:block;height:100%}
i.done{background:var(--done)}i.check{background:var(--check)}i.working{background:var(--working)}
.you{background:#fff6ea;border:1px solid #ecc894;border-radius:10px;padding:14px 18px;margin:20px 0}.you ul{margin:6px 0 0;padding-left:20px}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(235px,1fr));gap:12px;margin:12px 0 22px}
.card{font:inherit;color:inherit;text-align:left;background:var(--box);border:1px solid var(--line);border-radius:10px;padding:12px 14px;cursor:pointer;display:grid;grid-template-columns:1fr auto;align-content:start}
.card .bar,.card span{grid-column:1/3}.card span{font-size:14px;color:var(--soft)}.card[aria-pressed=true]{outline:3px solid var(--working)}
.key{display:flex;gap:18px;flex-wrap:wrap;font-size:14px;color:var(--soft);margin:0 0 12px}.key span{display:flex;align-items:center;gap:6px}
.dot{width:14px;height:14px;border-radius:50%;border:2px solid var(--todo);flex:none}
.done>.dot{background:var(--done);border-color:var(--done)}.check>.dot{background:var(--check);border-color:var(--check)}
.working>.dot{background:var(--working);border-color:var(--working)}.owner>.dot{background:var(--owner);border-color:var(--owner)}
.mile{background:var(--box);border:1px solid var(--line);border-radius:10px;margin:0 0 12px;padding:14px 18px}
summary{cursor:pointer}summary h2{display:inline}summary p{margin:4px 0;color:var(--soft)}
.tag{font-size:13px;padding:2px 9px;border-radius:10px;color:#fff;margin-left:6px;font-weight:600;white-space:nowrap}.tag.ok{background:var(--done)}.tag.now{background:var(--working)}
.sprint{border-top:1px solid var(--line);padding-top:12px;margin-top:14px}.sprint ul{list-style:none;margin:0;padding:0}
.task{display:grid;grid-template-columns:14px 1fr 92px 124px;gap:12px;padding:6px 0;align-items:start}.task .dot{margin-top:5px}
.who,.state{font-size:14px;color:var(--soft)}.task.done .what{color:var(--soft)}.task.owner .state{color:var(--owner);font-weight:600}
.task.working .state{color:var(--working);font-weight:600}.hide{display:none!important}.log{font-size:14px;color:var(--soft);padding-left:18px}
@media(max-width:640px){.task{grid-template-columns:14px 1fr}.who,.state{grid-column:2}.state{margin-top:-12px}}
</style></head><body><main>
<div class="top"><div><h1>Where we stand</h1><em>Last change: @@TIME. This page renews itself every minute.</em></div>
<div><strong>@@SHARE%</strong> <em>@@COUNT tasks completed</em></div></div>@@BAR
<div class="you"><h2>Waiting for you</h2><ul>@@WAIT</ul></div>
<h2>The agents</h2><em>Click an agent to see only its tasks. Click again to see all.</em><div class="cards">@@CARDS</div>
<div class="key">@@KEY</div>@@MILES
<h2>Latest changes</h2><ul class="log">@@RECENT</ul>
<em>The percentage counts tasks, not time: some tasks are much bigger than others.</em>
</main><script>
const get=k=>{try{return sessionStorage.getItem(k)}catch{return null}},put=(k,v)=>{try{sessionStorage.setItem(k,v)}catch{}};
const miles=[...document.querySelectorAll('.mile')];
miles.forEach(m=>{const s=get(m.id);if(s!==null)m.open=s==='1';});
function pick(a){document.querySelectorAll('.card').forEach(c=>c.setAttribute('aria-pressed',c.dataset.pick===a));
document.querySelectorAll('.task').forEach(t=>t.classList.toggle('hide',!!a&&t.dataset.agent!==a));
document.querySelectorAll('.sprint,.mile').forEach(s=>s.classList.toggle('hide',!!a&&!s.querySelector('.task:not(.hide)')));put('agent',a)}
document.querySelectorAll('.card').forEach(c=>c.onclick=()=>{const a=get('agent')===c.dataset.pick?'':c.dataset.pick;pick(a);if(a)miles.forEach(m=>m.open=true)});
pick(get('agent')||'');setInterval(()=>{miles.forEach(m=>put(m.id,m.open?'1':'0'));location.reload()},60000);
</script></body></html>"""


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="do", required=True)
    s = sub.add_parser("set"); s.add_argument("id"); s.add_argument("status", choices=STATUS)
    a = sub.add_parser("add"); a.add_argument("sprint"); a.add_argument("text"); a.add_argument("--agent", choices=AGENTS)
    d = sub.add_parser("drop"); d.add_argument("id")
    for c in (s, a, d):
        c.add_argument("--by", required=True, choices=[x for x in AGENTS if x != "owner"]); c.add_argument("--note")
    w = sub.add_parser("show"); w.add_argument("agent", nargs="?", choices=AGENTS); sub.add_parser("page")
    o = p.parse_args()
    if o.do == "show":
        for t in tasks(json.loads(DATA.read_text(encoding="utf-8"))):
            if o.agent in (None, t["agent"]):
                print(f'{t["id"]:5}{t["status"]:9}{t["agent"]:12}{t["text"]}')
        return
    with locked():
        data = json.loads(DATA.read_text(encoding="utf-8"))
        if o.do in ("set", "drop"):
            t = next((t for t in tasks(data) if t["id"] == o.id), None)
            if t is None:
                sys.exit(f"No task {o.id}. See: progress.py show")
            if o.by not in (t["agent"], "coordinator"):
                sys.exit(f'{o.id} belongs to {t["agent"]}, not to {o.by}. Nothing changed.')
            if o.do == "set":
                t["status"] = o.status
                if o.note is not None:
                    t["note"] = o.note
                text = f'{t["text"]}: {STATUS[o.status].lower()}'
            else:
                for sp in sprints(data):
                    sp["tasks"] = [x for x in sp["tasks"] if x is not t]
                text = f'removed "{t["text"]}"' + (f" ({o.note})" if o.note else "")
        elif o.do == "add":
            agent = o.agent or o.by
            if o.by not in (agent, "coordinator"):
                sys.exit("Add tasks only for yourself.")
            sp = next((x for x in sprints(data) if x["id"] == o.sprint), None)
            if sp is None:
                sys.exit("Sprints: " + ", ".join(x["id"] for x in sprints(data)))
            n = data["next"][agent] = data["next"].get(agent, 1)
            data["next"][agent] += 1
            new = {"id": f"{LETTER[agent]}{n}", "agent": agent, "text": o.text, "status": "todo"}
            if o.note:
                new["note"] = o.note
            sp["tasks"].append(new)
            text = f'new task "{o.text}"'
        if o.do != "page":
            stamp = datetime.now().strftime("%d %b, %H:%M")
            data["updated"] = stamp
            data["history"] = (data["history"] + [{"at": stamp, "by": o.by, "text": text}])[-300:]
            write(DATA, json.dumps(data, indent=1, ensure_ascii=False))
            print(text)
        write(PAGE, page(data))


if __name__ == "__main__":
    main()
