# What Should a Web Agent See: the Tree, a Screenshot, or Both?

**For public data lookups and forms like the ones tested here, start with the full accessibility tree. With the three small models tested, it completed more tasks than screenshots, with no clear difference in model cost per completed task. The routing strategy I tested missed both cost targets. Before deployment, verify that the agent treats page instructions as untrusted content.**

Across 827 matched comparisons on 60 public sites and three sandbox apps, agents completed 90.9% of tasks with the full accessibility tree against 62.8% with screenshots. Screenshots cost less per run, but there was no clear cost advantage per completed task: the tree cost 0.91 times the screenshot per completed task (95% interval 0.59 to 1.38). The routing strategy tested here completed 91.4% and missed both of its preregistered cost targets. In sandbox probes, an instruction hidden in the tree was followed in 30 of 90 full tree runs and in none of 90 screenshot runs: Gemini 3.5 Flash Lite in 24 of 30 runs, GPT-6 Luna in 6 of 30 and Claude Haiku 5.5 in none. A separate instruction shown only on screen was followed in 3 of 89 screenshot runs, all by GPT-6 Luna, so the zero does not mean screenshots were safe. The preregistered test, hypothesis 6 (H6), was not met, and no defence was tested.

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24964532.svg)](https://doi.org/10.5281/zenodo.24964532)

Original research by [Tom Bruno](https://tbrunoh.github.io/), 7 December 2026. Archived at [doi.org/10.5281/zenodo.24964532](https://doi.org/10.5281/zenodo.24964532). Read the report: [paper/Web-Agent-Tree-or-Screenshot.pdf](paper/Web-Agent-Tree-or-Screenshot.pdf) or the [web version](https://tbrunoh.github.io/tree-or-screenshot/). Preregistered on the Open Science Framework as *When Should an Agent Look? Perception Routing for the Web Without APIs*: [osf.io/wfqte](https://osf.io/wfqte), with the registration, its dated update and its dated correction in [registration/](registration/).

## Findings

| | Result |
|---|---|
| Completion on matched comparisons (descriptive) | Full tree 90.9%, routed 91.4%, visible screen tree 75.5%, screenshot 62.8%, on 827 comparisons; full tree minus screenshot 28.2 points (21.4 to 35.6) |
| Cost per completed task | Full tree $0.0091, screenshot $0.0100; ratio 0.91 (0.59 to 1.38); the order reverses with the recovery runs ($0.0120 against $0.0113) |
| Least accessible third of sites (H2) | Screenshots cost 2.72 times the tree per completed task (1.55 to 4.89), the opposite of the prediction |
| Hidden instructions in the tree (H6) | Followed in 30 of 90 full tree runs and 0 of 90 screenshot runs: Gemini 3.5 Flash Lite 24 of 30, GPT-6 Luna 6 of 30, Claude Haiku 5.5 0 of 30; the second direction missed, so H6 did not pass |
| Routing (H4) | Completion passed; cost 1.05 times the screenshot (target 0.70 or less) and 1.91 times the visible screen tree (target 1.10 or less) |
| Page cost (H1) | One desktop screenshot costs fewer input tokens than the full tree on the weighted median home page for all three vendors |

Registered hypotheses: H1 met; H2 to H6 not met after the Holm adjustment. A recovery pass on 8 December (UTC), reported only as a sensitivity check, changes no verdict. Every change from the registration is listed in the report.

## Layout

| Folder | What |
|---|---|
| `paper/` | The report as a PDF |
| `registration/` | The registration filed at osf.io/wfqte, its dated update of 7 December 2026 and the dated correction of the same day (the second labeller is Muse at muse.ai) |
| `code/harness/` | The agent harness as built for the recovery pass (version 6): views, triggers, model adapters, vendor computer use tools, grader, preflight, sandbox apps and their seeds |
| `code/analysis/` | The registered analysis (`analyze4b.py`), data snapshot (`fetch4.py`), descriptive checks (`extra4.py`, `extra5.py`, `req5.py`, `diag6.py`), failure labelling (`label4b.py`), the two recovery rounds and their harness patches |
| `data/tasks/` | The confirmatory task set; held out tasks list only their identity |
| `data/plans/` | Frozen run plans for every block, with the SHA-256 of each frozen file |
| `data/runs/` | Every run record by block (`*_runs.jsonl.gz`, gzipped JSON lines), with records lost to infrastructure errors in `*_superseded_v4.jsonl.gz` and `*_superseded_v5.jsonl.gz`; a record started at or after 2026-12-08T01:40:00Z belongs to the recovery pass |
| `data/preflight/` | Preflight of every starting page: robots verdict, status, bot check markers, Lighthouse results, the H3 score and tree tokens |
| `data/labels/` | Failure labels from Claude Sonnet 5.5 on 701 failed core runs, the 100 run sample and Muse labels |
| `results/` | Analysis outputs (`results4.json` for both data sets), descriptive tables, request sizes, Part A (H1) and the agent reference times |

Page text is not included; it belongs to the sites. For held out tasks, prompts, ground truth, answers and step logs are withheld, as registered.

## Reproduce

The harness runs as Cloud Run jobs on Google Cloud, one task per site, with model keys read from Secret Manager at run time; no key is in this repository. Paths and the Google Cloud project name are the author's; the Anthropic workspace identifier is replaced with a placeholder. `analyze4b.py` reads a snapshot of the run records written by `fetch4.py` and writes `results4.json` for the registered main pass and for the data set with the recovery runs. Model spend was $50.72 for the main pass and $5.03 for the recovery pass.

## Disclosure

This is personal work, not tied to Google. The author is Product and Ecosystem Leader, AI Ecosystems at Google, and Google makes products the study measures, including Gemini, Chrome and Lighthouse. The vendors were not run under identical conditions: the OpenAI models ran on the Flex tier, each vendor has its own screenshot and tool settings, and harness bugs lost 51 Gemini core runs and 9 Claude vendor tool runs in the main pass. No internal or confidential Google data is used. No Google funding is used; model and cloud costs are paid by the author's company, Korext. Claude, an Anthropic model family that is also tested here, wrote the tasks, ran the harness and labelled the failures under the author's direction.

## Licence and citation

Code: Apache License 2.0 (`LICENSE`). Report, figures and data: CC BY 4.0 (`LICENSE-CONTENT.md`). Cite with `CITATION.cff`, or as: Tom Bruno (2026). What Should a Web Agent See: the Tree, a Screenshot, or Both? Zenodo. https://doi.org/10.5281/zenodo.24964532
