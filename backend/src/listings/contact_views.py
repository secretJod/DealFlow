"""GET /api/listings/<id>/contact/ (#110, ADR 0003 §6).

Phone and WhatsApp numbers are never in listing payloads. A logged-in buyer
reveals them here, rate-limited per user, and only when the seller consented.
"""
import os

from django.shortcuts import get_object_or_404
from rest_framework import permissions
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from .models import Listing


class ContactRevealThrottle(UserRateThrottle):
    scope = "listing_contact"

    def get_rate(self):
        return os.getenv("CONTACT_REVEAL_RATE", "10/hour")


class ListingContactView(APIView):
    permission_classes = (permissions.IsAuthenticated,)
    throttle_classes = (ContactRevealThrottle,)

    def get(self, request, pk):
        listing = get_object_or_404(Listing, pk=pk, status=Listing.Status.PUBLISHED)
        whatsapp = listing.whatsapp or listing.phone  # ADR 0003: optional when same as phone
        if not listing.contact_consent or not (listing.phone or whatsapp):
            # 404, not 403: don't reveal whether a hidden number exists.
            return Response({"error": {"code": "not_found", "message": "This seller hasn't shared a number."}},
                            status=404)
        resp = Response({
            "phone": listing.phone or None,
            "whatsapp": whatsapp or None,
            "whatsapp_url": f"https://wa.me/{whatsapp.lstrip('+')}" if whatsapp else None,
        })
        resp["Cache-Control"] = "private, no-store"
        return resp
