from django.urls import path
from .views import PostDetailView, PostLikeView, PostListCreateView

app_name = 'posts'

urlpatterns = [
    path('posts/', PostListCreateView.as_view(), name='post_list_create'),
    path('posts/<int:pk>/', PostDetailView.as_view(), name='post_detail'),
    path('posts/<int:pk>/like/', PostLikeView.as_view(), name='post_like'),
]
