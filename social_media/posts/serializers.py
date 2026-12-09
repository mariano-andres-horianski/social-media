from rest_framework import serializers
from .models import Post


class PostSerializer(serializers.ModelSerializer):
    owner_email = serializers.EmailField(source='owner.email', read_only=True)

    class Meta:
        model = Post
        fields = (
            'id',
            'owner',
            'owner_email',
            'caption',
            'image',
            'likes',
            'comment_count',
            'repost_count',
            'quote_count',
            'created_at',
            'updated_at',
        )
        read_only_fields = (
            'id',
            'owner',
            'owner_email',
            'likes',
            'comment_count',
            'repost_count',
            'quote_count',
            'created_at',
            'updated_at',
        )

    def validate(self, attrs):
        caption = attrs.get('caption', '')
        image = attrs.get('image')
        if not self.instance and not (caption and caption.strip()) and not image:
            raise serializers.ValidationError('A post must include a caption or an image.')
        return attrs
