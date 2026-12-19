"""Owner-approval flow with a fake Telegram client (no network).  Run: .venv/bin/python tests/test_approvals.py"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("AGENT_TEST", "1")
import agent  # noqa: E402

sent = []          # (chat, text) of everything "sent to Telegram"


class Msg:
    _n = 100

    def __init__(self):
        Msg._n += 1
        self.id = Msg._n


async def fake_send(entity, text, **kw):
    sent.append((entity, text))
    return Msg()


agent.client.send_message = fake_send
agent.status_entity = "STATUS"
agent.me = type("Me", (), {"id": 1})()
agent.APPROVAL_TIMEOUT = 2


async def owner_says(allow, after=0.2):
    """Owner answers the newest 🔐 request by replying to it."""
    await asyncio.sleep(after)
    req = max(agent.approvals.values(), key=lambda v: v["msg_id"])
    agent.answer_approval(None, allow, req["msg_id"])


def check(name, cond):
    print(("ok   " if cond else "BAD  ") + name)
    return 0 if cond else 1


async def main():
    bad = 0
    outside = {"tool_name": "Read", "tool_input": {"file_path": "/etc/hostname"}}

    asyncio.create_task(owner_says(True))
    res = await agent.guard(outside, None, None)
    bad += check("file outside task folder: owner ALLOWS -> read goes ahead", res == {})
    bad += check("  ...and the request was posted to the status group only",
                 sent and sent[-1][0] == "STATUS" and "🔐" in sent[-1][1] and "/etc/hostname" in sent[-1][1])

    asyncio.create_task(owner_says(False))
    res = await agent.guard(outside, None, None)
    bad += check("file outside task folder: owner BLOCKS -> denied", res.get("hookSpecificOutput", {}).get("permissionDecision") == "deny")

    res = await agent.guard(outside, None, None)   # nobody answers
    bad += check("no answer in time -> denied", res.get("hookSpecificOutput", {}).get("permissionDecision") == "deny")

    n_before = len(sent)
    res = await agent.guard({"tool_name": "Read", "tool_input": {"file_path": os.path.join(agent.SECRETS, "tg.session")}}, None, None)
    bad += check("secrets: denied outright, owner not even asked",
                 res.get("hookSpecificOutput", {}).get("permissionDecision") == "deny" and len(sent) == n_before)

    res = await agent.guard({"tool_name": "Read", "tool_input": {"file_path": os.path.join(agent.WORK, "a.txt")}}, None, None)
    bad += check("file inside task folder: no question asked", res == {} and len(sent) == n_before)

    # Telegram actions beyond bot + status group
    async def fake_resolve(name):
        return ("me", "your Saved Messages") if name == "saved" else (("GROUP_X", "Friends group") if name == "friends" else (None, name))
    agent._resolve_chat = fake_resolve

    asyncio.create_task(owner_says(False))
    r = await agent.t_other.handler({"action": "send_message", "chat": "friends", "text": "hi all", "reason": "test"})
    bad += check("message to another group: owner BLOCKS -> nothing sent there",
                 "BLOCKED" in r["content"][0]["text"] and not any(c == "GROUP_X" for c, _ in sent))

    n_before = len(sent)
    r = await agent.t_other.handler({"action": "send_message", "chat": "saved", "text": "note", "reason": "test"})
    bad += check("Saved Messages: refused outright, owner not even asked",
                 "REFUSED" in r["content"][0]["text"] and len(sent) == n_before and ("me", "note") not in sent)

    r = await agent.t_other.handler({"action": "create_group", "chat": "New group", "reason": "test"})
    bad += check("create group with no answer -> blocked", "BLOCKED" in r["content"][0]["text"])

    r = await agent.t_other.handler({"action": "send_message", "chat": "nobody-xyz", "text": "x", "reason": "t"})
    bad += check("unknown chat -> refused without asking", "No chat found" in r["content"][0]["text"])

    tools = {t.name for t in agent.TG_TOOLS}
    bad += check("no direct group tools exist any more", not ({"send_to_group", "read_group"} & tools))
    print("\nALL PASSED" if not bad else f"\n{bad} FAILED")
    sys.exit(1 if bad else 0)


asyncio.run(main())
