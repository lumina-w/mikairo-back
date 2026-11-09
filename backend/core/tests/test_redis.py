"""Runs only where a real Redis exists (REDIS_URL), as in the CI quality job."""

import pytest
from django.core.cache.backends.redis import RedisCache

from conftest import redis_url

pytestmark = pytest.mark.skipif(not redis_url(), reason="REDIS_URL not set")


@pytest.mark.redis
def test_redis_cache_roundtrip():
    cache = RedisCache(redis_url(), {})
    cache.set("kairo-test", {"ok": True}, 5)
    assert cache.get("kairo-test") == {"ok": True}
    cache.delete("kairo-test")


@pytest.mark.redis
def test_celery_broker_reachable():
    import redis

    assert redis.Redis.from_url(redis_url()).ping() is True
