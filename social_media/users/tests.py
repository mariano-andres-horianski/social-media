from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APITestCase

User = get_user_model()


class UserAuthAPITests(APITestCase):
    def test_register_creates_user_and_returns_token(self):
        response = self.client.post(
            '/api/users/register/',
            {'email': 'alice@example.com', 'password': 'strongpassword123'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIn('token', response.data)
        self.assertEqual(response.data['user']['email'], 'alice@example.com')
        self.assertTrue(User.objects.filter(email='alice@example.com').exists())

    def test_register_rejects_duplicate_email(self):
        User.objects.create_user(email='alice@example.com', password='strongpassword123')
        response = self.client.post(
            '/api/users/register/',
            {'email': 'alice@example.com', 'password': 'anotherpassword123'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_login_valid_and_invalid_credentials(self):
        User.objects.create_user(email='bob@example.com', password='strongpassword123')

        ok_res = self.client.post(
            '/api/users/login/',
            {'email': 'bob@example.com', 'password': 'strongpassword123'},
            format='json',
        )
        self.assertEqual(ok_res.status_code, status.HTTP_200_OK)
        self.assertIn('token', ok_res.data)

        bad_res = self.client.post(
            '/api/users/login/',
            {'email': 'bob@example.com', 'password': 'wrongpassword'},
            format='json',
        )
        self.assertEqual(bad_res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_me_requires_authentication(self):
        unauth = self.client.get('/api/users/me/')
        self.assertEqual(unauth.status_code, status.HTTP_401_UNAUTHORIZED)

        user = User.objects.create_user(email='me@example.com', password='strongpassword123')
        self.client.force_authenticate(user=user)
        auth = self.client.get('/api/users/me/')
        self.assertEqual(auth.status_code, status.HTTP_200_OK)
        self.assertEqual(auth.data['email'], 'me@example.com')
