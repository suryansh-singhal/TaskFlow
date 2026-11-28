import pytest
from starlette.websockets import WebSocketDisconnect


def _connect(client, token):
    ws = client.websocket_connect("/api/v1/ws")
    conn = ws.__enter__()
    conn.send_json({"type": "auth", "token": token})
    return ws, conn


def test_rejects_bad_token(client):
    with client.websocket_connect("/api/v1/ws") as ws:
        ws.send_json({"type": "auth", "token": "garbage"})
        with pytest.raises(WebSocketDisconnect) as exc:
            ws.receive_json()
        assert exc.value.code == 4401


def test_rejects_first_message_that_is_not_auth(client):
    with client.websocket_connect("/api/v1/ws") as ws:
        ws.send_json({"type": "subscribe", "project_id": "x"})
        with pytest.raises(WebSocketDisconnect) as exc:
            ws.receive_json()
        assert exc.value.code == 4401


def test_live_board_updates_reach_other_members(client, alice, bob, helpers):
    ws_ = helpers.workspace(alice)
    helpers.add_member(alice, ws_, bob)
    project = helpers.project(alice, ws_)

    with client.websocket_connect("/api/v1/ws") as sock:
        sock.send_json({"type": "auth", "token": bob.tokens["access_token"]})
        assert sock.receive_json() == {"type": "auth.ok"}
        sock.send_json({"type": "subscribe", "project_id": project["id"]})
        sub = sock.receive_json()
        assert sub["type"] == "subscribed" and bob.id in sub["presence"]
        assert sock.receive_json()["type"] == "presence.update"

        task = helpers.task(alice, ws_, project, "Live!")
        event = sock.receive_json()
        assert event["type"] == "task.created"
        assert event["data"]["task_id"] == task["id"] and event["data"]["actor_id"] == alice.id

        alice.post(f"/tasks/{task['id']}/move", {"status": "done"})
        assert sock.receive_json()["type"] == "task.moved"


def test_assignment_notification_is_pushed_to_user_room(client, alice, bob, helpers):
    ws_ = helpers.workspace(alice)
    helpers.add_member(alice, ws_, bob)
    project = helpers.project(alice, ws_)
    alice.post(f"/workspaces/{ws_['id']}/projects/{project['id']}/members", {"user_id": bob.id})
    with client.websocket_connect("/api/v1/ws") as sock:
        sock.send_json({"type": "auth", "token": bob.tokens["access_token"]})
        assert sock.receive_json()["type"] == "auth.ok"
        helpers.task(alice, ws_, project, "For bob", assignee_id=bob.id)
        assert sock.receive_json()["type"] == "notification.new"


def test_cannot_subscribe_to_a_foreign_project(client, alice, mallory, helpers):
    ws_ = helpers.workspace(alice)
    project = helpers.project(alice, ws_)
    with client.websocket_connect("/api/v1/ws") as sock:
        sock.send_json({"type": "auth", "token": mallory.tokens["access_token"]})
        assert sock.receive_json()["type"] == "auth.ok"
        sock.send_json({"type": "subscribe", "project_id": project["id"]})
        assert sock.receive_json() == {"type": "error", "message": "Project not found"}
        helpers.task(alice, ws_, project, "secret")
        sock.send_json({"type": "ping"})
        assert sock.receive_json() == {"type": "pong"}  # nothing leaked in between


def test_events_are_not_sent_when_the_request_fails(client, alice, helpers):
    ws_ = helpers.workspace(alice)
    project = helpers.project(alice, ws_)
    with client.websocket_connect("/api/v1/ws") as sock:
        sock.send_json({"type": "auth", "token": alice.tokens["access_token"]})
        sock.receive_json()
        sock.send_json({"type": "subscribe", "project_id": project["id"]})
        sock.receive_json()
        sock.receive_json()  # own presence update
        bad = alice.post(f"/workspaces/{ws_['id']}/projects/{project['id']}/tasks", {"title": ""})
        assert bad.status_code == 422
        sock.send_json({"type": "ping"})
        assert sock.receive_json() == {"type": "pong"}
