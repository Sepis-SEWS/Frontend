"""Common application frame and safe read feedback."""
from contextlib import contextmanager
from html import escape
from pathlib import Path

import streamlit as st

from domain.presenters import time_label
from services.gateway import Gateway
from state import read


def panel(key: str):
    """Style only our explicit container keys via Streamlit's documented CSS hook."""
    return st.container(border=True, key=f"sews_panel_{key}")


def heading(title: str, description: str = "") -> None:
    st.html(f'<h1 class="sews-title">{escape(title)}</h1>')
    if description:
        st.caption(description)


@contextmanager
def heading_row(title: str):
    """Left page title; yield a right-aligned slot for the page action."""
    with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
        st.html(f'<h1 class="sews-title">{escape(title)}</h1>', width="content")
        yield


def read_feedback(key: str | tuple[str, ...], result) -> bool:
    """Return whether the displayed response is fresh enough for actions."""
    error = st.session_state.read_errors.get(key)
    if error:
        st.error(str(error))
        if result is not None:
            as_of = getattr(result, "as_of", None)
            label = f" · 마지막 성공 조회 {time_label(as_of, True)} KST" if as_of else ""
            st.warning(f"과거 데이터{label}")
    return result is not None and not error


def request_health_refresh() -> None:
    st.session_state.health_refresh_requested = True


def render_shell(gateway: Gateway, demo: bool, pages: dict) -> None:
    st.html(f"<style>{(Path(__file__).parents[1] / 'ui/styles.css').read_text()}</style>")
    refresh = st.session_state.pop("health_refresh_requested", False)
    health = read(st.session_state, "health", gateway.get_health, refresh)
    error = st.session_state.read_errors.get("health")
    store_down = health is not None and (health.status == "unavailable" or health.store_ready is False)
    if demo:
        connection, kind = "합성 데이터 · 실제 모델 미연결", "demo"
    elif error is not None:
        connection = {"connection_failed": "서버 연결 실패", "invalid_response": "서버 응답 형식 오류",
                      "store_unavailable": "데이터 저장소 사용 불가"}.get(error.code, "서버 상태 조회 실패")
        kind = "fail"
    elif store_down:
        connection, kind = "서버 응답 · 데이터 저장소 사용 불가", "fail"
    elif health and not health.model_ready:
        connection, kind = "서버 응답 · 모델 미준비", "warn"
    else:
        connection, kind = "서버 연결 정상", "ok"
    with st.sidebar:
        st.html('<div class="sews-sidebar-brand"><span class="sews-brand">SEWS</span>'
                '<span class="sews-unit">ICU-A</span></div>')
        st.caption("CLINICAL")
        st.page_link(pages["monitor"], label="통합 모니터", icon=":material/dashboard:")
        st.page_link(pages["alerts"], label="경보 이력", icon=":material/notifications:")
        if "calibration" in pages:
            st.page_link(pages["calibration"], label="모델 보정", icon=":material/analytics:")
        st.divider()
        st.caption("ICU-A · 관찰 중")
        st.caption("24시간 관찰\n\n향후 6시간 위험 평가")
        st.toggle("간결 보기", key="compact", help="환자 표에 핵심 열만 표시하고 상세 패널을 세로로 배치합니다.")
        seconds = st.session_state.settings.refresh_seconds
        st.toggle(f"환자 화면 자동 갱신 ({seconds}초)", key="auto_refresh")
        st.button("연결 상태 다시 확인", width="stretch", on_click=request_health_refresh)
        st.caption("합성 데이터 · 세션 내 가상 저장" if demo else "API 데이터 · 서버 저장")
        st.html(f'<div class="sews-sidebar-foot">'
                f'<p class="sews-connection sews-connection-{kind}">'
                f'<span class="sews-connection-dot" aria-hidden="true"></span>'
                f'{escape(connection)}</p>'
                f'<p class="sews-team">Team.중증예상센터</p></div>')
    with st.container(key="sews_service_status"):
        if demo:
            st.caption("DEMO · 모든 환자·관측·점수·설명은 합성 데이터입니다. 기록은 현재 세션에만 보관됩니다.")
        elif error is None and health is not None:
            if store_down:
                st.warning("데이터 저장소에 접근할 수 없습니다. 잠시 후 연결 상태를 다시 확인하세요.")
            if not health.model_ready:
                message = "모델이 준비되지 않았습니다."
                if not store_down:
                    message += " 기존 관측·경보·조치 기록은 조회할 수 있습니다."
                st.warning(message)
    st.caption("연구용 프로토타입 · 모델 점수는 발생 확률이나 진단을 의미하지 않습니다.")
