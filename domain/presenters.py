"""Pure, timezone-aware presentation helpers."""
from datetime import datetime
from zoneinfo import ZoneInfo

KST = ZoneInfo("Asia/Seoul")
RISK_LABELS = {"high": "! 고위험", "warning": "△ 주의", "low": "— 낮음", "unavailable": "예측 불가"}
TRENDS = {"rising": "↗ 상승", "stable": "→ 유지", "falling": "↘ 하락", None: "미제공"}
ALERT_SOURCE_LABELS = {"model": "모델 경보", "manual": "수동 작성"}


def data_delay_label(reason: str | None) -> str:
    return "과거 관측 데이터" if reason == "replay_historical" else "관측 데이터 지연"


def time_label(value: datetime | None, full: bool = False) -> str:
    """Distinguish missing time from an actual timestamp."""
    return value.astimezone(KST).strftime("%m.%d %H:%M" if full else "%H:%M") if value else "—"


def score_label(value: float | None) -> str:
    return "—" if value is None else f"{value * 100:.0f} / 100"
