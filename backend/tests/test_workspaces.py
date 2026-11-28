from app.services import email


def test_create_and_list_workspaces(alice, bob, helpers):
    ws = helpers.workspace(alice, "My Team!")
    assert ws["slug"] == "my-team" and ws["my_role"] == "owner"
    second = helpers.workspace(alice, "My Team!")
    assert second["slug"] == "my-team-2"  # slug collision handled
    assert {w["id"] for w in alice.get("/workspaces").json()} == {ws["id"], second["id"]}
    assert bob.get("/workspaces").json() == []


def test_workspace_name_validation(alice):
    assert alice.post("/workspaces", {"name": "x"}).status_code == 422


def test_update_requires_admin(alice, bob, helpers):
    ws = helpers.workspace(alice)
    helpers.add_member(alice, ws, bob, "member")
    assert bob.patch(f"/workspaces/{ws['id']}", {"name": "Hacked"}).status_code == 403
    r = alice.patch(f"/workspaces/{ws['id']}", {"name": "Renamed", "description": "d"})
    assert r.status_code == 200 and r.json()["name"] == "Renamed"


def test_only_owner_can_delete_workspace(alice, bob, helpers):
    ws = helpers.workspace(alice)
    helpers.add_member(alice, ws, bob, "admin")
    assert bob.delete(f"/workspaces/{ws['id']}").status_code == 403
    assert alice.delete(f"/workspaces/{ws['id']}").status_code == 204
    assert alice.get(f"/workspaces/{ws['id']}").status_code == 404


def test_delete_workspace_cascades(alice, helpers):
    ws = helpers.workspace(alice)
    p = helpers.project(alice, ws)
    t = helpers.task(alice, ws, p)
    assert alice.delete(f"/workspaces/{ws['id']}").status_code == 204
    assert alice.get(f"/tasks/{t['id']}").status_code == 404


def test_invitation_flow_and_email(alice, bob, helpers):
    ws = helpers.workspace(alice)
    r = alice.post(f"/workspaces/{ws['id']}/invitations", {"email": bob.email, "role": "admin"})
    assert r.status_code == 201
    link = r.json()["invite_link"]
    assert email.OUTBOX[-1]["to"] == bob.email and link in email.OUTBOX[-1]["body"]
    token = link.rsplit("/", 1)[1]

    # duplicate pending invite
    assert alice.post(f"/workspaces/{ws['id']}/invitations", {"email": bob.email}).status_code == 409
    accepted = bob.post("/invitations/accept", {"token": token})
    assert accepted.status_code == 200 and accepted.json()["my_role"] == "admin"
    # single use
    assert bob.post("/invitations/accept", {"token": token}).status_code == 409
    members = {m["user"]["email"]: m["role"] for m in alice.get(f"/workspaces/{ws['id']}/members").json()}
    assert members[bob.email] == "admin"
    # already a member
    assert alice.post(f"/workspaces/{ws['id']}/invitations", {"email": bob.email}).status_code == 409


def test_invitation_bound_to_email(alice, bob, mallory, helpers):
    ws = helpers.workspace(alice)
    r = alice.post(f"/workspaces/{ws['id']}/invitations", {"email": bob.email})
    token = r.json()["invite_link"].rsplit("/", 1)[1]
    assert mallory.post("/invitations/accept", {"token": token}).status_code == 403
    assert mallory.get(f"/workspaces/{ws['id']}").status_code == 404
    assert bob.post("/invitations/accept", {"token": "nonsense"}).status_code == 404


def test_invitation_permissions(alice, bob, mallory, helpers):
    ws = helpers.workspace(alice)
    helpers.add_member(alice, ws, bob, "member")
    assert bob.post(f"/workspaces/{ws['id']}/invitations", {"email": "x@example.com"}).status_code == 403
    assert alice.post(f"/workspaces/{ws['id']}/invitations", {"email": "x@example.com", "role": "owner"}).status_code == 422
    assert bob.get(f"/workspaces/{ws['id']}/invitations").status_code == 403


def test_admin_cannot_invite_admins_but_owner_can(alice, bob, helpers):
    ws = helpers.workspace(alice)
    helpers.add_member(alice, ws, bob, "admin")
    assert bob.post(f"/workspaces/{ws['id']}/invitations", {"email": "x@example.com", "role": "admin"}).status_code == 403
    assert bob.post(f"/workspaces/{ws['id']}/invitations", {"email": "x@example.com", "role": "member"}).status_code == 201


def test_expired_invitation_rejected(alice, bob, helpers):
    from datetime import timedelta

    from sqlalchemy import update

    from app.db.base import utcnow
    from app.db.session import get_sessionmaker
    from app.models import Invitation

    ws = helpers.workspace(alice)
    token = alice.post(f"/workspaces/{ws['id']}/invitations", {"email": bob.email}).json()["invite_link"].rsplit("/", 1)[1]
    db = get_sessionmaker()()
    db.execute(update(Invitation).values(expires_at=utcnow() - timedelta(days=1)))
    db.commit()
    db.close()
    assert bob.post("/invitations/accept", {"token": token}).status_code == 422


def test_role_changes_and_removal(alice, bob, mallory, helpers):
    ws = helpers.workspace(alice)
    helpers.add_member(alice, ws, bob, "member")
    helpers.add_member(alice, ws, mallory, "member")
    members = {m["user"]["email"]: m for m in alice.get(f"/workspaces/{ws['id']}/members").json()}
    bob_m, mal_m, alice_m = members[bob.email], members[mallory.email], members[alice.email]

    assert bob.patch(f"/workspaces/{ws['id']}/members/{mal_m['id']}", {"role": "admin"}).status_code == 403
    assert alice.patch(f"/workspaces/{ws['id']}/members/{bob_m['id']}", {"role": "admin"}).json()["role"] == "admin"
    assert alice.patch(f"/workspaces/{ws['id']}/members/{alice_m['id']}", {"role": "member"}).status_code == 403
    assert alice.patch(f"/workspaces/{ws['id']}/members/{bob_m['id']}", {"role": "owner"}).status_code == 422

    # admin may remove members, not the owner
    assert bob.delete(f"/workspaces/{ws['id']}/members/{alice_m['id']}").status_code == 403
    assert bob.delete(f"/workspaces/{ws['id']}/members/{mal_m['id']}").status_code == 204
    assert mallory.get(f"/workspaces/{ws['id']}").status_code == 404  # access gone immediately


def test_member_can_leave_but_not_remove_others(alice, bob, mallory, helpers):
    ws = helpers.workspace(alice)
    helpers.add_member(alice, ws, bob, "member")
    helpers.add_member(alice, ws, mallory, "member")
    members = {m["user"]["email"]: m for m in alice.get(f"/workspaces/{ws['id']}/members").json()}
    assert bob.delete(f"/workspaces/{ws['id']}/members/{members[mallory.email]['id']}").status_code == 403
    assert bob.delete(f"/workspaces/{ws['id']}/members/{members[bob.email]['id']}").status_code == 204


def test_labels(alice, bob, helpers):
    ws = helpers.workspace(alice)
    helpers.add_member(alice, ws, bob)
    r = bob.post(f"/workspaces/{ws['id']}/labels", {"name": "bug", "color": "#ff0000"})
    assert r.status_code == 201
    assert bob.post(f"/workspaces/{ws['id']}/labels", {"name": "BUG"}).status_code == 409
    assert bob.post(f"/workspaces/{ws['id']}/labels", {"name": "x", "color": "red"}).status_code == 422
    assert len(alice.get(f"/workspaces/{ws['id']}/labels").json()) == 1
