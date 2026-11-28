import uuid

from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import FileResponse

from app.api.deps import TaskCtx, task_ctx
from app.schemas.task import (
    AttachmentOut,
    CommentCreate,
    CommentOut,
    CommentUpdate,
    DependencyAdd,
    SubtaskCreate,
    SubtaskOut,
    SubtaskUpdate,
    TaskDetail,
    TaskMove,
    TaskUpdate,
)
from app.services.collab_service import CollabService
from app.services.task_service import TaskService

router = APIRouter(prefix="/tasks/{task_id}", tags=["tasks"])


@router.get("", response_model=TaskDetail)
def get_task(t: TaskCtx = Depends(task_ctx)):
    return TaskService(t.ws.db).detail(t.task)


@router.patch("", response_model=TaskDetail)
def update_task(data: TaskUpdate, t: TaskCtx = Depends(task_ctx)):
    return TaskService(t.ws.db).update(t, data)


@router.delete("", status_code=204)
def delete_task(t: TaskCtx = Depends(task_ctx)):
    TaskService(t.ws.db).delete(t)


@router.post("/move", response_model=TaskDetail)
def move_task(data: TaskMove, t: TaskCtx = Depends(task_ctx)):
    svc = TaskService(t.ws.db)
    svc.move(t, data)
    return svc.detail(t.task)


# --- dependencies -----------------------------------------------------------------
@router.post("/dependencies", response_model=TaskDetail, status_code=201)
def add_dependency(data: DependencyAdd, t: TaskCtx = Depends(task_ctx)):
    return TaskService(t.ws.db).add_dependency(t, data.depends_on_id)


@router.delete("/dependencies/{depends_on_id}", response_model=TaskDetail)
def remove_dependency(depends_on_id: uuid.UUID, t: TaskCtx = Depends(task_ctx)):
    return TaskService(t.ws.db).remove_dependency(t, depends_on_id)


# --- subtasks / checklist -----------------------------------------------------------
@router.post("/subtasks", response_model=SubtaskOut, status_code=201)
def add_subtask(data: SubtaskCreate, t: TaskCtx = Depends(task_ctx)):
    return TaskService(t.ws.db).add_subtask(t, data)


@router.patch("/subtasks/{subtask_id}", response_model=SubtaskOut)
def update_subtask(subtask_id: uuid.UUID, data: SubtaskUpdate, t: TaskCtx = Depends(task_ctx)):
    return TaskService(t.ws.db).update_subtask(t, subtask_id, data)


@router.delete("/subtasks/{subtask_id}", status_code=204)
def delete_subtask(subtask_id: uuid.UUID, t: TaskCtx = Depends(task_ctx)):
    TaskService(t.ws.db).delete_subtask(t, subtask_id)


# --- comments ---------------------------------------------------------------------------
@router.get("/comments", response_model=list[CommentOut])
def list_comments(t: TaskCtx = Depends(task_ctx)):
    return CollabService(t.ws.db).list_comments(t)


@router.post("/comments", response_model=CommentOut, status_code=201)
def add_comment(data: CommentCreate, t: TaskCtx = Depends(task_ctx)):
    return CollabService(t.ws.db).add_comment(t, data)


@router.patch("/comments/{comment_id}", response_model=CommentOut)
def update_comment(comment_id: uuid.UUID, data: CommentUpdate, t: TaskCtx = Depends(task_ctx)):
    return CollabService(t.ws.db).update_comment(t, comment_id, data)


@router.delete("/comments/{comment_id}", status_code=204)
def delete_comment(comment_id: uuid.UUID, t: TaskCtx = Depends(task_ctx)):
    CollabService(t.ws.db).delete_comment(t, comment_id)


# --- attachments ----------------------------------------------------------------------------
@router.get("/attachments", response_model=list[AttachmentOut])
def list_attachments(t: TaskCtx = Depends(task_ctx)):
    from app.repositories.misc_repo import AttachmentRepository

    return AttachmentRepository(t.ws.db).list_for_task(t.task.id)


@router.post("/attachments", response_model=AttachmentOut, status_code=201)
async def upload_attachment(file: UploadFile = File(...), t: TaskCtx = Depends(task_ctx)):
    # Read at most limit+1 bytes so an oversized upload is rejected without buffering it all.
    from app.core.config import get_settings

    data = await file.read(get_settings().max_upload_bytes + 1)
    return CollabService(t.ws.db).upload(t, file.filename or "file", file.content_type or "", data)


@router.get("/attachments/{attachment_id}/download")
def download_attachment(attachment_id: uuid.UUID, t: TaskCtx = Depends(task_ctx)):
    att, path = CollabService(t.ws.db).get_attachment(t, attachment_id)
    return FileResponse(
        path, media_type=att.content_type, filename=att.filename,
        content_disposition_type="attachment",
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.delete("/attachments/{attachment_id}", status_code=204)
def delete_attachment(attachment_id: uuid.UUID, t: TaskCtx = Depends(task_ctx)):
    CollabService(t.ws.db).delete_attachment(t, attachment_id)
