import json
import logging
import time
import redis
from django.conf import settings
from django.core.cache import cache
from django.core.management.base import BaseCommand
from posts.models import Post
from posts.views import FEED_CACHE_KEY

logger = logging.getLogger(__name__)


def sync_like_count(payload: dict) -> bool:
    """Idempotently sync a post's like count from the likes service and invalidate feed cache."""
    post_id = payload.get('post_id')
    likes_count = payload.get('likes_count')
    if post_id is None or likes_count is None:
        return False

    updated = Post.objects.filter(pk=post_id).update(likes=max(0, int(likes_count)))
    if updated:
        cache.delete(FEED_CACHE_KEY)
        return True
    return False


class Command(BaseCommand):
    help = 'Listen to Redis post_likes Pub/Sub events and sync like counts into Django MySQL.'

    def handle(self, *args, **options):
        self.stdout.write(f'Connecting to Redis Pub/Sub at {settings.REDIS_URL}...')
        while True:
            try:
                client = redis.Redis.from_url(settings.REDIS_URL, decode_responses=True)
                pubsub = client.pubsub(ignore_subscribe_messages=True)
                pubsub.subscribe('post_likes')
                self.stdout.write(self.style.SUCCESS('Subscribed to Redis channel: post_likes'))

                for message in pubsub.listen():
                    if message.get('type') != 'message':
                        continue
                    try:
                        payload = json.loads(message['data'])
                        if sync_like_count(payload):
                            self.stdout.write(
                                f"Synced post {payload['post_id']} -> likes={payload['likes_count']}"
                            )
                    except (ValueError, TypeError) as exc:
                        logger.warning('Ignoring malformed post_likes message: %s', exc)
            except Exception as exc:
                logger.error('Redis listener error: %s — reconnecting in 5s...', exc)
                time.sleep(5)
