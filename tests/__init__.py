# No test may reach a real model or the real agy (audit 2026-12-15): the proofread used to call `agy` from every
# test that runs `writer.write` (unmocked, it hit the owner's subscription and, when agy answered nothing, quietly
# consumed one of the test's mocked writer answers). Now:
#  - TT_AGY_BIN names a binary that does not exist, so reader.available() is False in every test;
#  - TT_PROOFREAD=0 turns the proofread gate off for tests that run the writer end to end; the gate has its own
#    tests (tt_shorts/tests/test_proofread.py) with the reader mocked, and a wiring test here switches it on.
import os

os.environ.setdefault("TT_AGY_BIN", "/nonexistent/agy")
os.environ.setdefault("TT_PROOFREAD", "0")
# The writer's free-model route (writer._route_text) is on by default in production; a test must never reach it (it
# reads the host's routing file and calls real free lanes). Its own tests switch it on with a fake router.
os.environ.setdefault("SHORTS_WRITER_ROUTE", "0")
