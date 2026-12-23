from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, StringConstraints

JobState = Literal["QUEUED", "RUNNING", "CANCEL_REQUESTED", "CANCELLED", "FAILED", "SUCCEEDED"]
Step = Literal["validate", "metadata", "extract", "prepare", "verify", "completed"]
Identifier = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{32}$")]


class Create(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100,
                                          pattern=r"^[^\x00-\x1f\x7f]+$")]


class Project(BaseModel):
    id: Identifier
    name: str
    created_at: float
    updated_at: float
    status: JobState | Literal["EMPTY", "READY"]


class Track(BaseModel):
    index: int
    kind: Literal["audio", "video"]
    codec: str
    language: str | None
    time_base: str
    start: float
    width: int | None = None
    height: int | None = None
    fps: float | None = None
    sample_rate: int | None = None
    samples: int | None = None
    channels: int | None = None


class Metadata(BaseModel):
    format: str
    duration: float
    has_audio: bool
    tracks: list[Track]


class FileInfo(BaseModel):
    id: Identifier
    size: int
    sha256: str
    metadata: Metadata
    created_at: float


class MediaAsset(FileInfo):
    project_id: Identifier
    extension: str


class Artifact(FileInfo):
    job_id: Identifier
    role: Literal["extract", "prepare"]


class Checkpoint(BaseModel):
    step: Step
    status: Literal["SUCCEEDED"]
    completed_at: float
    artifact_id: Identifier | None
    sha256: str
    version: str
    fingerprint: str


class Job(BaseModel):
    id: Identifier
    project_id: Identifier
    task_type: Literal["prepare_audio"]
    status: JobState
    progress: int
    current_step: Step
    attempt_count: int
    max_attempts: int
    created_at: float
    started_at: float | None
    updated_at: float
    finished_at: float | None
    error_code: str | None
    error_message: str | None
    worker_id: str | None
    heartbeat: float | None
    lease_until: float | None
    available_at: float


class JobDetail(Job):
    checkpoints: list[Checkpoint]
    artifacts: list[Artifact]


class Queue(BaseModel):
    workers: int
    counts: dict[JobState, int]
    concurrency: int
    upload_bytes: int
