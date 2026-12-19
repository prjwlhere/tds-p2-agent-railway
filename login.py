"""Run this once on your own computer. It logs in to Telegram, asks for your keys and writes railway-variables.txt,
which you paste into Railway.        pip install telethon        python login.py"""
import asyncio
import getpass
import os
import re
import sys

try:
    from telethon import TelegramClient, utils
    from telethon.sessions import StringSession
except ImportError:
    sys.exit("First run:  pip install telethon")

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "railway-variables.txt")
BOT = "tdsiitmbot"


async def main():
    print("What you paste as a key, hash or password stays invisible. That is normal.\n")
    print("1) TELEGRAM   https://my.telegram.org -> API development tools")
    while True:
        api_id = input("   API ID (a number): ").strip()
        api_hash = getpass.getpass("   API hash (hidden): ").strip()
        if api_id.isdigit() and re.fullmatch(r"[0-9a-fA-F]{32}", api_hash):
            break
        print("   That does not look right: the ID is a number, the hash has 32 letters and digits.")
    v = {"TG_API_ID": api_id, "TG_API_HASH": api_hash}
    client = TelegramClient(StringSession(), int(api_id), api_hash, device_model="TDS P2 agent (Railway)")
    await client.connect()
    try:
        print("   Telegram sends a login code to your app. Type it only here, never in a chat.")
        await client.start(phone=lambda: input("   Phone with country code (+91...): ").strip(),
                           password=lambda: getpass.getpass("   Two-step password (hidden): "))
        me = await client.get_me()
        print(f"   Logged in as {'@' + me.username if me.username else me.first_name}")
        while not any(m.out for m in await client.get_messages(BOT, limit=20)):
            input(f"   Open @{BOT} in Telegram and press START, then press Enter here... ")
        groups = [d async for d in client.iter_dialogs(limit=300) if d.is_group and "TDS P2 Agent" not in d.name][:40]
        print("\n2) P2 GROUP")
        for i, d in enumerate(groups, 1):
            print(f"   {i:>2}. {d.name}")
        a = input("   Number of your P2 group (Enter = none yet): ").strip()
        if a.isdigit() and 1 <= int(a) <= len(groups):
            v["P2_GROUP"] = str(utils.get_peer_id(groups[int(a) - 1].entity))
        v["TG_SESSION"] = client.session.save()
    finally:
        await client.disconnect()

    print("\n3) AI KEYS   at least one; a second one takes over when the first runs out")
    chain = []
    while not chain:
        for name, url in (("gemini", "https://aistudio.google.com/apikey"), ("nvidia", "https://build.nvidia.com"),
                          ("openrouter", "https://openrouter.ai/keys"), ("groq", "https://console.groq.com/keys")):
            key = getpass.getpass(f"   {name:<10} {url}  (hidden, Enter = skip): ").strip()
            if key:
                v[f"{name.upper()}_API_KEY"] = key
                chain.append(name)
    v["LLM_CHAIN"] = ",".join(chain)

    print("\n4) GITHUB (optional)   https://github.com/settings/tokens -> classic token, ONLY repo, workflow, gist")
    tok = getpass.getpass("   token (hidden, Enter = skip): ").strip()
    if tok:
        v["GITHUB_TOKEN"] = tok

    print("\n5) AUTO MODE   May the agent act under your name without asking? It could create repos, commit files, publish")
    print("   pages and post in your P2 group or other chats. If not, it asks in Telegram and skips when you don't answer.")
    v["AUTO_MODE"] = "on" if input("   Turn auto mode on? [y/N] ").strip().lower() in ("y", "yes") else "off"

    fd = os.open(OUT, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write("".join(f"{k}={x}\n" for k, x in v.items()))
    print(f"\nSaved: {OUT}\nPaste its lines into Railway > your service > Variables > Raw Editor, then DELETE the file.\n"
          "Whoever has it controls your Telegram account: never share, upload or commit it.")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, EOFError):
        sys.exit("\nStopped. Nothing was saved.")
