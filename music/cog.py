from __future__ import annotations

import asyncio
import logging
import random
from pathlib import Path
from typing import Optional

import discord
from discord.ext import commands

from .player import YTDLSource

logger = logging.getLogger(__name__)


# 실행 디렉터리 기준(개발 시: 프로젝트 루트, exe 시: dist 폴더)으로 찾는다.
DEFAULT_PLAYLIST_FILE = Path("플레이리스트.txt")


def _load_default_playlist(shuffle: bool = False) -> list[str]:
    if not DEFAULT_PLAYLIST_FILE.exists():
        return []

    lines = []
    for raw in DEFAULT_PLAYLIST_FILE.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        lines.append(line)

    if shuffle:
        random.shuffle(lines)
    return lines


import collections

MAX_CACHE_SIZE = 50

class Music(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.queue: asyncio.Queue[YTDLSource] = asyncio.Queue()
        self.current: Optional[YTDLSource] = None
        self.is_playing: bool = False
        self.cache: collections.OrderedDict[str, tuple[str, dict]] = collections.OrderedDict()
        self.is_loop_mode: bool = False
        self._last_query: Optional[str] = None
        self._default_entries: list[str] = []

    async def _get_or_load_source(self, keyword: str) -> Optional[YTDLSource]:
        """캐시를 확인하고 없으면 유튜브에서 정보를 가져와 플레이어 객체를 반환합니다."""
        try:
            if keyword in self.cache:
                filename, data = self.cache[keyword]
                # LRU 방식처럼 최근 사용 항목을 맨 뒤로 보냄
                self.cache.move_to_end(keyword)
            else:
                filename, data = await YTDLSource.get_filename(
                    keyword, loop=self.bot.loop, stream=True
                )
                self.cache[keyword] = filename, data
                if len(self.cache) > MAX_CACHE_SIZE:
                    self.cache.popitem(last=False)

            player = await YTDLSource.from_filename(filename, data)
            return player
        except Exception as e:
            logger.error("노래 로드 중 오류 발생 (%s): %s", keyword, e)
            return None

    @commands.command(aliases=["입장"])
    async def join(self, ctx: commands.Context):
        """음성 채널 입장 (= !입장)"""

        if ctx.author.voice and ctx.author.voice.channel:
            channel = ctx.author.voice.channel
            if ctx.voice_client is not None:
                await ctx.voice_client.disconnect()
            await ctx.send("봇이 {0.author.voice.channel} 채널에 입장합니다.".format(ctx))
            await channel.connect()
            logger.info("음성 채널 정보: %s", ctx.author.voice)
            logger.info("음성 채널 이름: %s", ctx.author.voice.channel)
        else:
            await ctx.send("음성 채널에 유저가 존재하지 않습니다. 1명 이상 입장해 주세요.")
            return

    @commands.command(aliases=["재생"])
    async def play(self, ctx: commands.Context, *, keyword: Optional[str] = None):
        """대기열(큐)에 노래 추가. 인자가 없으면 기본 플레이리스트 재생 (= !재생)"""

        keyword = (keyword or "").strip()

        # 인자가 없는 경우: 기본 플레이리스트 재생
        if not keyword or keyword.lower() in {"default", "기본", "playlist", "플레이리스트"}:
            await self._play_default_playlist(ctx, shuffle=True)
            return

        # 일반 재생 로직 (기존 동작)
        self._last_query = keyword
        async with ctx.typing():
            logger.info(
                "play 명령 호출 - author=%s, channel=%s, keyword=%s",
                ctx.author,
                ctx.channel,
                keyword,
            )

            player = await self._get_or_load_source(keyword)
            if player is None:
                await ctx.send("노래를 가져오는데 문제 발생. URL을 확인해주세요.")
                return

            await self.queue.put(player)
            position = self.queue.qsize()
            await ctx.send(f"{player.title}, #{position}번째로 대기열에 추가.")

            if not self.is_playing and not ctx.voice_client.is_playing():
                await self.play_next(ctx)

    async def _play_default_playlist(self, ctx: commands.Context, shuffle: bool):
        entries = _load_default_playlist(shuffle=False)
        if not entries:
            await ctx.send(
                "기본 플레이리스트가 비어 있거나 설정되지 않았습니다.\n"
                "`플레이리스트.txt` 파일에 유튜브 링크나 검색어를 줄바꿈으로 추가해 주세요."
            )
            return

        if shuffle:
            random.shuffle(entries)

        await ctx.send(
            f"기본 플레이리스트 {len(entries)}곡을 "
            f"{'셔플해서 ' if shuffle else ''}대기열에 추가합니다."
        )

        # 기본 플리는 새로 시작하는 느낌으로 큐 및 내부 리스트 초기화
        self.queue = asyncio.Queue()
        self._default_entries = entries

        if not self.is_playing and ctx.voice_client and not ctx.voice_client.is_playing():
            async with ctx.typing():
                await self._enqueue_next_default(ctx)
            if not self.queue.empty():
                await self.play_next(ctx)

    async def _enqueue_next_default(self, ctx: commands.Context):
        """기본 플레이리스트에서 다음 곡 하나만 로드해서 큐에 추가."""
        if not self._default_entries:
            return

        entry = self._default_entries.pop(0)
        self._last_query = entry

        player = await self._get_or_load_source(entry)
        if player is None:
            logger.warning("기본 플리 항목 로드 실패: %s", entry)
            return

        await self.queue.put(player)
        await ctx.send(f"[기본플리] {player.title} 대기열에 추가.")

    async def play_next(self, ctx: commands.Context):
        if not self.queue.empty():
            self.current = await self.queue.get()

            self.is_playing = True
            logger.info(
                "다음 곡 재생 시작 - title=%s",
                getattr(self.current, "title", None),
            )
            if not ctx.voice_client or not ctx.voice_client.is_connected():
                logger.warning("음성 연결이 없어 재생을 중단합니다.")
                self.is_playing = False
                return

            ctx.voice_client.play(
                self.current,
                after=lambda e: self.bot.loop.create_task(
                    self.play_next_after(ctx, e)
                ),
            )
            logger.debug("play 호출 완료")
            await ctx.send(f"Now playing: {self.current.title}")
        else:
            self.current = None
            self.is_playing = False

    async def play_next_after(self, ctx: commands.Context, error: Optional[Exception]):
        if error:
            logger.error("재생 after 에러: %r", error)
        self.is_playing = False

        if not ctx.voice_client or not ctx.voice_client.is_connected():
            logger.info("음성 연결이 끊겨 다음 곡 처리를 중단합니다.")
            return

        # 기본 플레이리스트가 활성화되어 있고 큐가 비어 있으면, 다음 곡 하나만 채워 넣는다.
        if not self.queue.empty():
            pass
        elif self._default_entries:
            async with ctx.typing():
                await self._enqueue_next_default(ctx)

        # 1순위: 대기열에 남은 곡이 있다면 순차 재생
        if not self.queue.empty():
            try:
                await self.play_next(ctx)
            except discord.ClientException as e:
                logger.warning("음성 연결 문제로 다음 곡 재생 실패: %s", e)
                self.is_playing = False
            return

        # 2순위: 대기열이 비어 있고, 루프 모드면 마지막 곡을 무한 반복
        if self.is_loop_mode and self._last_query:
            player = await self._get_or_load_source(self._last_query)
            if player is None:
                logger.warning("루프 모드에서 마지막 곡 로드 실패")
                return

            self.current = player
            self.is_playing = True
            ctx.voice_client.play(
                self.current,
                after=lambda e: self.bot.loop.create_task(
                    self.play_next_after(ctx, e)
                ),
            )
            logger.info("루프 모드 - 마지막 곡 반복 재생: %s", self.current.title)
            # 루프용 재생은 큐에 넣지 않고 직접 반복
            return

        # 3순위: 루프 모드가 아니고, 대기열도 비어 있으면 깨끗하게 종료
        logger.info("대기열이 비어 재생을 종료합니다.")

    @commands.command(aliases=["루프"])
    async def loop(self, ctx: commands.Context):
        self.is_loop_mode = not self.is_loop_mode
        status = "ON" if self.is_loop_mode else "OFF"
        await ctx.send(f"연속 재생 모드 **{status}**")

    @commands.command(aliases=["스킵"])
    async def skip(self, ctx: commands.Context):
        """현재 재생중인 노래 스킵 (= !스킵)"""
        if ctx.voice_client and ctx.voice_client.is_playing():
            ctx.voice_client.stop()
            await ctx.send("현재 노래를 건너뜁니다.")
        else:
            await ctx.send("현재 재생 중인 노래가 없습니다.")

    @commands.command(aliases=["볼륨"])
    async def volume(self, ctx: commands.Context, volume: int):
        """볼륨 조정 (불완전함) 사용법: !volume 50 (= !볼륨 50)"""
        if ctx.author.voice and ctx.author.voice.channel:
            if ctx.voice_client and ctx.voice_client.source:
                ctx.voice_client.source.volume = volume / 100
                await ctx.send(f"스피커 음량을 {volume}%로 변경")
            else:
                await ctx.send("No audio is currently playing.")
        else:
            return await ctx.send("음성 채널과 연결 불가능")

    @commands.command(aliases=["퇴장"])
    async def stop(self, ctx: commands.Context):
        """음성 채널 퇴장 (= !퇴장)"""

        self.queue = asyncio.Queue()
        if ctx.voice_client and ctx.voice_client.is_playing():
            ctx.voice_client.stop()

        await ctx.send("봇이 {0.author.voice.channel} 채널을 나갑니다.".format(ctx))
        await ctx.voice_client.disconnect()

    @commands.command(aliases=["일시정지"])
    async def pause(self, ctx: commands.Context):
        """음악을 일시정지 (= !일시정지)"""
        if ctx.voice_client.is_paused() or not ctx.voice_client.is_playing():
            await ctx.send("음악이 이미 일시 정지 중이거나 재생 중이지 않습니다.")
        else:
            ctx.voice_client.pause()
            await ctx.send("음악이 일시 정지되었습니다.")

    @commands.command(aliases=["다시재생"])
    async def resume(self, ctx: commands.Context):
        """일시정지된 음악을 다시 재생 (= !다시재생)"""
        if ctx.voice_client.is_playing() or not ctx.voice_client.is_paused():
            await ctx.send("음악이 이미 재생 중이거나 재생할 음악이 존재하지 않습니다.")
        else:
            ctx.voice_client.resume()
            await ctx.send("음악이 다시 재생됩니다.")

    @commands.command(aliases=["플리"])
    async def playlist(self, ctx: commands.Context):
        """대기열(큐) 목록 출력 (= !플리)"""
        if self.queue.empty():
            await ctx.send("대기열이 비어 있습니다.")
            return

        message = "플레이리스트:\n"
        # asyncio.Queue는 직접적인 이터레이션을 지원하지 않으므로 임시 리스트로 복사 후 순회합니다.
        temp_list = []
        while not self.queue.empty():
            temp_list.append(self.queue.get_nowait())

        for idx, player in enumerate(temp_list, start=1):
            message += f"{idx}. {player.title}\n"
        
        # 다시 큐에 넣기
        for item in temp_list:
            self.queue.put_nowait(item)

        await ctx.send(message)

    @commands.command(aliases=["삭제"])
    async def remove(self, ctx: commands.Context, index: int):
        """대기열(큐)에 있는 곡 삭제. 사용법: !remove 1 (= !삭제 1)"""
        if self.queue.empty():
            await ctx.send("대기열이 비어 있습니다.")
            return

        q_size = self.queue.qsize()
        if index <= 0 or index > q_size:
            await ctx.send("유효한 번호를 입력하세요.")
            return

        temp_list = []
        while not self.queue.empty():
            temp_list.append(self.queue.get_nowait())

        removed = temp_list.pop(index - 1)
        
        for item in temp_list:
            self.queue.put_nowait(item)

        await ctx.send(f"삭제: {removed.title}")

    @commands.command(aliases=["종료"])
    async def shutdown(self, ctx: commands.Context):
        """디코 봇 프로세스 종료 (= !종료, !exit)"""
        await ctx.send("봇을 안전하게 종료합니다.")
        await ctx.bot.close()

    @play.before_invoke
    @loop.before_invoke
    async def ensure_voice(self, ctx: commands.Context):
        if not (ctx.author.voice and ctx.author.voice.channel):
            await ctx.send("You are not connected to a voice channel.")
            raise commands.CommandError("Author not connected to a voice channel.")
        elif ctx.voice_client is None:
            if ctx.author.voice:
                await ctx.author.voice.channel.connect()
            else:
                await ctx.send("You are not connected to a voice channel.")
                raise commands.CommandError("Author not connected to a voice channel.")

