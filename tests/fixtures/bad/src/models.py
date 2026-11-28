# Synthetic example. JSON column mutated in place without flag_modified.
from sqlalchemy import Column, JSON


def mark_done(conversation, db):
    conversation.conversation_metadata.update({"summary_status": "completed"})
    db.commit()
