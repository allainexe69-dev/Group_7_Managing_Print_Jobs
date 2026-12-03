"""Text rendering of plans: tables and a small ASCII Gantt chart."""

from __future__ import annotations

from .scheduler import Plan
from .timeutil import fmt_duration, fmt_time


def plan_table(plan: Plan, jobs: dict, margin: float = 0.0) -> str:
    rows = ["Job  Customer     Pages  Mode    Printer  Start     Ready     Due       Status",
            "---  -----------  -----  ------  -------  --------  --------  --------  ----------------"]
    for s in sorted(plan.slots, key=lambda s: (s.start, s.printer_id)):
        j = jobs[s.job_id]
        if j.due is None:
            status = "printing" if s.fixed else "planned"
        elif s.end <= j.due - margin + 1e-9:
            status = f"on time ({fmt_duration(j.due - s.end)} early)"
        else:
            status = f"LATE by {fmt_duration(s.end - j.due)}"
        if s.fixed:
            status = "printing, " + status if j.due is not None else "printing"
        rows.append(f"{j.job_id:<4} {j.customer:<12} {j.remaining:>5}  {j.mode:<6}  {s.printer_id:<7}  "
                    f"{fmt_time(s.start)}  {fmt_time(s.end)}  {fmt_time(j.due):<8}  {status}")
    for jid in plan.unscheduled:
        j = jobs[jid]
        rows.append(f"{j.job_id:<4} {j.customer:<12} {j.remaining:>5}  {j.mode:<6}  {'-':<7}  "
                    f"{'--:--:--':<8}  {'--:--:--':<8}  {fmt_time(j.due):<8}  no capable printer available")
    return "\n".join(rows)


def gantt(plan: Plan, printer_ids: list[str], step_min: float = 1 / 6) -> str:
    """One row per printer, one character per `step_min` (default 10 seconds)."""
    if not plan.slots:
        return "(nothing planned)"
    start = min(min(s.start for s in plan.slots), plan.now)
    end = max(s.end for s in plan.slots)
    width = int(round((end - start) / step_min)) + 1
    lines = []
    for pid in printer_ids:
        row = ["."] * width
        for s in plan.slots:
            if s.printer_id != pid:
                continue
            a = int(round((s.start - start) / step_min))
            b = max(a + 1, int(round((s.end - start) / step_min)))
            label = s.job_id
            for k in range(a, min(b, width)):
                row[k] = "=" if not s.fixed else "#"
            for k, ch in enumerate(label):
                if a + k < min(b, width):
                    row[a + k] = ch
        lines.append(f"{pid:<4}|{''.join(row)}|")
    axis = f"    {fmt_time(start)}" + " " * max(1, width - 16) + f"{fmt_time(end)}"
    return "\n".join(lines + [axis, "    (1 char = 10 s, '#' = already printing, '=' = planned)"])
