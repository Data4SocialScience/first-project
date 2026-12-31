"""Read-only guard check for a content-engine change (owner's evaluator kit).

Compares a git ref (usually a fetched PR branch) with its merge-base against a
base (default origin/main). Uses only git diff/show; never checks out, edits,
commits or pushes anything.

Usage (use the repo's venv python, which has PyYAML):
  <repo>\\.venv\\Scripts\\python.exe -I tools\\check_pr.py --ref origin/feat/x
  ... --ref <commit> --base <commit>~1      # a single commit
Exit codes: 0 = nothing protected changed, 1 = owner attention, 2 = STOP item.
It is a guard, not a review: always read the diff too.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

import yaml

DEFAULT_REPO = Path(r"E:\content-engine\archive\content-engine-full-pipeline\video_pipeline")

# path prefix -> why (mirror of RISKY_FILES.md)
PROTECTED = {
    "src/vp/providers/http.py": "approvals, budget cap, ledger, paid-repeat guard, network policy",
    "src/vp/providers/secrets.py": "key handling",
    "src/vp/redaction.py": "log/URL redaction",
    "src/vp/observability.py": "log redaction install",
    "src/vp/providers/youtube.py": "publishing guards (private-only, refuses test mode)",
    "src/vp/providers/elevenlabs.py": "paid narration",
    "src/vp/providers/ollama.py": "model prompts, evidence review, fact/opinion rules",
    "src/vp/providers/pixabay.py": "stock selection, licence records",
    "src/vp/ledger/": "spend records and state machine",
    "src/vp/approvals.py": "human gates, approval hashing",
    "src/vp/review.py": "approval review",
    "src/vp/pipeline.py": "stage order, gates, strict checks, resume",
    "src/vp/stages.py": "caching and stage execution",
    "src/vp/adapters/builtins/render_adapters.py": "QC checks and thresholds",
    "src/vp/media/renderer.py": "render and audio chain (loudness, true peak)",
    "src/vp/media/captions.py": "RTL captions",
    "src/vp/contracts/capabilities.py": "stage contracts incl. AvatarRequest/AvatarResult (avatar boundary)",
    "src/vp/remote_gpu/": "GPU spend / avatar boundary",
    "config/providers.yaml": "network allowlist",
    "config/targets.yaml": "QC, cost and length thresholds",
    "config/profiles/ollama_cloud_elevenlabs_pixabay.yaml": "production profile",
    "src/vp/db/migrations/": "database schema",
    ".github/": "CI",
    "tests/conftest.py": "test isolation, network-deny guard",
}
AVATAR_PATH = re.compile(r"src/vp/adapters/.*avatar.*|src/vp/.*lipsync.*", re.I)
MEDIA = re.compile(r"\.(mp4|mov|mkv|webm|wav|mp3|m4a|flac|aac|png|jpe?g|webp|pt|pth|ckpt|safetensors|onnx|bin|zip|tar|gz|db|sqlite)$", re.I)
FONT = re.compile(r"\.(ttf|otf)$", re.I)
TOKEN = re.compile(
    r"(hf_[A-Za-z0-9]{30,}|ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|sk-[A-Za-z0-9_-]{30,}"
    r"|sk_[A-Za-z0-9]{30,}|AIza[0-9A-Za-z_-]{30,}|ya29\.[0-9A-Za-z_-]{20,}|1//0[0-9A-Za-z_-]{30,}"
    r"|BEGIN [A-Z ]*PRIVATE KEY)"
)
GUARD_WORDS = re.compile(
    r"(run_approval|max_budget|BUDGET_BLOCKED|UNKNOWN_OUTCOME|RECONCILING|redact|network_policy|\"deny\"|"
    r"strict_checks|POLICY_BLOCKED|INTEGRITY_FAILED|require_approved|approval[12]|privacyStatus|"
    r"containsSyntheticMedia|synthetic_disclosure|tp_target|true_peak|loudness|freeze|blackdetect|silence|"
    r"allowed_hosts|production|not_used|refuse)",
    re.I,
)
THRESHOLD_KEY = re.compile(r"(loud|peak|toleran|cost|cap|spend|qc|min_|max_|budget|avatar)", re.I)


def git(repo, *args, check=True):
    out = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                         encoding="utf-8", errors="replace")
    if check and out.returncode:
        raise SystemExit(f"git {' '.join(args)} failed:\n{out.stderr.strip()}")
    return out.stdout if out.returncode == 0 else None


def yaml_at(repo, ref, path):
    text = git(repo, "show", f"{ref}:{path}", check=False)
    return None if text is None else (yaml.safe_load(text) or {})


def flatten(d, prefix=""):
    out = {}
    if isinstance(d, dict):
        for k, v in d.items():
            out.update(flatten(v, f"{prefix}{k}."))
    else:
        out[prefix.rstrip(".")] = d
    return out


def hosts(cfg):
    found = set()
    for name, prov in ((cfg or {}).get("providers") or {}).items():
        for h in (prov or {}).get("allowed_hosts") or []:
            found.add(f"{name}:{h}")
    return found


def protected_reason(path):
    for prefix, why in PROTECTED.items():
        if path == prefix or (prefix.endswith("/") and path.startswith(prefix)):
            return why
    if AVATAR_PATH.search(path):
        return "avatar adapter / boundary"
    return None


def check(repo, ref, base):
    head = git(repo, "rev-parse", ref).strip()
    mb = git(repo, "merge-base", base, head).strip()
    f = {"STOP": [], "OWNER": [], "INFO": []}

    changes = [l.split("\t") for l in git(repo, "diff", "--name-status", "-M", f"{mb}..{head}").splitlines() if l]
    for parts in changes:
        status, path = parts[0], parts[-1]
        why = protected_reason(path) or (protected_reason(parts[1]) if len(parts) > 2 else None)
        if MEDIA.search(path) and not status.startswith("D"):
            f["STOP"].append(f"media/weights/database file added or changed: {path}")
        elif FONT.search(path) and not status.startswith("D"):
            f["OWNER"].append(f"font file added/changed (check OFL licence file present): {path}")
        if status.startswith("D") and path.startswith("tests/"):
            f["STOP"].append(f"test file deleted: {path}")
        elif why:
            f["OWNER"].append(f"{status:<4} {path}  -- {why}")
        else:
            f["INFO"].append(f"{status:<4} {path}")

    for line in git(repo, "diff", "--numstat", f"{mb}..{head}").splitlines():
        added, _, path = line.split("\t", 2)
        if added == "-" and not FONT.search(path):
            f["STOP"].append(f"binary file in diff: {path}")

    patch = git(repo, "diff", "-U0", f"{mb}..{head}")
    plus = [l[1:] for l in patch.splitlines() if l.startswith("+") and not l.startswith("+++")]
    minus = [l[1:] for l in patch.splitlines() if l.startswith("-") and not l.startswith("---")]
    if any(TOKEN.search(l) for l in plus):
        f["STOP"].append("token/private-key-like string added in diff")
    rem = [l.strip() for l in minus if re.match(r"\s*(async\s+)?def test_", l)]
    add = [l.strip() for l in plus if re.match(r"\s*(async\s+)?def test_", l)]
    if rem:
        f["OWNER"].append(f"{len(rem)} test function(s) removed/renamed, {len(add)} added: "
                          + "; ".join(t[:60] for t in rem[:8]))
    skips = [l.strip() for l in plus if re.search(r"pytest\.mark\.skip|pytest\.skip\(|xfail", l)]
    if skips:
        f["OWNER"].append(f"{len(skips)} new skip/xfail marker(s)")
    noqa = [l.strip() for l in plus if re.search(r"#\s*(noqa|type:\s*ignore)", l)]
    if noqa:
        f["INFO"].append(f"{len(noqa)} new noqa/type-ignore comment(s)")
    weakened = [l.strip() for l in minus if GUARD_WORDS.search(l)]
    if weakened:
        f["OWNER"].append(f"{len(weakened)} removed line(s) mention guards/thresholds, e.g.: "
                          + " | ".join(w[:80] for w in weakened[:5]))

    # thresholds and limits in config/targets.yaml
    tb, th = flatten(yaml_at(repo, mb, "config/targets.yaml")), flatten(yaml_at(repo, head, "config/targets.yaml"))
    for k in sorted(set(tb) | set(th)):
        if THRESHOLD_KEY.search(k) and tb.get(k) != th.get(k):
            f["OWNER"].append(f"threshold changed: {k}: {tb.get(k, '<none>')!r} -> {th.get(k, '<none>')!r}")

    # network allowlist
    hb, hh = hosts(yaml_at(repo, mb, "config/providers.yaml")), hosts(yaml_at(repo, head, "config/providers.yaml"))
    for h in sorted(hh - hb):
        f["STOP"].append(f"new network host allowed: {h} (owner approval required)")
    for h in sorted(hb - hh):
        f["INFO"].append(f"network host removed: {h}")

    # production profile
    prof = "config/profiles/ollama_cloud_elevenlabs_pixabay.yaml"
    pb, ph = yaml_at(repo, mb, prof) or {}, yaml_at(repo, head, prof) or {}
    if pb.get("production") is True and ph.get("production") is not True:
        f["STOP"].append("production profile no longer marked production: true")
    if pb.get("synthetic_disclosure") != ph.get("synthetic_disclosure"):
        f["OWNER"].append(f"profile synthetic_disclosure: {pb.get('synthetic_disclosure')} -> {ph.get('synthetic_disclosure')}")
    if set(pb.get("not_used") or []) != set(ph.get("not_used") or []):
        f["OWNER"].append(f"profile not_used changed: {sorted(set(pb.get('not_used') or []) ^ set(ph.get('not_used') or []))}")
    if pb.get("bindings") != ph.get("bindings"):
        f["OWNER"].append("production profile bindings changed")

    print(f"Repo   : {repo}\nRef    : {ref} = {head[:10]}   base {base} (merge-base {mb[:10]})\n"
          f"Files changed: {len(changes)}\n")
    for level, title in [("STOP", "STOP - resolve or get explicit owner approval"),
                         ("OWNER", "OWNER ATTENTION - protected area changed, review closely"),
                         ("INFO", "Other changes")]:
        items = f[level] if level != "INFO" or len(f[level]) <= 40 else f[level][:40] + [f"... {len(f[level]) - 40} more"]
        print(f"== {title}: {len(f[level])}")
        for i in items:
            print(f"   - {i}")
        print()
    return 2 if f["STOP"] else 1 if f["OWNER"] else 0


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--repo", default=str(DEFAULT_REPO))
    p.add_argument("--ref", required=True)
    p.add_argument("--base", default="origin/main")
    a = p.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    return check(a.repo, a.ref, a.base)


if __name__ == "__main__":
    sys.exit(main())
