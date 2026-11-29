"""Risk and freshness are separate dimensions."""
from html import escape

import streamlit as st

from domain.presenters import RISK_LABELS, data_delay_label, score_label, time_label
from domain.schemas import PatientSummary
from ui.tokens import RISK_COLORS


def render_risk(patient: PatientSummary) -> None:
    prediction = patient.prediction
    color = RISK_COLORS[prediction.risk_level]
    st.html(f'<span class="sews-badge" style="color:{color}">{escape(RISK_LABELS[prediction.risk_level])}</span>'
            f'<div class="sews-score" style="color:{color}">{score_label(prediction.risk_score)}</div>')
    st.caption("모델 점수 / 100 · 예측 시점까지의 관측 기반")
    st.caption(f"관측 {time_label(patient.last_observed_at, True)} · 예측 {time_label(prediction.predicted_at, True)} KST")
    if prediction.unavailable_reason:
        st.info("예측에 필요한 관측 이력이 부족합니다." if prediction.unavailable_reason == "insufficient_history"
                else "이 환자의 예측 점수를 확인할 수 없습니다.")
    if patient.data_delayed:
        st.warning(data_delay_label(patient.delay_reason))
    if prediction.calibration_available:
        st.write(f"연구용 보정 출력 {prediction.calibrated_probability:.4f}")
