from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework import status
from rest_framework.test import APITestCase
from posts.management.commands.listen_likes import sync_like_count
from posts.models import Post

User = get_user_model()


class PostAPITests(APITestCase):
    def setUp(self):
        cache.clear()
        self.alice = User.objects.create_user(email='alice@example.com', password='strongpassword123')
        self.bob = User.objects.create_user(email='bob@example.com', password='strongpassword123')

    def test_create_and_list_posts(self):
        self.client.force_authenticate(user=self.alice)
        create_res = self.client.post('/api/posts/', {'caption': 'Hello distributed world'}, format='json')
        self.assertEqual(create_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(create_res.data['owner_email'], 'alice@example.com')

        list_res = self.client.get('/api/posts/')
        self.assertEqual(list_res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(list_res.data), 1)
        self.assertEqual(list_res.data[0]['caption'], 'Hello distributed world')

    def test_unauthenticated_cannot_create_post(self):
        res = self.client.post('/api/posts/', {'caption': 'Unauthorized'}, format='json')
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_update_and_delete_enforces_ownership(self):
        post = Post.objects.create(owner=self.alice, caption='Original')

        # Bob cannot edit or delete Alice's post (prevents IDOR)
        self.client.force_authenticate(user=self.bob)
        self.assertEqual(
            self.client.put(f'/api/posts/{post.id}/', {'caption': 'Hacked'}, format='json').status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.delete(f'/api/posts/{post.id}/').status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # Alice can edit and delete her own post
        self.client.force_authenticate(user=self.alice)
        edit_res = self.client.put(f'/api/posts/{post.id}/', {'caption': 'Updated'}, format='json')
        self.assertEqual(edit_res.status_code, status.HTTP_200_OK)
        self.assertEqual(edit_res.data['caption'], 'Updated')

        del_res = self.client.delete(f'/api/posts/{post.id}/')
        self.assertEqual(del_res.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Post.objects.filter(pk=post.id).exists())

    def test_missing_post_returns_404(self):
        self.client.force_authenticate(user=self.alice)
        res = self.client.get('/api/posts/99999/')
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)

    @patch('posts.views.publish_message', return_value=True)
    def test_like_publishes_event_to_rabbitmq(self, mock_publish):
        post = Post.objects.create(owner=self.alice, caption='Likeable post')
        self.client.force_authenticate(user=self.bob)

        res = self.client.post(f'/api/posts/{post.id}/like/')
        self.assertEqual(res.status_code, status.HTTP_202_ACCEPTED)
        mock_publish.assert_called_once_with('likes_queue', {'post_id': post.id, 'user_id': self.bob.id})

    @patch('posts.views.publish_message', return_value=False)
    def test_like_returns_503_when_broker_unavailable(self, _mock_publish):
        post = Post.objects.create(owner=self.alice, caption='Post')
        self.client.force_authenticate(user=self.bob)

        res = self.client.post(f'/api/posts/{post.id}/like/')
        self.assertEqual(res.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)

    def test_sync_like_count_updates_db_and_invalidates_cache(self):
        post = Post.objects.create(owner=self.alice, caption='Sync test')
        self.client.get('/api/posts/')  # warm feed cache

        updated = sync_like_count({'post_id': post.id, 'likes_count': 7})
        self.assertTrue(updated)
        post.refresh_from_db()
        self.assertEqual(post.likes, 7)

        # Feed reflects updated likes immediately (cache was invalidated)
        feed = self.client.get('/api/posts/').data
        self.assertEqual(feed[0]['likes'], 7)
