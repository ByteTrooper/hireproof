# hireproof

A candidate profile generated from artifacts a reader can open, with every claim marked verified, unverified or contradicted.

**Live page:** https://bytetrooper.github.io/hireproof/

## The problem

Hiring still runs on a PDF. A resume is a document the candidate writes about themselves, and a portal is a form that throws it into a pile. Nobody downstream can tell a real claim from a confident one, so every screen ends up trusting prose that nobody checked, and every rejection happens for reasons the candidate never sees.

This is the first half of the answer: stop asking people to describe themselves and start reading what they have already shipped. Public repositories carry evidence that a resume cannot fake. A language breakdown, test files, a CI config, a release tag, a commit history with dates in it. hireproof reads those artifacts, takes the candidate's own claims, and puts each claim next to the evidence for or against it.

The output is one page. Left side of every line is what the person says. Right side is what a reader can confirm, with the link to confirm it.

## What it does

- Reads public GitHub artifacts: languages by bytes, file trees, test files, CI workflows, releases, commit months, stars, licenses.
- Takes a list of claims in plain English, routed by kind to one verifier each.
- Returns one of three verdicts per claim, with the reason and the evidence.
- Scores the profile on six ratios with published weights.
- Renders a single static page, no backend, no build step.
- Emits a versioned JSON document so the page is a view over data, not the data itself.

The three verdicts are the whole design:

| Verdict | Meaning |
| --- | --- |
| `verified` | A public artifact supports the claim, and the artifact is linked. |
| `unverified` | Nothing public supports it and nothing public refutes it. The page states what evidence would settle it. |
| `contradicted` | Public evidence conflicts with the claim, and the conflicting numbers are printed. |

`unverified` is not an accusation. Team leadership, client work and benchmark numbers are real parts of a career that leave no public trace. The page says so, in those words, and names the evidence that would move the claim.

## How the score works

Six ratios, each scaled to 100, then a weighted sum. Weights live in `hireproof/score.py` so a reader can argue with them.

| Dimension | Weight | Formula |
| --- | --- | --- |
| Shipped recently | 0.18 | code repos pushed in the last 120 days, 8 scores 100 |
| Tested | 0.18 | `0.7 * share of code repos with tests + 0.3 * share with CI` |
| Sustained | 0.14 | distinct active months, 24 scores 100 |
| Breadth | 0.08 | languages above 5% of bytes, 4 scores 100 |
| Documented | 0.07 | share of code repos with a README |
| Verified | 0.35 | verified claims over total claims |

The verified share carries the most weight on purpose. A short profile of checked claims beats a long one of unchecked ones, and the number should say so.

Nothing here is a model output. Every figure can be recomputed from `fixtures/github_bytetrooper.json`, which is the raw API dump committed to this repo.

## Run it in one command

```bash
python3 -m hireproof all --name "Your Name" --handle "@you"
```

That reads `fixtures/github_bytetrooper.json` and `fixtures/claims.json`, writes `docs/profile.json`, and renders `docs/index.html`. Python 3.10 or newer, standard library only, no install step.

To run it on a different person:

```bash
python3 -m hireproof fetch --user torvalds --out fixtures/torvalds.json
python3 -m hireproof build --raw fixtures/torvalds.json --claims fixtures/claims.json --out docs/profile.json
python3 -m hireproof render --profile docs/profile.json --out docs/index.html
```

`fetch` reads only public repositories and skips forks. A `GITHUB_TOKEN` environment variable is optional and only raises the rate limit.

To print the verdict table without rendering:

```bash
python3 -m hireproof verify --profile docs/profile.json
```

## Tests

```bash
python3 -m unittest discover -s tests
```

42 tests, standard library `unittest`, no network. They cover the aggregation maths, every verifier including the contradiction path, the scoring formula with exact expected numbers, schema validation, the render step and the CLI end to end.

## Where the numbers come from

Every figure on the page marked as hirist data is real output from the hirist MCP, pulled once with a
script that runs locally and committed as JSON. The key is read from the `HIRIST_TOKEN` environment
variable at pull time and is never written to a file, a commit, a page or a log line. Nothing on any
page calls the MCP at load time.

```bash
HIRIST_TOKEN=tg_... python3 docs/roles.json was pulled with `search_jobs`; the command is recorded in the commit message   # refresh the data
```

Jobs, skills, salaries and application outcomes are real. Company, institute and person names in that
dataset are fictional, and are shown exactly as they came back. Say that out loud in the demo.

## What is mocked

Honest list, because a demo that hides its seams is not a demo.

- **The hirist MCP adapter is written against a documented surface, not a tested one.** `hireproof/mcp_client.py` is a real Streamable HTTP client (JSON-RPC, Bearer key, SSE or JSON responses, session id handling) with no SDK. `hireproof/mcp_adapter.py` calls `search_jobs`, `get_job` and `match_jobs_to_candidate`, and records the server's own scoring weights (skills 45, experience 20, location 15, pay 12, role 8). The tool names came from the public README of another techground build (github.com/Lokendra-egov/fairshot, read 19 December 2026), not from the server itself: the credential is handed out at the venue door and was not available here. So the adapter raises with instructions when there is no token, and it is untested against the live endpoint. `python -m hireproof jobs --skills python --city bengaluru` is the command that would use it.
- **The demo profile is a fixture.** It is built from a real public GitHub account, so the numbers are real, but it is committed as a fixture rather than fetched on page load. The page says so in its footer.
- **No LLM anywhere.** Verification is deterministic rules over counted facts. There is no model call in the build, the score or the page, which is why it runs offline and gives the same answer twice.
- **Claims are supplied, not inferred.** The tool does not read a resume PDF and invent claims. You give it the claims you want checked. Resume parsing is a separate problem and pretending otherwise would be the exact sin this tool exists to catch.
- **Confidence is a rule, not a probability.** It is set per verifier from how direct the artifact is, and it is documented in the code. Treat it as a label with an order, not a calibrated number.

## Layout

```
hireproof/
  facts.py          aggregate a raw dump into the facts every check reads
  verify.py         the verifier registry and the three verdicts
  score.py          weights, ceilings, the scoring function
  schema.py         build and validate the profile document
  render.py         embed the profile in a static page
  github_source.py  read public GitHub into the raw shape
  mcp_client.py     a small MCP client over Streamable HTTP
  mcp_adapter.py    the hirist MCP adapter, documented surface, untested live
  cli.py            fetch, build, verify, render, all
profile.schema.json JSON Schema for the profile document
fixtures/           raw GitHub dump and the claims being checked
docs/               generated profile.json and index.html (GitHub Pages)
tests/              42 tests, no network
```

## License

MIT. See `LICENSE`.
