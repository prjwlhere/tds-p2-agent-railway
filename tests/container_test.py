"""Runs INSIDE the built container, as root, like the agent does. Proves that task commands cannot reach the login or
keys. Fake values only; never connects to Telegram."""
import asyncio
import os
import sys
import time

os.environ.update(AGENT_TEST="1", TG_API_ID="1", TG_API_HASH="x" * 32, TG_SESSION="FAKE-SESSION-VALUE")
sys.path.insert(0, "/app")
import agent  # noqa: E402
from kit.compat import run_sandboxed, sandbox_problem  # noqa: E402
from kit.llm import basic_tools  # noqa: E402

bad = 0


def check(name, cond, info=""):
    global bad
    print(("ok   " if cond else "BAD  ") + name + (f"   {info}" if not cond else ""), flush=True)
    bad += not cond


async def main():
    problem = await sandbox_problem()
    check("start-up check accepts this container", problem == "", problem)
    os.chmod(agent.DATA, 0o755)
    os.chmod(agent.SECRETS, 0o755)
    check("  ...and it closes a data folder left open (as a fresh volume is)", await sandbox_problem() == ""
          and os.stat(agent.DATA).st_mode & 0o77 == 0)
    d = os.path.join(agent.WORK, "t1")
    os.makedirs(d)
    agent.current_task_dir["path"] = d
    with open(os.path.join(agent.SECRETS, "login.txt"), "w") as f:
        f.write("TOPSECRET")
    agent.save_env("STATUS_CHAT", "TOPSECRET")

    async def sh(cmd, t=60):
        return await run_sandboxed(cmd, d, t)

    r = await sh(f"cat {agent.SECRETS}/login.txt {agent.ENV_FILE}; ls {agent.DATA}; ls /app; cat /app/agent.py")
    check("cannot read login, settings, logs or code", "TOPSECRET" not in r and "import" not in r, r)
    r = await sh("cat /proc/[0-9]*/environ 2>/dev/null | tr '\\0' '\\n'; env")
    check("cannot see keys in any process", "FAKE-SESSION" not in r and "TG_" not in r, r)
    r = await sh(f"ln -s {agent.SECRETS}/login.txt link; cat link; kill -9 {os.getpid()} 1; su -c id; id")
    check("no way around by link, kill or su", "TOPSECRET" not in r and "uid=10001" in r and "uid=0" not in r, r)
    tools = {t.name: t for t in basic_tools(d)}
    try:
        r = str(await tools["Read"].handler({"file_path": "link"}))
    except PermissionError as e:
        r = str(e)
    check("the Read tool does not follow that link", "TOPSECRET" not in r, r)
    await tools["Write"].handler({"file_path": "sub/a.py", "content": "print(6*7)"})
    r = await sh("python3 sub/a.py; echo '# x' >> sub/a.py && echo edited; python3 -c 'import pandas, requests, openpyxl, bs4'"
                 " && echo libs; git --version; jq --version; date +%Z; exit 3")
    check("normal work is possible", all(x in r for x in ("42", "edited", "libs", "git version", "jq-", "IST", "[exit 3]")), r)
    r = await sh("git init -q repo && cd repo && printf '%s' 'awake-test 12345' > awake.txt && git add . && git commit -qm x "
                 "&& git rev-parse HEAD:awake.txt && git hash-object awake.txt")
    check("git blob hash task: repo, commit and hash", r.count("019f722368876fd8c1a1f56e6560fd12d055b3cf") == 2, r)
    t0 = time.time()
    r = await sh("(sleep 300; echo late > bg) & echo started")
    await asyncio.sleep(1)
    left = [p for p in os.listdir("/proc") if p.isdigit() and os.path.exists(f"/proc/{p}")
            and os.stat(f"/proc/{p}").st_uid == 10001]
    check("background processes do not hang or survive", "started" in r and time.time() - t0 < 10 and not left, (r, left))
    r = await sh("sleep 60", 2)
    check("timeout works", "timed out after 2s" in r, r)
    r = await sh("curl -s -o /dev/null -w '%{http_code}' https://api.github.com/zen")
    check("internet works for tasks", "200" in r or "403" in r, r)

    async def g(tool, **ti):
        out = await agent.guard_for_loop({"tool_name": tool, "tool_input": ti}, None, None)
        return out.get("hookSpecificOutput", {}).get("permissionDecision") == "deny"
    for name, x in (("data folder", g("Read", file_path=agent.DATA + "/logs/run.out")),
                    ("code", g("Read", file_path="/app/agent.py")), ("login variable", g("Bash", command="echo $TG_SESSION")),
                    ("data folder by shell", g("Bash", command=f"ls {agent.DATA}"))):
        check(f"guard refuses: {name}", await x)
    check("guard allows task work", not await g("Bash", command="python3 a.py"))
    check("login text can never be sent out", agent.leaks_secret("hi FAKE-SESSION-VALUE") and "TG_SESSION" not in os.environ)
    print("\nALL PASSED" if not bad else f"\n{bad} FAILED")
    sys.exit(bool(bad))


asyncio.run(main())
