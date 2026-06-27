"""Watch the engine work. The library logs at DEBUG on its own loggers;
this just turns logging on and calls the public API directly.

    .venv/bin/python examples/demo.py
"""

import logging
from expreval import Engine

logging.basicConfig(level=logging.DEBUG, format="%(levelname)-5s %(name)s | %(message)s")

engine = Engine(functions={"discount": lambda price, pct: price * (1 - pct / 100)})

print("=>", engine.evaluate("2 + 3 * (x - 1)", {"x": 4}))          # cache MISS
print("=>", engine.evaluate("2 + 3 * (x - 1)", {"x": 9}))          # cache HIT
print("=>", engine.evaluate("score >= 90 ? 'A' : 'B'", {"score": 95}))
print("=>", engine.evaluate("max(2, 3) + sqrt(16)"))               # constant-folded
print("=>", engine.evaluate("discount(price, 10)", {"price": 200}))

try:
    engine.evaluate("budget * 2", {})                              # loud null error
except Exception as exc:
    print("!!", type(exc).__name__, "-", exc)
