"""Selected patient detail: observations, predictions, explanations and actions."""
import pandas as pd
import streamlit as st

from components.alert_activity import alert_activity
from components.charts import contributions, observation_chart, risk_chart, sofa_chart
from components.layout import heading, panel, read_feedback, request_health_refresh
from components.manual_alert_form import manual_alert_form
from components.risk import render_risk
from domain.presenters import time_label
from state import read

@st.fragment(run_every=st.session_state.settings.refresh_seconds if st.session_state.auto_refresh else None)
def render_detail():
    gateway = st.session_state.gateway
    patient_id = st.query_params.get("patient_id") or st.session_state.selected_patient_id
    with st.container(horizontal=True):
        if st.button("← 통합 모니터"):
            st.switch_page("views/monitor.py")
        refresh = bool(patient_id) and st.button("환자 정보 갱신", icon=":material/refresh:",
                                                on_click=request_health_refresh)
    if not patient_id:
        st.info("통합 모니터에서 환자를 먼저 선택하세요.")
        st.stop()
    refresh = refresh or st.session_state.auto_refresh
    key = f"patient_{patient_id}"
    detail = read(st.session_state, key, lambda: gateway.get_patient(patient_id), refresh)
    fresh = read_feedback(key, detail)
    if detail is None:
        st.stop()
    if st.session_state.read_errors.get(key) and not fresh:
        st.warning("환자 접근 가능 여부를 다시 확인할 때까지 상세 액션을 사용할 수 없습니다.")
    patient = detail.item
    heading(f"{patient.bed} / {patient.id}", f"환자 식별 재확인 · {patient.icu_id} · 담당 {patient.assignee}")
    with panel("patient_risk"):
        left, right = st.columns([1, 1])
        with left:
            render_risk(patient)
        with right:
            st.caption(f"모델 {patient.prediction.model_version}")
            st.caption(f"임계값 버전 {patient.prediction.threshold_version}")
            st.caption(f"조회 기준 {time_label(detail.as_of, True)} KST")
            st.caption("경보 확인 = 읽음 · 평가/조치 기록은 아래 경보를 선택해 작성합니다.")
    risk_chart(patient)
    with st.container(key="sews_detail_panels"):
        containers = [st.container(), st.container()] if st.session_state.compact else st.columns([3, 2])
    with containers[0]:
        with panel("observations"):
            st.subheader("생체·검사 추세")
            st.caption("측정 시각과 결측을 함께 확인합니다.")
            labels = {"Resp": "RR", "O2Sat": "SpO₂", "Temp": "체온"}
            if patient.observations:
                st.dataframe(pd.DataFrame([{"지표": labels.get(o.feature_name, o.feature_name),
                    "값": "— 미측정" if o.value is None else f"{o.value:g}", "단위": o.unit,
                    "측정 시각 KST": time_label(o.observed_at, True)} for o in patient.observations]),
                    hide_index=True, width="stretch")
            else:
                st.info("이 환자의 관측 데이터가 없습니다.")
            st.caption("RR=Resp, SpO₂=O2Sat · 화면 라벨 매핑")
            feature = st.selectbox("추세 지표", ["map", "hr", "lactate"], format_func=lambda f: f.upper())
            observation_chart(patient, feature)
            sofa_chart(patient.sofa)
    with containers[1]:
        with panel("contributions"):
            contributions(patient)
    api_mode = st.session_state.settings.mode == "api"
    with st.container(horizontal=True, gap="small", vertical_alignment="center"):
        st.subheader("경보 활동", width="content")
        open_alert_form = api_mode and st.button(
            "경보 이력 작성", type="primary", key=f"write_alert:{patient.id}", disabled=not fresh,
        )
    if api_mode:
        manual_alert_form(gateway, patient.id, fresh, open_requested=open_alert_form)
    alert_key = f"patient_alerts_{patient_id}"
    alerts = read(st.session_state, alert_key, lambda: gateway.list_alerts({"patient_id": patient_id}), refresh)
    alerts_fresh = read_feedback(alert_key, alerts)
    event = None
    if alerts is not None:
        if alerts.next_cursor:
            st.caption("최근 경보를 표시합니다. 전체 내역은 환자 경보 이력에서 조회할 수 있습니다.")
        if not alerts.items and alerts_fresh:
            st.info("이 환자의 경보가 없습니다.")
        event = alert_activity(gateway, alerts.items, patient_id=patient_id,
                               key="detail_alert", fresh=fresh and alerts_fresh, refresh=refresh)
    if st.button("환자 경보 이력 보기"):
        st.session_state.alert_cursor = None
        params = {"patient_id": patient_id}
        if event is not None:
            params["alert_id"] = event.id
        st.switch_page("views/alerts.py", query_params=params)


render_detail()
