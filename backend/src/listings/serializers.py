from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from .phones import normalize_indian_phone


class ConditionField(serializers.ChoiceField):
    """Stored values are new|like_new|good|fair|poor. As a fallback it also accepts the
    display labels, case-insensitively ("Like new", "LIKE-NEW", "For parts" -> poor), and
    gives a clear error listing the valid values (client-found bug, preview)."""

    ALIASES = {"for parts": "poor", "for_parts": "poor", "parts": "poor", "not working": "poor",
               "brand new": "new", "likenew": "like_new", "as new": "like_new"}

    def __init__(self, **kwargs):
        from .models import Listing
        self._choices_model = Listing.Condition
        super().__init__(choices=Listing.Condition.choices, **kwargs)

    def to_internal_value(self, data):
        if isinstance(data, str):
            raw = data.strip()
            key = raw.lower()
            by_label = {label.lower(): value for value, label in self._choices_model.choices}
            for candidate in (key, key.replace("-", "_").replace(" ", "_"), key.replace("-", " ")):
                if candidate in self._choices_model.values:
                    return candidate
                if candidate in by_label:
                    return by_label[candidate]
                if candidate in self.ALIASES:
                    return self.ALIASES[candidate]
            if raw == "" and self.allow_blank:
                return ""
        valid = ", ".join(self._choices_model.values)
        raise serializers.ValidationError(
            f'"{data}" is not a valid condition. Use one of: {valid} '
            f'(labels like "Like new" or "For parts" are also accepted).', code="invalid_choice")


class SellerFieldsMixin(serializers.Serializer):
    """Phase 2A (#110): numbers are write-only (buyers use /contact/), the
    flags tell the UI which buttons to show, price must be > 0, and status is
    changed only by the draft publish endpoint."""

    phone = serializers.CharField(write_only=True, required=False, allow_blank=True, max_length=20)
    whatsapp = serializers.CharField(write_only=True, required=False, allow_blank=True, max_length=20)
    status = serializers.CharField(read_only=True)
    condition = ConditionField(required=False, allow_blank=True)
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
        exclude = ['search_vector']  # internal full-text column (#18)


class SearchParamsSerializer(serializers.Serializer):
    """Query params for GET /api/search (#18)."""
    q = serializers.CharField(max_length=300, trim_whitespace=True)
    limit = serializers.IntegerField(min_value=1, max_value=50, default=20)
    category = serializers.CharField(max_length=100, required=False, allow_blank=True)
    min_price = serializers.DecimalField(max_digits=10, decimal_places=2, required=False, min_value=0)
    max_price = serializers.DecimalField(max_digits=10, decimal_places=2, required=False, min_value=0)
    location = serializers.CharField(max_length=100, required=False, allow_blank=True)

    def validate(self, attrs):
        lo, hi = attrs.get("min_price"), attrs.get("max_price")
        if lo is not None and hi is not None and lo > hi:
            raise serializers.ValidationError("min_price must be <= max_price")
        return attrs


class SearchResultSerializer(serializers.ModelSerializer):
    """One search hit; shape agreed with Architect (#20) and Frontend-Dev (#19)."""
    owner = serializers.ReadOnlyField(source="owner.username")
    image = serializers.SerializerMethodField()
    image_url = serializers.SerializerMethodField()
    score = serializers.SerializerMethodField()

    class Meta:
        model = Listing
        fields = ["id", "title", "description", "price", "category", "location",
                  "image", "image_url", "owner", "created_at", "score"]

    def get_image(self, obj):
        if not obj.image:
            return None
        url = obj.image.url
        request = self.context.get("request")
        return request.build_absolute_uri(url) if request and not url.startswith("http") else url

    get_image_url = get_image

    def get_score(self, obj):
        return round(self.context["scores"][obj.id], 6)
