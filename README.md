# Multi-Service Social Media Backend

[![CI](https://github.com/mariano-andres-horianski/social-media/actions/workflows/ci.yml/badge.svg)](https://github.com/mariano-andres-horianski/social-media/actions/workflows/ci.yml)

Containerized multi-service social media application combining a **Django REST API** (authentication, users, posts, feed caching), a **Flask Likes microservice**, **RabbitMQ** for asynchronous like event delivery, **Redis** for feed caching and Pub/Sub synchronization, **MySQL 8** for persistence, and a **Next.js** frontend—orchestrated with **Docker Compose**.

---

## Architecture

```mermaid
flowchart LR
    FE["Next.js Frontend\n(:3000)"] -->|REST + Token Auth| DJ["Django REST API\n(:8000)"]
    DJ -->|Read / Write| DB[("MySQL 8\n(:3306)")]
    DJ -->|Feed Cache / Sessions| RD[("Redis 6\n(:6379)")]
    DJ -->|Publish likes_queue| MQ[["RabbitMQ\n(:5672 / :15672)"]]
    MQ -->|Consume likes_queue| FL["Flask Likes Service\n(:5000)"]
    FL -->|Toggle post_user| DB
    FL -->|Publish post_likes| RD
    RD -->|Subscribe post_likes| SYNC["Django likes_sync Worker\n(manage.py listen_likes)"]
    SYNC -->|Update likes + Invalidate Cache| DB
    SYNC -->|Invalidate Feed Cache| RD
```

### How the Async Like Flow Works
1. Client sends `POST /api/posts/<id>/like/` to **Django** with `Authorization: Token <token>`.
2. Django validates the post exists, publishes `{"post_id": <id>, "user_id": <uid>}` to RabbitMQ queue **`likes_queue`**, and returns **`202 Accepted`** immediately.
3. **Flask (`flask_likes`)** consumes the message inside a Flask application context, toggles the `(user_id, post_id)` row in `post_user` (enforced by a database `UniqueConstraint`), caches the count in Redis, and publishes `{"post_id": <id>, "likes_count": <n>, "action": "liked"|"unliked"}` to Redis channel **`post_likes`**.
4. **Django's `likes_sync` worker** (`python manage.py listen_likes`) receives the Redis Pub/Sub event, idempotently updates `Post.likes`, and invalidates the Redis feed cache so subsequent `GET /api/posts/` calls reflect the new count.

### Design Trade-offs
- **Why split Likes into a separate service?** Primarily a hands-on distributed-systems exercise to practice service decoupling and fault isolation: if `flask_likes` goes down temporarily, users can still register, log in, read feeds, and create posts while RabbitMQ buffers like events durably until `flask_likes` recovers. At small production scale, a modular monolith would be simpler.
- **Idempotent count sync over blind increments:** Publishing the authoritative `likes_count` (rather than `likes += 1`) handles both likes and unlikes cleanly and prevents drift if a sync message is reprocessed.
- **Ownership & access control:** Post updates and deletions enforce `post.owner_id == request.user.id` (`403 Forbidden` on cross-user writes) and read-only serializer fields prevent clients from spoofing `owner` or `likes`.

---

## Tech Stack

| Layer | Technologies |
|---|---|
| **Core API & Sync Worker** | Python 3.10, Django 4.1, Django REST Framework (Token Auth), `django-redis`, `pika` |
| **Likes Microservice** | Python 3.10, Flask 2.3, Flask-SQLAlchemy, `pika`, `redis`, `pytest` |
| **Frontend** | Next.js 15, React 18, Axios |
| **Data & Messaging** | MySQL 8, RabbitMQ 3 (Management UI), Redis 6 (AOF persistence) |
| **Infrastructure & CI** | Docker, Docker Compose (healthchecks), GitHub Actions |

---

## Quick Start (Docker Compose)

```bash
git clone https://github.com/mariano-andres-horianski/social-media.git
cd social-media
cp .env.example .env
docker compose up --build
```

Services started:
- **Frontend:** `http://localhost:3000`
- **Django API:** `http://localhost:8000/api/health/`
- **Flask Likes Service:** `http://localhost:5000/health`
- **RabbitMQ Management UI:** `http://localhost:15672` (`guest` / `guest`)

---

## API Walkthrough (`curl`)

```bash
# 1. Register a user (returns an auth token)
curl -X POST http://localhost:8000/api/users/register/ \
  -H "Content-Type: application/json" \
  -d '{"email": "alice@example.com", "password": "strongpassword123"}'

# 2. Create a post
curl -X POST http://localhost:8000/api/posts/ \
  -H "Authorization: Token <YOUR_TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"caption": "First post on the multi-service backend"}'

# 3. Queue an async like via RabbitMQ -> Flask -> Redis -> Django
curl -X POST http://localhost:8000/api/posts/1/like/ \
  -H "Authorization: Token <YOUR_TOKEN>"

# 4. Read the feed (cached in Redis, invalidated on mutations & like sync)
curl http://localhost:8000/api/posts/
```

### Endpoints Summary

| Service | Method & Path | Auth | Description |
|---|---|---|---|
| Django | `GET /api/health/` | Public | Health check |
| Django | `POST /api/users/register/` | Public | Create account & issue DRF token (`201`) |
| Django | `POST /api/users/login/` | Public | Authenticate & return DRF token (`200` / `401`) |
| Django | `GET /api/users/me/` | Token | Current authenticated user profile |
| Django | `GET /api/posts/` | Public | List posts (Redis cached; `?mine=true` for own posts) |
| Django | `POST /api/posts/` | Token | Create post (`201`) |
| Django | `GET / PUT / DELETE /api/posts/<id>/` | Public (`GET`) / Owner | Retrieve, update, or delete own post (`403` if not owner) |
| Django | `POST /api/posts/<id>/like/` | Token | Publish async like event to RabbitMQ (`202`) |
| Flask | `GET /health` | Public | Likes service health check |
| Flask | `GET /api/posts/<id>/likes` | Public | Current authoritative like count for post |
| Flask | `POST /api/posts/<id>/like` | Internal / Direct | Toggle like directly with `{"user_id": <int>}` |

---

## Running Tests

Both test suites run locally (without requiring MySQL, Redis, or RabbitMQ) and automatically in GitHub Actions CI:

```bash
# Django API & Redis sync tests (11 tests)
cd social_media
USE_SQLITE=1 USE_LOCAL_CACHE=1 python manage.py test --verbosity=2

# Flask Likes service tests (5 tests)
cd social_media_likes
pytest -v

# Next.js frontend production build check
cd social_media_frontend
npm install && npm run build
```

---

## Project Structure

```text
social-media/
├── .github/workflows/ci.yml        # GitHub Actions CI (Django, Flask, Next.js build)
├── docker-compose.yml              # 7-container orchestration with healthchecks
├── .env.example                    # Environment template (no committed secrets)
├── social_media/                   # Django REST API + likes_sync worker
│   ├── posts/                      # Post model, CRUD/like views, listen_likes command, tests
│   ├── users/                      # CustomUser (email auth), register/login/me API, tests
│   ├── utils/rabbitmq.py           # Durable RabbitMQ publisher
│   ├── entrypoint.sh               # DB wait + migrate + server start
│   └── Dockerfile
├── social_media_likes/             # Flask Likes microservice
│   ├── main.py                     # SQLAlchemy PostUser model, toggle_like, Redis pub/sub
│   ├── consumer.py                 # Background RabbitMQ consumer thread
│   ├── tests/test_likes.py         # Pytest suite
│   └── Dockerfile
└── social_media_frontend/          # Next.js feed client
    ├── pages/index.js              # Register/login, create/delete posts, async like UI
    ├── utils/api.js                # Axios client
    └── Dockerfile
```
