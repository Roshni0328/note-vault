from app.core.security import create_access_token


def register_user(client, email):
    response = client.post(
        "/auth/register",
        json={
            "email": email,
            "name": "Test User",
            "password": "password123",
        },
    )
    assert response.status_code == 201

    user_id = response.json()["id"]
    token = create_access_token(user_id)

    return {"Authorization": f"Bearer {token}"}


def create_note(client, headers, title="Test Note"):
    response = client.post(
        "/notes",
        headers=headers,
        json={
            "title": title,
            "content": "Test content",
            "is_pinned": False,
        },
    )
    assert response.status_code == 201
    return response.json()


def test_soft_delete_note(client):
    headers = register_user(client, "user1@example.com")
    note = create_note(client, headers)

    response = client.delete(f"/notes/{note['id']}", headers=headers)
    assert response.status_code == 204

    response = client.get("/notes", headers=headers)
    assert response.status_code == 200
    assert response.json() == []

    response = client.get("/notes/trash", headers=headers)
    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["id"] == note["id"]
    assert response.json()[0]["deleted_at"] is not None

    response = client.get(f"/notes/{note['id']}", headers=headers)
    assert response.status_code == 404


def test_restore_note(client):
    headers = register_user(client, "user2@example.com")
    note = create_note(client, headers)

    client.delete(f"/notes/{note['id']}", headers=headers)

    response = client.post(
        f"/notes/{note['id']}/restore",
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json()["id"] == note["id"]

    response = client.get("/notes", headers=headers)
    assert len(response.json()) == 1

    response = client.get("/notes/trash", headers=headers)
    assert response.json() == []


def test_restore_active_note_returns_409(client):
    headers = register_user(client, "user3@example.com")
    note = create_note(client, headers)

    response = client.post(
        f"/notes/{note['id']}/restore",
        headers=headers,
    )
    assert response.status_code == 409


def test_permanent_delete_trashed_note(client):
    headers = register_user(client, "user4@example.com")
    note = create_note(client, headers)

    client.delete(f"/notes/{note['id']}", headers=headers)

    response = client.delete(
        f"/notes/{note['id']}/permanent",
        headers=headers,
    )
    assert response.status_code == 204

    response = client.get("/notes/trash", headers=headers)
    assert response.json() == []

    response = client.get(f"/notes/{note['id']}", headers=headers)
    assert response.status_code == 404


def test_permanent_delete_active_note_returns_409(client):
    headers = register_user(client, "user5@example.com")
    note = create_note(client, headers)

    response = client.delete(
        f"/notes/{note['id']}/permanent",
        headers=headers,
    )
    assert response.status_code == 409


def test_user_cannot_access_another_users_note(client):
    user1_headers = register_user(client, "user6@example.com")
    user2_headers = register_user(client, "user7@example.com")

    note = create_note(client, user1_headers)

    response = client.get(
        f"/notes/{note['id']}",
        headers=user2_headers,
    )
    assert response.status_code == 404

    response = client.delete(
        f"/notes/{note['id']}",
        headers=user2_headers,
    )
    assert response.status_code == 404


def test_deleted_note_cannot_be_updated(client):
    headers = register_user(client, "user8@example.com")
    note = create_note(client, headers)

    client.delete(f"/notes/{note['id']}", headers=headers)

    response = client.patch(
        f"/notes/{note['id']}",
        headers=headers,
        json={"title": "Updated title"},
    )
    assert response.status_code == 404


def test_already_deleted_note_returns_404(client):
    headers = register_user(client, "user9@example.com")
    note = create_note(client, headers)

    client.delete(f"/notes/{note['id']}", headers=headers)

    response = client.delete(
        f"/notes/{note['id']}",
        headers=headers,
    )
    assert response.status_code == 404
def test_user_cannot_access_another_users_trashed_note(client):
    user_a_headers = register_user(client, "user10@example.com")
    user_b_headers = register_user(client, "user11@example.com")

    # User A creates and soft-deletes a note.
    note = create_note(client, user_a_headers)

    response = client.delete(
        f"/notes/{note['id']}",
        headers=user_a_headers,
    )
    assert response.status_code == 204

    # User B must not see User A's trashed note.
    response = client.get("/notes/trash", headers=user_b_headers)
    assert response.status_code == 200
    assert response.json() == []

    # User B must not be able to restore User A's note.
    response = client.post(
        f"/notes/{note['id']}/restore",
        headers=user_b_headers,
    )
    assert response.status_code == 404

    # User B must not be able to permanently delete User A's note.
    response = client.delete(
        f"/notes/{note['id']}/permanent",
        headers=user_b_headers,
    )
    assert response.status_code == 404

    # User A's note must still exist in User A's trash.
    response = client.get("/notes/trash", headers=user_a_headers)
    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["id"] == note["id"]
def test_bulk_delete_trash(client):
    user_a_headers = register_user(client, "user12@example.com")
    user_b_headers = register_user(client, "user13@example.com")

    # User A creates two notes and User B creates one note.
    trashed_note_1 = create_note(client, user_a_headers, "Trashed Note 1")
    trashed_note_2 = create_note(client, user_a_headers, "Trashed Note 2")
    active_note = create_note(client, user_a_headers, "Active Note")
    user_b_note = create_note(client, user_b_headers, "User B Note")

    # Move two of User A's notes and User B's note to trash.
    client.delete(
        f"/notes/{trashed_note_1['id']}",
        headers=user_a_headers,
    )
    client.delete(
        f"/notes/{trashed_note_2['id']}",
        headers=user_a_headers,
    )
    client.delete(
        f"/notes/{user_b_note['id']}",
        headers=user_b_headers,
    )

    # User A permanently deletes all notes in their trash.
    response = client.delete("/notes/trash", headers=user_a_headers)
    assert response.status_code == 204

    # User A's trash should now be empty.
    response = client.get("/notes/trash", headers=user_a_headers)
    assert response.status_code == 200
    assert response.json() == []

    # User A's active note must remain untouched.
    response = client.get("/notes", headers=user_a_headers)
    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["id"] == active_note["id"]

    # User B's trashed note must remain untouched.
    response = client.get("/notes/trash", headers=user_b_headers)
    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["id"] == user_b_note["id"]

    # The two permanently deleted notes must no longer be accessible.
    for note in [trashed_note_1, trashed_note_2]:
        response = client.get(
            f"/notes/{note['id']}",
            headers=user_a_headers,
        )
        assert response.status_code == 404