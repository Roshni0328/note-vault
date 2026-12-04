# Soft Delete for Notes

## Design

Notes are soft-deleted using a nullable `deleted_at` column. A `NULL` value means the note is active; a UTC timestamp means it is in the trash. The column is indexed and added through an Alembic migration with upgrade and downgrade operations.

The service layer handles deletion, restoration, permanent deletion, ownership checks and filtering. Active-note queries exclude deleted notes. The trash endpoint returns only the authenticated user's deleted notes, ordered by `deleted_at` descending. Restoring a note sets `deleted_at` to `NULL`.

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| DELETE | `/notes/{note_id}` | Move a note to trash |
| GET | `/notes` | List active notes |
| GET | `/notes/trash` | List trashed notes |
| DELETE | `/notes/trash` | Permanently delete the user's trash |
| POST | `/notes/{note_id}/restore` | Restore a trashed note |
| DELETE | `/notes/{note_id}/permanent` | Permanently delete a trashed note |

Existing GET and PATCH endpoints only operate on active notes. All operations enforce user ownership. Invalid operations return the required 404 or 409 status codes.

## Relationship Considerations

`User.notes` and `Tag.notes` are ORM relationships that do not automatically filter out soft-deleted notes. Directly accessing these collections can therefore expose trashed notes. The note API uses explicit, ownership-scoped service queries with active-note filters instead of relying on these unfiltered relationship collections.

## Testing

Tests use a separate in-memory SQLite database with foreign-key enforcement enabled. The test suite covers soft deletion, trash ordering, restoration, individual and bulk permanent deletion, database removal, ownership and invalid operations.