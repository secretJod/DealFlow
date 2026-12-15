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
        fields = '__all__'