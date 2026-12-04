"""Reliability curves from the served model's Validation report."""

import streamlit as st

from components.charts import base_figure
from components.layout import heading, read_feedback
from state import read
from ui.tokens import BLUE, MUTED, RED


heading("모델 보정", "Validation · 관측 이력 24시간 이상인 시점")
key = "calibration_report"
refresh = st.button("보정 결과 갱신")
report = read(st.session_state, key, st.session_state.gateway.get_calibration, refresh)
read_feedback(key, report)
if report is None:
    st.stop()

st.caption(f"{report.model} · {report.rows:,}개 시간별 예측 · 이 검증 세트에서 보정기를 적합했습니다.")
zoom = st.checkbox("0–20% 구간 확대")
limit = 0.2 if zoom else 1
fig = base_figure(420)
fig.add_scatter(x=[0, 1], y=[0, 1], mode="lines", name="이상적 일치",
                line=dict(color=MUTED, dash="dot"))
for name, curve, color in [
    ("원시 점수", report.calibration.raw, RED),
    ("Platt 보정 후", report.calibration.calibrated, BLUE),
]:
    fig.add_scatter(x=[b.mean_score for b in curve.bins],
                    y=[b.positive_fraction for b in curve.bins],
                    customdata=[b.count for b in curve.bins], name=name, mode="lines+markers",
                    line=dict(color=color),
                    hovertemplate="평균 %{x:.1%}<br>실제 양성 비율 %{y:.1%}<br>%{customdata:,}건")
fig.update_layout(showlegend=True)
fig.update_xaxes(title_text="구간 평균 모델 점수", range=[0, limit], tickformat=".0%")
fig.update_yaxes(title_text="구간 실제 양성 비율", range=[0, limit], tickformat=".0%")
st.plotly_chart(fig, width="stretch")
raw, calibrated = report.calibration.raw, report.calibration.calibrated
left, right = st.columns(2)
left.metric("Brier · 보정 전 → 후", f"{raw.brier:.5f} → {calibrated.brier:.5f}")
right.metric("ECE · 보정 전 → 후", f"{raw.ece:.5f} → {calibrated.ece:.5f}")
