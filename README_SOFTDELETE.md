# Soft Delete Implementation

## Overview

Notes are soft-deleted instead of immediately removed from the database. The nullable `deleted_at` column determines their status:

- `NULL`: Active note.
- Timestamp: Trashed note.

The column is indexed, and its migration supports upgrade and downgrade operations.

## API Behaviour

| Method | Endpoint | Behaviour |
|---|---|---|
| GET | `/notes` | Lists active notes |
| GET | `/notes/{note_id}` | Retrieves an active note |
| PATCH | `/notes/{note_id}` | Updates an active note |
| DELETE | `/notes/{note_id}` | Soft-deletes a note |
| GET | `/notes/trash` | Lists trashed notes, newest deletion first |
| POST | `/notes/{note_id}/restore` | Restores a trashed note |
| DELETE | `/notes/{note_id}/permanent` | Permanently deletes a trashed note |
| DELETE | /notes/trash | Permanently deletes all trashed notes belonging to the current user |

Soft deletion records the current UTC timestamp. Restoring a note sets `deleted_at` to `NULL`.

## Relationship Leak Points

The `Note` model has ORM relationships through `User.notes` and `Tag.notes`.

These relationships can return soft-deleted notes because soft deletion does not remove database rows, and the relationships do not automatically filter on `deleted_at`.

In this implementation, the note service uses explicit SQLAlchemy queries with `deleted_at IS NULL` for active-note listing and uses an ownership-aware lookup helper for individual active-note retrieval and updates. The trash endpoint uses a separate query for deleted notes.

The API endpoints therefore do not rely on unfiltered `User.notes` or `Tag.notes` collections to retrieve notes. Any future code accessing these relationships directly must apply the appropriate deletion filter.

## Error Handling and Ownership

- 404: Note is missing, belongs to another user, or is deleted when an active note is requested.
- 409: Attempt to restore an active note or permanently delete an active note.
- 204: Successful soft deletion or permanent deletion.

All note operations enforce user ownership, including trash, restore, and permanent deletion.

## Testing

The pytest suite uses a separate temporary SQLite database with foreign-key enforcement enabled.

Tests cover soft deletion, trash listing, restoration, permanent deletion, invalid operations, ownership checks, and attempts to delete or update notes that are already in the trash, as well as bulk deletion of trash while preserving active notes and other users' trash.