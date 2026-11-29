"""Streamlit workflows, including reruns and blank/failed form submissions."""
from pathlib import Path
from datetime import UTC, datetime

import pytest
from streamlit.testing.v1 import AppTest

from domain.schemas import AlertEvent
from services.demo import DemoGateway

ROOT = Path(__file__).parents[1]


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setenv("SEWS_MODE", "demo")
    return AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()


def element(elements, label):
    return next(e for e in elements if e.label == label)


def alert_markup(app):
    return "\n".join(node.proto.body for node in app.get("html"))


def test_monitor_filters_clear_invisible_patient(app):
    assert not app.exception
    element(app.selectbox, "환자 선택").select("P-2041").run()
    assert app.session_state["selected_patient_id"] == "P-2041"
    element(app.text_input, "환자·병상 검색").input("no-such-patient").run()
    assert app.session_state["selected_patient_id"] is None
    assert not app.exception


def test_patient_ack_record_and_reruns_do_not_duplicate(app):
    element(app.selectbox, "환자 선택").select("P-2041").run()
    element(app.button, "환자 상세 보기").click().run()
    assert not app.exception
    assert "패혈증 위험 경보" in alert_markup(app)
    assert "발생 당시 모델 점수" in alert_markup(app)
    assert all(widget.label != "경보 선택" for widget in app.selectbox)
    app.button(key="detail_alert:respond:demo-alert-0").click().run()
    gateway = app.session_state["gateway"]
    assert gateway.alerts["demo-alert-0"].status == "unacknowledged"
    element(app.button, "경보 확인").click().run()
    assert gateway.alerts["demo-alert-0"].status == "acknowledged"
    element(app.button, "평가·조치 저장").click().run()
    assert app.error
    assert not gateway.alerts["demo-alert-0"].records
    element(app.text_area, "환자 평가").input("데모 평가")
    element(app.text_area, "조치 및 계획").input("데모 조치")
    element(app.button, "평가·조치 저장").click().run()
    assert not app.exception
    assert len(gateway.alerts["demo-alert-0"].records) == 1
    assert not element(app.text_area, "환자 평가").value
    app.run()
    assert len(gateway.alerts["demo-alert-0"].records) == 1
    element(app.button, "환자 경보 이력 보기").click().run()
    assert not app.exception
    assert app.query_params["patient_id"] == "P-2041"
    assert app.query_params["alert_id"] == "demo-alert-0"
    assert element(app.selectbox, "조회 기간").value == "전체"
    assert "데모 평가" in alert_markup(app)
    assert "데모 조치" in alert_markup(app)
    assert not app.expander
    element(app.button, "전체 환자 경보 보기").click().run()
    assert "patient_id" not in app.query_params
    assert "alert_id" not in app.query_params
    assert element(app.selectbox, "조회 기간").value == "오늘"
    element(app.selectbox, "조회 기간").select("전체").run()
    assert element(app.selectbox, "조회 기간").value == "전체"


def test_detail_restores_patient_and_alert_without_session_selection(app):
    assert app.session_state["selected_patient_id"] is None
    app.switch_page("views/patient_detail.py")
    app.query_params = {"patient_id": ["P-2041"], "alert_id": ["demo-alert-0"]}
    app.run()
    assert not app.exception
    assert element(app.button, "경보 확인").key == "ack_demo-alert-0"


def test_detail_rejects_alert_for_different_patient(app):
    app.switch_page("views/patient_detail.py")
    app.query_params = {"patient_id": ["P-2041"], "alert_id": ["demo-alert-1"]}
    app.run()
    assert not app.exception
    assert any("이 환자의 이력에서" in message.value for message in app.error)
    assert all(button.label != "경보 확인" for button in app.button)


def test_write_history_from_patient_detail_with_no_alerts(monkeypatch):
    class PreviewApi(DemoGateway):
        def create_manual_alert(self, patient_id, draft, key):
            event = AlertEvent(id="manual-a", patient_id=patient_id, source="manual", title=draft.title,
                               message=draft.message,
                               created_by="qa", risk_score=None, risk_level=None, model_version=None,
                               threshold_version=None, occurred_at=datetime.now(UTC), status="unacknowledged")
            self.alerts[event.id] = event
            return event

    monkeypatch.setenv("SEWS_MODE", "api")
    monkeypatch.setenv("API_BASE_URL", "http://backend.test")
    monkeypatch.setattr("services.api_client.ApiGateway", lambda settings: PreviewApi())
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
    app.switch_page("views/patient_detail.py")
    app.query_params = {"patient_id": "P-2080"}
    app.run()
    assert any("이 환자의 경보가 없습니다." in message.value for message in app.info)
    element(app.button, "경보 이력 작성").click().run()
    element(app.text_area, "경보 내용").input("수동 작성 확인 <예시>")
    element(app.button, "경보 이력 저장").click().run()
    assert any(message.value == "경보 제목을 입력하세요." for message in app.error)
    element(app.text_input, "경보 제목").input("관측 이력 검토")
    element(app.button, "경보 이력 저장").click().run()
    assert not app.exception
    assert app.query_params["alert_id"] == "manual-a"
    assert any(message.value == "경보 이력을 저장했습니다." for message in app.success)
    assert "관측 이력 검토" in alert_markup(app)
    assert "수동 작성 확인 &lt;예시&gt;" in alert_markup(app)


def test_no_selection_and_compact_mode(app):
    app.switch_page("views/patient_detail.py").run()
    assert not app.exception
    assert any("먼저 선택" in item.value for item in app.info)
    app.switch_page("views/monitor.py").run()
    element(app.toggle, "간결 보기").set_value(True).run()
    element(app.selectbox, "환자 선택").select("P-2041").run()
    element(app.button, "환자 상세 보기").click().run()
    assert not app.exception


def test_two_apps_do_not_share_demo_acknowledgements(app):
    other = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
    app.session_state["gateway"].acknowledge_alert("demo-alert-0")
    assert other.session_state["gateway"].alerts["demo-alert-0"].status == "unacknowledged"


def test_filters_survive_page_navigation(app):
    element(app.text_input, "환자·병상 검색").input("ICU-03").run()
    app.switch_page("views/alerts.py").run()
    app.switch_page("views/monitor.py").run()
    assert element(app.text_input, "환자·병상 검색").value == "ICU-03"


def test_form_retains_failed_submission_and_pending_body(app):
    from services.gateway import ServiceError

    element(app.selectbox, "환자 선택").select("P-2041").run()
    element(app.button, "환자 상세 보기").click().run()
    app.button(key="detail_alert:respond:demo-alert-0").click().run()
    element(app.button, "경보 확인").click().run()
    gateway = app.session_state["gateway"]
    save = gateway.save_record

    def timeout(*args):
        raise ServiceError("연결 시간 초과", uncertain=True)

    gateway.save_record = timeout
    element(app.text_area, "환자 평가").input("보존할 평가")
    element(app.text_area, "조치 및 계획").input("보존할 조치")
    element(app.button, "평가·조치 저장").click().run()
    assert app.error
    assert app.session_state["record_drafts"]["demo-alert-0"]["assessment"] == "보존할 평가"
    assert app.session_state["pending_submission"]["demo-alert-0"]["draft"].action == "보존할 조치"
    gateway.save_record = save
    app.run()
    element(app.button, "같은 내용으로 저장 재시도").click().run()
    assert len(gateway.alerts["demo-alert-0"].records) == 1
    assert not app.exception
