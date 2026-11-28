import io

import pytest

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


@pytest.fixture
def env(alice, bob, mallory, helpers):
    ws = helpers.workspace(alice)
    helpers.add_member(alice, ws, bob)
    helpers.add_member(alice, ws, mallory)
    p = helpers.project(alice, ws)
    alice.post(f"/workspaces/{ws['id']}/projects/{p['id']}/members", {"user_id": bob.id})
    t = helpers.task(alice, ws, p, "Discuss me", assignee_id=bob.id)
    return {"ws": ws, "p": p, "t": t}


def test_comments_with_threads(alice, bob, env):
    tid = env["t"]["id"]
    c = alice.post(f"/tasks/{tid}/comments", {"body": "  First!  "})
    assert c.status_code == 201 and c.json()["body"] == "First!" and c.json()["author"]["id"] == alice.id
    reply = bob.post(f"/tasks/{tid}/comments", {"body": "Reply", "parent_id": c.json()["id"]})
    assert reply.status_code == 201 and reply.json()["parent_id"] == c.json()["id"]
    # threads are one level deep
    assert alice.post(f"/tasks/{tid}/comments", {"body": "x", "parent_id": reply.json()["id"]}).status_code == 422
    assert alice.post(f"/tasks/{tid}/comments", {"body": "x", "parent_id": "00000000-0000-0000-0000-000000000000"}).status_code == 404
    assert [x["body"] for x in alice.get(f"/tasks/{tid}/comments").json()] == ["First!", "Reply"]
    assert alice.get(f"/tasks/{tid}").json()["comment_count"] == 2
    assert alice.post(f"/tasks/{tid}/comments", {"body": ""}).status_code == 422
    assert alice.post(f"/tasks/{tid}/comments", {"body": "x" * 5001}).status_code == 422


def test_comment_edit_and_delete_permissions(alice, bob, env, make_actor):
    tid = env["t"]["id"]
    c = bob.post(f"/tasks/{tid}/comments", {"body": "mine"}).json()
    assert alice.patch(f"/tasks/{tid}/comments/{c['id']}", {"body": "edited by admin"}).status_code == 403
    assert bob.patch(f"/tasks/{tid}/comments/{c['id']}", {"body": "edited"}).json()["body"] == "edited"
    assert alice.delete(f"/tasks/{tid}/comments/{c['id']}").status_code == 204  # admins may moderate
    c2 = alice.post(f"/tasks/{tid}/comments", {"body": "alice's"}).json()
    assert bob.delete(f"/tasks/{tid}/comments/{c2['id']}").status_code == 403


def test_comment_notifications_and_mentions(alice, bob, env):
    tid = env["t"]["id"]
    alice.post(f"/tasks/{tid}/comments", {"body": "plain comment"})
    notes = bob.get("/notifications").json()["items"]
    assert any(n["type"] == "comment" and n["task_id"] == tid for n in notes)

    handle = bob.email.split("@")[0]
    alice.post(f"/tasks/{tid}/comments", {"body": f"hey @{handle} please check"})
    types = [n["type"] for n in bob.get("/notifications").json()["items"] if n["task_id"] == tid]
    assert types.count("mention") == 1
    assert types.count("comment") == 1  # mentioned user gets the mention, not a duplicate comment alert
    # authors are not notified about their own comments
    assert not any(n["type"] == "comment" for n in alice.get("/notifications").json()["items"])


def test_notification_center(alice, bob, env):
    tid = env["t"]["id"]
    alice.post(f"/tasks/{tid}/comments", {"body": "ping"})
    assert bob.get("/notifications/unread-count").json()["count"] >= 1
    first = bob.get("/notifications", params={"unread_only": "true"}).json()["items"][0]
    assert bob.post(f"/notifications/{first['id']}/read").json()["is_read"] is True
    # other users can't touch it
    assert alice.post(f"/notifications/{first['id']}/read").status_code == 404
    bob.post("/notifications/read-all")
    assert bob.get("/notifications/unread-count").json()["count"] == 0
    assert bob.get("/notifications", params={"unread_only": "true"}).json()["total"] == 0


def test_attachment_upload_download_delete(alice, bob, env):
    tid = env["t"]["id"]
    up = alice.post(f"/tasks/{tid}/attachments", files={"file": ("../../etc/passwd.png", io.BytesIO(PNG), "image/png")})
    assert up.status_code == 201
    att = up.json()
    assert att["size_bytes"] == len(PNG) and "/" not in att["filename"] and ".." not in att["filename"].replace("passwd.png", "")
    dl = bob.get(f"/tasks/{tid}/attachments/{att['id']}/download")
    assert dl.status_code == 200 and dl.content == PNG
    assert dl.headers["content-disposition"].startswith("attachment")
    assert dl.headers["x-content-type-options"] == "nosniff"
    assert len(alice.get(f"/tasks/{tid}/attachments").json()) == 1
    assert bob.delete(f"/tasks/{tid}/attachments/{att['id']}").status_code == 403  # not uploader/admin
    assert alice.delete(f"/tasks/{tid}/attachments/{att['id']}").status_code == 204
    assert alice.get(f"/tasks/{tid}/attachments/{att['id']}/download").status_code == 404


@pytest.mark.parametrize(
    "name,content,ctype",
    [
        ("evil.exe", b"MZ\x90\x00", "application/x-msdownload"),
        ("page.html", b"<script>alert(1)</script>", "text/html"),
        ("fake.png", b"<html>not a png</html>", "image/png"),  # content does not match declared type
        ("fake.pdf", b"hello", "application/pdf"),
        ("empty.txt", b"", "text/plain"),
        ("bin.txt", b"\xff\xfe\x00\x80", "text/plain"),
    ],
)
def test_attachment_rejects_unsafe_files(alice, env, name, content, ctype):
    r = alice.post(f"/tasks/{env['t']['id']}/attachments", files={"file": (name, io.BytesIO(content), ctype)})
    assert r.status_code == 422, r.text


def test_attachment_size_limit(alice, env, settings):
    settings.max_upload_bytes = 1024
    ok = alice.post(f"/tasks/{env['t']['id']}/attachments", files={"file": ("a.txt", io.BytesIO(b"a" * 1024), "text/plain")})
    too_big = alice.post(f"/tasks/{env['t']['id']}/attachments", files={"file": ("b.txt", io.BytesIO(b"a" * 1025), "text/plain")})
    assert ok.status_code == 201 and too_big.status_code == 422


def test_non_project_member_cannot_upload(mallory, env):
    r = mallory.post(f"/tasks/{env['t']['id']}/attachments", files={"file": ("a.png", io.BytesIO(PNG), "image/png")})
    assert r.status_code == 403
