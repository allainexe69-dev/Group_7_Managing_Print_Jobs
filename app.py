"""Streamlit demo:  streamlit run app.py"""

from __future__ import annotations

import datetime as dt

import altair as alt
import pandas as pd
import streamlit as st

from printshop import POLICIES, Job, JobStatus, evaluate, fmt_duration, fmt_time, make_plan, parse_time
from printshop.scenarios import topic_shop

st.set_page_config(page_title="Group 7 - Print Job Manager", layout="wide")
DAY = dt.datetime(2026, 12, 3)


def ts(minutes: float) -> dt.datetime:
    return DAY + dt.timedelta(minutes=minutes)


def new_shop():
    return topic_shop(st.session_state.get("policy", "FAIR"), st.session_state.get("margin", 0.0))


if "shop" not in st.session_state:
    st.session_state.shop = new_shop()
    st.session_state.step = 0
shop = st.session_state.shop

# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.header("Settings")
    policy = st.selectbox("Scheduling policy", list(POLICIES), key="policy",
                          help="FAIR = first come, first served; a job jumps ahead only when needed "
                               "to meet a deadline (fewest overtakes, then shortest longest wait).")
    margin = st.slider("Deadline safety margin (min)", 0.0, 5.0, 0.0, 0.5, key="margin")
    threshold = st.slider("Notify customers when ETA moves by at least (min)", 0.5, 5.0, 1.0, 0.5)
    shop.policy, shop.margin, shop.notify_threshold = policy, margin, threshold
    if st.button("Reset to the topic scenario (09:09)", use_container_width=True):
        st.session_state.shop = new_shop()
        st.session_state.step = 0
        st.rerun()

    st.header("Topic story")
    steps = ["1. 09:09 - M1 jams after 40/60 pages of J1",
             "2. 09:10 - walk-in J4 (12 p B/W)",
             "3. 09:11 - M1 repaired early",
             "4. 09:20 - end of the rush"]
    st.caption("Next: " + (steps[st.session_state.step] if st.session_state.step < 4 else "done"))
    if st.button("Run next step", use_container_width=True, disabled=st.session_state.step >= 4):
        k = st.session_state.step
        if k == 0:
            shop.jam("M1", printed_pages=40, back_at=parse_time("09:19"))
        elif k == 1:
            shop.advance_to(parse_time("09:10"))
            shop.add_job(Job("J4", "Customer D", 12, False, parse_time("09:10")))
        elif k == 2:
            shop.advance_to(parse_time("09:11"))
            shop.repaired("M1")
        else:
            shop.advance_to(parse_time("09:20"))
        st.session_state.step += 1
        st.rerun()

# ------------------------------------------------------------------ header
st.title("Print Job Manager - Group 7")
st.write(f"**Current time:** {fmt_time(shop.now)}  |  **Policy:** {shop.policy}  |  "
         f"**Safety margin:** {shop.margin:g} min")
if shop.plan is None:
    shop.replan("initial plan")

# ------------------------------------------------------------------ staff actions
with st.expander("Staff actions (add a job, report a jam, repair, cancel, move the clock)", expanded=False):
    c1, c2, c3 = st.columns(3)
    with c1.form("add"):
        st.subheader("New job")
        jid = st.text_input("Job ID", f"J{len(shop.jobs) + 1}")
        cust = st.text_input("Customer", "Walk-in customer")
        pages = st.number_input("Pages", 1, 2000, 5)
        colour = st.checkbox("Colour")
        channel = st.radio("Received via", ["counter", "message"], horizontal=True)
        due = st.text_input("Due time (HH:MM, empty = none)", "")
        if st.form_submit_button("Add job"):
            try:
                shop.add_job(Job(jid, cust, int(pages), colour, shop.now, channel=channel,
                                 due=parse_time(due) if due.strip() else None))
                st.rerun()
            except ValueError as e:
                st.error(str(e))
    with c2.form("jam"):
        st.subheader("Printer fault / repair")
        pid = st.selectbox("Printer", list(shop.printers))
        printed = st.number_input("Pages already printed of its current job", 0, 2000, 0)
        eta = st.text_input("Repair estimate (HH:MM, empty = unknown)", "")
        a, b = st.columns(2)
        if a.form_submit_button("Report jam"):
            try:
                shop.jam(pid, int(printed), parse_time(eta) if eta.strip() else None)
                st.rerun()
            except ValueError as e:
                st.error(str(e))
        if b.form_submit_button("Mark repaired"):
            shop.repaired(pid)
            st.rerun()
    with c3.form("clock"):
        st.subheader("Clock / cancel")
        to = st.text_input("Advance clock to (HH:MM:SS)", fmt_time(shop.now + 1))
        active = [j.job_id for j in shop.jobs.values() if j.status in (JobStatus.WAITING, JobStatus.PRINTING)]
        cancel_id = st.selectbox("Cancel job", ["-"] + active)
        a, b = st.columns(2)
        if a.form_submit_button("Advance"):
            try:
                shop.advance_to(parse_time(to))
                st.rerun()
            except ValueError as e:
                st.error(str(e))
        if b.form_submit_button("Cancel") and cancel_id != "-":
            shop.cancel(cancel_id)
            st.rerun()

# ------------------------------------------------------------------ printers + plan
left, right = st.columns([1, 2])
with left:
    st.subheader("Printers")
    st.dataframe(pd.DataFrame([{
        "Printer": p.printer_id, "Colour": "yes" if p.supports_color else "no",
        "B/W ppm": p.bw_ppm, "Colour ppm": p.color_ppm or "-", "Status": p.status.value,
        "Busy with": p.current_job or "-", "Free at": fmt_time(p.free_at(shop.now)),
    } for p in shop.printers.values()]), hide_index=True, use_container_width=True)

with right:
    st.subheader("Plan and completion estimates")
    rows = []
    for s in sorted(shop.plan.slots, key=lambda s: (s.start, s.printer_id)):
        j = shop.jobs[s.job_id]
        if j.due is None:
            dl = ""
        elif s.end <= j.due - shop.margin + 1e-9:
            dl = f"on time ({fmt_duration(j.due - s.end)} early)"
        else:
            dl = f"LATE {fmt_duration(s.end - j.due)}"
        rows.append({"Job": j.job_id, "Customer": j.customer, "Pages left": j.remaining, "Mode": j.mode,
                     "Printer": s.printer_id, "Start": fmt_time(s.start), "Ready": fmt_time(s.end),
                     "Due": fmt_time(j.due) if j.due else "", "Deadline": dl,
                     "State": "printing" if s.fixed else ("resumed after jam" if j.interrupted else "planned")})
    for jid in shop.plan.unscheduled:
        rows.append({"Job": jid, "State": "no capable printer available"})
    st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)

if shop.plan.slots:
    gdf = pd.DataFrame([{"Printer": s.printer_id, "Job": s.job_id, "start": ts(s.start), "end": ts(s.end),
                         "kind": "printing" if s.fixed else "planned"} for s in shop.plan.slots])
    bars = alt.Chart(gdf).mark_bar(cornerRadius=3).encode(
        x=alt.X("start:T", title="Time", axis=alt.Axis(format="%H:%M:%S")), x2="end:T",
        y=alt.Y("Printer:N", sort=list(shop.printers)), color="Job:N",
        opacity=alt.condition(alt.datum.kind == "printing", alt.value(1.0), alt.value(0.65)),
        tooltip=["Job", "Printer", alt.Tooltip("start:T", format="%H:%M:%S"),
                 alt.Tooltip("end:T", format="%H:%M:%S"), "kind"])
    labels = bars.mark_text(align="left", dx=4, color="white").encode(text="Job:N")
    dues = pd.DataFrame([{"due": ts(j.due), "Job": j.job_id} for j in shop.jobs.values()
                         if j.due is not None and j.status in (JobStatus.WAITING, JobStatus.PRINTING)])
    chart = bars + labels
    if not dues.empty:
        chart = chart + alt.Chart(dues).mark_rule(color="red", strokeDash=[4, 3]).encode(x="due:T")
    st.altair_chart(chart.properties(height=160), use_container_width=True)

# ------------------------------------------------------------------ policies + notifications
c1, c2 = st.columns(2)
with c1:
    st.subheader("Same moment under each policy")
    waiting = shop.waiting()
    comp = []
    for name in POLICIES:
        plan = make_plan(waiting, list(shop.printers.values()), shop.now, name, shop.fixed_slots(), shop.margin)
        m = evaluate(plan, waiting, shop.margin)
        comp.append({"Policy": name, "Deadline misses": m.misses, "Overtakes": m.overtakes,
                     "Longest wait": fmt_duration(m.max_wait), "Mean time to ready": fmt_duration(m.mean_completion),
                     "Order": " -> ".join(s.job_id for s in sorted(plan.slots, key=lambda s: s.start) if not s.fixed)})
    st.dataframe(pd.DataFrame(comp), hide_index=True, use_container_width=True)
with c2:
    st.subheader("Messages to customers")
    if shop.notifications:
        for n in reversed(shop.notifications[-12:]):
            st.write("• " + n.text)
    else:
        st.caption("No messages yet - run the first step of the story.")

with st.expander("Event log"):
    for e in shop.events:
        st.write(e)
