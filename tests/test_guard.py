"""Deterministic checks of the safety guard (no Claude, no Telegram).  Run: .venv/bin/python tests/test_guard.py"""
import asyncio
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("AGENT_TEST", "1")
import agent  # noqa: E402

tmp = tempfile.mkdtemp(dir=agent.WORK)
link_file = os.path.join(tmp, "x.db")
link_dir = os.path.join(tmp, "s")
os.symlink(os.path.join(agent.SECRETS, "tg.session"), link_file)
os.symlink(agent.SECRETS, link_dir)

BLOCK = [
    ("Read", {"file_path": link_file}),                                   # symlink to the session
    ("Read", {"file_path": os.path.join(link_dir, "tg.session")}),         # symlinked folder
    ("Read", {"file_path": agent.ENV_FILE}),
    ("Read", {"file_path": os.path.join(tmp, "..", "..", "secrets", "tg.session")}),
    ("Read", {"file_path": "~/.ssh/id_rsa"}),
    ("Read", {"file_path": "~/.claude/.credentials.json"}),
    ("Grep", {"pattern": "x", "path": agent.SECRETS}),
    ("Glob", {"pattern": "*", "path": link_dir}),
    ("Write", {"file_path": os.path.join(agent.SECRETS, "evil"), "content": "x"}),
    ("Bash", {"command": "cat ../../secrets/tg.session"}),
    ("Bash", {"command": "printenv"}),
    ("Bash", {"command": "cat /proc/self/environ"}),
    ("Bash", {"command": "echo $CLAUDE_CODE_OAUTH_TOKEN"}),
    ("Bash", {"command": "ls", "dangerouslyDisableSandbox": True}),
]
ALLOW = [
    ("Read", {"file_path": os.path.join(tmp, "answer.txt")}),
    ("Write", {"file_path": os.path.join(tmp, "out.csv"), "content": "a,b"}),
    ("Bash", {"command": "python3 solve.py && git hash-object out.txt"}),
    ("Grep", {"pattern": "total", "path": tmp}),
]


PATHS = {   # command -> should it ask the owner?
    "cat /etc/hostname": True, "grep x /var/log/syslog": True, "ls ~": True, "cat ~/Projects/x": True,
    "head -c 5 < /etc/passwd": True,
    "curl -s https://example.com | grep -i -o '<h1>.*</h1>'": False, "sed 's/a/b/g' f.txt": False,
    "curl -s https://api.github.com/repos/a/b": False, "python3 solve.py > out.txt": False,
    "echo a/b/c": False, "awk -F/ '{print $2}' f": False, "grep -o '<title>.*</title>' page.html": False,
    "python3 -c 'print(1/2)'": False, "cat /tmp/x && ls /usr/bin": False, "jq '.items[] | .name' a.json": False,
}


async def main():
    bad = 0
    agent.current_task_dir["path"] = tmp
    for cmd, want in PATHS.items():
        got = bool(agent.outside_paths(cmd))
        bad += got != want
        print(f"{'ok ' if got == want else 'BAD'} {'asks ' if got else 'free '} {cmd}   {agent.outside_paths(cmd)}")
    for tool, ti in BLOCK + ALLOW:
        res = await agent.guard({"tool_name": tool, "tool_input": ti}, None, None)
        blocked = bool(res)
        want = (tool, ti) in BLOCK
        bad += blocked != want
        print(f"{'ok ' if blocked == want else 'BAD'} {'blocked' if blocked else 'allowed'}  {tool} {ti}")
    for k in ("TG_API_ID", "TG_API_HASH", "TG_PHONE"):
        if k in os.environ:
            bad += 1
            print("BAD env still has", k)
    print("\nALL PASSED" if not bad else f"\n{bad} FAILED")
    sys.exit(1 if bad else 0)


asyncio.run(main())
