"""Generate a standalone dashboard from committed, verified public evidence."""

import argparse
import json
from pathlib import Path

from scripts import autonomous_research, monitor_research, research_loop


def build(output, *, state=None, watch=None, cycle_status=None):
    ledger, results = research_loop.review(research_loop.read(research_loop.LEDGER))
    datasets = [research_loop.read(Path(f"evidence/kraken-2026Q{quarter}.json")) for quarter in (2, 3)]
    payload = {
        "ledger": {"evidence": ledger},
        "operations": state if state is not None else monitor_research.published_state(ledger, results, None),
        "next_proposal": autonomous_research.handoff(),
        "watchdog": watch,
        "cycle_status": cycle_status,
        "baseline": results["QL-BASELINE-001"],
        "exploratory": results["QL-EXPLORATORY-001"],
        "validation": results["QL-VALIDATION-001"],
        "ai": results["QL-FREQAI-001"],
        "datasets": datasets,
        "candidates": results.get("QL-CONFIRMATION-001", {}).get("paper_candidates", []),
        "approvals": len(research_loop.read(Path("research/paper_approvals.json"))["approvals"]),
    }
    snapshot = json.dumps(payload, allow_nan=False).replace("<", "\\u003c")
    template = Path("dashboard/template.html").read_text()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(template.replace("__QUANTLAB_DATA__", snapshot))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    build(args.output)
