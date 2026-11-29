"""Create a patient-scoped alert from the real dashboard."""
from uuid import uuid4

import streamlit as st
from pydantic import ValidationError

from components.layout import panel
from domain.schemas import ManualAlertDraft, RecordDraft
from services.api_client import ApiGateway
from services.gateway import ServiceError
from state import invalidate


def _save(gateway: ApiGateway, patient_id: str, draft: ManualAlertDraft, key: str, pending_key: str) -> None:
    try:
        event = gateway.create_manual_alert(patient_id, draft, key)
    except ServiceError as error:
        if error.uncertain:
            st.session_state[pending_key] = (draft, key)
            st.rerun()
        st.session_state.pop(pending_key, None)
        st.error(str(error))
        return

    st.session_state.pop(pending_key, None)
    st.session_state.pop(f"manual_alert_open:{patient_id}", None)
    st.session_state.alert_cursor = None
    invalidate(st.session_state)
    st.session_state.notice = "경보 이력을 저장했습니다."
    st.switch_page("views/alerts.py", query_params={"patient_id": patient_id, "alert_id": event.id})


def manual_alert_form(gateway: ApiGateway, patient_id: str, fresh: bool, *, open_requested: bool) -> None:
    open_key = f"manual_alert_open:{patient_id}"
    pending_key = f"manual_alert_pending:{patient_id}"
    if open_requested:
        st.session_state[open_key] = True
    if not st.session_state.get(open_key):
        return

    with panel("manual_alert"):
        st.subheader("경보 이력 작성")
        pending = st.session_state.get(pending_key)
        if pending:
            draft, key = pending
            st.warning("저장 결과를 확인하지 못했습니다. 같은 내용으로 다시 저장할 수 있습니다.")
            if draft.title:
                st.text(draft.title)
            st.text(draft.message)
            if draft.record:
                st.text(f"평가: {draft.record.assessment}\n조치: {draft.record.action}")
            if st.button("같은 경보 이력 다시 저장", type="primary", disabled=not fresh):
                _save(gateway, patient_id, draft, key, pending_key)
            return

        with st.form(f"manual_alert:{patient_id}"):
            title = st.text_input("경보 제목", max_chars=100)
            message = st.text_area("경보 내용", max_chars=2000)
            assessment = st.text_area("환자 평가 (선택)", max_chars=2000)
            action = st.text_area("조치 및 계획 (선택)", max_chars=2000)
            st.caption("평가와 조치를 함께 입력하면 경보 확인과 조치 기록도 저장됩니다.")
            submitted = st.form_submit_button("경보 이력 저장", type="primary", disabled=not fresh)
            canceled = st.form_submit_button("취소")
        if canceled:
            st.session_state.pop(open_key, None)
            st.rerun()
        if submitted:
            if not title.strip():
                st.error("경보 제목을 입력하세요.")
                return
            if not message.strip():
                st.error("경보 내용을 입력하세요.")
                return
            try:
                record = None
                if assessment.strip() or action.strip():
                    record = RecordDraft(assessment=assessment, action=action)
            except ValidationError:
                st.error("평가·조치를 작성하려면 두 항목을 각각 1–2000자로 입력하세요.")
                return
            try:
                draft = ManualAlertDraft(title=title, message=message, record=record)
            except ValidationError:
                st.error("경보 제목은 한 줄에 1–100자, 내용은 1–2000자로 입력하세요.")
                return
            _save(gateway, patient_id, draft, str(uuid4()), pending_key)
