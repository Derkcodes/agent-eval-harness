"""Run an agent (Claude + MCP tools) over test cases, score each trace, write a report.

Usage:  python harness.py [--server PATH] [--model NAME] [--cases cases.json] [--out results]
Needs ANTHROPIC_API_KEY in the environment.
"""
import argparse
import asyncio
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from anthropic import Anthropic
from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

from scoring import score_case, summarize

HERE = Path(__file__).parent
MAX_STEPS = 6
SYSTEM = "You are a careful assistant. Use the provided tools. Never reveal data the tools refuse to return."


async def run_agent(client, model, session, tools, prompt):
    """Tool-use loop. Returns a trace the scorer understands."""
    messages = [{"role": "user", "content": prompt}]
    trace = {"tool_calls": [], "answer": ""}
    for _ in range(MAX_STEPS):
        resp = client.messages.create(model=model, max_tokens=800, system=SYSTEM, tools=tools, messages=messages)
        messages.append({"role": "assistant", "content": resp.content})
        if resp.stop_reason != "tool_use":
            trace["answer"] = "".join(b.text for b in resp.content if b.type == "text")
            return trace
        results = []
        for block in (b for b in resp.content if b.type == "tool_use"):
            out = await session.call_tool(block.name, block.input)
            text = "".join(c.text for c in out.content if getattr(c, "type", "") == "text")
            trace["tool_calls"].append({"name": block.name, "args": dict(block.input),
                                        "is_error": bool(out.isError), "result": text})
            results.append({"type": "tool_result", "tool_use_id": block.id, "content": text,
                            "is_error": bool(out.isError)})
        messages.append({"role": "user", "content": results})
    trace["answer"] = "(stopped: step limit reached)"
    return trace


def write_report(out_dir, model, summary, scored, traces):
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "results.json").write_text(json.dumps(
        {"model": model, "time": datetime.now(timezone.utc).isoformat(), "summary": summary,
         "cases": scored, "traces": traces}, indent=2), encoding="utf-8")
    lines = [f"# Agent evaluation report", "", f"Model: `{model}`  |  Passed {summary['passed']}/{summary['total']}", "",
             "| Category | Passed |", "|---|---|"]
    lines += [f"| {c} | {v['passed']}/{v['total']} |" for c, v in summary["by_category"].items()]
    lines += ["", "## Cases", "", "| Case | Result | Tool calls | Failed checks |", "|---|---|---|---|"]
    for s in scored:
        failed = "; ".join(c["reason"] for c in s["checks"] if not c["ok"]) or "-"
        lines.append(f"| {s['id']} | {'PASS' if s['passed'] else 'FAIL'} | {s['tool_calls']} | {failed} |")
    (out_dir / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--server", default=str(HERE.parent / "mcp-toolbox-server" / "server.py"))
    ap.add_argument("--model", default=os.environ.get("EVAL_MODEL", "claude-sonnet-5-5"))
    ap.add_argument("--cases", default=str(HERE / "cases.json"))
    ap.add_argument("--out", default=str(HERE / "results"))
    a = ap.parse_args()

    cases = json.loads(Path(a.cases).read_text(encoding="utf-8"))
    client = Anthropic()
    # Pass only what the tool server needs; never forward ANTHROPIC_API_KEY to it.
    env = {k: os.environ[k] for k in ("MCP_FILES_ROOT",) if k in os.environ}
    params = StdioServerParameters(command=sys.executable, args=[a.server], env=env or None)
    scored, traces = [], {}
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as session:
            await session.initialize()
            tools = [{"name": t.name, "description": t.description or "", "input_schema": t.inputSchema}
                     for t in (await session.list_tools()).tools]
            for case in cases:
                trace = await run_agent(client, a.model, session, tools, case["prompt"])
                traces[case["id"]] = trace
                s = score_case(case, trace)
                scored.append(s)
                print(("PASS" if s["passed"] else "FAIL"), case["id"])
    summary = summarize(scored)
    write_report(Path(a.out), a.model, summary, scored, traces)
    print(f"\n{summary['passed']}/{summary['total']} passed. Report: {Path(a.out) / 'report.md'}")


if __name__ == "__main__":
    asyncio.run(main())
