"""Display alert content and keep response actions addressable by URL."""
from html import escape

import streamlit as st

from components.care_form import care_form
from components.charts import prediction_basis
from components.layout import read_feedback
from domain.presenters import ALERT_SOURCE_LABELS, RISK_LABELS, score_label, time_label
from domain.schemas import AlertEvent
from services.alerts import find_alert
from services.gateway import Gateway
from state import read


def clear_alert_selection() -> None:
    st.query_params.pop("alert_id", None)
    st.query_params.pop("alert_patient_id", None)


def _select_alert(event: AlertEvent, patient_id: str | None) -> None:
    if patient_id is None:
        st.query_params.update(alert_id=event.id, alert_patient_id=event.patient_id)
    else:
        st.query_params["alert_id"] = event.id


def _alert_header(event: AlertEvent, show_patient: bool) -> str:
    title = event.title or ("수동 경보" if event.source == "manual" else "패혈증 위험 경보")
    status, style = ("확인됨", "acknowledged") if event.status == "acknowledged" else ("미확인", "unacknowledged")
    metadata = [ALERT_SOURCE_LABELS[event.source], f"{time_label(event.occurred_at, True)} KST"]
    if show_patient:
        metadata.insert(0, f"{event.bed or '병상 미제공'} / {event.patient_id}")
        if event.assignee:
            metadata.append(f"담당 {event.assignee}")
    if event.created_by:
        metadata.append(f"작성 {event.created_by}")
    if event.acknowledged_at:
        metadata.append(f"{event.acknowledged_by} 확인 · {time_label(event.acknowledged_at, True)} KST")
    if event.repeat_count:
        metadata.append(f"반복 {event.repeat_count}건")
    return (
        f'<div class="sews-alert-heading"><h3>{escape(title)}</h3>'
        f'<span class="sews-alert-status sews-alert-status-{style}">{status}</span></div>'
        f'<p class="sews-alert-meta">{escape(" · ".join(metadata))}</p>'
    )


def _alert_body(event: AlertEvent) -> str:
    body = event.message
    if event.source == "model":
        risk = RISK_LABELS.get(event.risk_level, "미제공").lstrip("!△— ")
        body = f"발생 당시 모델 점수 {score_label(event.risk_score)} · 위험 단계 {risk}"
    records = "".join(
        '<div class="sews-alert-record">'
        f'<p class="sews-alert-meta">평가·조치 · {escape(record.author)} · {time_label(record.saved_at, True)} KST</p>'
        f'<p class="sews-alert-body"><strong>평가</strong> {escape(record.assessment)}</p>'
        f'<p class="sews-alert-body"><strong>조치</strong> {escape(record.action)}</p></div>'
        for record in event.records
    )
    lead = "<strong>작성 사유</strong> " if event.source == "manual" else ""
    return f'<p class="sews-alert-body">{lead}{escape(body or "")}</p>{records}'


def alert_activity(gateway: Gateway, items: list[AlertEvent], *, patient_id: str | None,
                   key: str, fresh: bool, refresh: bool) -> AlertEvent | None:
    events = {event.id: event for event in items if patient_id is None or event.patient_id == patient_id}
    requested_id = st.query_params.get("alert_id")
    requested_patient = patient_id or st.query_params.get("alert_patient_id")
    selection_fresh = fresh
    if requested_id and requested_patient and requested_id not in events and fresh:
        lookup_key = ("selected_alert", requested_patient, requested_id)
        event = read(st.session_state, lookup_key, lambda: find_alert(gateway, requested_patient, requested_id), refresh)
        selection_fresh = read_feedback(lookup_key, event)
        if event is not None:
            events = {event.id: event, **events}
            st.caption("선택한 경보를 현재 목록 범위 밖의 이력에서 불러왔습니다.")

    selected = events.get(requested_id)
    for event in events.values():
        is_selected = selected is event
        style_key = "sews_alert_entry_selected" if is_selected else "sews_alert_entry"
        with st.container(border=True, key=f"{style_key}_{key}_{event.id}"):
            with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="top"):
                st.html(_alert_header(event, show_patient=patient_id is None), width="content")
                if not is_selected:
                    st.button("경보 대응", key=f"{key}:respond:{event.id}", disabled=not fresh,
                              on_click=_select_alert, args=(event, patient_id))
            st.html(_alert_body(event))
            if is_selected:
                if event.source == "model":
                    st.subheader("이 경보의 근거")
                    basis_key = ("alert_basis", event.patient_id, event.id)
                    basis = read(st.session_state, basis_key, lambda: gateway.get_alert_basis(event), refresh)
                    read_feedback(basis_key, basis)
                    if basis is not None and basis.prediction is not None and basis.explanation is not None:
                        prediction_basis(basis.prediction, basis.explanation, f"{key}_{event.id}")
                    elif basis is not None:
                        st.info("합성 경보의 기록에는 시점별 예측 근거가 없습니다.")
                care_form(gateway, event, selection_fresh)
    return selected
