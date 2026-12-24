"""Helpers used by AIChatView (ADR 0002 steps 1 and 6) and the conversation APIs."""
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from src.listings.models import Listing

from .models import Conversation, Message

HISTORY_TURNS = 10  # messages sent to the AI service as `history`
TITLE_LENGTH = 60
PREVIEW_LENGTH = 80


class ConversationNotFound(Exception):
    """Unknown id, or a conversation that belongs to another user (-> 404)."""


def _shorten(text, length):
    text = " ".join((text or "").split())
    return text if len(text) <= length else text[: length - 1].rstrip() + "…"


def get_or_create_conversation(user, conversation_id=None):
    """Load the user's conversation, or start a new one when no id is given.

    Another user's id raises ConversationNotFound: we never reveal it exists.
    """
    if not conversation_id:
        return Conversation.objects.create(user=user)
    try:
        return Conversation.objects.get(pk=conversation_id, user=user)
    except (Conversation.DoesNotExist, ValidationError, ValueError, TypeError) as exc:  # malformed UUID too
        raise ConversationNotFound(str(conversation_id)) from exc


def history_for(conversation, turns=HISTORY_TURNS):
    """Last `turns` messages, oldest first, as [{role, content}] for /v2/chat."""
    recent = list(conversation.messages.order_by("-created_at", "-id")[:turns])
    return [{"role": m.role, "content": m.content} for m in reversed(recent)]


@transaction.atomic
def record_turn(conversation, user_message, reply, *, intent="", cited_listing_ids=(),
                prompt_tokens=None, completion_tokens=None, summary=None):
    """Persist one user + assistant exchange (ADR 0002 step 6)."""
    user_msg = Message.objects.create(conversation=conversation, role=Message.Role.USER,
                                      content=user_message, tokens=prompt_tokens)
    assistant_msg = Message.objects.create(
        conversation=conversation, role=Message.Role.ASSISTANT, content=reply, intent=intent or "",
        tokens=completion_tokens, cited_listing_ids=[int(i) for i in cited_listing_ids],
    )
    if not conversation.title:
        conversation.title = _shorten(user_message, TITLE_LENGTH)
    if summary is not None:
        conversation.summary = summary
    conversation.updated_at = timezone.now()
    conversation.save(update_fields=["title", "summary", "updated_at"])
    return user_msg, assistant_msg


def listing_card(listing, request=None):
    image_url = None
    if listing.image:
        url = listing.image.url
        image_url = request.build_absolute_uri(url) if request and not url.startswith("http") else url
    return {"id": listing.id, "title": listing.title, "price": str(listing.price),
            "image_url": image_url, "location": listing.location, "category": listing.category}


def hydrate_cards(listing_ids, request=None):
    """Cards for cited ids, in citation order; deleted/unknown ids are dropped."""
    ids = [int(i) for i in listing_ids]
    found = Listing.objects.filter(status=Listing.Status.PUBLISHED).in_bulk(ids)
    seen, cards = set(), []
    for i in ids:
        if i in found and i not in seen:
            seen.add(i)
            cards.append(listing_card(found[i], request))
    return cards


def preview(text):
    return _shorten(text, PREVIEW_LENGTH)
