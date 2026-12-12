from redis import Redis
from rq import Queue

from .config import settings

redis_connection = Redis.from_url(settings.redis_url)
analysis_queue = Queue("resume-analysis", connection=redis_connection, default_timeout=900)
