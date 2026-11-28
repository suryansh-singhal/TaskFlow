from datetime import date, timedelta


def test_dashboard_numbers(alice, bob, helpers):
    ws = helpers.workspace(alice)
    helpers.add_member(alice, ws, bob)
    p1 = helpers.project(alice, ws, "Alpha")
    p2 = helpers.project(alice, ws, "Beta")
    alice.post(f"/workspaces/{ws['id']}/projects/{p1['id']}/members", {"user_id": bob.id})
    yesterday = (date.today() - timedelta(days=1)).isoformat()

    helpers.task(alice, ws, p1, "a", priority="high", status="done", assignee_id=bob.id)
    helpers.task(alice, ws, p1, "b", priority="high", status="todo", due_date=yesterday, assignee_id=bob.id)
    helpers.task(alice, ws, p1, "c", priority="low", status="in_progress")
    helpers.task(alice, ws, p2, "d", priority="critical", status="done", due_date=yesterday)  # done => not overdue

    d = alice.get(f"/workspaces/{ws['id']}/dashboard").json()
    assert (d["total_projects"], d["total_tasks"], d["completed_tasks"], d["pending_tasks"], d["overdue_tasks"]) == (2, 4, 2, 2, 1)
    assert {b["key"]: b["count"] for b in d["by_priority"]} == {"high": 2, "low": 1, "critical": 1}
    assert {b["key"]: b["count"] for b in d["by_status"]} == {"done": 2, "todo": 1, "in_progress": 1}
    progress = {p["name"]: p for p in d["project_progress"]}
    assert progress["Alpha"]["percent"] == 33 and progress["Beta"]["percent"] == 100
    team = {m["full_name"]: m for m in d["team"]}
    assert (team["Bob"]["assigned"], team["Bob"]["completed"]) == (2, 1)
    assert sum(b["count"] for b in d["completed_last_7_days"]) == 2 and len(d["completed_last_7_days"]) == 7

    only = alice.get(f"/workspaces/{ws['id']}/dashboard", params={"project_id": p2["id"]}).json()
    assert (only["total_projects"], only["total_tasks"]) == (1, 1)


def test_dashboard_empty_workspace(alice, helpers):
    ws = helpers.workspace(alice)
    d = alice.get(f"/workspaces/{ws['id']}/dashboard").json()
    assert d["total_tasks"] == 0 and d["project_progress"] == [] and len(d["team"]) == 1


def test_global_search(alice, bob, helpers):
    ws = helpers.workspace(alice)
    helpers.add_member(alice, ws, bob)
    p = helpers.project(alice, ws, "Billing Revamp")
    helpers.task(alice, ws, p, "Invoice PDF export", description="uses billing templates")
    helpers.task(alice, ws, p, "Unrelated")
    r = alice.get(f"/workspaces/{ws['id']}/search", params={"q": "billing"}).json()
    assert [t["title"] for t in r["tasks"]] == ["Invoice PDF export"]
    assert [x["name"] for x in r["projects"]] == ["Billing Revamp"]
    assert [m["email"] for m in alice.get(f"/workspaces/{ws['id']}/search", params={"q": "bob"}).json()["members"]] == [bob.email]
    assert alice.get(f"/workspaces/{ws['id']}/search", params={"q": "b"}).status_code == 422  # min length 2


def test_upcoming_deadlines_via_filters(alice, helpers):
    ws = helpers.workspace(alice)
    p = helpers.project(alice, ws)
    soon = (date.today() + timedelta(days=2)).isoformat()
    later = (date.today() + timedelta(days=60)).isoformat()
    helpers.task(alice, ws, p, "soon", due_date=soon, assignee_id=alice.id)
    helpers.task(alice, ws, p, "later", due_date=later, assignee_id=alice.id)
    horizon = (date.today() + timedelta(days=7)).isoformat()
    r = alice.get(
        f"/workspaces/{ws['id']}/tasks",
        params={"assignee": "me", "due_after": date.today().isoformat(), "due_before": horizon, "sort": "due_date"},
    ).json()
    assert [t["title"] for t in r["items"]] == ["soon"]


def test_deadline_reminder_job_notifies_once(alice, helpers):
    from app.tasks.jobs import send_deadline_reminders

    ws = helpers.workspace(alice)
    p = helpers.project(alice, ws)
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    helpers.task(alice, ws, p, "Due tomorrow", due_date=tomorrow, assignee_id=alice.id)
    helpers.task(alice, ws, p, "Far away", due_date=(date.today() + timedelta(days=30)).isoformat(), assignee_id=alice.id)
    assert send_deadline_reminders() == 1
    assert send_deadline_reminders() == 0  # de-duplicated
    notes = alice.get("/notifications").json()["items"]
    assert [n["type"] for n in notes] == ["deadline"]


def test_health_and_openapi(client):
    assert client.get("/api/health").json() == {"status": "ok"}
    spec = client.get("/api/openapi.json").json()
    assert "/api/v1/auth/login" in spec["paths"] and "/api/v1/tasks/{task_id}/move" in spec["paths"]
