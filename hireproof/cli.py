"""Command line entry point.

    python -m hireproof fetch  --user ByteTrooper --out fixtures/github_bytetrooper.json
    python -m hireproof build  --raw fixtures/github_bytetrooper.json --claims fixtures/claims.json --out docs/profile.json
    python -m hireproof render --profile docs/profile.json --out docs/index.html
    python -m hireproof verify --profile docs/profile.json
    python -m hireproof all
"""

import argparse
import json
import os
import sys

from . import claims as claims_mod
from . import facts as facts_mod
from . import render as render_mod
from . import schema as schema_mod
from . import score as score_mod
from . import verify as verify_mod


def _subject(args, doc):
    subject = dict(doc.get("subject") or {})
    if args.name:
        subject["name"] = args.name
    if args.handle:
        subject["handle"] = args.handle
    if args.headline:
        subject["headline"] = args.headline
    subject.setdefault("name", subject.get("handle", "Candidate"))
    subject.setdefault("handle", "")
    subject.setdefault("headline", "")
    from datetime import datetime, timezone
    subject["generated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return subject


def cmd_build(args):
    raw = json.load(open(args.raw, encoding="utf-8"))
    doc = json.load(open(args.claims, encoding="utf-8"))
    claim_list = claims_mod.validate(doc["claims"] if isinstance(doc, dict) else doc)

    facts = facts_mod.aggregate(raw)
    checks = verify_mod.verify_all(facts, claim_list)
    scored = score_mod.score(facts, checks)

    sources = [{
        "kind": "github",
        "label": f"github.com/{facts['login']} public repositories",
        "url": f"https://github.com/{facts['login']}",
        "fetched_at": facts["fetched_at"],
        "note": "Public repositories only, forks excluded, read from the GitHub API.",
    }]

    profile = schema_mod.build_profile(facts, checks, scored, _subject(args, doc), sources)
    profile["notice"] = args.notice or doc.get("notice", "")

    errors = schema_mod.validate(profile)
    if errors:
        for e in errors:
            print(f"schema: {e}", file=sys.stderr)
        return 2

    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(profile, f, indent=1)
    s = verify_mod.summary(checks)
    print(f"wrote {args.out}: score {scored['total']}, "
          f"{s['verified']} verified, {s['unverified']} unverified, {s['contradicted']} contradicted")
    return 0


def cmd_render(args):
    profile = json.load(open(args.profile, encoding="utf-8"))
    out = render_mod.render_to_file(profile, args.out)
    print(f"wrote {out}")
    return 0


def cmd_verify(args):
    profile = json.load(open(args.profile, encoding="utf-8"))
    for c in profile["checks"]:
        print(f"{c['verdict']:<13} {c['claim_id']:<4} {c['claim']}")
        print(f"{'':<13} {c['reason']}")
    s = verify_mod.summary_from_dicts(profile["checks"])
    print(f"\n{s['verified']} verified, {s['unverified']} unverified, "
          f"{s['contradicted']} contradicted, {s['total']} total")
    return 0


def cmd_fetch(args):
    from . import github_source
    raw = github_source.fetch(args.user, token=args.token, include_private=args.include_private)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(raw, f, indent=1)
    print(f"wrote {args.out}: {len(raw['repos'])} public repositories for {args.user}")
    return 0


def cmd_jobs(args):
    from .mcp_adapter import HiristMCPAdapter
    from .mcp_client import MCPError
    adapter = HiristMCPAdapter()
    try:
        jobs = adapter.search(skills=args.skills.split(",") if args.skills else None,
                              city=args.city, limit=args.limit)
    except MCPError as exc:
        print(f"hirist MCP unavailable: {exc}", file=sys.stderr)
        return 3
    if args.json:
        print(json.dumps(jobs, indent=1))
        return 0
    for j in jobs:
        print(f"{j['company'] or '?':<22} {j['title'][:44]:<44} {j['location'][:18]:<18} {j['id']}")
    print(f"\n{len(jobs)} live roles from the hirist MCP")
    return 0


def cmd_compare(args):
    left = json.load(open(args.left, encoding="utf-8"))
    right = json.load(open(args.right, encoding="utf-8"))
    html = render_mod.render_compare(left, right)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"wrote {args.out}: {left['score']['total']} beside {right['score']['total']}")
    return 0


def cmd_mcp_proxy(args):
    from .mcp_proxy import serve
    serve(port=args.port, mcp_url=args.url)
    return 0


def cmd_all(args):
    args.raw = args.raw or "fixtures/github_bytetrooper.json"
    args.claims = args.claims or "fixtures/claims.json"
    profile_out = args.profile or "docs/profile.json"
    args.out = profile_out
    rc = cmd_build(args)
    if rc:
        return rc
    args.profile = profile_out
    args.out = args.page or "docs/index.html"
    rc = cmd_render(args)
    if rc:
        return rc

    padded_raw = args.raw
    padded_claims = "fixtures/claims_padded.json"
    padded_out = "docs/profile_padded.json"
    args.claims = padded_claims
    args.out = padded_out
    rc = cmd_build(args)
    if rc:
        return rc
    return cmd_compare(argparse.Namespace(left=profile_out, right=padded_out, out="docs/compare.html"))


def build_parser():
    p = argparse.ArgumentParser(prog="hireproof", description="A candidate profile built from checkable artifacts.")
    sub = p.add_subparsers(dest="cmd", required=True)

    f = sub.add_parser("fetch", help="read public GitHub data into a raw dump")
    f.add_argument("--user", required=True)
    f.add_argument("--out", required=True)
    f.add_argument("--token", default=None)
    f.add_argument("--include-private", action="store_true")
    f.set_defaults(func=cmd_fetch)

    b = sub.add_parser("build", help="aggregate, verify and score into profile.json")
    b.add_argument("--raw", required=True)
    b.add_argument("--claims", required=True)
    b.add_argument("--out", required=True)
    b.add_argument("--name")
    b.add_argument("--handle")
    b.add_argument("--headline")
    b.add_argument("--notice")
    b.set_defaults(func=cmd_build)

    r = sub.add_parser("render", help="render profile.json into a static page")
    r.add_argument("--profile", required=True)
    r.add_argument("--out", required=True)
    r.set_defaults(func=cmd_render)

    v = sub.add_parser("verify", help="print the verdict table for a profile")
    v.add_argument("--profile", required=True)
    v.set_defaults(func=cmd_verify)

    px = sub.add_parser("mcp-proxy", help="serve the live page locally and proxy /mcp to hirist")
    px.add_argument("--port", type=int, default=8765)
    px.add_argument("--url")
    px.set_defaults(func=cmd_mcp_proxy)

    cmp_ = sub.add_parser("compare", help="two profiles side by side, same artifacts")
    cmp_.add_argument("--left", required=True)
    cmp_.add_argument("--right", required=True)
    cmp_.add_argument("--out", required=True)
    cmp_.set_defaults(func=cmd_compare)

    j = sub.add_parser("jobs", help="live roles for a skill set, from the hirist MCP")
    j.add_argument("--skills", help="comma separated")
    j.add_argument("--city")
    j.add_argument("--limit", type=int, default=10)
    j.add_argument("--json", action="store_true")
    j.set_defaults(func=cmd_jobs)

    a = sub.add_parser("all", help="build then render")
    a.add_argument("--raw")
    a.add_argument("--claims")
    a.add_argument("--profile")
    a.add_argument("--page")
    a.add_argument("--name")
    a.add_argument("--handle")
    a.add_argument("--headline")
    a.add_argument("--notice")
    a.set_defaults(func=cmd_all)
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    return args.func(args)
