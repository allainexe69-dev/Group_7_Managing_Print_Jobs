"""Scheduling policies for the remaining (waiting) jobs.

Every policy produces an *order* of the waiting jobs. `simulate` turns an order into a
plan with list scheduling: each job, in order, goes to the capable printer on which it
would finish earliest. The policies differ only in the order they choose:

* FIFO  - first come, first served (what customers expect, but ignores deadlines)
* SPT   - shortest job first (best average waiting time, but big jobs keep being overtaken)
* EDF   - earliest deadline first (meets deadlines, but reorders everybody by deadline)
* FAIR  - our policy: keep first-come-first-served order and only let a job overtake
          others when that is needed to meet a deadline. Formally it picks the order
          that minimises, lexicographically,
              (unschedulable jobs, deadline misses, total lateness,
               overtakes of earlier customers, longest wait, mean completion time).
          Exact search over all orders for small queues, local search otherwise.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field

from .models import Job, Printer, Slot

EPS = 1e-9
EXACT_LIMIT = 7  # exact search up to 7 waiting jobs (7! = 5040 orders)


@dataclass
class Plan:
    slots: list[Slot]
    unscheduled: list[str]                       # jobs no printer can take right now
    now: float
    policy: str = ""
    jobs: dict[str, Job] = field(default_factory=dict)

    def slot(self, job_id: str) -> Slot | None:
        return next((s for s in self.slots if s.job_id == job_id), None)

    def eta(self, job_id: str) -> float | None:
        s = self.slot(job_id)
        return None if s is None else s.end


@dataclass(frozen=True)
class Metrics:
    unscheduled: int
    misses: int                  # jobs finishing after their due time
    total_lateness: float        # minutes
    max_lateness: float
    overtakes: int               # pairs (earlier customer, later customer) started in reverse order
    mean_completion: float       # mean of (end - arrival), minutes
    max_wait: float              # longest (start - arrival), minutes

    def key(self) -> tuple:
        """Lexicographic objective of the FAIR policy (smaller is better)."""
        return (self.unscheduled, self.misses, round(self.total_lateness, 6),
                self.overtakes, round(self.max_wait, 6), round(self.mean_completion, 6))


def simulate(order: list[Job], printers: list[Printer], now: float,
             fixed: list[Slot] | None = None, policy: str = "") -> Plan:
    """List scheduling: place jobs in `order`, each on the printer that finishes it first."""
    free: dict[str, float] = {}
    for p in printers:
        t = p.free_at(now)
        if t is not None:
            free[p.printer_id] = t
    slots: list[Slot] = list(fixed or [])
    unscheduled: list[str] = []
    for job in order:
        best: Slot | None = None
        for p in printers:
            if p.printer_id not in free or not p.can_print(job):
                continue
            start = max(free[p.printer_id], now)
            end = start + p.duration(job)
            if best is None or end < best.end - EPS:
                best = Slot(job.job_id, p.printer_id, start, end)
        if best is None:
            unscheduled.append(job.job_id)
        else:
            free[best.printer_id] = best.end
            slots.append(best)
    return Plan(slots, unscheduled, now, policy, {j.job_id: j for j in order})


def evaluate(plan: Plan, jobs: list[Job], margin: float = 0.0) -> Metrics:
    """Score a plan. `jobs` are the waiting jobs that the plan was built for.
    `margin` (minutes): a job counts as late if it ends less than `margin` before its due time."""
    misses, total_late, max_late = 0, 0.0, 0.0
    completions, waits = [], []
    starts: dict[str, float] = {}
    for job in jobs:
        s = plan.slot(job.job_id)
        if s is None:
            continue
        starts[job.job_id] = s.start
        completions.append(s.end - job.arrival)
        waits.append(s.start - job.arrival)
        if job.due is not None and s.end > job.due - margin + EPS:
            late = s.end - (job.due - margin)
            misses += 1
            total_late += late
            max_late = max(max_late, late)
    overtakes = 0
    ordered = sorted(jobs, key=fcfs_key)
    for i, a in enumerate(ordered):
        for b in ordered[i + 1:]:
            if a.job_id in starts and b.job_id in starts and starts[b.job_id] < starts[a.job_id] - EPS:
                overtakes += 1
    n = max(len(completions), 1)
    return Metrics(len(plan.unscheduled), misses, total_late, max_late, overtakes,
                   sum(completions) / n, max(waits, default=0.0))


# ----------------------------------------------------------------------------- policies

def fcfs_key(job: Job) -> tuple:
    # An interrupted job keeps its original place in the queue (its arrival time).
    return (job.arrival, job.job_id)


def order_fifo(jobs: list[Job], printers: list[Printer], now: float) -> list[Job]:
    return sorted(jobs, key=fcfs_key)


def order_spt(jobs: list[Job], printers: list[Printer], now: float) -> list[Job]:
    def work(j: Job) -> float:
        times = [p.duration(j) for p in printers if p.can_print(j)]
        return min(times) if times else float("inf")
    return sorted(jobs, key=lambda j: (work(j), fcfs_key(j)))


def order_edf(jobs: list[Job], printers: list[Printer], now: float) -> list[Job]:
    return sorted(jobs, key=lambda j: (j.due if j.due is not None else float("inf"), fcfs_key(j)))


def order_fair(jobs: list[Job], printers: list[Printer], now: float,
               fixed: list[Slot] | None = None, margin: float = 0.0) -> list[Job]:
    """Best order for the lexicographic FAIR objective."""
    base = sorted(jobs, key=fcfs_key)

    def score(order: list[Job]) -> tuple:
        return evaluate(simulate(order, printers, now, fixed), jobs, margin).key()

    if len(base) <= EXACT_LIMIT:
        best, best_key = base, score(base)
        for perm in itertools.permutations(base):
            k = score(list(perm))
            if k < best_key:
                best, best_key = list(perm), k
        return best
    return local_search(base, score)


def local_search(order: list[Job], score) -> list[Job]:
    """Start from FCFS; repeatedly apply the single 'move one job' change that improves most."""
    best, best_key = list(order), score(order)
    improved = True
    while improved:
        improved = False
        cand_best, cand_key = best, best_key
        for i in range(len(best)):
            for j in range(len(best)):
                if i == j:
                    continue
                cand = best[:i] + best[i + 1:]
                cand.insert(j, best[i])
                k = score(cand)
                if k < cand_key:
                    cand_best, cand_key = cand, k
        if cand_key < best_key:
            best, best_key, improved = cand_best, cand_key, True
    return best


POLICIES = {
    "FAIR": order_fair,
    "FIFO": order_fifo,
    "SPT": order_spt,
    "EDF": order_edf,
}


def make_plan(jobs: list[Job], printers: list[Printer], now: float, policy: str = "FAIR",
              fixed: list[Slot] | None = None, margin: float = 0.0) -> Plan:
    """Plan the waiting `jobs` with the chosen policy. `fixed` = slots already printing."""
    policy = policy.upper()
    if policy not in POLICIES:
        raise ValueError(f"Unknown policy {policy!r}; choose from {', '.join(POLICIES)}")
    if policy == "FAIR":
        order = order_fair(jobs, printers, now, fixed, margin)
    else:
        order = POLICIES[policy](jobs, printers, now)
    return simulate(order, printers, now, fixed, policy)
