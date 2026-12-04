"""Data-driven charts; never render static Figma sample curves as patient data."""
from datetime import timedelta

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from domain.presenters import KST, time_label
from domain.schemas import Contribution, Explanation, Observation, PatientDetail, Prediction, SOFA, ValueComparison
from ui.tokens import BLUE, BLUE_SOFT, BORDER, MUTED, PANEL, RED, RISK_COLORS, TEXT
from components.layout import panel


def base_figure(height: int = 260) -> go.Figure:
    fig = go.Figure()
    fig.update_layout(height=height, margin=dict(l=10, r=16, t=15, b=25),
                      paper_bgcolor=PANEL, plot_bgcolor=PANEL,
                      font=dict(family="sans-serif", size=12, color=TEXT),
                      xaxis=dict(showgrid=False, automargin=True),
                      yaxis=dict(gridcolor=BORDER, automargin=True), showlegend=False)
    return fig


def sofa_chart(sofa: SOFA) -> None:
    st.subheader("SOFA 구성요소")
    st.caption("최근 최대 24시간의 실제 관측 중 가장 나쁜 값을 사용합니다. 전체 SOFA는 미제공입니다.")
    labels = {
        "respiratory": "호흡", "coagulation": "응고", "liver": "간",
        "cardiovascular": "심혈관", "neurologic": "신경", "renal": "신장",
    }
    if not sofa.components:
        st.info("SOFA 구성요소 데이터가 없습니다.")
        return
    scored = [(labels[key], component) for key, component in sofa.components.items()
              if key in labels and component.score is not None]
    if scored:
        fig = base_figure(235)
        fig.add_bar(y=[label for label, _ in scored], x=[c.score for _, c in scored],
                    text=[f"{'≥' if c.lower_bound else ''}{c.score}점" for _, c in scored],
                    textposition="outside", orientation="h", marker_color=BLUE, cliponaxis=False)
        fig.update_xaxes(range=[0, 4.8], tickvals=list(range(5)), title_text="관측 기준 점수")
        st.plotly_chart(fig, width="stretch")
    for key, label in labels.items():
        component = sofa.components.get(key)
        if component and component.missing:
            status = "하한만 산출" if component.lower_bound else "미제공"
            st.caption(f"{label} · {status} · {component.missing}")


def risk_chart(patient: PatientDetail) -> None:
    with panel("risk_chart"):
        st.subheader("모델 위험 점수 추세")
        st.caption("실선: 과거 예측 이력 · 파란 영역: 현재 예측의 향후 6시간 평가 구간")
        points = sorted([p for p in patient.series if p.predicted_at is not None], key=lambda p: p.predicted_at)
        current = patient.prediction.predicted_at
        if current:
            points = [p for p in points if current-timedelta(hours=24) <= p.predicted_at <= current]
        if not any(p.risk_score is not None for p in points):
            st.info("표시할 예측 이력이 없습니다.")
            return
        fig = base_figure()
        fig.add_trace(go.Scatter(x=[p.predicted_at.astimezone(KST) for p in points],
            y=[None if p.risk_score is None else p.risk_score*100 for p in points],
            connectgaps=False, mode="lines+markers", line=dict(color=BLUE, width=2), marker=dict(size=4),
            hovertemplate="%{x|%m.%d %H:%M}<br>모델 점수 %{y:.0f} / 100<extra></extra>"))
        if current:
            start, end = current.astimezone(KST), (current+timedelta(hours=6)).astimezone(KST)
            fig.add_vrect(x0=start, x1=end, fillcolor=BLUE_SOFT, opacity=.8, line_width=0, layer="below")
            fig.add_vline(x=start, line_dash="dot", line_color=MUTED)
            fig.update_xaxes(range=[start-timedelta(hours=24), end])
        fig.update_xaxes(tickformat="%m.%d %H:%M", nticks=7)
        for threshold, label, color in [
            (patient.prediction.warning_threshold, "주의", RISK_COLORS["warning"]),
            (patient.prediction.score_threshold, "경보", RED),
        ]:
            if threshold is not None:
                fig.add_hline(y=threshold * 100, line_dash="dash", line_color=color,
                              annotation_text=f"{label} {threshold * 100:.2f}",
                              annotation_position="top right")
        fig.update_yaxes(range=[0, 100], title_text="모델 점수 / 100")
        st.plotly_chart(fig, width="stretch", key=f"risk_{patient.id}")
        st.caption("미래 점수 곡선은 표시하지 않습니다. 결측 구간은 연결하지 않습니다.")


def observation_chart(patient: PatientDetail, feature: str) -> None:
    points = sorted(patient.series, key=lambda p: p.observed_at)
    values = [getattr(p, feature) for p in points]
    if all(value is None for value in values):
        st.info(f"표시할 {feature.upper()} 관측값이 없습니다.")
        return
    fig = base_figure(180)
    fig.add_trace(go.Scatter(x=[p.observed_at.astimezone(KST) for p in points],
                            y=values, connectgaps=False,
                            mode="lines+markers", line=dict(color=MUTED, width=2), marker=dict(size=3)))
    fig.update_xaxes(tickformat="%m.%d %H:%M", nticks=7)
    st.plotly_chart(fig, width="stretch", key=f"observations_{patient.id}")


VARIABLES = {
    "HR": "심박수", "Temp": "체온", "Resp": "호흡수", "O2Sat": "맥박산소포화도",
    "MAP": "평균 동맥압", "SBP": "수축기 혈압", "DBP": "이완기 혈압",
    "Lactate": "젖산", "WBC": "백혈구", "Platelets": "혈소판", "BUN": "혈중요소질소",
    "Creatinine": "크레아티닌", "Glucose": "혈당", "FiO2": "FiO₂", "EtCO2": "EtCO₂",
    "Bilirubin_total": "총 빌리루빈", "Bilirubin_direct": "직접 빌리루빈",
    "BaseExcess": "염기 과잉", "ICULOS": "ICU 체류 시간", "Age": "나이", "HospAdmTime": "입원 후 ICU 입실 시점",
}
STATS = {"latest": "최근 시점", "mean_24h": "최근 24시간 평균", "std_24h": "최근 24시간 변동성",
         "delta_24h": "최근 24시간 변화", "mean": "평균", "std": "변동성"}
CHANNELS = {"value": "", "observed": " 측정 여부", "measurement_age": " 마지막 측정 후 경과",
            "never_observed": " 측정 이력 없음"}
TRENDS = {"delta_6h": "6시간 변화", "observed_6h": "6시간 전후 측정 여부", "count_6h": "6시간 측정 건수"}
PERSONAL = {"first_value": "첫 관측값", "first_age": "첫 관측 후 경과", "delta_first": "첫 관측 대비 변화",
            "initial6_mean": "초기 6시간 평균", "delta_initial6": "초기 6시간 평균 대비 변화",
            "initial6_count": "초기 6시간 측정 비율", "personal_valid": "측정 이력 있음"}
SHOCK = {"shock_index": "쇼크 지수 입력", "shock_index_valid": "쇼크 지수 계산 가능 여부"}


def feature_label(name: str) -> str:
    if "__" in name:
        stat, variable = name.split("__", 1)
        return f"{VARIABLES.get(variable, variable)} · {PERSONAL.get(stat, stat)}"
    parts = name.split(".")
    interval = ""
    if parts[0].startswith("hours_"):
        _, start, _, end = parts.pop(0).split("_")
        interval = f" · {start}~{end}시간"
    if len(parts) == 2 and parts[1] in SHOCK:
        return f"{SHOCK[parts[1]]} · {STATS[parts[0]]}"
    if len(parts) != 3 or parts[0] not in STATS:
        return VARIABLES.get(name, name)
    stat, variable, channel = parts
    if variable in TRENDS:
        return f"{VARIABLES.get(channel, channel)} · {TRENDS[variable]} ({STATS[stat]})"
    return f"{VARIABLES.get(variable, variable)}{CHANNELS.get(channel, '')} · {STATS[stat]}{interval}"


def observation_label(obs: Observation | None) -> str:
    if obs is None or obs.value is None:
        return "미관측"
    value = f"{obs.value:g} {obs.unit}".strip()
    return f"{value} · {time_label(obs.observed_at, True)}"


def contribution_summary(feature: Contribution) -> str:
    label = feature_label(feature.name)
    summaries = []
    for source in feature.observations:
        recent = source.latest
        source_label = (f"{VARIABLES.get(source.feature_name, source.feature_name)} "
                        if source.feature_name != feature.name else "")
        if recent is None or recent.value is None:
            recorded = "해당 구간 미관측"
        else:
            recent_value = f"{recent.value:g} {recent.unit}".strip()
            first = source.first
            if first is not None and first.value is not None and first.value != recent.value:
                recorded = f"첫 관측 {first.value:g} → 최근 {recent_value}"
            else:
                recorded = f"최근 관측 {recent_value}"
        summaries.append(f"{source_label}{recorded} · {source.observed_count}/{source.expected_count}건")
    details = f" · {' / '.join(summaries)}" if summaries else ""
    return f"**{label} {feature.contribution:+.3f}**{details}"


def prediction_basis(prediction: Prediction, explanation: Explanation, key: str) -> None:
    if prediction.risk_score is not None and prediction.score_threshold is not None:
        score, threshold = prediction.risk_score, prediction.score_threshold
        comparison = "이상으로 경보 발생" if score >= threshold else "미만으로 경보 기준 미충족"
        precision = 5 if score == threshold or round(score, 5) != round(threshold, 5) else 12
        st.write(f"모델 원시 점수 **{score:.{precision}f}** · 경보 기준 **{threshold:.{precision}f}** {comparison}")
    if prediction.predicted_at is not None:
        st.caption(f"예측 {time_label(prediction.predicted_at, True)} KST · 모델 {prediction.model_version.split(':')[0]}")
    if not explanation.available:
        messages = {
            "insufficient_history": "연속 관측 24건이 모이면 예측과 근거를 계산할 수 있습니다.",
            "prediction_mismatch": "저장된 모델 점수를 재현하지 못해 특징별 기여도를 표시할 수 없습니다.",
            "explanation_failed": "이 예측의 특징별 기여도를 계산할 수 없습니다.",
        }
        message = messages.get(explanation.unavailable_reason, "이 예측의 특징별 기여도를 제공할 수 없습니다.")
        st.info(message)
        return
    if (not explanation.prediction_id or explanation.prediction_id != prediction.prediction_id
            or explanation.model_version != prediction.model_version):
        st.warning("예측과 근거의 연결을 확인할 수 없습니다.")
        return
    scale = ("모델 기여도 (로그 오즈)" if explanation.method in {"TreeSHAP", "Shapley sampling"}
             else explanation.output_scale or "모델 기여도")
    comparison = explanation.value_comparison
    if comparison is not None:
        st.caption("SHAP 추정 · 양수는 모델 출력을 높이고 음수는 낮춥니다.")
        measured, combined = st.tabs(["측정값 영향", "전체 입력 영향"])
        with measured:
            st.caption("측정 시각과 결측 이력을 유지하고, 측정값을 학습 데이터 중앙값으로 바꾼 입력과 비교합니다.")
            attribution_details(comparison, explanation.raw_margin, scale, f"{key}_values")
        with combined:
            st.caption("관측이 전혀 없는 입력과 비교합니다. 측정 여부와 마지막 측정 이후 경과도 포함합니다.")
            attribution_details(explanation, explanation.raw_margin, scale, key)
        return
    if explanation.method == "synthetic-demo":
        st.caption("합성 예시")
    else:
        method = "SHAP 추정 · 관측이 없는 입력 기준" if explanation.method == "Shapley sampling" else "TreeSHAP"
        st.caption(f"{method} · 빨간색은 모델 출력을 높인 특징, 파란색은 낮춘 특징")
    attribution_details(explanation, explanation.raw_margin, scale, key)


def attribution_details(attribution: Explanation | ValueComparison, raw_margin: float | None,
                        scale: str, key: str) -> None:
    if not attribution.features:
        st.info("이 기준에서 표시할 특징별 기여도가 없습니다.")
        return
    higher = max(attribution.features, key=lambda feature: feature.contribution)
    lower = min(attribution.features, key=lambda feature: feature.contribution)
    if higher.contribution > 0:
        st.write(f"가장 큰 상승 요인 · {contribution_summary(higher)}")
    if lower.contribution < 0:
        st.write(f"가장 큰 하락 요인 · {contribution_summary(lower)}")

    features = sorted(attribution.features, key=lambda f: abs(f.contribution))[-8:]
    labels = [feature_label(f.name) for f in features]
    fig = base_figure(max(250, 38 * len(features) + 100))
    if attribution.base_value is not None and attribution.other_contribution is not None:
        contributions_shown = [f.contribution for f in reversed(features)]
        fig.add_trace(go.Waterfall(
            orientation="h", y=["기준값", *reversed(labels), "기타 특징 합계", "모델 출력"],
            x=[attribution.base_value, *contributions_shown, attribution.other_contribution, 0],
            measure=["absolute", *(["relative"] * (len(features) + 1)), "total"],
            increasing=dict(marker=dict(color=RED)), decreasing=dict(marker=dict(color=BLUE)),
            totals=dict(marker=dict(color=MUTED)),
        ))
        fig.update_yaxes(autorange="reversed")
    else:
        fig.add_trace(go.Bar(y=labels, x=[f.contribution for f in features],
            orientation="h", marker_color=[RED if f.contribution > 0 else BLUE for f in features],
            text=[f"{f.contribution:+.3f}" for f in features], textposition="auto"))
    fig.update_xaxes(title_text=scale, zeroline=True, zerolinecolor=MUTED)
    st.plotly_chart(fig, width="stretch", key=f"explanation_{key}")
    rows = [
        {"모델 특징": label, "원본 지표": VARIABLES.get(obs.feature_name, obs.feature_name),
         "조회 구간 KST": f"{time_label(obs.window_from, True)} ~ {time_label(obs.window_to, True)}",
         "관측 건수": f"{obs.observed_count}/{obs.expected_count}",
         "첫 관측값": observation_label(obs.first), "최근 관측값": observation_label(obs.latest)}
        for feature, label in zip(reversed(features), reversed(labels)) for obs in feature.observations
    ]
    if rows:
        with st.expander("기여 특징과 관련된 원본 관측 보기"):
            st.caption("해당 구간의 실제 기록을 표시합니다. 모델 입력에는 전처리와 결측 처리가 적용됩니다.")
            st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    if all(value is not None for value in (
        raw_margin, attribution.base_value, attribution.other_contribution,
    )):
        with st.expander("모델 출력 계산 내역"):
            shown_total = sum(feature.contribution for feature in features)
            st.write(f"기준값 {attribution.base_value:+.5f} + 표시한 기여도 합계 ({shown_total:+.5f}) "
                     f"+ 나머지 합계 ({attribution.other_contribution:+.5f}) = 원시 마진 {raw_margin:+.5f}")
    st.caption("기여도는 이 시점의 모델 출력을 설명합니다. 임상 판단에는 관측값과 환자 평가를 함께 확인하세요.")


def contributions(patient: PatientDetail) -> None:
    st.subheader("위험도 판단 근거")
    prediction_basis(patient.prediction, patient.explanation, patient.id)
