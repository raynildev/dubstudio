"""Control-plane boundary. Never forward local jobs implicitly."""
from typing import Protocol, TypedDict

from .repository import Repository
from .storage import Problem


class Capabilities(TypedDict):
    id: str
    status: str
    tasks: list[str]


class Provider(Protocol):
    def capabilities(self) -> Capabilities: ...
    def submit(self, project: str) -> dict: ...
    def status(self, job: str) -> dict: ...
    def cancel(self, job: str) -> dict: ...
    def artifact(self, project: str, key: str) -> dict: ...


class LocalCPU:
    def __init__(self, repo: Repository):
        self.repo = repo

    def capabilities(self) -> Capabilities:
        return {"id": "local_cpu", "status": "IMPLEMENTED", "tasks": ["prepare_audio"]}

    def submit(self, project):
        return self.repo.submit(project)

    def status(self, job):
        return self.repo.job(job)

    def cancel(self, job):
        return self.repo.command(job, "cancel")

    def artifact(self, project, key):
        return self.repo.artifact(project, key)


def provider(repo, name) -> Provider:
    if name != "local_cpu":
        raise Problem("NOT_IMPLEMENTED", "This provider is not implemented.", 501)
    return LocalCPU(repo)
