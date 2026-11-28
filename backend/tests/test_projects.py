def test_project_crud_and_defaults(alice, helpers):
    ws = helpers.workspace(alice)
    p = helpers.project(alice, ws, "Mobile App v2", description="d", priority="high", deadline="2030-01-31")
    assert p["key"] == "MAV" and p["status"] == "active" and p["priority"] == "high"  # initials of the name
    assert [m["user"]["id"] for m in p["members"]] == [alice.id]  # creator joins automatically

    got = alice.get(f"/workspaces/{ws['id']}/projects/{p['id']}").json()
    assert got["deadline"] == "2030-01-31"
    upd = alice.patch(f"/workspaces/{ws['id']}/projects/{p['id']}", {"status": "on_hold", "name": "Renamed"})
    assert upd.status_code == 200 and upd.json()["status"] == "on_hold" and upd.json()["name"] == "Renamed"
    assert alice.delete(f"/workspaces/{ws['id']}/projects/{p['id']}").status_code == 204
    assert alice.get(f"/workspaces/{ws['id']}/projects/{p['id']}").status_code == 404


def test_project_keys_are_unique_per_workspace(alice, helpers):
    ws = helpers.workspace(alice)
    a = helpers.project(alice, ws, "Web Platform")
    b = helpers.project(alice, ws, "Web Portal")
    assert a["key"] != b["key"]
    dup = alice.post(f"/workspaces/{ws['id']}/projects", {"name": "Other", "key": a["key"]})
    assert dup.status_code == 409
    assert alice.post(f"/workspaces/{ws['id']}/projects", {"name": "Other", "key": "1bad"}).status_code == 422


def test_project_validation(alice, helpers):
    ws = helpers.workspace(alice)
    base = f"/workspaces/{ws['id']}/projects"
    assert alice.post(base, {"name": "x"}).status_code == 422
    assert alice.post(base, {"name": "Valid", "status": "bogus"}).status_code == 422
    assert alice.post(base, {"name": "Valid", "deadline": "not-a-date"}).status_code == 422


def test_project_list_filter_search_pagination_with_counts(alice, helpers):
    ws = helpers.workspace(alice)
    for i in range(5):
        helpers.project(alice, ws, f"Project {i}")
    p = helpers.project(alice, ws, "Special", status="planning")
    helpers.task(alice, ws, p, "t1")
    helpers.task(alice, ws, p, "t2", status="done")

    base = f"/workspaces/{ws['id']}/projects"
    page = alice.get(base, params={"page": 1, "page_size": 4}).json()
    assert page["total"] == 6 and len(page["items"]) == 4 and page["page_size"] == 4
    assert len(alice.get(base, params={"page": 2, "page_size": 4}).json()["items"]) == 2
    assert alice.get(base, params={"status": "planning"}).json()["total"] == 1
    found = alice.get(base, params={"q": "speci"}).json()["items"]
    assert len(found) == 1 and (found[0]["total_tasks"], found[0]["done_tasks"]) == (2, 1)
    assert alice.get(base, params={"page_size": 1000}).status_code == 422


def test_members_can_create_projects_but_only_admin_or_creator_can_edit(alice, bob, mallory, helpers):
    ws = helpers.workspace(alice)
    helpers.add_member(alice, ws, bob, "member")
    helpers.add_member(alice, ws, mallory, "member")
    p = helpers.project(bob, ws, "Bob's project")
    url = f"/workspaces/{ws['id']}/projects/{p['id']}"
    assert mallory.patch(url, {"name": "Stolen"}).status_code == 403
    assert mallory.delete(url).status_code == 403
    assert bob.patch(url, {"name": "Mine"}).status_code == 200
    assert alice.patch(url, {"name": "Admin edit"}).status_code == 200  # owner may manage anything


def test_project_membership_management(alice, bob, helpers):
    ws = helpers.workspace(alice)
    helpers.add_member(alice, ws, bob)
    p = helpers.project(alice, ws)
    base = f"/workspaces/{ws['id']}/projects/{p['id']}/members"
    assert bob.post(base, {"user_id": bob.id}).status_code == 403  # members can't self-add
    r = alice.post(base, {"user_id": bob.id})
    assert r.status_code == 201 and len(r.json()["members"]) == 2
    assert alice.post(base, {"user_id": bob.id}).status_code == 409
    assert len(alice.delete(f"{base}/{bob.id}").json()["members"]) == 1
    assert alice.delete(f"{base}/{bob.id}").status_code == 404


def test_non_project_member_can_view_but_not_modify_tasks(alice, bob, helpers):
    ws = helpers.workspace(alice)
    helpers.add_member(alice, ws, bob)  # workspace member, not on the project
    p = helpers.project(alice, ws)
    t = helpers.task(alice, ws, p)
    assert bob.get(f"/tasks/{t['id']}").status_code == 200
    assert bob.get(f"/workspaces/{ws['id']}/projects/{p['id']}/board").status_code == 200
    assert bob.post(f"/workspaces/{ws['id']}/projects/{p['id']}/tasks", {"title": "x"}).status_code == 403
    assert bob.patch(f"/tasks/{t['id']}", {"title": "x"}).status_code == 403
    assert bob.post(f"/tasks/{t['id']}/comments", {"body": "hi"}).status_code == 403


def test_activity_feed_records_changes(alice, helpers):
    ws = helpers.workspace(alice)
    p = helpers.project(alice, ws, "Feed")
    t = helpers.task(alice, ws, p, "Ship it")
    alice.post(f"/tasks/{t['id']}/move", {"status": "in_progress"})
    feed = alice.get(f"/workspaces/{ws['id']}/projects/{p['id']}/activity").json()
    actions = [a["action"] for a in feed["items"]]
    assert {"project.created", "task.created", "task.moved"} <= set(actions)
    assert feed["items"][0]["actor"]["id"] == alice.id
    assert alice.get(f"/workspaces/{ws['id']}/activity").json()["total"] >= feed["total"]
