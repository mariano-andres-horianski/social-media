import os
from unittest.mock import patch
import pytest

os.environ['DATABASE_URL'] = 'sqlite:///:memory:'
os.environ['ENABLE_CONSUMER'] = 'false'

import main as likes_app  # noqa: E402


@pytest.fixture
def client():
    likes_app.app.config['TESTING'] = True
    with likes_app.app.app_context():
        likes_app.db.create_all()
        yield likes_app.app.test_client()
        likes_app.db.session.remove()
        likes_app.db.drop_all()


def test_health_endpoint(client):
    res = client.get('/health')
    assert res.status_code == 200
    assert res.get_json()['status'] == 'ok'


@patch('main.redis_client')
def test_toggle_like_adds_and_removes_like(mock_redis, client):
    res1 = client.post('/api/posts/42/like', json={'user_id': 1})
    assert res1.status_code == 200
    assert res1.get_json() == {'action': 'liked', 'post_id': 42, 'user_id': 1, 'likes_count': 1}
    mock_redis.publish.assert_called_once()

    # Second like by another user increments count to 2
    res2 = client.post('/api/posts/42/like', json={'user_id': 2})
    assert res2.get_json()['likes_count'] == 2

    # Repeat call by user 1 unlikes (idempotent toggle)
    res3 = client.post('/api/posts/42/like', json={'user_id': 1})
    assert res3.get_json() == {'action': 'unliked', 'post_id': 42, 'user_id': 1, 'likes_count': 1}

    get_res = client.get('/api/posts/42/likes')
    assert get_res.status_code == 200
    assert get_res.get_json() == {'post_id': 42, 'likes_count': 1}


def test_like_endpoint_validates_user_id(client):
    res = client.post('/api/posts/42/like', json={})
    assert res.status_code == 400


@patch('main.redis_client')
def test_process_like_event_handles_rabbitmq_payload(mock_redis, client):
    result = likes_app.process_like_event({'post_id': 10, 'user_id': 5})
    assert result == {'action': 'liked', 'post_id': 10, 'user_id': 5, 'likes_count': 1}
    mock_redis.set.assert_called_with('post:10:likes', 1)
    mock_redis.publish.assert_called_once()


def test_process_like_event_rejects_malformed_payload(client):
    with pytest.raises(ValueError):
        likes_app.process_like_event({'post_id': 10})
