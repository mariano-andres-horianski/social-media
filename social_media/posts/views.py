from django.core.cache import cache
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from utils.rabbitmq import publish_message
from .models import Post
from .serializers import PostSerializer

FEED_CACHE_KEY = 'posts:feed:all'
FEED_CACHE_TTL_SECONDS = 30


class PostListCreateView(APIView):
    def get_permissions(self):
        if self.request.method == 'GET':
            return [AllowAny()]
        return [IsAuthenticated()]

    def get(self, request):
        mine_only = request.query_params.get('mine', '').lower() in ('1', 'true', 'yes')
        if mine_only:
            if not request.user.is_authenticated:
                return Response({'detail': 'Authentication required.'}, status=status.HTTP_401_UNAUTHORIZED)
            posts = Post.objects.select_related('owner').filter(owner=request.user)
            return Response(PostSerializer(posts, many=True).data)

        cached = cache.get(FEED_CACHE_KEY)
        if cached is not None:
            return Response(cached)

        posts = Post.objects.select_related('owner').all()
        data = PostSerializer(posts, many=True).data
        cache.set(FEED_CACHE_KEY, data, timeout=FEED_CACHE_TTL_SECONDS)
        return Response(data)

    def post(self, request):
        serializer = PostSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        serializer.save(owner=request.user)
        cache.delete(FEED_CACHE_KEY)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class PostDetailView(APIView):
    def get_permissions(self):
        if self.request.method == 'GET':
            return [AllowAny()]
        return [IsAuthenticated()]

    def get(self, _request, pk):
        post = get_object_or_404(Post.objects.select_related('owner'), pk=pk)
        return Response(PostSerializer(post).data)

    def put(self, request, pk):
        post = get_object_or_404(Post, pk=pk)
        if post.owner_id != request.user.id:
            return Response({'detail': 'You do not have permission to edit this post.'}, status=status.HTTP_403_FORBIDDEN)

        serializer = PostSerializer(post, data=request.data, partial=True)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        serializer.save()
        cache.delete(FEED_CACHE_KEY)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, pk):
        post = get_object_or_404(Post, pk=pk)
        if post.owner_id != request.user.id:
            return Response({'detail': 'You do not have permission to delete this post.'}, status=status.HTTP_403_FORBIDDEN)

        post.delete()
        cache.delete(FEED_CACHE_KEY)
        return Response(status=status.HTTP_204_NO_CONTENT)


class PostLikeView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        post = get_object_or_404(Post, pk=pk)
        payload = {'post_id': post.id, 'user_id': request.user.id}
        published = publish_message('likes_queue', payload)
        if not published:
            return Response(
                {'detail': 'Like event broker is temporarily unavailable.'},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        return Response(
            {'status': 'queued', 'post_id': post.id},
            status=status.HTTP_202_ACCEPTED,
        )
