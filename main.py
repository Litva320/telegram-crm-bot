import asyncio
import logging
import os
from aiohttp import web

import asyncpg
from aiogram import Bot, Dispatcher
from dotenv import load_dotenv

from database.database import Database, set_bot_telegram_id
from utils.scheduler import init_scheduler
from app.routers import routers


async def health(request):
    return web.Response(text="OK")


async def start_health_server():
    app = web.Application()
    app.router.add_get("/", health)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, host="0.0.0.0", port=7860)
    await site.start()


async def on_startup(bot: Bot):
    logging.info("Starting health server...")
    await start_health_server()
    logging.info("Health server started")

    logging.info("Connecting to database...")
    await Database.connect()
    logging.info("Database connected")

    me = await bot.get_me()
    set_bot_telegram_id(me.id)
    logging.info(f"Bot ID: {me.id}")


async def on_shutdown():
    logging.info("Shutting down...")
    await Database.disconnect()
    logging.info("Database disconnected")
    logging.info("Bot shutdown complete")


async def main():
    load_dotenv()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(name)s - %(message)s"
    )

    bot_token = os.getenv("BOT_TOKEN")
    if not bot_token:
        raise ValueError("BOT_TOKEN is not set in .env file")

    bot = Bot(token=bot_token)
    dp = Dispatcher()

    for router in routers:
        dp.include_router(router)

    dp.startup.register(on_startup)
    dp.shutdown.register(on_shutdown)

    init_scheduler(bot)

    logging.info("Starting bot...")
    await bot.delete_webhook(drop_pending_updates=True)
    await asyncio.sleep(1)
    await dp.start_polling(bot)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logging.info("Bot stopped!")
