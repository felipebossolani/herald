"""Slack and Discord incoming webhooks against contract-checked fakes (no live network)."""

from __future__ import annotations

from datetime import date

from herald.notify import Briefing
from herald.notify.chat import DiscordNotifier, SlackNotifier
from tests.conftest import make_ctx
from tests.fakes import discord, slack
from tests.test_notify import briefing

STORIES = 40
LONG_MD = "# Herald — 30/11\n\n" + "\n\n".join(
    f"### Story (#{i:02d})\n\n" + "Words of the summary. " * 40 for i in range(1, STORIES + 1)
)


def notifier(cls, url: str, ctx):
    n = cls({"webhook_url": url}, ctx)
    n.slept = []

    async def sleep(seconds):
        n.slept.append(seconds)

    n.sleep = sleep
    return n


async def test_Should_WaitAndResendTheSameMessage_When_DiscordAnswers429(tmp_path):
    fake = discord.FakeDiscord(script=[204, 429])
    n = notifier(DiscordNotifier, discord.URL, make_ctx(tmp_path, fake.transport()))

    res = await n.send(Briefing(date(2026, 11, 30), "en", LONG_MD, [], "Herald"))

    assert res.ok, res.detail
    assert n.slept == [1.5]
    contents = [r["content"] for r in fake.requests]
    assert contents[1] == contents[2]  # the rate-limited message, sent again
    assert len(contents) == int(res.detail.split()[0]) + 1
    text = "".join(contents)
    assert all(f"(#{i:02d})" in text for i in range(1, STORIES + 1))


async def test_Should_FailNamingTheMessage_When_DiscordKeepsRateLimiting(tmp_path):
    fake = discord.FakeDiscord(script=[204, 429, 429, 429])
    n = notifier(DiscordNotifier, discord.URL, make_ctx(tmp_path, fake.transport()))

    res = await n.send(Briefing(date(2026, 11, 30), "en", LONG_MD, [], "Herald"))

    assert not res.ok and res.detail.startswith("message 2/") and "HTTP 429" in res.detail
    assert len(fake.requests) == 4 and n.slept == [1.5, 1.5]


async def test_Should_NotRetry_When_DiscordRejectsTheMessage(tmp_path):
    fake = discord.FakeDiscord(script=[404])
    n = notifier(DiscordNotifier, discord.URL, make_ctx(tmp_path, fake.transport()))

    res = await n.send(briefing())

    assert not res.ok and "HTTP 404" in res.detail and "Unknown Webhook" in res.detail
    assert len(fake.requests) == 1 and n.slept == []


async def test_Should_NeverMentionAnyone_When_FeedTextLooksLikeAMention(tmp_path):
    fake = discord.FakeDiscord()
    n = notifier(DiscordNotifier, discord.URL, make_ctx(tmp_path, fake.transport()))
    md = "# Herald\n\n### <@123456789012345678> and @everyone in a headline\n\nText."

    assert (await n.send(Briefing(date(2026, 11, 30), "en", md, [], "Herald"))).ok

    assert fake.requests[0]["allowed_mentions"] == {"parse": []}
    assert fake.requests[0]["flags"] == 4


async def test_Should_RetryAfterTheWait_When_SlackAnswers429(tmp_path):
    fake = slack.FakeSlack(script=["rate_limited"])
    n = notifier(SlackNotifier, slack.URL, make_ctx(tmp_path, fake.transport()))

    res = await n.send(briefing())

    assert res.ok and n.slept == [2.0]
    assert len(fake.requests) == 2 and fake.requests[0] == fake.requests[1]


async def test_Should_ReportSlacksErrorString_When_TheWebhookIsGone(tmp_path):
    fake = slack.FakeSlack(script=["channel_not_found"])
    n = notifier(SlackNotifier, slack.URL, make_ctx(tmp_path, fake.transport()))

    res = await n.send(briefing())

    assert not res.ok and res.detail == "HTTP 404: channel_not_found" and n.slept == []
