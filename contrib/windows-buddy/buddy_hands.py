"""Buddy's hands: a Claude Agent SDK session (Claude Code's engine) for what the screen alone can't do:
files and folders, the web, a terminal, code. Freefall's planner hands a request over with
`done "HANDS: <request>"`; buddy calls Hands.run() and speaks the answer when it's ready.

Reading (files, search, web) runs straight away. Anything that changes something (writing files,
commands, edits) is asked out loud first: buddy says "Should I ...?" and waits for yes / no.
Uses ANTHROPIC_API_KEY. BUDDY_HANDS=off turns it off; BUDDY_HANDS_MODEL picks the model.
"""
import asyncio
import os
import re
import threading

READ_ONLY = {"Read", "Glob", "Grep", "LS", "WebSearch", "WebFetch", "TodoWrite", "NotebookRead", "Task", "Agent",
             "ToolSearch", "ListMcpResourcesTool", "ReadMcpResourceTool"}
SAFE_BASH = re.compile(r"^\s*(?:ls|dir|pwd|cd|cat|type|head|tail|wc|where|which|whoami|date|echo|find|tree|"
                       r"git (?:status|log|diff|show|branch)|python --version|node --version)\b[^;|&><`$]*$", re.I)
SAFE_PS = re.compile(r"^\s*(?:Get-ChildItem|gci|ls|dir|Get-Item|Get-Content|gc|cat|type|Test-Path|Resolve-Path|"
                     r"Get-Location|pwd|Get-Date|Measure-Object|Select-Object|Sort-Object|Where-Object|"
                     r"Format-Table|Format-List|Select-String)(?=\s|$)(?:[^;&><`$(){}]|\$env:\w+|\$_\.\w+)*$", re.I)
HANDOFF = re.compile(r"^\s*HANDS:\s*(.+)$", re.I | re.S)

VOICE_RULES = (
    "You are the hands of a voice assistant called Jarvis, working on the user's own computer. The user speaks to "
    "you and your final answer is read aloud: one to three short spoken sentences, plain words, no markdown, no "
    "lists, no code, no file paths longer than needed. Put anything long (documents, code, tables, research "
    "notes) into a file, in ~/Documents/Jarvis unless the user said where, and say where it is. Do the work "
    "yourself; ask a question only when you truly can't guess. To look at files and folders use Glob, Grep, Read and LS, not shell commands. If the request names a window title, the file or folder in it is probably "
    "what they mean: search the whole home folder for it before asking where it is. Reply in the language the user spoke."
)


def handoff(result_text):
    """'HANDS: find my resume' -> 'find my resume'; None for an ordinary result."""
    m = HANDOFF.match(result_text or "")
    return m[1].strip().strip('"') if m else None


def needs_ok(tool, args):
    """None when a tool call can run without asking, else the question to ask out loud."""
    if tool in READ_ONLY or tool.startswith("mcp__") and re.search(r"__(?:get|list|search|read|fetch|find)", tool):
        return None
    if tool in ("Bash", "PowerShell"):
        cmd = str(args.get("command", ""))
        if (SAFE_BASH if tool == "Bash" else SAFE_PS).match(cmd) and (tool == "Bash" or all(
                SAFE_PS.match(part) for part in cmd.split("|"))):
            return None
        what = args.get("description") or cmd
        return f"run this command: {what[:120]}"
    if tool in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
        name = os.path.basename(str(args.get("file_path") or args.get("notebook_path") or "a file"))
        return f"{'create' if tool == 'Write' else 'change'} the file {name}"
    return f"use {tool}"


def available():
    if os.environ.get("BUDDY_HANDS", "").lower() in ("off", "0", "no") or not os.environ.get("ANTHROPIC_API_KEY"):
        return False
    try:
        import claude_agent_sdk  # noqa: F401
        return True
    except ImportError:
        return False


class Hands:
    """One warm Agent SDK session on its own thread. run() returns at once; on_done(text) fires later."""

    def __init__(self, ask, on_done, on_step=print):
        self.ask, self.on_done, self.on_step = ask, on_done, on_step
        self.busy, self.client = False, None
        self.loop = asyncio.new_event_loop()
        threading.Thread(target=self.loop.run_forever, daemon=True).start()
        self._lock = None

    # --- called from buddy's threads
    def run(self, request):
        self.busy = True
        asyncio.run_coroutine_threadsafe(self._job(request), self.loop)

    def stop(self):
        if self.busy and self.client is not None:
            asyncio.run_coroutine_threadsafe(self.client.interrupt(), self.loop)

    # --- on the hands thread
    def _options(self):
        from claude_agent_sdk import ClaudeAgentOptions, PermissionResultAllow, PermissionResultDeny

        async def gate(tool, args, context):
            question = needs_ok(tool, args)
            if question is None:
                return PermissionResultAllow(updated_input=args)
            ok = await asyncio.get_running_loop().run_in_executor(None, self.ask, f"Should I {question}?")
            return PermissionResultAllow(updated_input=args) if ok else \
                PermissionResultDeny(message="The user said no. Don't do it; tell them what you would have done.")

        return ClaudeAgentOptions(
            system_prompt={"type": "preset", "preset": "claude_code", "append": VOICE_RULES},
            model=os.environ.get("BUDDY_HANDS_MODEL", "claude-sonnet-5-5"),
            cwd=os.path.expanduser("~"),
            setting_sources=[],  # not your Claude Code plugins and hooks: buddy's own, predictable setup
            can_use_tool=gate,
            max_turns=40,
            max_budget_usd=float(os.environ.get("BUDDY_HANDS_BUDGET", "1.0")),  # per request
        )

    async def _job(self, request):
        from claude_agent_sdk import AssistantMessage, ClaudeSDKClient, ResultMessage, TextBlock, ToolUseBlock
        self._lock = self._lock or asyncio.Lock()
        text, cost = "", None
        async with self._lock:  # one request at a time; a second one waits its turn
            try:
                if limit_reached():
                    return self._finish("Today's AI limit is used up, so I can't do that now.", None)
                if self.client is None:
                    self.client = ClaudeSDKClient(options=self._options())
                    await self.client.connect()
                await self.client.query(request)
                async for msg in self.client.receive_response():
                    if isinstance(msg, AssistantMessage):
                        for block in msg.content:
                            if isinstance(block, TextBlock) and block.text.strip():
                                text = block.text.strip()
                            elif isinstance(block, ToolUseBlock):
                                self.on_step(f"[hands] {block.name}")
                    elif isinstance(msg, ResultMessage):
                        cost = msg.total_cost_usd
                        if msg.subtype == "error_max_budget_usd":
                            text = "That was getting expensive, so I stopped. " + (text or "")
                        elif getattr(msg, "terminal_reason", "") in ("aborted_streaming", "aborted_tools"):
                            text = "Okay, stopped."
                        elif msg.result:
                            text = msg.result.strip()
            except Exception as e:  # a broken session must not take buddy down; start fresh next time
                self.on_step(f"[hands] failed: {type(e).__name__}: {e}")
                text, self.client = "Sorry, my hands ran into a problem with that.", None
            self._finish(text or "Done.", cost)

    def _finish(self, text, cost):
        if cost:
            try:
                from freefall import spend
                from freefall.config import load_config
                spend.add(load_config().data_dir, cost)
            except Exception:
                pass
        self.busy = False
        self.on_done(spoken(text))


def limit_reached():
    try:
        from freefall import spend
        from freefall.config import load_config
        cfg = load_config()
        return cfg.daily_limit_usd > 0 and spend.today(cfg.data_dir) >= cfg.daily_limit_usd
    except Exception:
        return False


def spoken(text):
    """Markdown off for the voice: no **, #, `, bullets or link syntax."""
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"[*_`#>]+", "", text)
    text = re.sub(r"^\s*[-•]\s+", "", text, flags=re.M)
    return " ".join(text.split())


def selftest():
    for ok in ("Get-ChildItem $env:USERPROFILE\\Downloads -Directory | Select-Object Name", "dir C:\\x", "ls -Force"):
        assert needs_ok("PowerShell", {"command": ok}) is None, ok
    for bad in (" Remove-Item x", "Get-ChildItem | Remove-Item", "gci; del x", "gcix", "ls > out.txt",
                "Get-ChildItem | ForEach-Object { Remove-Item $_ }", "Get-Content (Invoke-WebRequest x)"):
        assert needs_ok("PowerShell", {"command": bad}), bad
    assert handoff('HANDS: find my resume') == "find my resume"
    assert handoff("Done.") is None
    assert needs_ok("Read", {"file_path": "a"}) is None and needs_ok("WebSearch", {}) is None
    assert needs_ok("Bash", {"command": "git status"}) is None
    assert needs_ok("Bash", {"command": "rm -rf x", "description": "delete x"}) == "run this command: delete x"
    assert needs_ok("Bash", {"command": "ls; rm x"}) is not None
    assert needs_ok("Write", {"file_path": "/a/notes.md"}) == "create the file notes.md"
    assert needs_ok("mcp__jira__search_issues", {}) is None and needs_ok("mcp__jira__create_issue", {}) is not None
    assert spoken("**Done.** See [the file](x).") == "Done. See the file."


if __name__ == "__main__":
    selftest()
    print("hands selftest ok")
