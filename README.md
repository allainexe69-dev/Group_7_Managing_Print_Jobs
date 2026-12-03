# Group 7 – Managing Print Jobs

CSC10014 Computational Thinking (HCMUS, class 25C07) – *Apply CT to real-world problems*, topic 4.

> Print shop staff receive files through messages or at the counter and send each job to an available
> printer. Today, printer M1 jams after printing 40 of the 60 pages in a black-and-white job. A two-page
> job is waiting, and a five-page colour job is due before 09:13. Printer M2 is available and can handle
> both types of printing. Staff want to arrange the remaining jobs in a way customers consider fair and
> give updated completion estimates when the schedule changes.

This repository contains a small scheduling engine, a command-line replay of the scenario, an
interactive Streamlit app, a policy benchmark, unit tests and the report (`report/Report.pdf`).

## Quick start

```bash
pip install -r requirements.txt
python -m printshop.demo          # replay the topic's morning step by step
python -m printshop.benchmark     # compare policies on 300 random snapshots
python -m pytest -q               # 17 tests
streamlit run app.py              # interactive demo in the browser
```

## The idea in one paragraph

Customers judge fairness by **queue order**: whoever came first is served first. The only reason
staff should let somebody jump the queue is a **promised deadline** that would otherwise be missed.
So the `FAIR` policy keeps first-come-first-served order and searches for the order of the waiting
jobs that minimises, in this priority:

1. jobs no printer can take (e.g. a colour job when the only colour printer is down),
2. deadline misses, then total lateness,
3. overtakes – pairs where a later customer starts before an earlier one,
4. the longest wait of any customer (nobody is left behind),
5. the mean time until jobs are ready (efficiency, last).

Each order is turned into a plan by list scheduling: every job goes to the capable printer on which
it finishes first (B/W jobs can use M1 or M2, colour jobs only M2). Up to 7 waiting jobs the search
is exact (all 5,040 orders); above that a local search ("move one job") is used – it matched the
exact optimum on 294 of 300 random snapshots.

A jammed job keeps its original place in the queue (its arrival time) and only its remaining pages
are re-printed. Jobs already printing are never interrupted. After every event (new job, jam, repair,
cancellation, clock moving) the shop re-plans and sends a message to each customer whose estimate
moved by at least 1 minute.

## Result on the topic scenario (assumptions below)

| Policy | Deadline misses | Overtakes | Longest wait | Order after the jam |
|--------|-----------------|-----------|--------------|---------------------|
| **FAIR** | **0** | **1** | 5m30s | J1 → J3 → J2 |
| FIFO   | 1 (J3 late 36 s) | 0 | 4m06s | J1 → J2 → J3 |
| SPT    | 0 | 2 | 6m36s | J2 → J3 → J1 |
| EDF    | 0 | 2 | 5m30s | J3 → J1 → J2 |

FIFO breaks the promise to the colour customer; SPT and EDF meet it but push J1 (the customer who
was already hit by the jam) back. FAIR resumes J1 first on M2 and still finishes J3 at 09:12:30.
On 300 random snapshots FAIR had the fewest deadline misses (44 vs 50 for EDF, 126 for FIFO) with
1.03 overtakes per snapshot (EDF 2.53, SPT 3.82) and the same mean ready time as FIFO.

### Assumptions (editable in the app / `printshop/scenarios.py`)

| Item | Value |
|------|-------|
| Speeds | M1: B/W 20 ppm; M2: B/W 20 ppm, colour 10 ppm |
| Handling per job | 1 min (open file, check settings, hand over) |
| J1 | 60 pages B/W, arrived 09:05 at the counter, started on M1 at 09:06, jammed at 09:09 after 40 pages |
| J2 | 2 pages B/W, message at 09:07 |
| J3 | 5 pages colour, message at 09:08, due 09:13 |
| M1 repair | first estimated for 09:19, actually back at 09:11 |
| Extra event | walk-in J4 (12 pages B/W) at 09:10 |

## Project layout

```
printshop/
  models.py      Job, Printer, Slot (abstraction: only what affects the schedule)
  scheduler.py   simulate (list scheduling), evaluate (metrics), FIFO/SPT/EDF/FAIR policies
  shop.py        PrintShop: events (jam, repair, new job, cancel, advance clock) + notifications
  scenarios.py   the topic scenario and a random snapshot generator
  report.py      text table and ASCII Gantt chart
  demo.py        CLI replay of the topic
  benchmark.py   policy comparison on random snapshots
app.py           Streamlit demo
tests/           pytest suite
report/          Report.tex and Report.pdf
```

## Group members

| Student ID | Name | Main tasks | Contribution |
|------------|------|------------|--------------|
| 23127460 | Lê Đình Minh Quân | FAIR scheduling algorithm, integration, report | 100% |
| 25127127 | Nguyễn Minh Quang | Team lead, problem definition, event handling and ETA notifications | 100% |
| 25127307 | Nguyễn Trí Dũng | Streamlit app, command-line replay | 100% |
| 25127206 | Nguyễn Đình Hoàng Lân | Unit tests, policy benchmark, README | 100% |
| 25127109 | Phạm Ngọc Bình Nguyên | Use case diagram, decomposition, pattern recognition, abstraction, flowchart, pseudocode | 100% |

Contribution is rated on a 100-point scale per member (100% = assigned tasks fully completed).
