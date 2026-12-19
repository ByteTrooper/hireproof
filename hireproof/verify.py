"""Verification engine: turn a claim plus artifacts into a verdict.

Three verdicts, and the distinction between the last two is the point of the tool:

  verified     a public artifact directly supports the claim
  unverified   nothing public supports it, and nothing public refutes it
  contradicted public evidence conflicts with the claim

"Unverified" is not an accusation. It is a statement that the claim rests on the
candidate's word, and a reader should know which of the two they are reading.
"""

from dataclasses import dataclass, field, asdict

VERIFIED = "verified"
UNVERIFIED = "unverified"
CONTRADICTED = "contradicted"

VERDICTS = (VERIFIED, UNVERIFIED, CONTRADICTED)


@dataclass
class Evidence:
    label: str
    url: str = ""
    excerpt: str = ""

    def as_dict(self):
        return asdict(self)


@dataclass
class Check:
    claim_id: str
    claim: str
    kind: str
    verdict: str
    confidence: float
    reason: str
    evidence: list = field(default_factory=list)
    settling_evidence: str = ""

    def as_dict(self):
        d = asdict(self)
        d["evidence"] = [e.as_dict() if isinstance(e, Evidence) else e for e in self.evidence]
        return d


REGISTRY = {}


def verifier(kind):
    def wrap(fn):
        REGISTRY[kind] = fn
        return fn
    return wrap


def _result(verdict, confidence, reason, evidence=None, settling=""):
    return verdict, round(confidence, 2), reason, evidence or [], settling


@verifier("language_primary")
def _language_primary(facts, claim):
    """Claim: a named language is the candidate's main working language."""
    lang = claim["value"]
    share = facts["language_share"].get(lang, 0.0)
    nbytes = facts["language_bytes"].get(lang, 0)
    ev = [
        Evidence(
            label=f"{facts['login']} public repositories, language bytes",
            url=f"https://github.com/{facts['login']}",
            excerpt=f"{lang} is {share}% of {facts['total_bytes']} bytes across "
                    f"{facts['repo_count']} public repos.",
        )
    ]
    if share >= 40:
        return _result(VERIFIED, 0.9, f"{lang} is {share}% of public code by bytes.", ev)
    if share >= 15:
        return _result(VERIFIED, 0.6, f"{lang} is present at {share}% of public code, "
                                      "which supports the claim but does not lead it.", ev)
    if share == 0:
        return _result(CONTRADICTED, 0.85, f"No public repository contains {lang}.", ev)
    top = next(iter(facts["language_share"]), "none")
    return _result(CONTRADICTED, 0.7,
                   f"{lang} is only {share}% of public code. {top} leads at "
                   f"{facts['language_share'][top]}%, so the claim inverts the record.", ev)


@verifier("tests")
def _tests(facts, claim):
    """Claim: the candidate writes tests. Threshold is a share of code repos."""
    threshold = float(claim.get("threshold", 0.4))
    ratio = facts["repos_with_tests"] / max(1, facts["code_repo_count"])
    ev = [
        Evidence(
            label="Repository file trees",
            url=f"https://github.com/{facts['login']}?tab=repositories",
            excerpt=f"{facts['repos_with_tests']} of {facts['code_repo_count']} code repos carry test "
                    f"files ({round(ratio * 100, 1)}%), {facts['repos_with_ci']} run CI.",
        )
    ]
    if ratio >= threshold:
        conf = min(0.95, 0.6 + ratio * 0.4)
        return _result(VERIFIED, conf,
                       f"{facts['repos_with_tests']} of {facts['code_repo_count']} code repos contain "
                       f"tests, above the {int(threshold * 100)}% bar.", ev)
    if facts["repos_with_tests"] > 0:
        return _result(UNVERIFIED, 0.4,
                       f"Only {facts['repos_with_tests']} of {facts['code_repo_count']} code repos "
                       f"contain tests, below the {int(threshold * 100)}% bar.", ev)
    return _result(CONTRADICTED, 0.8, "No public repository contains test files.", ev)


@verifier("releases")
def _releases(facts, claim):
    """Claim: the candidate ships versioned releases."""
    threshold = int(claim.get("threshold", 1))
    n = facts["release_count"]
    ev = [
        Evidence(
            label="Repository releases",
            url=f"https://github.com/{facts['login']}?tab=repositories",
            excerpt=f"{n} tagged releases across {facts['repo_count']} public repos.",
        )
    ]
    if n >= threshold:
        return _result(VERIFIED, 0.75 if n < 5 else 0.9,
                       f"{n} tagged releases exist in the public record.", ev,
                       "More releases with changelogs would raise confidence.")
    if n > 0:
        return _result(UNVERIFIED, 0.35, f"Only {n} release exists, below the {threshold} asked for.", ev)
    return _result(CONTRADICTED, 0.6, "No tagged release exists in the public record.", ev)


@verifier("sustained")
def _sustained(facts, claim):
    """Claim: the candidate has kept shipping over time. Threshold is months of span."""
    threshold = int(claim.get("threshold", 18))
    first, last = facts["first_month"], facts["last_month"]
    if not first or not last:
        return _result(UNVERIFIED, 0.3, "No dated public activity to measure.", [])
    fy, fm = (int(x) for x in first.split("-"))
    ly, lm = (int(x) for x in last.split("-"))
    span = (ly - fy) * 12 + (lm - fm) + 1
    active = facts["distinct_months"]
    ev = [
        Evidence(
            label="Commit history",
            url=f"https://github.com/{facts['login']}",
            excerpt=f"Commits span {span} months, {first} to {last}, with activity in {active} of them.",
        )
    ]
    if span >= threshold:
        conf = 0.85 if active >= threshold else 0.6
        return _result(VERIFIED, conf,
                       f"Commits span {span} months, {first} to {last}, with activity in "
                       f"{active} of those months.", ev)
    return _result(UNVERIFIED, 0.4,
                   f"The public history spans {span} months, below the {threshold} asked for.", ev)


@verifier("project")
def _project(facts, claim):
    """Claim: a named public project exists and is maintained."""
    name = claim["value"]
    match = next((r for r in facts["repos"] if r["name"].lower() == name.lower()), None)
    if match is None:
        return _result(CONTRADICTED, 0.9, f"No public repository named {name} exists.",
                       [], f"Publish {name} publicly, or link the private artifact.")
    ev = [Evidence(label=match["name"], url=match["url"],
                   excerpt=f"{match['language'] or 'unknown language'}, last push {match['pushed_at'][:10]}, "
                           f"{match['stars']} stars, tests: {match['has_tests']}, CI: {match['has_ci']}.")]
    return _result(VERIFIED, 0.95, f"Public repository {name} exists and can be opened.", ev)


@verifier("metric")
def _metric(facts, claim):
    """Claim: a number from a project. Prose numbers need a benchmark artifact."""
    return _result(UNVERIFIED, 0.5,
                   "A number stated in prose. Nothing in the public record measures it, "
                   "so it cannot be checked without the benchmark or the dashboard.",
                   [], "A committed benchmark script with its output, or a public dashboard.")


@verifier("unobservable")
def _unobservable(facts, claim):
    """Claim: something no artifact can show, such as team leadership."""
    return _result(UNVERIFIED, 0.5,
                   "Not observable from artifacts. It may well be true, and this page does not "
                   "claim otherwise, but nothing here can confirm it.",
                   [], "A reference who will confirm it, or an artifact that names the person.")


def verify_claim(facts, claim):
    fn = REGISTRY.get(claim.get("kind"))
    if fn is None:
        return Check(
            claim_id=claim.get("id", ""), claim=claim.get("text", ""), kind=claim.get("kind", ""),
            verdict=UNVERIFIED, confidence=0.0,
            reason=f"No verifier is registered for kind '{claim.get('kind')}'.",
        )
    verdict, conf, reason, ev, settling = fn(facts, claim)
    return Check(claim_id=claim.get("id", ""), claim=claim.get("text", ""), kind=claim.get("kind", ""),
                 verdict=verdict, confidence=conf, reason=reason, evidence=ev,
                 settling_evidence=settling)


def verify_all(facts, claims):
    return [verify_claim(facts, c) for c in claims]


def summary(checks):
    out = {v: 0 for v in VERDICTS}
    for c in checks:
        out[c.verdict] = out.get(c.verdict, 0) + 1
    out["total"] = len(checks)
    return out

@verifier("tenure")
def _tenure(facts, claim):
    """Claim: a number of years in a discipline. Only public history can be checked."""
    claimed_years = float(claim["value"])
    first, last = facts["first_month"], facts["last_month"]
    if not first or not last:
        return _result(UNVERIFIED, 0.3, "No dated public activity to measure.", [])
    fy, fm = (int(x) for x in first.split("-"))
    ly, lm = (int(x) for x in last.split("-"))
    span_months = (ly - fy) * 12 + (lm - fm) + 1
    span_years = round(span_months / 12.0, 1)
    ev = [Evidence(
        label="Public commit history",
        url=f"https://github.com/{facts['login']}",
        excerpt=f"Earliest and latest commit by this account span {span_months} months, "
                f"{first} to {last}.",
    )]
    if claimed_years <= span_years:
        return _result(VERIFIED, 0.8,
                       f"{claimed_years:g} years fits inside the {span_years} years of public history.",
                       ev)
    return _result(UNVERIFIED, 0.5,
                   f"The public record covers {span_years} years ({first} to {last}). "
                   f"The other {round(claimed_years - span_years, 1)} years happened somewhere "
                   "this source cannot see, so the claim stays on their word.", ev,
                   "A reference, a letter, or a public artifact from the earlier period.")


def summary_from_dicts(checks):
    out = {v: 0 for v in VERDICTS}
    for c in checks:
        out[c["verdict"]] = out.get(c["verdict"], 0) + 1
    out["total"] = len(checks)
    return out
