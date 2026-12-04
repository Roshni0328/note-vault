from datetime import datetime
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.core.security import create_access_token
from app.models import Note


def register_user(client: TestClient, email: str) -> dict[str, str]:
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


def create_note(
    client: TestClient,
    headers: dict[str, str],
    title: str = "Test Note",
) -> dict[str, Any]:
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


def test_soft_delete_note(client: TestClient) -> None:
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


def test_restore_note(client: TestClient) -> None:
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
    assert response.status_code == 200
    assert len(response.json()) == 1

    response = client.get("/notes/trash", headers=headers)
    assert response.json() == []


def test_restore_active_note_returns_409(client: TestClient) -> None:
    headers = register_user(client, "user3@example.com")
    note = create_note(client, headers)

    response = client.post(
        f"/notes/{note['id']}/restore",
        headers=headers,
    )
    assert response.status_code == 409


def test_permanent_delete_trashed_note(
    client: TestClient,
    test_session_factory: sessionmaker[Session],
) -> None:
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

    # Verify that the row has actually been removed from the database.
    with test_session_factory() as db:
        deleted_note = db.get(Note, note["id"])
        assert deleted_note is None


def test_permanent_delete_active_note_returns_409(
    client: TestClient,
) -> None:
    headers = register_user(client, "user5@example.com")
    note = create_note(client, headers)

    response = client.delete(
        f"/notes/{note['id']}/permanent",
        headers=headers,
    )
    assert response.status_code == 409


def test_user_cannot_access_another_users_note(
    client: TestClient,
) -> None:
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


def test_deleted_note_cannot_be_updated(client: TestClient) -> None:
    headers = register_user(client, "user8@example.com")
    note = create_note(client, headers)

    client.delete(f"/notes/{note['id']}", headers=headers)

    response = client.patch(
        f"/notes/{note['id']}",
        headers=headers,
        json={"title": "Updated title"},
    )
    assert response.status_code == 404


def test_already_deleted_note_returns_404(client: TestClient) -> None:
    headers = register_user(client, "user9@example.com")
    note = create_note(client, headers)

    client.delete(f"/notes/{note['id']}", headers=headers)

    response = client.delete(
        f"/notes/{note['id']}",
        headers=headers,
    )
    assert response.status_code == 404


def test_user_cannot_access_another_users_trashed_note(
    client: TestClient,
) -> None:
    user_a_headers = register_user(client, "user10@example.com")
    user_b_headers = register_user(client, "user11@example.com")
    note = create_note(client, user_a_headers)

    response = client.delete(
        f"/notes/{note['id']}",
        headers=user_a_headers,
    )
    assert response.status_code == 204

    response = client.get("/notes/trash", headers=user_b_headers)
    assert response.status_code == 200
    assert response.json() == []

    response = client.post(
        f"/notes/{note['id']}/restore",
        headers=user_b_headers,
    )
    assert response.status_code == 404

    response = client.delete(
        f"/notes/{note['id']}/permanent",
        headers=user_b_headers,
    )
    assert response.status_code == 404

    response = client.get("/notes/trash", headers=user_a_headers)
    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["id"] == note["id"]


def test_bulk_delete_trash(client: TestClient) -> None:
    user_a_headers = register_user(client, "user12@example.com")
    user_b_headers = register_user(client, "user13@example.com")

    trashed_note_1 = create_note(
        client, user_a_headers, "Trashed Note 1"
    )
    trashed_note_2 = create_note(
        client, user_a_headers, "Trashed Note 2"
    )
    active_note = create_note(
        client, user_a_headers, "Active Note"
    )
    user_b_note = create_note(
        client, user_b_headers, "User B Note"
    )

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

    response = client.delete("/notes/trash", headers=user_a_headers)
    assert response.status_code == 204

    response = client.get("/notes/trash", headers=user_a_headers)
    assert response.status_code == 200
    assert response.json() == []

    response = client.get("/notes", headers=user_a_headers)
    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["id"] == active_note["id"]

    response = client.get("/notes/trash", headers=user_b_headers)
    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["id"] == user_b_note["id"]

    for note in [trashed_note_1, trashed_note_2]:
        response = client.get(
            f"/notes/{note['id']}",
            headers=user_a_headers,
        )
        assert response.status_code == 404


def test_trash_is_ordered_newest_first(
    client: TestClient,
    test_session_factory: sessionmaker[Session],
) -> None:
    headers = register_user(client, "user14@example.com")

    older_note = create_note(client, headers, "Older deletion")
    newer_note = create_note(client, headers, "Newer deletion")

    client.delete(
        f"/notes/{older_note['id']}",
        headers=headers,
    )
    client.delete(
        f"/notes/{newer_note['id']}",
        headers=headers,
    )

    # Set deterministic timestamps so the ordering assertion is reliable.
    with test_session_factory() as db:
        older_db_note = db.get(Note, older_note["id"])
        newer_db_note = db.get(Note, newer_note["id"])

        assert older_db_note is not None
        assert newer_db_note is not None

        older_db_note.deleted_at = datetime(2026, 12, 1, 10, 0, 0)
        newer_db_note.deleted_at = datetime(2026, 12, 2, 10, 0, 0)
        db.commit()

    response = client.get("/notes/trash", headers=headers)

    assert response.status_code == 200
    returned_ids = [item["id"] for item in response.json()]

    assert returned_ids == [newer_note["id"], older_note["id"]]