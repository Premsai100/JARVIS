"""freefall.memory: the macOS MemoryStore rules, in Python, same memory.json."""

from freefall import memory


def test_records_tasks_and_stated_preferences(tmp_path):
    path = tmp_path / "memory.json"
    c = memory.record(memory.load(path), "Remember that I use Chrome for work")
    c = memory.record(c, "open notepad")
    memory.save(path, c)
    c = memory.load(path)
    assert [e["text"] for e in c["preferences"]] == ["I use Chrome for work"]
    assert [e["text"] for e in c["tasks"]][:2] == ["open notepad", "Remember that I use Chrome for work"]
    ctx = memory.context(c)
    assert ctx.startswith("Stated preferences: I use Chrome for work") and "open notepad" in ctx


def test_newest_first_without_duplicates_and_capped():
    c = memory.empty()
    for i in range(20):
        c = memory.record(c, f"task {i}")
    c = memory.record(c, "TASK 5")
    texts = [e["text"] for e in c["tasks"]]
    assert texts[0] == "TASK 5" and len(texts) == memory.MAX_TASKS and "task 5" not in texts


def test_secrets_are_never_stored():
    c = memory.record(memory.empty(), "remember my password is hunter2")
    assert c == memory.empty()
    c = memory.record(memory.empty(), "use key sk-ant-api03abcdefghijklmnop123456 for this")
    assert c["tasks"][0]["text"] == "use key for this"


def test_stated_preference_forms():
    assert memory.stated_preference("Always reply in Hindi.") == "Always reply in Hindi"
    assert memory.stated_preference("remember: my manager is Vishnu") == "my manager is Vishnu"
    assert memory.stated_preference("open chrome") is None
