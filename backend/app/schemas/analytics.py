import uuid

from pydantic import BaseModel


class CountBucket(BaseModel):
    key: str
    count: int


class MemberStat(BaseModel):
    user_id: uuid.UUID
    full_name: str
    assigned: int
    completed: int


class ProjectProgress(BaseModel):
    project_id: uuid.UUID
    name: str
    key: str
    total: int
    done: int
    percent: int


class DashboardOut(BaseModel):
    total_projects: int
    total_tasks: int
    completed_tasks: int
    pending_tasks: int
    overdue_tasks: int
    by_priority: list[CountBucket]
    by_status: list[CountBucket]
    project_progress: list[ProjectProgress]
    team: list[MemberStat]
    completed_last_7_days: list[CountBucket]
