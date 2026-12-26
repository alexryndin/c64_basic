"""albertoarena/laravel-c64 (MIT) on both PAL ROM pairs: a tiny "framework" in pure
BASIC V2.  A GET-based line reader (lines 6000-6070) takes paths and commands,
routes come from DATA, bodies are rendered from [name] templates, `inspire` picks
a random line from RND seeded with the jiffy clock."""
import sys; sys.path.insert(0, "tests"); import games
from games import Step

games.SOURCES["apps-laravel64.bas"] = (
    "albertoarena/laravel-c64/a418187c862cde6036376abc8b4b6440cccb4b0a/src/app.bas",
    "4cab167d66c50b9d74b7a9f4316e03d2cfbcb135e871a109bbce35b21266b810")

# Line 10 seeds RND with -TI, so the `inspire` line depends on the jiffy count at
# RUN and differs between machines.  At the entry of RND the argument is already
# in the FAC; this monitor command replaces it with the constant -4660 (exponent,
# four mantissa bytes, sign) on both machines, the same idea as the CIA samples
# replayed for RND(0).
SEED = ("> 0061 94 91 a0 00 00 ff",)

COMMANDS = [
    ("/", "HELLO, WORLD!"),
    ("/USERS", "USERS: ADA, LINUS"),
    ("/ADMIN", "403 FORBIDDEN"),
    ("LOGIN C64", "TOKEN SAVED"),
    ("/ADMIN", "ADMIN: ALL GOOD"),
    ("ROUTE:LIST", "GUARD"),
    ("ABOUT", "FREE MEMORY: 35860 BYTES"),
    ("INSPIRE", "THE CURSOR WAITS. SO DOES YOUR IDEA."),
    ("LOGOUT", "TOKEN CLEARED"),
    ("/NOPE", "404 NOT FOUND"),
]


def laravel():
    yield Step("rnd", 10, text="LARAVEL 64", commands=SEED)
    # One GET hit per key; the next hit after the keys is the first poll of the
    # prompt.  GET never reaches the line editor's LOOP3, so at most ten keys are
    # queued at a stop and longer commands are typed in two parts.
    pending, visible = 0, "PATH?"
    for command, response in COMMANDS:
        keys = command + "\r"
        for i in range(0, len(keys), 10):
            chunk = keys[i:i + 10]
            yield Step("get", 6020, chunk, visible, skip=pending)
            pending = len(chunk)
            typed = keys[:i + len(chunk)]
            visible = response if typed.endswith("\r") else "PATH? " + typed
    yield Step("get", 6020, "EXIT\r", visible, skip=pending)
    yield Step("end", 30, text="BYE")


TESTS = [
    ("apps-laravel64.bas", laravel),
]


if __name__ == "__main__":
    import replay
    replay.run(TESTS)
