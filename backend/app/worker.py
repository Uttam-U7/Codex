from rq import Worker

from .queue import analysis_queue, redis_connection


if __name__ == "__main__":
    Worker([analysis_queue], connection=redis_connection).work()
