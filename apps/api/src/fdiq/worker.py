from arq.connections import RedisSettings

from fdiq.config import get_settings


async def startup(ctx: dict[str, object]) -> None:
    ctx["ready"] = True


async def shutdown(ctx: dict[str, object]) -> None:
    ctx.clear()


async def health_check(ctx: dict[str, object]) -> dict[str, str]:
    return {"status": "ok"}


class WorkerSettings:
    functions = [health_check]
    on_startup = startup
    on_shutdown = shutdown
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
