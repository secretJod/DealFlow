from rest_framework import serializers
from .models import Listing
from .validators import validate_listing_image

class ListingSerializer(serializers.ModelSerializer):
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
