"""Strictly validated dashboard contracts shared by API and synthetic demo."""
from typing import Generic, Literal, TypeVar

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

RiskLevel = Literal["high", "warning", "low", "unavailable"]
Score = float | None


class Model(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)


class Prediction(Model):
    risk_score: Score = Field(ge=0, le=1)
    risk_level: RiskLevel
    predicted_at: AwareDatetime | None
    model_version: str
    threshold_version: str
    prediction_id: str | None = None
    score_threshold: Score = Field(default=None, ge=0, le=1)
    warning_threshold: Score = Field(default=None, ge=0, le=1)
    calibrated_probability: Score = Field(default=None, ge=0, le=1)
    calibration_available: bool = False
    unavailable_reason: str | None = None

    @model_validator(mode="after")
    def consistency(self) -> "Prediction":
        if (self.risk_score is None) != (self.risk_level == "unavailable"):
            raise ValueError("null score must have unavailable risk level")
        if self.risk_score is None and not self.unavailable_reason:
            raise ValueError("unavailable prediction needs a reason")
        if self.risk_score is not None and self.predicted_at is None:
            raise ValueError("prediction needs a timestamp")
        if self.calibration_available != (self.calibrated_probability is not None):
            raise ValueError("calibration availability and value disagree")
        return self


class PatientSummary(Model):
    id: str
    bed: str
    assignee: str
    icu_id: str = "ICU-A"
    last_observed_at: AwareDatetime | None
    prediction: Prediction
    data_delayed: bool
    delay_reason: str | None = None
    trend: Literal["rising", "stable", "falling"] | None = None
    latest_alert_id: str | None = None
    unacknowledged_alert_count: int | None = Field(default=None, ge=0)


class Observation(Model):
    feature_name: str
    value: float | None
    unit: str
    observed_at: AwareDatetime | None


class TimePoint(Model):
    observed_at: AwareDatetime
    predicted_at: AwareDatetime | None = None
    risk_score: Score = Field(default=None, ge=0, le=1)
    hr: float | None = None
    map: float | None = None
    lactate: float | None = None


class ObservationEvidence(Model):
    feature_name: str
    unit: str = ""
    window_from: AwareDatetime
    window_to: AwareDatetime
    observed_count: int = Field(ge=0)
    expected_count: int = Field(ge=1)
    first: Observation | None = None
    latest: Observation | None = None


class Contribution(Model):
    name: str
    value: float | None = None
    unit: str = ""
    contribution: float
    observations: list[ObservationEvidence] = Field(default_factory=list)


class ValueComparison(Model):
    base_value: float
    other_contribution: float
    features: list[Contribution]


class Explanation(Model):
    available: bool
    method: str | None = None
    model_version: str | None = None
    prediction_id: str | None = None
    output_scale: str | None = None
    features: list[Contribution] = Field(default_factory=list)
    base_value: float | None = None
    raw_margin: float | None = None
    other_contribution: float | None = None
    unavailable_reason: str | None = None
    value_comparison: ValueComparison | None = None

    @model_validator(mode="after")
    def consistency(self) -> "Explanation":
        if not self.available and (self.features or not self.unavailable_reason):
            raise ValueError("unavailable explanation needs an empty list and reason")
        return self


class AlertBasis(Model):
    alert_id: str
    patient_id: str
    source: Literal["model", "manual"]
    occurred_at: AwareDatetime
    prediction: Prediction | None = None
    explanation: Explanation | None = None
    manual_reason: str | None = None
    created_by: str | None = None


class SOFAComponent(Model):
    score: int | None = Field(default=None, ge=0, le=4)
    lower_bound: bool = False
    missing: str | None = None


class SOFA(Model):
    available: bool = False
    total: float | None = None
    components: dict[str, SOFAComponent] = Field(default_factory=dict)
    unavailable_reason: str | None = None

    @model_validator(mode="after")
    def consistency(self) -> "SOFA":
        if not self.available and self.total is not None:
            raise ValueError("incomplete SOFA cannot have a total")
        return self


class CalibrationBin(Model):
    count: int = Field(ge=1)
    mean_score: float = Field(ge=0, le=1)
    positive_fraction: float = Field(ge=0, le=1)


class Reliability(Model):
    bins: list[CalibrationBin]
    brier: float
    ece: float


class CalibrationCurves(Model):
    raw: Reliability
    calibrated: Reliability


class CalibrationReport(Model):
    model: str
    split: Literal["validation"]
    rows: int = Field(ge=1)
    calibration: CalibrationCurves


class PatientDetail(PatientSummary):
    observations: list[Observation]
    series: list[TimePoint]
    explanation: Explanation
    sofa: SOFA


class RecordDraft(Model):
    model_config = ConfigDict(str_strip_whitespace=True)
    assessment: str = Field(min_length=1, max_length=2000)
    action: str = Field(min_length=1, max_length=2000)


class CareRecord(RecordDraft):
    id: str
    alert_id: str
    author: str
    saved_at: AwareDatetime


class ManualAlertDraft(Model):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str | None = Field(default=None, min_length=1, max_length=100, pattern=r"^[^\r\n]+$")
    message: str = Field(min_length=1, max_length=2000)
    record: RecordDraft | None = None


class AlertEvent(Model):
    id: str
    patient_id: str
    bed: str | None = None
    assignee: str | None = None
    source: Literal["model", "manual"] = "model"
    title: str | None = Field(default=None, min_length=1, max_length=100, pattern=r"^[^\r\n]+$")
    message: str | None = Field(default=None, min_length=1, max_length=2000)
    created_by: str | None = None
    risk_score: Score = Field(ge=0, le=1)
    risk_level: Literal["high", "warning", "low"] | None
    model_version: str | None
    threshold_version: str | None
    occurred_at: AwareDatetime
    status: Literal["unacknowledged", "acknowledged"]
    acknowledged_by: str | None = None
    acknowledged_at: AwareDatetime | None = None
    repeat_count: int = Field(default=0, ge=0)
    records: list[CareRecord] = Field(default_factory=list)

    @model_validator(mode="after")
    def consistency(self) -> "AlertEvent":
        model_fields = (self.risk_score, self.risk_level, self.model_version, self.threshold_version)
        if self.source == "manual":
            if not self.message or not self.created_by or any(field is not None for field in model_fields):
                raise ValueError("manual alert needs a message and author without model fields")
        elif (self.title is not None or self.message is not None or self.created_by is not None
              or any(field is None for field in model_fields)):
            raise ValueError("model alert needs model fields without manual metadata")
        acknowledged = self.status == "acknowledged"
        if acknowledged != (self.acknowledged_at is not None and bool(self.acknowledged_by)):
            raise ValueError("acknowledgement fields disagree")
        if not acknowledged and (self.acknowledged_at or self.acknowledged_by or self.records):
            raise ValueError("unacknowledged alert cannot contain acknowledgement or records")
        if any(record.alert_id != self.id for record in self.records):
            raise ValueError("record belongs to another alert")
        return self


class Summary(Model):
    scope: Literal["global", "filtered"]
    total: int = Field(ge=0)
    high: int = Field(default=0, ge=0)
    warning: int = Field(default=0, ge=0)
    unavailable_count: int = Field(default=0, ge=0)
    unacknowledged_alert_count: int = Field(default=0, ge=0)
    unacknowledged_high_count: int = Field(default=0, ge=0)
    oldest_unacknowledged_at: AwareDatetime | None = None
    acknowledged_count: int = Field(default=0, ge=0)
    recorded_count: int = Field(default=0, ge=0)


T = TypeVar("T")


class Listing(Model, Generic[T]):
    items: list[T]
    as_of: AwareDatetime
    snapshot_id: str | None = None
    next_cursor: str | None = None
    summary: Summary


class Detail(Model):
    item: PatientDetail
    as_of: AwareDatetime
    snapshot_id: str | None = None


class Health(Model):
    status: Literal["ok", "degraded", "unavailable"]
    model_ready: bool
    checked_at: AwareDatetime
    store_ready: bool | None = None
