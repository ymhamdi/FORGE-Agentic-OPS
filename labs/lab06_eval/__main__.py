"""Run the lab 0.6 eval and write a results file under labs/lab06_eval/results/.

uv run python -m labs.lab06_eval --offline              # reference model: a harness self-test
uv run --env-file .env python -m labs.lab06_eval --k 3  # the live model, 3 runs per case
uv run --env-file .env python -m labs.lab06_eval --k 3 --case days-10   # one case only

Run it on a clean tree: the results file records the git SHA and whether the tree was dirty.
"""

import argparse
import json
import sys

from labs.lab01_agent_loop.llm import budget_from_env, fast_model, make_client
from labs.lab06_eval.harness import load_cases, run_eval, write_results
from labs.lab06_eval.reference import MODEL_ID, ReferenceModel


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--offline", action="store_true", help="use the reference model")
    parser.add_argument("--k", type=int, default=5, help="runs per case")
    parser.add_argument("--pause", type=float, default=2.0, help="seconds between live runs")
    parser.add_argument("--case", action="append", help="run only this case id (repeatable)")
    args = parser.parse_args()

    # A subset hashes differently from the full set, so its numbers can't pass for the full set's.
    cases = [c for c in load_cases() if not args.case or c.id in args.case]
    if args.offline:
        results = run_eval(lambda: ReferenceModel(cases), MODEL_ID, cases, args.k)
    else:
        client, budget = make_client(), budget_from_env()
        results = run_eval(lambda: client, fast_model(), cases, args.k, budget, args.pause)
    path = write_results(results)

    print(json.dumps(results["summary"], indent=2))
    for run in results["runs"]:
        if not run["passed"]:
            print(f"FAIL {run['case']} #{run['run']}: {run['reason']}")
    if results["stopped_early"]:
        print(f"stopped early: {results['stopped_early']}")
    print(f"model {results['model']}, git {results['git_sha'][:7]} dirty={results['git_dirty']}")
    print(f"results: {path}")


if __name__ == "__main__":
    main()
