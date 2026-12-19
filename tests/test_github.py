"""github_action: every change asks the owner, nothing without Allow, no delete, token never exposed.
GitHub and Telegram are simulated.  Run: .venv/bin/python tests/test_github.py"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("AGENT_TEST", "1")
import agent  # noqa: E402

FAKE_TOKEN = "github_pat_FAKE0000000000000000000000000000"
agent.GITHUB_TOKEN = FAKE_TOKEN
agent.SECRET_VALUES.append(FAKE_TOKEN)
calls, asked = [], []
decision = {"allow": False}


def fake_gh(method, path, body=None):
    calls.append((method, path, body))
    if path == "/user":
        return 200, {"login": "me-user"}
    if method == "GET":
        return 404, {"message": "Not Found"}
    return 201, {"html_url": f"https://github.com/me-user/x{path}", "full_name": "me-user/x", "content": {"html_url": "u"}}


async def fake_ask(what, timeout=None):
    asked.append(what)
    return decision["allow"]


agent._gh = fake_gh
agent.ask_owner = fake_ask
bad = 0


def check(name, cond):
    global bad
    print(("ok   " if cond else "BAD  ") + name)
    bad += not cond


def txt(r):
    return r["content"][0]["text"]


async def main():
    d = os.path.join(agent.WORK, "ghtest")
    os.makedirs(d, exist_ok=True)
    good = os.path.join(d, "index.html")
    open(good, "w").write("<h1>hello</h1>")
    secret_file = os.path.join(d, "leak.txt")
    open(secret_file, "w").write("token=" + FAKE_TOKEN)

    check("token removed from the environment", "GITHUB_TOKEN" not in os.environ)

    n = len(calls)
    decision["allow"] = False
    r = await agent.t_github.handler({"action": "create_repo", "name": "proof-1"})
    check("create_repo: owner was asked with the exact repo", asked and "CREATE PUBLIC repo  me-user/proof-1" in asked[-1])
    check("create_repo BLOCKED -> no POST to GitHub", not any(c[0] == "POST" for c in calls[n:]) and "BLOCKED" in txt(r))

    decision["allow"] = True
    n = len(calls)
    r = await agent.t_github.handler({"action": "create_repo", "name": "proof-1", "private": True})
    check("create_repo ALLOWED -> one POST /user/repos (private)",
          [c[:2] for c in calls[n:]] == [("POST", "/user/repos")] and calls[-1][2]["private"] is True)

    n = len(calls)
    r = await agent.t_github.handler({"action": "write_file", "repo": "proof-1", "path": "index.html", "local_path": good})
    check("write_file ALLOWED -> PUT contents", calls[-1][0] == "PUT" and "/contents/index.html" in calls[-1][1])
    check("owner saw a preview of the file", "<h1>hello</h1>" in asked[-1])

    n, na = len(calls), len(asked)
    r = await agent.t_github.handler({"action": "write_file", "repo": "proof-1", "path": "a.txt", "local_path": "/etc/hostname"})
    check("file outside task folder -> refused, owner not asked, no call", "REFUSED" in txt(r) and len(asked) == na and len(calls) == n)
    r = await agent.t_github.handler({"action": "write_file", "repo": "proof-1", "path": "a.txt",
                                      "local_path": os.path.join(agent.SECRETS, "tg.session")})
    check("login file -> refused", "REFUSED" in txt(r))
    r = await agent.t_github.handler({"action": "write_file", "repo": "proof-1", "path": "a.txt", "local_path": secret_file})
    check("file containing the token -> refused before asking", "REFUSED" in txt(r) and len(asked) == na)
    r = await agent.t_github.handler({"action": "write_file", "repo": "proof-1", "path": "../../x", "content": "x"})
    check("path traversal in repo path -> refused", "REFUSED" in txt(r))

    r = await agent.t_github.handler({"action": "create_repo", "name": "someone-else/evil"})
    check("another owner's repo name is forced into YOUR account", calls[-1][2]["name"] == "evil" and "me-user/evil" in asked[-1])

    r = await agent.t_github.handler({"action": "enable_pages", "repo": "proof-1"})
    check("enable_pages asks and says the site becomes public", "public" in asked[-1].lower() and calls[-1][1].endswith("/pages"))
    r = await agent.t_github.handler({"action": "create_gist", "local_paths": [good], "public": False})
    check("create_gist asks and sends only task-folder files", calls[-1][1] == "/gists" and "index.html" in calls[-1][2]["files"])

    na, n = len(asked), len(calls)
    r = await agent.t_github.handler({"action": "repo_info", "repo": "proof-1"})
    check("repo_info is read-only and doesn't ask", len(asked) == na and calls[-1][0] == "GET")

    check("NO delete call ever made", not any(c[0] == "DELETE" for c in calls))
    check("the tool has no delete action", "delete" not in str(agent.t_github.input_schema).lower())
    outputs = " ".join(asked) + " ".join(str(c) for c in calls if c[0] != "GET")
    check("token never appears in questions or request bodies", FAKE_TOKEN not in outputs)

    agent.GITHUB_TOKEN = ""
    r = await agent.t_github.handler({"action": "create_repo", "name": "x"})
    check("without a token it says so and does nothing", "not connected" in txt(r))
    print("\nALL PASSED" if not bad else f"\n{bad} FAILED")
    sys.exit(1 if bad else 0)


asyncio.run(main())
