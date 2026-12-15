from .models import Actor

TICKET_DELETE_OWNER_TELEGRAM_ID = 8989453853


def can_inspect_drafts(actor: Actor) -> bool:
    return actor.active and actor.telegram_user_id == TICKET_DELETE_OWNER_TELEGRAM_ID


def can_delete_tickets(actor: Actor) -> bool:
    return actor.active and actor.telegram_user_id == TICKET_DELETE_OWNER_TELEGRAM_ID
