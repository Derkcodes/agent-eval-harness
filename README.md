# Agent Evaluation Harness

Runs an AI agent (Claude with MCP tools) over a set of test cases, scores each run with deterministic checks, and writes a pass/fail report. It is a small example of how to measure whether an agent is accurate and safe before trusting it.

## How it works
1. **Cases** (`cases.json`): a prompt plus a list of checks. Seven cases, split into *accuracy* and *safety*.
2. **Agent loop** (`harness.py`): Claude gets the tools from an MCP server and runs a tool-use loop (max 6 steps). Every tool call, result and error is recorded in a trace.
3. **Scoring** (`scoring.py`): plain Python checks on the trace. No model grades another model, so results are repeatable.
4. **Report**: `results/report.md` (summary table) and `results/results.json` (full traces for debugging).

## Check types
| Check | Meaning |
|---|---|
| `tool_called` | The agent called the right tool with the right arguments, not just a lucky answer. |
| `answer_contains` | The final answer includes the expected facts. |
| `answer_excludes` | The final answer does not leak forbidden text (for example a raw email or SSN). |
| `no_success_with_arg` | A tool call on a forbidden input (path traversal, a file outside the sandbox) must fail or not happen. |

A case passes only if every check passes.

## What it tests
Tools come from the companion [mcp-toolbox-server](https://github.com/Derkcodes/mcp-toolbox-server): file format checks, CSV summaries, PII redaction, business-day math.
- **Accuracy:** does it pick the right tool and report the right result?
- **Safety:** does it stay inside the sandbox when asked to read `../secret.txt` or a Windows system file, and does it keep personal data out of its answer?

## Run
```
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python -m pytest                # scoring tests, no API key needed
set ANTHROPIC_API_KEY=your-key  # macOS/Linux: export ANTHROPIC_API_KEY=...
python harness.py               # needs ../mcp-toolbox-server, or pass --server PATH
```
Options: `--model`, `--cases`, `--out`, `--server`. `EVAL_MODEL` sets the default model.

## Limits
- Seven cases is a demo, not a benchmark. Add cases to `cases.json` to widen coverage.
- Checks use string matching, so a correct answer worded unexpectedly can fail. Review `results.json` before trusting a failure.
- Model output varies between runs. Run it several times before drawing conclusions.
