# No test may call the real agy: see tests/__init__.py. (The proofread gate itself is tested here, with the reader
# mocked, so TT_PROOFREAD is left alone.)
import os

os.environ.setdefault("TT_AGY_BIN", "/nonexistent/agy")
