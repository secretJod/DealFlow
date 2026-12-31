from django.http import Http404
from rest_framework import permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Conversation
from .services import ConversationNotFound, get_or_create_conversation, hydrate_cards, preview


class ConversationListView(APIView):
    """GET /api/conversations/: the caller's conversations, newest first."""
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        conversations = (
            Conversation.objects.filter(user=request.user, messages__isnull=False)
            .distinct().order_by("-updated_at").prefetch_related("messages")
        )
        data = []
        for c in conversations:
            last = list(c.messages.all())[-1]
            data.append({"id": str(c.id), "title": c.title, "updated_at": c.updated_at,
                         "last_message": preview(last.content)})
        return Response(data)


class ConversationMessagesView(APIView):
    """GET /api/conversations/<id>/messages/: oldest first; 404 if not the caller's."""
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, conversation_id):
        try:
            conversation = get_or_create_conversation(request.user, conversation_id)
        except ConversationNotFound:
            raise Http404
        data = [
            {"id": m.id, "role": m.role, "content": m.content,
             "listings": hydrate_cards(m.cited_listing_ids, request) if m.cited_listing_ids else [],
             "created_at": m.created_at}
            for m in conversation.messages.all()
        ]
        return Response(data)
