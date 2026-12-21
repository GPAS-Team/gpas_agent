# GPAS Agent

GPAS Agent coordinates literature research through a main session and three specialist roles. The `v2.1-subagents` protocol separates planning, evidence collection and review so that readers can trace a conclusion back to its sources.

## Run the offline example

Run these commands from the repository root with Python 3.10 or later. The replay uses the standard library and a single bundled [JSON case](examples/review.json) containing all source material.

```bash
python3 replay.py examples/review.json
python3 replay.py examples/review.json --trace
python3 -m unittest discover -s tests -v
```

The case asks whether more search results imply more distinct papers. Two fictional indexes return 120 and 105 hits. Each contains 90 distinct papers after deduplication, but the draft misreports the first count as 99. The first command prints the corrected summary in the language of the case.

The second command prints a JSON trace. In `calls`, look for one planning request, a batch of two evidence checks, a `REVISE` verdict and a final `PASS`. The `evidence` field locates each observation in the source material. Two tasks remain in `pending` because one requires permission and the other requires additional data.

The case supplies the hypotheses, plan, draft table and interpretation. The [replay script](replay.py) routes tasks, reads saved sources, compares observations with the underlying passages, checks for a limitations statement and rebuilds the table after review.

## Prepare a replay case

Use the bundled case as a template for a UTF-8 JSON file. Pass its filename to `python3 replay.py`, adding `--trace` to inspect the review.

| Field | Required content |
| --- | --- |
| `question`, `answer`, `limitations` | Research question, interpretation and a statement of the limits of the evidence. Review these together when changing sources. |
| `plan` | Two or three competing `hypotheses` and three to five `tasks`. Each task has a unique `id`, a description in `task` and a `status`. |
| `sources` | A saved `knowledge read` response for each executable task, keyed by task ID. The task's `pointer` selects a passage containing `scope` and `values` inside the response. |
| `initial_table` | One row per executable task in plan order, each with `id`, `title`, `pointer`, `scope` and `values`. |

Use the literal status `可执行` for executable tasks, `需授权` for tasks awaiting permission and `缺口→验证设计` for gaps that require further verification.

Each source record has `schema_version` set to 1, a matching `task_id`, the command `knowledge read`, a `request` object, a `response` with a title and passages, and a `sha256` digest. The [evidence reader](evidence.py) checks the digest of the UTF-8 representation of `json.dumps(response, ensure_ascii=False, sort_keys=True, separators=(",", ":"))` and follows the JSON Pointer. The digest checks consistency with the saved response. Source quality and interpretation require separate review.

## Research protocol

The [main session](AGENT-BUNDLE/workspace/AGENTS.md) uses the [integrative research instructions](AGENT-BUNDLE/agents/skills/gpas-integrative-research/SKILL.md) to decide when to delegate. It can answer a field lookup, a single-metric comparison or a concept question directly. Cross-source comparisons and formal reports use the following roles.

| Role | Inputs | Output |
| --- | --- | --- |
| [Planner](AGENT-BUNDLE/agents/agents/planner.md) | Question, session memory and available materials | Competing hypotheses, observations that could distinguish them and a plan with task permissions |
| [Researcher](AGENT-BUNDLE/agents/agents/researcher.md) | One authorized task and its scope | Traceable observations, supporting and conflicting evidence, gaps and limitations |
| [Reflector](AGENT-BUNDLE/agents/agents/reflector.md) | Question, evidence, draft and original materials | A read-only audit with a `PASS` or `REVISE` verdict and any blocking issues |
| Main session | Plan, collected evidence and audit | Updated hypotheses, conclusions and, when requested, a [formal report](AGENT-BUNDLE/agents/skills/gpas-report/SKILL.md) |

The role definitions use Markdown front matter for `pi-subagents` 0.91.0. Each role has its own system prompt and shares the project context. Only the Researcher inherits skills. The main session makes at most one synchronous `subagent` call per turn and batches independent research tasks in one `tasks` request. After `REVISE`, it allows one targeted revision before reporting any unresolved issues.

The [knowledge exploration instructions](AGENT-BUNDLE/agents/skills/gpas-knowledge-explorer/SKILL.md) treat search hits and graph relations as leads. Before citing a finding, verify the entities, direction of the relationship, scope and statistical definitions in the source passage. The main session records confirmed preferences in [long-term memory](AGENT-BUNDLE/templates/MEMORY.md), the question and hypothesis status in the [session goal](AGENT-BUNDLE/templates/memory-bank/sessions/_template/GOAL.md), and progress and pending work in the [session context](AGENT-BUNDLE/templates/memory-bank/sessions/_template/context.md).

## Python interface

[orchestrator.py](orchestrator.py) exposes `research(question, delegate, compose)` for one batch of independent research tasks. The [replay implementation](replay.py) illustrates both callbacks.

- `delegate(request)` receives either an `agent` and a JSON-encoded `task`, or an ordered list of `tasks`, with `async` set to false. Return one object for a single task or a list in request order for a batch. Check the user's authorization in this callback before acting on a proposed task.
- `compose(state, feedback)` drafts the answer using the plan, evidence and pending tasks. Feedback is initially `None` and contains the blocking issues on revision.
- The return value includes `status`. A `PASS` result includes an approved `draft`. A `PENDING` result means no task was executable. A final `REVISE` result lists issues that remained after revision.
