"""Command-line demo: replays the topic's morning, step by step.

    python -m printshop.demo              # FAIR policy
    python -m printshop.demo --margin 1   # require 1 minute of slack before each due time
"""

from __future__ import annotations

import argparse

from .models import Job
from .report import gantt, plan_table
from .scenarios import topic_shop
from .scheduler import POLICIES, make_plan
from .timeutil import fmt_duration, fmt_time, parse_time as T


def banner(title: str) -> None:
    print("\n" + "=" * 78 + f"\n{title}\n" + "=" * 78)


def show(shop) -> None:
    print(plan_table(shop.plan, shop.jobs, shop.margin))
    print()
    print(gantt(shop.plan, list(shop.printers)))


def compare_policies(margin: float) -> None:
    banner("Step 1b - Same situation (09:09, right after the jam) under each policy")
    print(f"{'Policy':<6}  {'Misses':>6}  {'Lateness':>9}  {'Overtakes':>9}  {'Mean wait->ready':>16}  {'Max wait':>8}")
    for name in POLICIES:
        shop = topic_shop(name, margin)
        shop.jam("M1", printed_pages=40, back_at=T("09:19"))
        m = shop.metrics()
        order = " -> ".join(s.job_id for s in sorted(shop.plan.slots, key=lambda s: s.start))
        print(f"{name:<6}  {m.misses:>6}  {fmt_duration(m.total_lateness):>9}  {m.overtakes:>9}  "
              f"{fmt_duration(m.mean_completion):>16}  {fmt_duration(m.max_wait):>8}   order: {order}")
    print("\nFAIR picks, among the orders with the fewest deadline misses, the one that overtakes the fewest"
          "\nearlier customers, then the one whose longest wait is shortest, then the fastest on average.")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--policy", default="FAIR", choices=list(POLICIES))
    ap.add_argument("--margin", type=float, default=0.0, help="minutes of slack required before a due time")
    args = ap.parse_args(argv)

    shop = topic_shop(args.policy, args.margin)
    banner("Step 0 - 09:09: J1 (60 p B/W) is printing on M1; J2 (2 p) and J3 (5 p colour, due 09:13) wait")
    print(plan_table(make_plan(shop.waiting(), list(shop.printers.values()), shop.now, args.policy,
                               shop.fixed_slots(), args.margin), shop.jobs, args.margin))

    banner(f"Step 1 - 09:09: M1 jams after 40/60 pages of J1 (repair estimate 09:19), policy {args.policy}")
    for n in shop.jam("M1", printed_pages=40, back_at=T("09:19")):
        print("NOTIFY", n.text)
    print()
    show(shop)
    compare_policies(args.margin)

    banner("Step 2 - 09:10: a walk-in customer brings J4 (12 p B/W, no deadline)")
    shop.advance_to(T("09:10"))
    for n in shop.add_job(Job("J4", "Customer D", 12, False, T("09:10"), channel="counter")):
        print("NOTIFY", n.text)
    print()
    show(shop)

    banner("Step 3 - 09:11: M1 is repaired earlier than expected")
    shop.advance_to(T("09:11"))
    for n in shop.repaired("M1"):
        print("NOTIFY", n.text)
    print()
    show(shop)

    banner("Step 4 - 09:20: end of the rush")
    shop.advance_to(T("09:20"))
    for job in sorted(shop.jobs.values(), key=lambda j: j.arrival):
        due = ""
        if job.due is not None:
            due = f", due {fmt_duration(job.due - job.end)} early" if job.end <= job.due else ", LATE"
        print(f"{job.job_id}: {job.status.value} at {fmt_time(job.end)} on {job.printer_id}{due}")
    print("\nEvent log:")
    for e in shop.events:
        print("  " + e)


if __name__ == "__main__":
    main()
