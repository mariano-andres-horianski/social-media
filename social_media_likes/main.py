import json
import logging
import os
import time
from flask import Flask, jsonify, request
from flask_cors import CORS
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import UniqueConstraint
import redis
from consumer import RabbitMQConsumer

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def build_database_uri() -> str:
    if os.environ.get('DATABASE_URL'):
        return os.environ['DATABASE_URL']
    user = os.environ.get('DATABASE_USER', 'social_user')
    password = os.environ.get('DATABASE_PASSWORD', 'social_dev_password')
    host = os.environ.get('DATABASE_HOST', 'db')
    port = os.environ.get('DATABASE_PORT', '3306')
    name = os.environ.get('DATABASE_NAME', 'social_media')
    return f'mysql://{user}:{password}@{host}:{port}/{name}'


app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = build_database_uri()
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
CORS(app)

db = SQLAlchemy(app)
redis_client = redis.Redis.from_url(
    os.environ.get('REDIS_URL', 'redis://redis:6379/0'),
    decode_responses=True,
)


class PostUser(db.Model):
    __tablename__ = 'post_user'
    __table_args__ = (
        UniqueConstraint('user_id', 'post_id', name='user_post_unique'),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, nullable=False, index=True)
    post_id = db.Column(db.Integer, nullable=False, index=True)


def publish_like_update(post_id: int, likes_count: int, action: str) -> None:
    """Cache current like count and notify Django's Redis Pub/Sub listener."""
    event = json.dumps({'post_id': post_id, 'likes_count': likes_count, 'action': action})
    try:
        redis_client.set(f'post:{post_id}:likes', likes_count)
        redis_client.publish('post_likes', event)
    except Exception as exc:
        logger.warning('Failed to publish Redis update for post %s: %s', post_id, exc)


def toggle_like(user_id: int, post_id: int) -> dict:
    """Toggle a user's like on a post inside the current Flask app context."""
    existing = PostUser.query.filter_by(user_id=user_id, post_id=post_id).first()
    if existing:
        db.session.delete(existing)
        action = 'unliked'
    else:
        db.session.add(PostUser(user_id=user_id, post_id=post_id))
        action = 'liked'
    db.session.commit()

    likes_count = PostUser.query.filter_by(post_id=post_id).count()
    publish_like_update(post_id, likes_count, action)
    return {'action': action, 'post_id': post_id, 'user_id': user_id, 'likes_count': likes_count}


def process_like_event(message: dict) -> dict:
    """RabbitMQ consumer callback — runs safely inside Flask's application context."""
    post_id = message.get('post_id')
    user_id = message.get('user_id')
    if post_id is None or user_id is None:
        raise ValueError(f'Missing post_id or user_id in message: {message}')

    with app.app_context():
        result = toggle_like(int(user_id), int(post_id))
        logger.info('Processed like event: %s', result)
        return result


@app.route('/health', methods=['GET'])
def health():
    return jsonify({'status': 'ok', 'service': 'flask_likes'}), 200


@app.route('/api/posts/<int:post_id>/likes', methods=['GET'])
def get_post_likes(post_id: int):
    likes_count = PostUser.query.filter_by(post_id=post_id).count()
    return jsonify({'post_id': post_id, 'likes_count': likes_count}), 200


@app.route('/api/posts/<int:post_id>/like', methods=['POST'])
def like_post(post_id: int):
    data = request.get_json(silent=True) or {}
    user_id = data.get('user_id')
    if user_id is None:
        return jsonify({'error': 'user_id is required'}), 400

    result = toggle_like(int(user_id), post_id)
    return jsonify(result), 200


def init_db_with_retry(retries: int = 10, delay: int = 3) -> None:
    for attempt in range(1, retries + 1):
        try:
            with app.app_context():
                db.create_all()
            logger.info('Likes database tables ready.')
            return
        except Exception as exc:
            logger.warning('DB init attempt %s/%s failed: %s', attempt, retries, exc)
            time.sleep(delay)
    raise RuntimeError('Could not initialize likes database tables after retries.')


if __name__ == '__main__':
    init_db_with_retry()
    if os.environ.get('ENABLE_CONSUMER', 'true').lower() in ('1', 'true', 'yes'):
        likes_consumer = RabbitMQConsumer(process_like_event, 'likes_queue')
        likes_consumer.start()
    debug = os.environ.get('FLASK_DEBUG', 'False').lower() in ('1', 'true', 'yes')
    app.run(debug=debug, use_reloader=False, host='0.0.0.0', port=5000)
