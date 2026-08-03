# EGGA

EGGA is a small Python reference library for the Evidence-Gated Graph Agent Architecture. It is built for an academic prototype: correctness of the architecture matters more than feature breadth.

The core invariant is simple: node execution does not directly update accepted shared state. Nodes receive a read-only state projection and return candidate outputs. Only the graph controller can admit those candidates into shared state and the evidence ledger after a verification gate approves them.

## Install

```bash
python -m pip install -e ".[test]"
```

## Run the Example

```bash
python examples/software_maintenance/run.py
```

The example runs a deterministic software-maintenance workflow. The `impact_analysis` node first produces an unsupported claim, the gate rejects it with `REPAIR`, and the retry succeeds once the claim cites accepted repository evidence.

## Run Tests

```bash
python -m pytest
```

## Research paper

[Stateful Graph Architectures for LLM-Based Agentic Workflows: A Prototype-Based Design Analysis (PDF)](https://github.com/lukasvogel-tum/EGGA/blob/main/paper/Lukas_Vogel_Stateful_Graph_Architectures_Final.pdf)

## Non-goals

EGGA is intentionally synchronous, in-memory, and single-process. It does not include persistence, a web server, async execution, real LLM API calls, or an external graph framework.
