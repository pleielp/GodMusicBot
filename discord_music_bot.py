import asyncio

import discord
from discord.ext import commands

from config import get_discord_token, setup_logging
from music import Music


logger = setup_logging()


intents = discord.Intents.default()
intents.message_content = True

bot = commands.Bot(
    command_prefix=commands.when_mentioned_or("!"),
    description="봇 사용설명서",
    intents=intents,
)


@bot.event
async def on_ready():
    logger.info("%s 봇 실행!! (ID: %s)", bot.user, bot.user.id)


@bot.event
async def on_command_error(ctx, error):
    logger.error(
        "커맨드 에러 - command=%s, author=%s, error=%r",
        getattr(ctx.command, "name", None),
        ctx.author,
        error,
    )
    if isinstance(error, commands.MissingRequiredArgument):
        return await ctx.send("인자가 부족해요. 예: `!재생 <검색어/URL>`")
    if isinstance(error, commands.CommandNotFound):
        return
    return await ctx.send("명령 처리 중 오류가 발생했어요. `bot.log`를 확인해 주세요.")


async def main():
    async with bot:
        await bot.add_cog(Music(bot))
        await bot.start(get_discord_token())


asyncio.run(main())

