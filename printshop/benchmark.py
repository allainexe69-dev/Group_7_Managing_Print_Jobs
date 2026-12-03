"""Compare the policies on many random shop snapshots.

    python -m printshop.benchmark --runs 300 --seed 7
"""

from __future__ import annotations

import argparse
import random

from .scenarios import random_instance
from .scheduler import EXACT_LIMIT, POLICIES, evaluate, local_search, make_plan, simulate


def run(runs: int, seed: int, min_jobs: int = 3, max_jobs: int = 6) -> dict:
    rng = random.Random(seed)
    totals = {name: {"miss_runs": 0, "misses": 0, "overtakes": 0, "mean": 0.0, "maxwait": 0.0}
              for name in POLICIES}
    heuristic_same = 0
    for _ in range(runs):
        printers, jobs, now = random_instance(rng, rng.randint(min_jobs, max_jobs))
        for name in POLICIES:
            m = evaluate(make_plan(jobs, printers, now, name), jobs)
            t = totals[name]
            t["miss_runs"] += m.misses > 0
            t["misses"] += m.misses
            t["overtakes"] += m.overtakes
            t["mean"] += m.mean_completion
            t["maxwait"] += m.max_wait
        # Is the fast local search as good as the exact search?
        score = lambda order: evaluate(simulate(order, printers, now), jobs).key()  # noqa: E731
        exact = evaluate(make_plan(jobs, printers, now, "FAIR"), jobs).key()
        heur = score(local_search(sorted(jobs, key=lambda j: (j.arrival, j.job_id)), score))
        heuristic_same += heur == exact
    return {"totals": totals, "runs": runs, "heuristic_same": heuristic_same}


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--runs", type=int, default=300)
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args(argv)
    res = run(args.runs, args.seed)
    n = res["runs"]
    print(f"{n} random snapshots (2-3 printers, 3-6 waiting jobs, ~35% colour, ~35% with a due time)\n")
    print(f"{'Policy':<6}  {'runs w/ miss':>12}  {'misses':>7}  {'overtakes/run':>13}  "
          f"{'mean ready (min)':>16}  {'max wait (min)':>14}")
    for name, t in res["totals"].items():
        print(f"{name:<6}  {t['miss_runs']:>12}  {t['misses']:>7}  {t['overtakes'] / n:>13.2f}  "
              f"{t['mean'] / n:>16.2f}  {t['maxwait'] / n:>14.2f}")
    print(f"\nLocal search (used above {EXACT_LIMIT} jobs) reached the exact optimum in "
          f"{res['heuristic_same']}/{n} snapshots.")


if __name__ == "__main__":
    main()
