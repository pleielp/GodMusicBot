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
async def on_command_error(ctx: commands.Context, error: commands.CommandError):
    command_name = getattr(ctx.command, "name", "알 수 없는 명령어")
    logger.error("명령어 에러 발생 [%s] (user: %s) - %s", command_name, ctx.author, error)

    if isinstance(error, commands.MissingRequiredArgument):
        await ctx.send(f"필요한 인자가 부족합니다. (예: `!{command_name} <내용>`)")
    elif isinstance(error, commands.CommandNotFound):
        # 명령어를 찾지 못한 경우는 보통 무시합니다.
        pass
    elif isinstance(error, commands.CommandOnCooldown):
        await ctx.send(f"명령어 쿨타임입니다. {error.retry_after:.1f}초 후에 다시 시도해주세요.")
    else:
        # 이외의 예외 (에러 로그에 기록되고 유저에게 기본 메시지 전달)
        await ctx.send("명령어 처리 중 오류가 발생했습니다. 자세한 사항은 봇의 로그를 확인해주세요.")


async def main() -> None:
    async with bot:
        await bot.add_cog(Music(bot))
        try:
            token = get_discord_token()
            await bot.start(token)
        except Exception as e:
            logger.critical("봇 시작 실패: %s", e)
            raise


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("봇 실행이 사용자에 의해 중단되었습니다.")

