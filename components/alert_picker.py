"""Restore alert selections from the URL and read their records from the gateway."""
import streamlit as st

from components.layout import read_feedback
from domain.presenters import ALERT_SOURCE_LABELS, time_label
from domain.schemas import AlertEvent
from services.alerts import find_alert
from services.gateway import Gateway
from state import read


def clear_alert_selection() -> None:
    st.query_params.pop("alert_id", None)
    st.query_params.pop("alert_patient_id", None)


def alert_picker(gateway: Gateway, items: list[AlertEvent], *, patient_id: str | None,
                 key: str, fresh: bool, refresh: bool) -> tuple[AlertEvent | None, bool]:
    events = {event.id: event for event in items if patient_id is None or event.patient_id == patient_id}
    requested_id = st.query_params.get("alert_id")
    requested_patient = patient_id or st.query_params.get("alert_patient_id")
    if requested_id and requested_patient and requested_id not in events and fresh:
        lookup_key = ("selected_alert", requested_patient, requested_id)
        event = read(st.session_state, lookup_key, lambda: find_alert(gateway, requested_patient, requested_id), refresh)
        fresh = read_feedback(lookup_key, event)
        if event is not None:
            events[event.id] = event
            st.caption("선택한 경보를 현재 목록 범위 밖의 이력에서 불러왔습니다.")

    selected = requested_id if requested_id in events else None
    if st.session_state.get(key) != selected:
        st.session_state[key] = selected

    def update_selection() -> None:
        event = events.get(st.session_state[key])
        if event is None:
            clear_alert_selection()
        elif patient_id is None:
            st.query_params.update(alert_id=event.id, alert_patient_id=event.patient_id)
        else:
            st.query_params["alert_id"] = event.id

    def label(alert_id: str | None) -> str:
        if alert_id is None:
            return "경보를 선택하세요"
        event = events[alert_id]
        occurred = time_label(event.occurred_at, True)
        return f"{event.bed or event.patient_id} · {occurred} · {ALERT_SOURCE_LABELS[event.source]} · {event.id}"

    event_id = st.selectbox("경보 선택", [None, *events], key=key, format_func=label,
                            placeholder="경보를 선택하세요", on_change=update_selection, disabled=not events)
    return events.get(event_id), fresh
