from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from .phones import normalize_indian_phone


class SellerFieldsMixin(serializers.Serializer):
    """Phase 2A (#110): numbers are write-only (buyers use /contact/), the
    flags tell the UI which buttons to show, price must be > 0, and status is
    changed only by the draft publish endpoint."""

    phone = serializers.CharField(write_only=True, required=False, allow_blank=True, max_length=20)
    whatsapp = serializers.CharField(write_only=True, required=False, allow_blank=True, max_length=20)
    status = serializers.CharField(read_only=True)
    has_phone = serializers.SerializerMethodField()
    has_whatsapp = serializers.SerializerMethodField()
    has_contact = serializers.SerializerMethodField()

    def get_has_phone(self, obj):
        return bool(obj.contact_consent and obj.phone)

    def get_has_whatsapp(self, obj):
        # WhatsApp falls back to the phone number (ADR 0003).
        return bool(obj.contact_consent and (obj.whatsapp or obj.phone))

    def get_has_contact(self, obj):
        return self.get_has_phone(obj) or self.get_has_whatsapp(obj)

    def _phone(self, value):
        try:
            return normalize_indian_phone(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages[0])

    def validate_phone(self, value):
        return self._phone(value)

    def validate_whatsapp(self, value):
        return self._phone(value)

    def validate_price(self, value):
        if value is not None and value <= 0:
            raise serializers.ValidationError("Price must be more than ₹0.")
        return value

    # Drafts (#108) may be incomplete; a direct listing create may not.
    require_listing_fields = True
    LISTING_REQUIRED = ("title", "description", "price", "category", "location")

    def validate(self, attrs):
        attrs = super().validate(attrs)
        if self.require_listing_fields:
            creating = self.instance is None
            missing = {f: "This field is required." for f in self.LISTING_REQUIRED
                       if (creating or f in attrs) and attrs.get(f) in (None, "")}
            if missing:
                raise serializers.ValidationError(missing)
        return attrs


from rest_framework import serializers
from .models import Listing
from .validators import validate_listing_image

class ListingSerializer(SellerFieldsMixin, serializers.ModelSerializer):
    owner = serializers.ReadOnlyField(source='owner.username')
    # ADD THIS LINE: It sends the seller's email to React
    seller_email = serializers.ReadOnlyField(source='owner.email') 

    def validate_image(self, value):  # type + size check before Cloudinary (#80)
        return validate_listing_image(value)

    class Meta:
        model = Listing
        fields = '__all__'