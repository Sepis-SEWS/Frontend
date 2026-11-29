"""Alert history with server-side filters and independent acknowledgement/records."""
from datetime import datetime, time, timedelta

import streamlit as st

from components.alert_activity import alert_activity, clear_alert_selection
from components.layout import heading_row, read_feedback, request_health_refresh
from components.summary import alert_summary
from domain.presenters import KST, time_label
from state import read

gateway = st.session_state.gateway
patient_id = st.query_params.get("patient_id")
filter_suffix = f":{patient_id}" if patient_id else ""
with heading_row("경보 이력"):
    refresh = st.button("경보 목록 갱신", icon=":material/refresh:", on_click=request_health_refresh)
if patient_id:
    st.info(f"환자별 경보 이력 · {patient_id}")
    if st.button("전체 환자 경보 보기"):
        st.session_state.alert_cursor = None
        st.switch_page("views/alerts.py")
period_options = ["전체", "오늘", "최근 7일"] if patient_id else ["오늘", "최근 7일", "전체"]
left, right = st.columns(2)
with left:
    period = st.selectbox("조회 기간", period_options, key=f"alert_period{filter_suffix}", on_change=clear_alert_selection)
    query = st.text_input("환자·병상 검색", key=f"alert_query{filter_suffix}", on_change=clear_alert_selection)
with right:
    status = st.selectbox("확인 상태", [None, "unacknowledged", "acknowledged"], key=f"alert_status{filter_suffix}",
                          placeholder="전체", on_change=clear_alert_selection,
                          format_func=lambda x: {None: "전체", "unacknowledged": "미확인", "acknowledged": "확인됨"}[x])
    assignee = st.text_input("담당자", key=f"alert_assignee{filter_suffix}", on_change=clear_alert_selection)
filters = {k: v for k, v in {"query": query.strip(), "status": status, "assignee": assignee.strip(),
           "patient_id": patient_id}.items() if v}
if period != "전체":
    today = datetime.now(KST).date()
    start = datetime.combine(today, time.min, KST) - timedelta(days=6 if period == "최근 7일" else 0)
    filters["from"] = start.isoformat()
    filters["to"] = datetime.combine(today+timedelta(days=1), time.min, KST).isoformat()
signature = tuple(sorted(filters.items()))
if st.session_state.get("alert_signature") != signature:
    st.session_state.alert_cursor = None
st.session_state.alert_signature = signature
cursor = st.session_state.alert_cursor
key = f"alerts_{signature}_{cursor}"
page = read(st.session_state, key, lambda: gateway.list_alerts(filters, cursor), refresh)
fresh = read_feedback(key, page)
if page is None:
    st.stop()
alert_summary(page.summary)
st.caption(f"조회 조건 전체 {page.summary.total}건 · 현재 페이지 {len(page.items)}건 · 기준 {time_label(page.as_of, True)} KST")
if not page.items and fresh:
    if page.summary.total:
        st.info("이 페이지에 경보가 없습니다. 첫 페이지를 다시 조회하세요.")
    elif patient_id and period == "전체" and not (query.strip() or status or assignee.strip()):
        st.info("이 환자의 경보가 없습니다.")
    else:
        st.info("조건에 맞는 경보가 없습니다.")
alert_activity(gateway, page.items, patient_id=patient_id, key="history_alert", fresh=fresh, refresh=refresh)
if page.next_cursor or cursor:
    left, right = st.columns(2)
    if left.button("첫 페이지", disabled=not cursor):
        clear_alert_selection()
        st.session_state.alert_cursor = None
        st.rerun()
    if right.button("다음 페이지", disabled=not page.next_cursor):
        clear_alert_selection()
        st.session_state.alert_cursor = page.next_cursor
        st.rerun()
st.caption("확인은 읽음 상태입니다. 기록 저장으로 위험 단계가 바뀌거나 경보가 종료되지 않습니다.")
