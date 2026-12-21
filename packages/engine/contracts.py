"""Interfaces only. References identify private artifacts, never client-supplied paths."""

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol


class Stage(StrEnum):
    PREPARE = "prepare"
    SEPARATE = "separate"
    TRANSCRIBE = "transcribe"
    DIARIZE = "diarize"
    ALIGN = "align"
    TRANSLATE = "translate"
    SYNTHESIZE = "synthesize"
    RETIME = "retime"
    LIP_SYNC = "lip_sync"
    MIX = "mix"
    EXPORT = "export"


class Device(StrEnum):
    CPU = "cpu"
    CUDA = "cuda"


@dataclass(frozen=True)
class AdapterSpec:
    name: str
    revision: str
    stage: Stage
    devices: frozenset[Device]
    languages: frozenset[str] | None  # None for language-independent operations
    code_license: str
    weights_license: str | None


@dataclass(frozen=True)
class Artifact:
    role: str
    object_id: str
    sha256: str


@dataclass(frozen=True)
class Task:
    job_id: str
    unit_id: str
    stage: Stage
    device: Device
    inputs: tuple[Artifact, ...]
    settings_id: str
    source_language: str | None = None
    target_language: str | None = None
    consent_id: str | None = None

    def __post_init__(self):
        if self.stage in (Stage.TRANSLATE, Stage.SYNTHESIZE) and not self.target_language:
            raise ValueError("Target language required")
        if any(a.role == "voice_reference" for a in self.inputs) or self.stage == Stage.LIP_SYNC:
            if not (self.consent_id or "").strip():
                raise ValueError("A consent record is required")


class RunContext(Protocol):
    def cancelled(self) -> bool: ...
    def require_consent(self, task: Task) -> None:
        """Raise if the referenced grant is absent, expired, revoked or out of scope."""
        ...


class Adapter(Protocol):
    spec: AdapterSpec

    def run(self, task: Task, context: RunContext) -> tuple[Artifact, ...]:
        """Process a single unit. Only the orchestrator may commit a checkpoint."""
        ...

    def close(self) -> None:
        """Release all model resources before another adapter loads."""
        ...
