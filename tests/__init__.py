# No test may reach a real model or the real agy (audit 2026-12-15): the proofread used to call `agy` from every
# test that runs `writer.write` (unmocked, it hit the owner's subscription and, when agy answered nothing, quietly
# consumed one of the test's mocked writer answers). Now:
#  - TT_AGY_BIN names a binary that does not exist, so reader.available() is False in every test;
#  - TT_PROOFREAD=0 turns the proofread gate off for tests that run the writer end to end; the gate has its own
#    tests (tt_shorts/tests/test_proofread.py) with the reader mocked, and a wiring test here switches it on.
import os

os.environ.setdefault("TT_AGY_BIN", "/nonexistent/agy")
os.environ.setdefault("TT_PROOFREAD", "0")
# The final editor (tt_shorts/editor.py) runs whenever the proofread gate is on; a test that switches the gate on to
# test the narrow word check gets that check, and the editor's own tests switch the editor on. Its Claude fallback
# would reach the real `claude` CLI and the owner's subscription, so it is off unless a test mocks it.
os.environ.setdefault("TT_FINAL_EDITOR", "0")
os.environ.setdefault("TT_EDITOR_FALLBACK", "0")
os.environ.setdefault("TT_EDITOR_LESSONS", "0")  # no test reads the live KAeasy memory into a prompt
os.environ.setdefault("TT_CLAUDE_BIN", "/nonexistent/claude")
# The writer's free-model route (writer._route_text) is on by default in production; a test must never reach it (it
# reads the host's routing file and calls real free lanes). Its own tests switch it on with a fake router.
os.environ.setdefault("SHORTS_WRITER_ROUTE", "0")
