"""Structured evidence outcome and exact timing contracts.

This module defines report shapes only. It does not parse FFprobe output,
collect decoded frames or samples, validate media timelines, or assert that
evidence has been collected.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from enum import Enum, StrEnum
from fractions import Fraction
from typing import Generic, TypeVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictStr, field_validator, model_validator

from .models import RationalValue


class EvidencePhase(StrEnum):
    """Operation phase in which evidence was requested or evaluated."""

    INPUT_PREFLIGHT = "input_preflight"
    OUTPUT_QC = "output_qc"


class EvidenceTimeline(StrEnum):
    """Presentation timeline to which an exact media-time value belongs."""

    PER_CLIP_PRESENTATION = "per_clip_presentation"
    CONCATENATED_OUTPUT_PRESENTATION = "concatenated_output_presentation"


class EvidenceStatus(StrEnum):
    """Collection and validation state of an evidence result."""

    NOT_COLLECTED = "not_collected"
    COMPLETE = "complete"
    INCOMPLETE = "incomplete"
    UNAVAILABLE = "unavailable"
    FAILED = "failed"


class EvidenceDiagnosticSeverity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


class EvidenceDiagnosticCode(StrEnum):
    """Failure reasons named by the approved evidence design."""

    MALFORMED_RECORD = "malformed_record"
    TRUNCATED_RECORD = "truncated_record"
    OVERSIZED_RECORD = "oversized_record"
    UNEXPECTED_RECORD = "unexpected_record"
    MISSING_FIELD = "missing_field"
    ESCAPING_ERROR = "escaping_error"
    INCOMPLETE_OUTPUT = "incomplete_output"
    PARSER_TERMINATED = "parser_terminated"
    MISSING_TIMELINE_EVIDENCE = "missing_timeline_evidence"
    UNCLASSIFIABLE_CADENCE = "unclassifiable_cadence"
    CONTRADICTORY_EVIDENCE = "contradictory_evidence"
    RESOURCE_LIMIT_EXCEEDED = "resource_limit_exceeded"
    TIMEOUT = "timeout"
    CANCELLED = "cancelled"
    CLEANUP_DEADLINE_EXPIRED = "cleanup_deadline_expired"


class EvidenceTime(BaseModel):
    """An exact rational number of seconds on an explicitly named timeline."""

    seconds: RationalValue
    timeline: EvidenceTimeline

    model_config = ConfigDict(frozen=True, extra="forbid")


class EvidenceDiagnostic(BaseModel):
    """Structured diagnostic summary; raw subprocess streams are not fields."""

    phase: EvidencePhase
    code: EvidenceDiagnosticCode
    severity: EvidenceDiagnosticSeverity
    message: StrictStr

    model_config = ConfigDict(frozen=True, extra="forbid")

    @field_validator("message")
    @classmethod
    def message_must_be_nonblank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("message must not be blank")
        return value


EvidenceValue = TypeVar("EvidenceValue", bound=BaseModel)


_IMMUTABLE_SCALAR_TYPES = frozenset(
    {
        type(None),
        bool,
        int,
        float,
        complex,
        str,
        bytes,
        Decimal,
        Fraction,
        date,
        datetime,
        time,
        timedelta,
        timezone,
        UUID,
        range,
    }
)


def _validate_immutable_value_graph(
    value: object,
    *,
    path: str,
    active_model_ids: set[int],
    validated_model_ids: set[int],
) -> None:
    """Reject mutable or unknown objects anywhere in a complete payload.

    Only exact known immutable scalar/container types and frozen Pydantic
    models are accepted. This intentionally rejects arbitrary custom objects,
    mappings, mutable containers, and model classes whose frozen setting does
    not extend to every stored field value.
    """
    if type(value) in _IMMUTABLE_SCALAR_TYPES:
        return

    if isinstance(value, Enum):
        _validate_immutable_value_graph(
            value.value,
            path=f"{path}.value",
            active_model_ids=active_model_ids,
            validated_model_ids=validated_model_ids,
        )
        for name, attribute in vars(value).items():
            is_enum_class_reference = name == "__objclass__" and attribute is type(value)
            if name != "_value_" and not is_enum_class_reference:
                _validate_immutable_value_graph(
                    attribute,
                    path=f"{path}.{name}",
                    active_model_ids=active_model_ids,
                    validated_model_ids=validated_model_ids,
                )
        for enum_type in type(value).__mro__:
            slots = enum_type.__dict__.get("__slots__", ())
            if isinstance(slots, str):
                slots = (slots,)
            for name in slots:
                if name in {"__dict__", "__weakref__", "_value_"}:
                    continue
                if hasattr(value, name):
                    _validate_immutable_value_graph(
                        getattr(value, name),
                        path=f"{path}.{name}",
                        active_model_ids=active_model_ids,
                        validated_model_ids=validated_model_ids,
                    )
        return

    if type(value) in {tuple, frozenset}:
        for index, item in enumerate(value):
            _validate_immutable_value_graph(
                item,
                path=f"{path}[{index}]" if type(value) is tuple else f"{path}{{member}}",
                active_model_ids=active_model_ids,
                validated_model_ids=validated_model_ids,
            )
        return

    if isinstance(value, BaseModel):
        model_type = type(value)
        if model_type.model_config.get("frozen", False) is not True:
            raise ValueError(f"{path} contains a mutable Pydantic model")

        model_id = id(value)
        if model_id in active_model_ids:
            raise ValueError(f"{path} contains a cyclic Pydantic model graph")
        if model_id in validated_model_ids:
            return

        field_names = set(model_type.model_fields)
        stored_values = object.__getattribute__(value, "__dict__")
        if type(stored_values) is not dict:
            raise ValueError(f"{path} contains unsupported Pydantic model storage")
        stored_names = field_names | {"__pydantic_extra__", "__pydantic_private__"}
        if set(stored_values) - stored_names or not field_names.issubset(stored_values):
            raise ValueError(f"{path} contains unsupported Pydantic model state")

        active_model_ids.add(model_id)
        try:
            for field_name in model_type.model_fields:
                _validate_immutable_value_graph(
                    stored_values[field_name],
                    path=f"{path}.{field_name}",
                    active_model_ids=active_model_ids,
                    validated_model_ids=validated_model_ids,
                )
            extras = object.__getattribute__(value, "__pydantic_extra__") or {}
            if type(extras) is not dict:
                raise ValueError(f"{path} contains unsupported Pydantic extra storage")
            for extra_name, extra_value in extras.items():
                if type(extra_name) is not str:
                    raise ValueError(f"{path} contains an unsupported extra-field key")
                _validate_immutable_value_graph(
                    extra_value,
                    path=f"{path}.extra[{extra_name!r}]",
                    active_model_ids=active_model_ids,
                    validated_model_ids=validated_model_ids,
                )
            private_values = object.__getattribute__(value, "__pydantic_private__") or {}
            if type(private_values) is not dict:
                raise ValueError(f"{path} contains unsupported Pydantic private storage")
            for private_name, private_value in private_values.items():
                if type(private_name) is not str:
                    raise ValueError(f"{path} contains an unsupported private-field key")
                _validate_immutable_value_graph(
                    private_value,
                    path=f"{path}.private[{private_name!r}]",
                    active_model_ids=active_model_ids,
                    validated_model_ids=validated_model_ids,
                )
            for base_type in model_type.__mro__:
                if base_type in {BaseModel, object}:
                    continue
                slots = base_type.__dict__.get("__slots__", ())
                if isinstance(slots, str):
                    slots = (slots,)
                for slot_name in slots:
                    if slot_name in {"__dict__", "__weakref__"} or slot_name in stored_names:
                        continue
                    try:
                        slot_value = object.__getattribute__(value, slot_name)
                    except AttributeError:
                        continue
                    _validate_immutable_value_graph(
                        slot_value,
                        path=f"{path}.{slot_name}",
                        active_model_ids=active_model_ids,
                        validated_model_ids=validated_model_ids,
                    )
        finally:
            active_model_ids.remove(model_id)
        validated_model_ids.add(model_id)
        return

    raise ValueError(f"{path} contains unsupported mutable or custom value type {type(value).__name__}")


class EvidenceOutcome(BaseModel, Generic[EvidenceValue]):
    """Typed result envelope that distinguishes absent, valid and failed evidence.

    A complete outcome requires a typed value. Other states cannot carry a
    value that a caller might accidentally treat as complete evidence. A
    future adapter must set COMPLETE only after its own evidence validation;
    constructing this envelope does not collect or validate media evidence.
    """

    status: EvidenceStatus
    value: EvidenceValue | None = None
    diagnostics: tuple[EvidenceDiagnostic, ...] = Field(default_factory=tuple)

    model_config = ConfigDict(frozen=True, extra="forbid")

    @model_validator(mode="after")
    def validate_state(self) -> EvidenceOutcome[EvidenceValue]:
        has_value = self.value is not None
        has_error = any(
            diagnostic.severity == EvidenceDiagnosticSeverity.ERROR
            for diagnostic in self.diagnostics
        )

        if self.status == EvidenceStatus.NOT_COLLECTED:
            if has_value or self.diagnostics:
                raise ValueError("not_collected evidence cannot include a value or diagnostics")
        elif self.status == EvidenceStatus.COMPLETE:
            if not has_value:
                raise ValueError("complete evidence requires a typed value")
            _validate_immutable_value_graph(
                self.value,
                path="value",
                active_model_ids=set(),
                validated_model_ids=set(),
            )
            if has_error:
                raise ValueError("complete evidence cannot contain error diagnostics")
        else:
            if has_value:
                raise ValueError(f"{self.status.value} evidence cannot include a validated value")
            if not has_error:
                raise ValueError(f"{self.status.value} evidence requires an error diagnostic")
        return self

    @property
    def is_complete(self) -> bool:
        """Whether evidence was collected and represented by its validated value."""
        return self.status == EvidenceStatus.COMPLETE
