from __future__ import annotations

import asyncio
import logging
import os
import re
from dataclasses import dataclass
from typing import Any

import discord
import praw
import requests
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

from book_store import PublishedBookStore

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("literature-bot")

GUTENDEX_URL = "https://gutendex.com/books/"


@dataclass(frozen=True)
class Settings:
    discord_token: str
    guild_id: int | None
    channel_id: int | None
    reddit_client_id: str
    reddit_client_secret: str
    reddit_user_agent: str
    database_path: str
    max_reddit_posts: int
    max_books_per_run: int
    gutendex_timeout: int

    @classmethod
    def from_env(cls) -> "Settings":
        required = (
            "DISCORD_BOT_TOKEN",
            "REDDIT_CLIENT_ID",
            "REDDIT_CLIENT_SECRET",
            "REDDIT_USER_AGENT",
        )
        missing = [key for key in required if not os.getenv(key)]
        if missing:
            raise RuntimeError(f"Variáveis obrigatórias ausentes: {', '.join(missing)}")

        return cls(
            discord_token=os.environ["DISCORD_BOT_TOKEN"],
            guild_id=_optional_int("DISCORD_GUILD_ID"),
            channel_id=_optional_int("DISCORD_CHANNEL_ID"),
            reddit_client_id=os.environ["REDDIT_CLIENT_ID"],
            reddit_client_secret=os.environ["REDDIT_CLIENT_SECRET"],
            reddit_user_agent=os.environ["REDDIT_USER_AGENT"],
            database_path=os.getenv("DATABASE_PATH", "data/books.sqlite3"),
            max_reddit_posts=_bounded_int("MAX_REDDIT_POSTS", 25, 1, 100),
            max_books_per_run=_bounded_int("MAX_BOOKS_PER_RUN", 8, 1, 20),
            gutendex_timeout=_bounded_int("GUTENDEX_TIMEOUT_SECONDS", 15, 3, 60),
        )


def _optional_int(name: str) -> int | None:
    value = os.getenv(name, "").strip()
    return int(value) if value else None


def _bounded_int(name: str, default: int, minimum: int, maximum: int) -> int:
    value = int(os.getenv(name, str(default)))
    return max(minimum, min(value, maximum))


class BookDiscovery:
    """Collects Reddit recommendations, extracts titles and resolves Gutenberg links."""

    def __init__(self, settings: Settings, published_books: PublishedBookStore) -> None:
        self.settings = settings
        self.published_books = published_books
        self.reddit = praw.Reddit(
            client_id=settings.reddit_client_id,
            client_secret=settings.reddit_client_secret,
            user_agent=settings.reddit_user_agent,
        )
        self.http = requests.Session()
        self.http.headers.update({"User-Agent": "LiteratureDiscordBot/1.0"})

    def _reddit_posts(self) -> list[dict[str, str]]:
        subreddit = self.reddit.subreddit("Literature")
        posts = []
        for submission in subreddit.new(limit=self.settings.max_reddit_posts):
            if submission.stickied:
                continue
            posts.append({
                "title": submission.title[:300],
                "text": (submission.selftext or "")[:1800],
                "url": f"https://www.reddit.com{submission.permalink}",
            })
        return posts

    def _extract_books(self, posts: list[dict[str, str]]) -> list[dict[str, str]]:
        """Extract explicitly formatted book titles without an external AI service."""
        books: list[dict[str, str]] = []
        seen: set[str] = set()

        patterns = (
            re.compile(r'(?P<title>[^.!?\n]{2,120}?)\s+by\s+(?P<author>[^.!?\n]{2,100})', re.IGNORECASE),
            re.compile(r'["“](?P<title>[^"”\n]{2,120})["”](?:\s+by\s+(?P<author>[^.!?\n]{2,100}))?', re.IGNORECASE),
            re.compile(r'\*(?P<title>[^*\n]{2,120})\*', re.IGNORECASE),
        )

        for post in posts:
            content = f"{post['title']}\n{post['text']}"
            for pattern in patterns:
                for match in pattern.finditer(content):
                    title = match.group("title").strip().strip("\\"'“”*_[]()")
                    author = (match.groupdict().get("author") or "").strip().strip("\\"'“”*_[]()")
                    normalized = _normalize(title)
                    if not title or not normalized or normalized in seen:
                        continue
                    seen.add(normalized)
                    books.append({"title": title[:200], "author": author[:160]})
                    if len(books) >= self.settings.max_books_per_run:
                        return books

        return books

    def _find_gutenberg(self, book: dict[str, str]) -> dict[str, Any] | None:
        query = " ".join(part for part in (book["title"], book["author"]) if part)
        response = self.http.get(
            GUTENDEX_URL,
            params={"search": query},
            timeout=self.settings.gutendex_timeout,
        )
        response.raise_for_status()
        results = response.json().get("results", [])
        if not results:
            return None

        target = _normalize(book["title"])
        candidates = sorted(
            results,
            key=lambda result: _title_score(target, _normalize(result.get("title", ""))),
            reverse=True,
        )
        best = candidates[0]
        if _title_score(target, _normalize(best.get("title", ""))) < 0.55:
            return None

        gutenberg_id = int(best["id"])
        if self.published_books.is_published(gutenberg_id):
            logger.info("Livro já publicado; ignorando Gutenberg ID %s", gutenberg_id)
            return None

        formats = best.get("formats", {})
        download_url = (
            formats.get("application/epub+zip")
            or formats.get("text/html; charset=utf-8")
            or formats.get("text/html")
            or formats.get("application/pdf")
        )
        if not download_url:
            return None

        authors = ", ".join(author.get("name", "") for author in best.get("authors", []))
        return {
            "gutenberg_id": gutenberg_id,
            "title": best.get("title", book["title"]),
            "author": authors or book["author"] or "Autor não identificado",
            "gutenberg_url": f"https://www.gutenberg.org/ebooks/{gutenberg_id}",
            "download_url": download_url,
            "reddit_title": book["title"],
        }

    def discover(self) -> tuple[list[dict[str, Any]], int]:
        posts = self._reddit_posts()
        books = self._extract_books(posts)
        matches = []
        for book in books:
            try:
                result = self._find_gutenberg(book)
            except (requests.RequestException, ValueError, KeyError) as exc:
                logger.warning("Falha ao consultar Gutendex para %r: %s", book["title"], exc)
                continue
            if result:
                matches.append(result)
        return matches, len(posts)


def _normalize(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()


def _title_score(target: str, candidate: str) -> float:
    if not target or not candidate:
        return 0.0
    if target == candidate:
        return 1.0
    target_words, candidate_words = set(target.split()), set(candidate.split())
    return len(target_words & candidate_words) / max(len(target_words), 1)


class LiteratureBot(commands.Bot):
    def __init__(self, settings: Settings) -> None:
        intents = discord.Intents.default()
        super().__init__(command_prefix="!", intents=intents)
        self.settings = settings
        self.published_books = PublishedBookStore(settings.database_path)
        self.discovery = BookDiscovery(settings, self.published_books)
        self.publication_lock = asyncio.Lock()

    async def setup_hook(self) -> None:
        if self.settings.guild_id:
            guild = discord.Object(id=self.settings.guild_id)
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)
            logger.info("Comandos sincronizados na guild %s", self.settings.guild_id)
        else:
            await self.tree.sync()
            logger.info("Comandos globais sincronizados")


settings = Settings.from_env()
bot = LiteratureBot(settings)


@bot.event
async def on_ready() -> None:
    logger.info("Bot conectado como %s", bot.user)


async def _publish_new_books(
    interaction: discord.Interaction,
    limit: int,
) -> None:
    try:
        matches, post_count = await asyncio.to_thread(bot.discovery.discover)
    except Exception:
        logger.exception("Falha durante a descoberta de livros")
        await interaction.followup.send(
            "Não consegui consultar o Reddit, a Gutendex ou o histórico SQLite desta vez. Verifique os logs.",
            ephemeral=True,
        )
        return

    matches = matches[: min(limit, settings.max_books_per_run)]
    if not matches:
        await interaction.followup.send(
            f"Consultei {post_count} publicações, mas não encontrei livros novos "
            "com correspondências confiáveis no catálogo do Project Gutenberg.",
            ephemeral=True,
        )
        return

    channel: Any = interaction.channel
    if settings.channel_id:
        channel = bot.get_channel(settings.channel_id)
        if channel is None:
            try:
                channel = await bot.fetch_channel(settings.channel_id)
            except discord.NotFound:
                await interaction.followup.send(
                    "O canal configurado em DISCORD_CHANNEL_ID não existe ou não está acessível.",
                    ephemeral=True,
                )
                return

    if not hasattr(channel, "send"):
        await interaction.followup.send("Não foi possível enviar mensagens nesse canal.", ephemeral=True)
        return

    await channel.send(
        f"📚 **Livros novos encontrados a partir de r/Literature** "
        f"({len(matches)} resultado(s), {post_count} publicação(ões) analisada(s))"
    )
    published_count = 0
    for book in matches:
        embed = discord.Embed(
            title=book["title"][:256],
            url=book["gutenberg_url"],
            description=f"**Autor:** {book['author']}\n"
                        f"**Arquivo/edição:** [Abrir no Project Gutenberg]({book['download_url']})",
            color=discord.Color.from_rgb(105, 75, 150),
        )
        embed.set_footer(text="Fonte de descoberta: r/Literature · Catálogo: Project Gutenberg")
        await channel.send(embed=embed)
        # Persist only after Discord confirms that the message was sent.
        await asyncio.to_thread(bot.published_books.mark_published, book)
        published_count += 1

    confirmation = f"Publiquei {published_count} livro(s) novo(s) em <#{channel.id}>."
    await interaction.followup.send(
        confirmation,
        ephemeral=(channel.id != interaction.channel_id),
    )


@bot.tree.command(
    name="literature",
    description="Busca livros novos mencionados no r/Literature e encontra edições no Project Gutenberg.",
)
@app_commands.describe(limit="Quantidade máxima de livros novos a publicar (1 a 10).")
@app_commands.checks.cooldown(1, 60)
async def literature(
    interaction: discord.Interaction,
    limit: app_commands.Range[int, 1, 10] = 5,
) -> None:
    await interaction.response.defer(thinking=True)
    # Serialize searches in this bot process so concurrent commands cannot publish duplicates.
    async with bot.publication_lock:
        await _publish_new_books(interaction, limit)


@literature.error
async def literature_error(
    interaction: discord.Interaction,
    error: app_commands.AppCommandError,
) -> None:
    if isinstance(error, app_commands.CommandOnCooldown):
        message = "Aguarde um minuto antes de executar a busca novamente."
    else:
        logger.exception("Erro no comando /literature", exc_info=error)
        message = "Ocorreu um erro ao executar o comando."
    if interaction.response.is_done():
        await interaction.followup.send(message, ephemeral=True)
    else:
        await interaction.response.send_message(message, ephemeral=True)


def main() -> None:
    bot.run(settings.discord_token)


if __name__ == "__main__":
    main()
