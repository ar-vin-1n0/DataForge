"""Keep original bytes private and commit them with the import in PostgreSQL."""

from app.models.upload import Upload


def save(db, dataset_id, actor, filename, source, content, count):
    upload = Upload(
        dataset_id=dataset_id,
        created_by=actor,
        filename=filename,
        source=source,
        content=content,
        row_count=count,
    )
    db.add(upload)
    return upload
