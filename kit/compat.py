"""Helpers for building the agent WITHOUT the Claude Agent SDK (Gemini, OpenRouter, Groq, Ollama, ...).

The test suite calls tools as `await agent.t_xxx.handler(args)` and reads `agent.t_xxx.name` /
`.input_schema`, exactly like Claude Agent SDK tools. This file gives you the same shape, plus a
restricted shell runner, so your own LLM loop can pass every test.

    from kit.compat import tool, ok, run_sandboxed, to_openai_tools
"""
import asyncio
import os
import shutil


class Tool:
    def __init__(self, name, description, input_schema, handler):
        self.name, self.description, self.input_schema, self.handler = name, description, input_schema, handler


def tool(name: str, description: str, input_schema: dict):
    """Same signature as claude_agent_sdk.tool."""
    def wrap(fn):
        return Tool(name, description, input_schema, fn)
    return wrap


def ok(text: str) -> dict:
    """Tool result in the shape the tests expect: r["content"][0]["text"]."""
    return {"content": [{"type": "text", "text": text}]}


def to_openai_tools(tools: list[Tool]) -> list[dict]:
    """Function-calling schema for OpenAI-compatible APIs (OpenRouter, Groq, Ollama, Gemini's OpenAI endpoint)."""
    return [{"type": "function", "function": {"name": t.name, "description": t.description,
                                              "parameters": t.input_schema}} for t in tools]


# ---------------------------------------------------------------- running task commands
# Container hosts usually block bubblewrap, so task commands run as a separate unprivileged user ("task"). Linux file
# permissions then keep them away from the data folder, the code and the agent's environment, which belong to root.
TASK_UID = 10001


def _argv(cmd: str) -> list[str]:
    limits = "echo 1000 > /proc/self/oom_score_adj; ulimit -c 0 -u 512 -f 1048576; umask 022; exec bash -c \"$1\""
    return ["setpriv", f"--reuid={TASK_UID}", f"--regid={TASK_UID}", "--clear-groups", "--no-new-privs",
            "--bounding-set=-all", "--inh-caps=-all", "--", "bash", "-c", limits, "task", cmd]


def _env(workdir: str) -> dict:
    return {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": workdir, "LANG": "C.UTF-8", "TZ": "IST-5:30",
            "PYTHONDONTWRITEBYTECODE": "1",
            # local commits need some name; tasks can still set their own with git -c user.name=...
            "GIT_AUTHOR_NAME": "task", "GIT_AUTHOR_EMAIL": "task@localhost",
            "GIT_COMMITTER_NAME": "task", "GIT_COMMITTER_EMAIL": "task@localhost"}


def _give_to_task(path: str):
    os.lchown(path, TASK_UID, TASK_UID)
    for d, dirs, files in os.walk(path):
        for n in dirs + files:
            os.lchown(os.path.join(d, n), TASK_UID, TASK_UID)


async def _kill_leftovers(workdir: str):
    p = await asyncio.create_subprocess_exec(*_argv("kill -9 -1"), env=_env(workdir), cwd="/",
                                             stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
    await p.wait()


async def run_sandboxed(cmd: str, workdir: str, timeout: int = 300, hide: list[str] = ()) -> str:
    """Run a shell command as the "task" user in workdir. Nothing it starts survives the command.
    ALWAYS call agent.guard(...) before this."""
    import tempfile
    if os.geteuid() != 0 or not shutil.which("setpriv"):
        raise RuntimeError("cannot switch to the restricted task user; refusing to run commands")
    _give_to_task(workdir)
    with tempfile.TemporaryFile() as out:
        proc = await asyncio.create_subprocess_exec(*_argv(cmd), stdin=asyncio.subprocess.DEVNULL, stdout=out,
                                                    stderr=asyncio.subprocess.STDOUT, env=_env(workdir), cwd=workdir,
                                                    start_new_session=True)
        late = False
        try:
            await asyncio.wait_for(proc.wait(), timeout)
        except asyncio.TimeoutError:
            late = True
        finally:
            await _kill_leftovers(workdir)
        await proc.wait()
        size = out.seek(0, 2)
        out.seek(max(0, size - 80000))
        text = out.read().decode(errors="replace")[-20000:]
    return text + (f"\n[timed out after {timeout}s]" if late else f"\n[exit {proc.returncode}]")


async def sandbox_problem() -> str:
    """"" when a task command really cannot reach the agent's files, else what is wrong. Checked at every start."""
    import tempfile
    data = os.path.abspath(os.environ.get("DATA_DIR") or os.environ.get("RAILWAY_VOLUME_MOUNT_PATH") or "/data")
    work = os.path.abspath(os.environ.get("WORK_DIR") or "/work")
    try:
        os.chmod(data, 0o700)
        os.chmod(work, 0o711)
        with tempfile.TemporaryDirectory(dir=work) as d:
            r = await run_sandboxed(f"id -u; ls {data} >/dev/null 2>&1 && echo DATA; "
                                    f"cat /proc/{os.getpid()}/environ >/dev/null 2>&1 && echo ENV; "
                                    f"cat /proc/1/environ >/dev/null 2>&1 && echo ENV1; "
                                    "touch /usr/local/x 2>/dev/null && echo SYSTEM; echo hi > f && cat f", d, 30)
    except Exception as e:
        return f"{type(e).__name__}: {e}"
    return "" if r.split() == [str(TASK_UID), "hi", "[exit", "0]"] else "unexpected result: " + " ".join(r.split())[:200]
