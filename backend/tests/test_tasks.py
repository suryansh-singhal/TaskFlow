import pytest


@pytest.fixture
def env(alice, bob, helpers):
    ws = helpers.workspace(alice)
    helpers.add_member(alice, ws, bob)
    project = helpers.project(alice, ws, "Platform")
    alice.post(f"/workspaces/{ws['id']}/projects/{project['id']}/members", {"user_id": bob.id})
    return {"ws": ws, "p": project, "base": f"/workspaces/{ws['id']}/projects/{project['id']}"}


def test_task_crud(alice, env, helpers):
    t = helpers.task(alice, env["ws"], env["p"], "  Write docs  ", description="# Hi", priority="high", due_date="2030-05-01")
    assert t["title"] == "Write docs" and t["number"] == 1 and t["status"] == "todo"
    assert t["priority"] == "high" and t["due_date"] == "2030-05-01"
    assert helpers.task(alice, env["ws"], env["p"], "Second")["number"] == 2

    upd = alice.patch(f"/tasks/{t['id']}", {"title": "Docs", "priority": "critical", "description": "**bold**"})
    assert upd.status_code == 200
    body = upd.json()
    assert (body["title"], body["priority"], body["description"]) == ("Docs", "critical", "**bold**")
    assert body["due_date"] == "2030-05-01"  # untouched fields are preserved
    assert alice.patch(f"/tasks/{t['id']}", {"due_date": None}).json()["due_date"] is None  # explicit null clears
    assert alice.delete(f"/tasks/{t['id']}").status_code == 204
    assert alice.get(f"/tasks/{t['id']}").status_code == 404


def test_task_validation(alice, env):
    url = f"{env['base']}/tasks"
    assert alice.post(url, {"title": ""}).status_code == 422
    assert alice.post(url, {"title": "x" * 301}).status_code == 422
    assert alice.post(url, {"title": "ok", "priority": "urgent"}).status_code == 422
    assert alice.post(url, {"title": "ok", "status": "nope"}).status_code == 422
    assert alice.post(url, {"title": "ok", "due_date": "tomorrow"}).status_code == 422
    assert alice.post(url, {"title": "ok", "assignee_id": "not-a-uuid"}).status_code == 422


def test_default_board_columns_and_ordering(alice, env, helpers):
    helpers.task(alice, env["ws"], env["p"], "A", status="backlog")
    helpers.task(alice, env["ws"], env["p"], "B", status="in_progress")
    helpers.task(alice, env["ws"], env["p"], "C", status="in_progress")
    board = alice.get(f"{env['base']}/board").json()
    assert list(board) == ["backlog", "todo", "in_progress", "in_review", "done"]
    assert [t["title"] for t in board["in_progress"]] == ["B", "C"]


def test_drag_and_drop_reordering_and_column_moves(alice, env, helpers):
    a = helpers.task(alice, env["ws"], env["p"], "A")
    b = helpers.task(alice, env["ws"], env["p"], "B")
    c = helpers.task(alice, env["ws"], env["p"], "C")

    def order(col="todo"):
        return [t["title"] for t in alice.get(f"{env['base']}/board").json()[col]]

    assert order() == ["A", "B", "C"]
    # C dropped between A and B
    assert alice.post(f"/tasks/{c['id']}/move", {"status": "todo", "before_id": a["id"], "after_id": b["id"]}).status_code == 200
    assert order() == ["A", "C", "B"]
    # A dropped at the bottom
    alice.post(f"/tasks/{a['id']}/move", {"status": "todo", "before_id": b["id"]})
    assert order() == ["C", "B", "A"]
    # B to the top of another column
    r = alice.post(f"/tasks/{b['id']}/move", {"status": "in_review"})
    assert r.json()["status"] == "in_review"
    assert order() == ["C", "A"] and order("in_review") == ["B"]


def test_many_reorders_keep_a_stable_order(alice, env, helpers):
    tasks = [helpers.task(alice, env["ws"], env["p"], f"T{i}") for i in range(4)]
    # Repeatedly drop the last card between the first two. The gap halves every
    # time, so this forces the renumbering path once float precision runs out.
    for _ in range(40):
        col = alice.get(f"{env['base']}/board").json()["todo"]
        r = alice.post(
            f"/tasks/{col[-1]['id']}/move",
            {"status": "todo", "before_id": col[0]["id"], "after_id": col[1]["id"]},
        )
        assert r.status_code == 200
    col = alice.get(f"{env['base']}/board").json()["todo"]
    assert col[0]["title"] == "T0"  # the first card never moved
    assert sorted(t["title"] for t in col) == sorted(t["title"] for t in tasks)
    positions = [t["position"] for t in col]
    assert positions == sorted(positions) and len(set(positions)) == 4


def test_completed_at_tracks_done_status(alice, env, helpers):
    t = helpers.task(alice, env["ws"], env["p"])
    assert t["completed_at"] is None
    assert alice.post(f"/tasks/{t['id']}/move", {"status": "done"}).json()["completed_at"] is not None
    assert alice.post(f"/tasks/{t['id']}/move", {"status": "todo"}).json()["completed_at"] is None


def test_assignment_rules_and_notifications(alice, bob, env, helpers):
    t = helpers.task(alice, env["ws"], env["p"], "Assign me")
    r = alice.patch(f"/tasks/{t['id']}", {"assignee_id": bob.id})
    assert r.status_code == 200 and r.json()["assignee"]["id"] == bob.id

    notes = bob.get("/notifications").json()["items"]
    assert any(n["type"] == "assignment" and n["task_id"] == t["id"] for n in notes)
    # assigning yourself does not notify yourself
    t2 = helpers.task(alice, env["ws"], env["p"], "Mine", assignee_id=alice.id)
    assert not any(n["task_id"] == t2["id"] for n in alice.get("/notifications").json()["items"])
    # unassign with explicit null
    assert alice.patch(f"/tasks/{t['id']}", {"assignee_id": None}).json()["assignee"] is None


def test_assignee_must_belong_to_project(alice, mallory, env, helpers):
    t = helpers.task(alice, env["ws"], env["p"])
    assert alice.patch(f"/tasks/{t['id']}", {"assignee_id": mallory.id}).status_code == 422


def test_labels_on_tasks(alice, env, helpers):
    ws_id = env["ws"]["id"]
    bug = alice.post(f"/workspaces/{ws_id}/labels", {"name": "bug", "color": "#ff0000"}).json()
    feat = alice.post(f"/workspaces/{ws_id}/labels", {"name": "feature"}).json()
    t = helpers.task(alice, env["ws"], env["p"], label_ids=[bug["id"]])
    assert [l["name"] for l in t["labels"]] == ["bug"]
    upd = alice.patch(f"/tasks/{t['id']}", {"label_ids": [feat["id"]]}).json()
    assert [l["name"] for l in upd["labels"]] == ["feature"]
    only_feat = alice.get(f"{env['base']}/tasks", params={"label_id": feat["id"]}).json()
    assert only_feat["total"] == 1
    assert alice.patch(f"/tasks/{t['id']}", {"label_ids": []}).json()["labels"] == []


def test_filtering_sorting_searching_pagination(alice, bob, env, helpers):
    ws, p = env["ws"], env["p"]
    helpers.task(alice, ws, p, "Fix login bug", priority="critical", status="in_progress", assignee_id=bob.id, due_date="2000-01-01")
    helpers.task(alice, ws, p, "Write report", priority="low", status="todo", due_date="2099-01-01")
    helpers.task(alice, ws, p, "Refactor auth", priority="high", status="done", assignee_id=bob.id, due_date="2000-01-01")
    helpers.task(alice, ws, p, "100% coverage_goal", priority="medium", status="backlog")
    url = f"{env['base']}/tasks"

    def titles(**params):
        return [t["title"] for t in alice.get(url, params=params).json()["items"]]

    assert titles(assignee_id=bob.id, sort="title") == ["Fix login bug", "Refactor auth"]
    assert titles(unassigned="true", sort="title") == ["100% coverage_goal", "Write report"]
    assert titles(priority=["high", "critical"], sort="title") == ["Fix login bug", "Refactor auth"]
    assert titles(status=["todo", "backlog"], sort="title") == ["100% coverage_goal", "Write report"]
    assert titles(overdue="true") == ["Fix login bug"]  # done tasks are never overdue
    assert titles(due_before="2000-12-31", sort="title") == ["Fix login bug", "Refactor auth"]
    assert titles(due_after="2050-01-01") == ["Write report"]
    assert titles(q="AUTH") == ["Refactor auth"]  # case-insensitive
    assert titles(q="100%") == ["100% coverage_goal"]  # LIKE wildcards are escaped
    assert titles(q="%") == ["100% coverage_goal"]
    assert titles(sort="priority", order="desc")[:2] == ["Fix login bug", "Refactor auth"]
    assert titles(sort="due_date", order="asc")[-1] == "100% coverage_goal"  # NULL due dates last

    page = alice.get(url, params={"page_size": 3, "page": 2, "sort": "title"}).json()
    assert page["total"] == 4 and len(page["items"]) == 1
    assert alice.get(url, params={"sort": "password"}).status_code == 422
    assert alice.get(url, params={"status": "bogus"}).status_code == 422


def test_personal_dashboard_query(alice, bob, env, helpers):
    helpers.task(alice, env["ws"], env["p"], "For Bob", assignee_id=bob.id)
    helpers.task(alice, env["ws"], env["p"], "For Alice", assignee_id=alice.id)
    mine = bob.get(f"/workspaces/{env['ws']['id']}/tasks", params={"assignee": "me"}).json()
    assert [t["title"] for t in mine["items"]] == ["For Bob"]
    assert bob.get(f"/workspaces/{env['ws']['id']}/tasks", params={"assignee": "junk"}).status_code == 422


def test_subtasks_and_checklist_progress(alice, env, helpers):
    t = helpers.task(alice, env["ws"], env["p"])
    s1 = alice.post(f"/tasks/{t['id']}/subtasks", {"title": "one"}).json()
    alice.post(f"/tasks/{t['id']}/subtasks", {"title": "two"})
    assert alice.patch(f"/tasks/{t['id']}/subtasks/{s1['id']}", {"is_done": True}).json()["is_done"] is True
    detail = alice.get(f"/tasks/{t['id']}").json()
    assert (detail["subtasks_total"], detail["subtasks_done"]) == (2, 1)
    assert [s["title"] for s in detail["subtasks"]] == ["one", "two"]
    assert alice.delete(f"/tasks/{t['id']}/subtasks/{s1['id']}").status_code == 204
    assert alice.get(f"/tasks/{t['id']}").json()["subtasks_total"] == 1


def test_dependencies_block_completion(alice, env, helpers):
    blocker = helpers.task(alice, env["ws"], env["p"], "Blocker")
    blocked = helpers.task(alice, env["ws"], env["p"], "Blocked")
    r = alice.post(f"/tasks/{blocked['id']}/dependencies", {"depends_on_id": blocker["id"]})
    assert r.status_code == 201
    assert [b["id"] for b in r.json()["blocked_by"]] == [blocker["id"]] and r.json()["is_blocked"] is True
    assert [b["id"] for b in alice.get(f"/tasks/{blocker['id']}").json()["blocking"]] == [blocked["id"]]

    assert alice.post(f"/tasks/{blocked['id']}/move", {"status": "done"}).status_code == 422
    alice.post(f"/tasks/{blocker['id']}/move", {"status": "done"})
    assert alice.post(f"/tasks/{blocked['id']}/move", {"status": "done"}).status_code == 200
    assert alice.get(f"/tasks/{blocked['id']}").json()["is_blocked"] is False


def test_dependency_validation(alice, env, helpers):
    a = helpers.task(alice, env["ws"], env["p"], "A")
    b = helpers.task(alice, env["ws"], env["p"], "B")
    c = helpers.task(alice, env["ws"], env["p"], "C")
    assert alice.post(f"/tasks/{a['id']}/dependencies", {"depends_on_id": a["id"]}).status_code == 422
    assert alice.post(f"/tasks/{a['id']}/dependencies", {"depends_on_id": b["id"]}).status_code == 201
    assert alice.post(f"/tasks/{a['id']}/dependencies", {"depends_on_id": b["id"]}).status_code == 409
    assert alice.post(f"/tasks/{b['id']}/dependencies", {"depends_on_id": c["id"]}).status_code == 201
    # c -> a would close the cycle a -> b -> c -> a
    assert alice.post(f"/tasks/{c['id']}/dependencies", {"depends_on_id": a["id"]}).status_code == 409
    assert alice.post(f"/tasks/{b['id']}/dependencies", {"depends_on_id": a["id"]}).status_code == 409
    assert alice.delete(f"/tasks/{a['id']}/dependencies/{b['id']}").status_code == 200
    assert alice.delete(f"/tasks/{a['id']}/dependencies/{b['id']}").status_code == 404


def test_delete_permissions(alice, bob, env, helpers):
    t = helpers.task(alice, env["ws"], env["p"], "Alice's task")
    assert bob.delete(f"/tasks/{t['id']}").status_code == 403  # project member, not reporter/admin
    own = bob.post(f"{env['base']}/tasks", {"title": "Bob's"}).json()
    assert bob.delete(f"/tasks/{own['id']}").status_code == 204
    assert alice.delete(f"/tasks/{t['id']}").status_code == 204


def test_deleting_a_project_removes_its_tasks(alice, env, helpers):
    t = helpers.task(alice, env["ws"], env["p"])
    alice.delete(f"/workspaces/{env['ws']['id']}/projects/{env['p']['id']}")
    assert alice.get(f"/tasks/{t['id']}").status_code == 404
