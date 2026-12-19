"""Catch-up tests: the agent must never miss, repeat or replay a bot message across restarts.

No LLM and no real Telegram: a fake client and a fake Claude session. Runs in a second.
  .venv/bin/python tests/test_catchup.py
"""
import asyncio
import datetime as dt
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["AGENT_TEST"] = "1"
import agent  # noqa: E402

NOW = lambda: dt.datetime.now(dt.timezone.utc)  # noqa: E731


class Ent:
    def __init__(self, id, name):
        self.id, self.title, self.first_name, self.username = id, name, name, name


BOT, ME, STATUS = Ent(777, "tdsiitmbot"), Ent(1, "me"), Ent(-1001, "status")


class Msg:
    def __init__(self, id, text, sender=BOT, age=0, edited=None):
        self.id, self.text, self.sender_id, self._sender = id, text, sender.id, sender
        self.chat_id = BOT.id
        self.date = NOW() - dt.timedelta(seconds=age)
        self.edit_date = edited
        self.media, self.buttons, self.reply_to_msg_id, self.raw_text = None, None, None, text

    async def get_sender(self):
        return self._sender


class Event:
    def __init__(self, m):
        self.message, self.raw_text = m, m.text
        self.replies = []

    async def reply(self, text):
        self.replies.append(text)


class FakeClient:
    def __init__(self):
        self.history, self.sent = [], []

    async def get_messages(self, entity, limit=20, ids=None):
        return list(reversed(self.history[-limit:]))         # newest first, like Telegram

    async def send_message(self, entity, text="", **kw):
        self.sent.append(text)


class FakeClaude:
    prompts = []

    def __init__(self, options=None):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def query(self, prompt):
        FakeClaude.prompts.append(prompt)

    async def receive_response(self):
        if False:
            yield None


def fresh(mark=None):
    """Reset the agent's catch-up state as if the process had just started."""
    agent.client = FakeClient()
    agent.bot_entity, agent.status_entity, agent.me = BOT, STATUS, ME
    agent.inbox = asyncio.Queue()
    agent.seen_keys.clear(), agent.seen_ids.clear(), agent.caught_up_ids.clear()
    agent.state["paused"] = False
    if os.path.exists(agent.MARK_FILE):
        os.remove(agent.MARK_FILE)
    if mark is not None:
        agent.save_mark(mark)


def queued():
    out = []
    while not agent.inbox.empty():
        out.append(agent.inbox.get_nowait().id)
    return out


results = []


def check(name, cond, detail=""):
    results.append(cond)
    print(f"{'PASS' if cond else 'FAIL'}  {name}" + (f"   ({detail})" if detail and not cond else ""))


async def main():
    # C01 first run ever: start from now, do not replay old history
    fresh()
    agent.client.history = [Msg(50, "old results"), Msg(51, "old question")]
    n = await agent.sweep("startup")
    check("C01 first run replays nothing and sets the mark to the newest message",
          n == 0 and queued() == [] and agent.load_mark() == 51, f"n={n} mark={agent.load_mark()}")

    # C02 restart: a question arrived while the agent was down -> handled once, flagged late, owner told
    fresh(mark=100)
    agent.client.history = [Msg(100, "handled before"), Msg(101, "Q: what is 2+2? /answer sum VALUE", age=90)]
    n = await agent.sweep("startup")
    q = queued()
    check("C02 missed question is queued after restart", n == 1 and q == [101], f"n={n} q={q}")
    check("C03 it is flagged as late", 101 in agent.caught_up_ids)
    check("C04 owner is told in the status group", any("Caught up 1" in s for s in agent.client.sent), str(agent.client.sent))

    # C05 Telegram's own replay of the same message (client.catch_up) does not queue it twice
    await agent.on_message(Event(agent.client.history[-1]))
    check("C05 replayed duplicate is not queued again", queued() == [])

    # C06 a periodic sweep right after does not queue it a third time
    n = await agent.sweep("periodic check")
    check("C06 periodic sweep does not repeat a queued message", n == 0 and queued() == [])

    # C07 live message first, then the sweep sees it: queued once only
    fresh(mark=200)
    m = Msg(201, "live question")
    agent.client.history = [m]
    await agent.on_message(Event(m))
    n = await agent.sweep("periodic check")
    check("C07 live + sweep = queued once, not flagged late", queued() == [201] and n == 0 and 201 not in agent.caught_up_ids)

    # C08 a message at or below the mark (already handled before a restart) is skipped
    fresh(mark=300)
    await agent.on_message(Event(Msg(300, "handled")))
    await agent.on_message(Event(Msg(299, "older")))
    check("C08 already-handled messages are not redone", queued() == [])

    # C09 but an EDIT of an already-handled question is news and is queued
    await agent.on_message(Event(Msg(300, "handled (corrected)", edited=NOW())))
    check("C09 edit of a handled question is queued", queued() == [300])

    # C10 stale: a bot message older than CATCHUP_HOURS is skipped
    fresh(mark=400)
    agent.client.history = [Msg(401, "ancient", age=int(agent.CATCHUP_MAX_AGE.total_seconds()) + 60)]
    n = await agent.sweep("startup")
    check("C10 messages older than the catch-up window are skipped", n == 0 and queued() == [])

    # C11 our own messages in the bot chat are never treated as tasks
    fresh(mark=500)
    agent.client.history = [Msg(501, "/answer sum 4", sender=ME)]
    n = await agent.sweep("startup")
    check("C11 own messages are not queued", n == 0 and queued() == [])

    # C12 mark never moves backwards
    fresh(mark=600)
    agent.save_mark(550)
    check("C12 mark never goes backwards", agent.load_mark() == 600)

    # C13 run_task saves the mark and tells Claude a late message may already be answered
    if hasattr(agent, "solve"):                       # kit builds: the one place the LLM is called
        async def fake_solve(prompt, task_dir, transcript):
            FakeClaude.prompts.append(prompt)
            return "(done)", None
        agent.solve = fake_solve
    elif hasattr(agent, "ClaudeSDKClient"):
        agent.ClaudeSDKClient = FakeClaude
    else:
        print("SKIP  C13-C15 (no solve() and no Claude SDK client to replace)")
        return await tail()
    fresh(mark=700)
    late = Msg(701, "Q: late question", age=600)
    agent.client.history = [late]
    await agent.sweep("startup")
    await agent.run_task([agent.inbox.get_nowait()])
    check("C13 run_task saves the mark after the task", agent.load_mark() == 701, f"mark={agent.load_mark()}")
    check("C14 late task prompt tells Claude to check history first", "arrived while the agent was offline"
          in FakeClaude.prompts[-1])
    await agent.on_message(Event(Msg(702, "Q: on-time question")))
    await agent.run_task([agent.inbox.get_nowait()])
    check("C15 on-time task prompt has no late note", "offline" not in FakeClaude.prompts[-1] and agent.load_mark() == 702)
    await tail()


async def tail():

    # C16 a crash mid-task (process dies) leaves the mark unchanged, so the restart redoes it
    fresh(mark=800)
    agent.client.history = [Msg(801, "Q: x")]
    await agent.on_message(Event(agent.client.history[0]))   # queued, then the process "dies" before run_task
    agent.seen_keys.clear(), agent.seen_ids.clear()           # new process: memory is empty
    agent.inbox = asyncio.Queue()
    n = await agent.sweep("startup")
    check("C16 task cut off by a crash is picked up again after restart", n == 1 and queued() == [801])

    # C17 an owner command sent before startup (replayed by catch-up) is ignored
    fresh()
    old = Msg(900, "!pause", sender=ME, age=600)
    ev = Event(old)
    await agent.on_owner_command(ev)
    check("C17 stale !pause from before startup is ignored", agent.state["paused"] is False and ev.replies == [])
    ev = Event(Msg(901, "!pause", sender=ME))
    await agent.on_owner_command(ev)
    check("C18 a fresh !pause still works", agent.state["paused"] is True)
    agent.state["paused"] = False

    if os.path.exists(agent.MARK_FILE):
        os.remove(agent.MARK_FILE)
    print(f"\n{sum(results)}/{len(results)} passed")
    sys.exit(0 if all(results) else 1)


asyncio.run(main())
