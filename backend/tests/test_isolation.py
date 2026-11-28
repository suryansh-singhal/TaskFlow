"""Tenant isolation: a user must not read or modify anything in a workspace
they do not belong to, and must not even learn that it exists (404, not 403)."""

import io


def _setup(alice, helpers):
    ws = helpers.workspace(alice, "Secret Corp")
    project = helpers.project(alice, ws, "Classified")
    task = helpers.task(alice, ws, project, "Launch codes")
    return ws, project, task


def test_outsider_gets_404_for_every_workspace_resource(alice, mallory, helpers):
    ws, project, task = _setup(alice, helpers)
    w, p = ws["id"], project["id"]
    checks = [
        ("GET", f"/workspaces/{w}"), ("PATCH", f"/workspaces/{w}"), ("DELETE", f"/workspaces/{w}"),
        ("GET", f"/workspaces/{w}/members"), ("GET", f"/workspaces/{w}/invitations"),
        ("GET", f"/workspaces/{w}/labels"), ("GET", f"/workspaces/{w}/dashboard"),
        ("GET", f"/workspaces/{w}/search?q=launch"), ("GET", f"/workspaces/{w}/tasks"),
        ("GET", f"/workspaces/{w}/activity"), ("GET", f"/workspaces/{w}/projects"),
        ("GET", f"/workspaces/{w}/projects/{p}"), ("GET", f"/workspaces/{w}/projects/{p}/board"),
        ("GET", f"/workspaces/{w}/projects/{p}/tasks"), ("GET", f"/workspaces/{w}/projects/{p}/activity"),
        ("GET", f"/tasks/{task['id']}"), ("GET", f"/tasks/{task['id']}/comments"),
        ("GET", f"/tasks/{task['id']}/attachments"),
    ]
    for method, path in checks:
        r = mallory.request(method, path, json={} if method in ("PATCH", "POST") else None)
        assert r.status_code == 404, f"{method} {path} -> {r.status_code}"


def test_outsider_cannot_write_to_foreign_workspace(alice, mallory, helpers):
    ws, project, task = _setup(alice, helpers)
    w, p, t = ws["id"], project["id"], task["id"]
    writes = [
        ("POST", f"/workspaces/{w}/projects", {"name": "Pwned"}),
        ("POST", f"/workspaces/{w}/projects/{p}/tasks", {"title": "Pwned"}),
        ("PATCH", f"/tasks/{t}", {"title": "Pwned"}),
        ("DELETE", f"/tasks/{t}", None),
        ("POST", f"/tasks/{t}/move", {"status": "done"}),
        ("POST", f"/tasks/{t}/comments", {"body": "hi"}),
        ("POST", f"/tasks/{t}/subtasks", {"title": "x"}),
        ("POST", f"/workspaces/{w}/labels", {"name": "x"}),
        ("POST", f"/workspaces/{w}/invitations", {"email": "m@example.com"}),
    ]
    for method, path, body in writes:
        assert mallory.request(method, path, json=body).status_code == 404, f"{method} {path}"
    # and nothing changed
    assert alice.get(f"/tasks/{t}").json()["title"] == "Launch codes"


def test_outsider_cannot_upload_or_download_attachments(alice, mallory, helpers):
    ws, project, task = _setup(alice, helpers)
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 32
    up = alice.post(f"/tasks/{task['id']}/attachments", files={"file": ("a.png", io.BytesIO(png), "image/png")})
    assert up.status_code == 201
    att = up.json()["id"]
    assert mallory.get(f"/tasks/{task['id']}/attachments/{att}/download").status_code == 404
    assert mallory.post(f"/tasks/{task['id']}/attachments", files={"file": ("a.png", io.BytesIO(png), "image/png")}).status_code == 404


def test_workspace_listing_only_shows_own(alice, mallory, helpers):
    _setup(alice, helpers)
    mine = helpers.workspace(mallory, "Mallory Inc")
    assert [w["id"] for w in mallory.get("/workspaces").json()] == [mine["id"]]


def test_project_id_from_other_workspace_is_not_resolvable(alice, mallory, helpers):
    """Mallory owns workspace B; using Alice's project id under B's URL must fail."""
    _, project_a, _ = _setup(alice, helpers)
    ws_b = helpers.workspace(mallory, "Workspace B")
    r = mallory.get(f"/workspaces/{ws_b['id']}/projects/{project_a['id']}")
    assert r.status_code == 404
    r = mallory.post(f"/workspaces/{ws_b['id']}/projects/{project_a['id']}/tasks", {"title": "x"})
    assert r.status_code == 404


def test_cross_workspace_references_are_rejected(alice, mallory, helpers):
    ws_a, project_a, task_a = _setup(alice, helpers)
    ws_b = helpers.workspace(mallory, "Workspace B")
    project_b = helpers.project(mallory, ws_b)
    task_b = helpers.task(mallory, ws_b, project_b)

    # Assigning Alice (not a member of B) to a task in B
    r = mallory.post(f"/workspaces/{ws_b['id']}/projects/{project_b['id']}/tasks", {"title": "x", "assignee_id": alice.id})
    assert r.status_code == 422
    # Adding a foreign user to a project
    r = mallory.post(f"/workspaces/{ws_b['id']}/projects/{project_b['id']}/members", {"user_id": alice.id})
    assert r.status_code == 422
    # Using a label from another workspace
    label_a = alice.post(f"/workspaces/{ws_a['id']}/labels", {"name": "internal"}).json()
    r = mallory.post(f"/workspaces/{ws_b['id']}/projects/{project_b['id']}/tasks", {"title": "x", "label_ids": [label_a["id"]]})
    assert r.status_code == 422
    # Depending on a task from another workspace looks like "not found"
    r = mallory.post(f"/tasks/{task_b['id']}/dependencies", {"depends_on_id": task_a["id"]})
    assert r.status_code == 404


def test_search_and_task_lists_never_leak_across_workspaces(alice, mallory, helpers):
    _setup(alice, helpers)
    ws_b = helpers.workspace(mallory, "Workspace B")
    project_b = helpers.project(mallory, ws_b)
    helpers.task(mallory, ws_b, project_b, "Launch party")
    hits = mallory.get(f"/workspaces/{ws_b['id']}/search", params={"q": "launch"}).json()
    assert [t["title"] for t in hits["tasks"]] == ["Launch party"]
    listing = mallory.get(f"/workspaces/{ws_b['id']}/tasks").json()
    assert listing["total"] == 1


def test_removed_member_loses_access_immediately(alice, bob, helpers):
    ws, project, task = _setup(alice, helpers)
    helpers.add_member(alice, ws, bob)
    assert bob.get(f"/tasks/{task['id']}").status_code == 200
    member = next(m for m in alice.get(f"/workspaces/{ws['id']}/members").json() if m["user"]["email"] == bob.email)
    alice.delete(f"/workspaces/{ws['id']}/members/{member['id']}")
    assert bob.get(f"/tasks/{task['id']}").status_code == 404
