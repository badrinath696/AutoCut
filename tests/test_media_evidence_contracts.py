from __future__ import annotations

from enum import StrEnum

import pytest
from pydantic import BaseModel, ConfigDict, PrivateAttr, ValidationError

from app.media_tools.evidence import (
    EvidenceDiagnostic,
    EvidenceDiagnosticCode,
    EvidenceDiagnosticSeverity,
    EvidenceOutcome,
    EvidencePhase,
    EvidenceStatus,
    EvidenceTime,
    EvidenceTimeline,
)
from app.media_tools.models import RationalValue


class _EvidenceSummary(BaseModel):
    """Test-only typed payload; decoded evidence schemas are future work."""

    record_count: int

    model_config = ConfigDict(frozen=True)


class _MutableEvidenceSummary(BaseModel):
    record_count: int


class _FrozenListSummary(BaseModel):
    values: list[int]

    model_config = ConfigDict(frozen=True)


class _FrozenDictSummary(BaseModel):
    values: dict[str, int]

    model_config = ConfigDict(frozen=True)


class _MutableLeaf(BaseModel):
    label: str


class _FrozenNestedSummary(BaseModel):
    leaf: _MutableLeaf

    model_config = ConfigDict(frozen=True)


class _FrozenExtraSummary(BaseModel):
    record_count: int

    model_config = ConfigDict(frozen=True, extra="allow")


class _FrozenPrivateSummary(BaseModel):
    record_count: int
    _payload: object = PrivateAttr(default_factory=list)

    model_config = ConfigDict(frozen=True)


class _FrozenImmutablePrivateSummary(BaseModel):
    record_count: int
    _payload: object = PrivateAttr(default=("immutable", 1))

    model_config = ConfigDict(frozen=True)


class _SlottedBase(BaseModel):
    __slots__ = ("_slot_payload",)


class _FrozenSlottedSummary(_SlottedBase):
    record_count: int

    model_config = ConfigDict(frozen=True)


class _CyclicSummary(BaseModel):
    child: _CyclicSummary | None = None

    model_config = ConfigDict(frozen=True)


class _PayloadKind(StrEnum):
    FRAME = "frame"
    AUDIO = "audio"


class _FrozenLeaf(BaseModel):
    kind: _PayloadKind
    time: RationalValue

    model_config = ConfigDict(frozen=True)


class _RecursivelyImmutableSummary(BaseModel):
    leaf: _FrozenLeaf
    times: tuple[RationalValue, ...]
    kinds: frozenset[_PayloadKind]

    model_config = ConfigDict(frozen=True)


def _diagnostic(
    code: EvidenceDiagnosticCode,
    *,
    severity: EvidenceDiagnosticSeverity = EvidenceDiagnosticSeverity.ERROR,
) -> EvidenceDiagnostic:
    return EvidenceDiagnostic(
        phase=EvidencePhase.INPUT_PREFLIGHT,
        code=code,
        severity=severity,
        message=f"test: {code.value}",
    )


def test_evidence_time_uses_exact_seconds_and_explicit_timeline() -> None:
    value = EvidenceTime(
        seconds=RationalValue(numerator=1001, denominator=30000),
        timeline=EvidenceTimeline.PER_CLIP_PRESENTATION,
    )

    assert value.seconds.numerator == 1001
    assert value.seconds.denominator == 30000
    assert value.timeline == EvidenceTimeline.PER_CLIP_PRESENTATION
    with pytest.raises(ValidationError):
        value.seconds = RationalValue(numerator=1, denominator=1)  # type: ignore[misc]


def test_evidence_time_rejects_invalid_exact_rational_values() -> None:
    for numerator, denominator in ((1, 0), (True, 2), (1, True)):
        with pytest.raises(ValidationError):
            EvidenceTime(
                seconds=RationalValue(
                    numerator=numerator,  # type: ignore[arg-type]
                    denominator=denominator,  # type: ignore[arg-type]
                ),
                timeline=EvidenceTimeline.CONCATENATED_OUTPUT_PRESENTATION,
            )


def test_not_collected_outcome_has_no_value_or_diagnostics() -> None:
    outcome = EvidenceOutcome[_EvidenceSummary](status=EvidenceStatus.NOT_COLLECTED)

    assert outcome.value is None
    assert outcome.diagnostics == ()
    assert not outcome.is_complete
    with pytest.raises(ValidationError):
        EvidenceOutcome[_EvidenceSummary](
            status=EvidenceStatus.NOT_COLLECTED,
            value=_EvidenceSummary(record_count=0),
        )


def test_complete_outcome_requires_typed_value_and_no_errors() -> None:
    outcome = EvidenceOutcome[_EvidenceSummary](
        status=EvidenceStatus.COMPLETE,
        value=_EvidenceSummary(record_count=3),
        diagnostics=(
            _diagnostic(
                EvidenceDiagnosticCode.MISSING_FIELD,
                severity=EvidenceDiagnosticSeverity.WARNING,
            ),
        ),
    )

    assert outcome.is_complete
    assert outcome.value == _EvidenceSummary(record_count=3)
    with pytest.raises(ValidationError):
        EvidenceOutcome[_EvidenceSummary](status=EvidenceStatus.COMPLETE)
    with pytest.raises(ValidationError):
        EvidenceOutcome[_EvidenceSummary](
            status=EvidenceStatus.COMPLETE,
            value=_EvidenceSummary(record_count=3),
            diagnostics=(_diagnostic(EvidenceDiagnosticCode.CONTRADICTORY_EVIDENCE),),
        )
    with pytest.raises(ValidationError, match="mutable Pydantic model"):
        EvidenceOutcome[_MutableEvidenceSummary](
            status=EvidenceStatus.COMPLETE,
            value=_MutableEvidenceSummary(record_count=3),
        )


@pytest.mark.parametrize(
    "payload",
    [
        _FrozenListSummary(values=[1, 2]),
        _FrozenDictSummary(values={"frame": 1}),
        _FrozenNestedSummary(leaf=_MutableLeaf(label="mutable child")),
    ],
)
def test_complete_outcome_rejects_mutable_payload_graphs(payload: BaseModel) -> None:
    with pytest.raises(ValidationError, match="mutable"):
        EvidenceOutcome(
            status=EvidenceStatus.COMPLETE,
            value=payload,
        )


def test_complete_outcome_accepts_recursively_immutable_payload() -> None:
    payload = _RecursivelyImmutableSummary(
        leaf=_FrozenLeaf(
            kind=_PayloadKind.FRAME,
            time=RationalValue(numerator=1001, denominator=30000),
        ),
        times=(
            RationalValue(numerator=1, denominator=25),
            RationalValue(numerator=2, denominator=25),
        ),
        kinds=frozenset({_PayloadKind.FRAME, _PayloadKind.AUDIO}),
    )

    outcome = EvidenceOutcome[_RecursivelyImmutableSummary](
        status=EvidenceStatus.COMPLETE,
        value=payload,
    )

    assert outcome.is_complete
    assert outcome.value is payload


@pytest.mark.parametrize(
    "payload",
    [
        _FrozenExtraSummary(record_count=1, metadata=["mutable extra"]),
        _FrozenPrivateSummary(record_count=1),
        _FrozenSlottedSummary(record_count=1),
    ],
)
def test_complete_outcome_rejects_mutable_extra_private_and_slot_values(
    payload: BaseModel,
) -> None:
    if isinstance(payload, _FrozenPrivateSummary):
        assert payload.__pydantic_private__["_payload"] == []
    elif isinstance(payload, _FrozenSlottedSummary):
        object.__setattr__(payload, "_slot_payload", ["mutable slot"])

    with pytest.raises(ValidationError, match="mutable"):
        EvidenceOutcome(status=EvidenceStatus.COMPLETE, value=payload)


@pytest.mark.parametrize(
    "payload",
    [
        _FrozenExtraSummary(record_count=1, metadata=("immutable", 1)),
        _FrozenImmutablePrivateSummary(record_count=1),
        _FrozenSlottedSummary(record_count=1),
    ],
)
def test_complete_outcome_accepts_immutable_extra_private_and_slot_values(
    payload: BaseModel,
) -> None:
    if isinstance(payload, _FrozenImmutablePrivateSummary):
        assert payload.__pydantic_private__["_payload"] == ("immutable", 1)
    elif isinstance(payload, _FrozenSlottedSummary):
        object.__setattr__(payload, "_slot_payload", ("immutable", 1))

    outcome = EvidenceOutcome(status=EvidenceStatus.COMPLETE, value=payload)

    assert outcome.is_complete
    assert outcome.value is payload


def test_complete_outcome_rejects_cyclic_pydantic_graph() -> None:
    payload = _CyclicSummary.model_construct(child=None)
    object.__setattr__(payload, "child", payload)

    with pytest.raises(ValidationError, match="cyclic Pydantic model graph"):
        EvidenceOutcome[_CyclicSummary](
            status=EvidenceStatus.COMPLETE,
            value=payload,
        )


@pytest.mark.parametrize(
    "status,code",
    [
        (EvidenceStatus.INCOMPLETE, EvidenceDiagnosticCode.TRUNCATED_RECORD),
        (EvidenceStatus.UNAVAILABLE, EvidenceDiagnosticCode.MISSING_TIMELINE_EVIDENCE),
        (EvidenceStatus.FAILED, EvidenceDiagnosticCode.CONTRADICTORY_EVIDENCE),
        (EvidenceStatus.INCOMPLETE, EvidenceDiagnosticCode.CANCELLED),
        (EvidenceStatus.INCOMPLETE, EvidenceDiagnosticCode.TIMEOUT),
        (EvidenceStatus.INCOMPLETE, EvidenceDiagnosticCode.CLEANUP_DEADLINE_EXPIRED),
    ],
)
def test_noncomplete_outcomes_require_error_diagnostic(
    status: EvidenceStatus, code: EvidenceDiagnosticCode
) -> None:
    outcome = EvidenceOutcome[_EvidenceSummary](
        status=status,
        diagnostics=(_diagnostic(code),),
    )

    assert not outcome.is_complete
    with pytest.raises(ValidationError):
        EvidenceOutcome[_EvidenceSummary](status=status)
    with pytest.raises(ValidationError):
        EvidenceOutcome[_EvidenceSummary](
            status=status,
            value=_EvidenceSummary(record_count=1),
            diagnostics=(_diagnostic(code),),
        )


def test_evidence_diagnostic_requires_safe_nonblank_typed_fields() -> None:
    diagnostic = _diagnostic(EvidenceDiagnosticCode.RESOURCE_LIMIT_EXCEEDED)
    assert diagnostic.phase == EvidencePhase.INPUT_PREFLIGHT
    assert diagnostic.severity == EvidenceDiagnosticSeverity.ERROR

    with pytest.raises(ValidationError):
        EvidenceDiagnostic(
            phase=EvidencePhase.OUTPUT_QC,
            code=EvidenceDiagnosticCode.TIMEOUT,
            severity=EvidenceDiagnosticSeverity.ERROR,
            message="  ",
        )
    with pytest.raises(ValidationError):
        EvidenceDiagnostic(
            phase="unknown",  # type: ignore[arg-type]
            code=EvidenceDiagnosticCode.TIMEOUT,
            severity=EvidenceDiagnosticSeverity.ERROR,
            message="timeout",
        )


def test_evidence_outcome_and_diagnostics_are_immutable() -> None:
    outcome = EvidenceOutcome[_EvidenceSummary](
        status=EvidenceStatus.FAILED,
        diagnostics=(_diagnostic(EvidenceDiagnosticCode.MALFORMED_RECORD),),
    )

    with pytest.raises(ValidationError):
        outcome.status = EvidenceStatus.COMPLETE  # type: ignore[misc]
    with pytest.raises(ValidationError):
        outcome.diagnostics += (_diagnostic(EvidenceDiagnosticCode.TIMEOUT),)  # type: ignore[misc]
    with pytest.raises(ValidationError):
        outcome.diagnostics[0].message = "changed"  # type: ignore[misc]
