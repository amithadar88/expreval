import logging
import threading
from typing import Any, Optional

from expreval.parser import parse
from expreval.folder import fold
from expreval.evaluator import evaluate_node
from expreval.builtins import DEFAULT_FUNCTIONS, make_user_function

log = logging.getLogger(__name__)  # silent by default; enable via logging config


class Engine:
    def __init__(self, cache_maxsize: int = 1024, functions: Optional[dict] = None):
        if cache_maxsize < 1:
            raise ValueError("cache_maxsize must be >= 1")
        self._cache: dict = {}
        self._lock = threading.Lock()
        self._maxsize = cache_maxsize
        # Built-ins + caller functions; collisions with built-ins are rejected so
        # constant folding of built-in names stays sound.
        self._functions = dict(DEFAULT_FUNCTIONS)
        for name, fn in (functions or {}).items():
            if name in DEFAULT_FUNCTIONS:
                raise ValueError(f"cannot override built-in function {name!r}")
            self._functions[name] = make_user_function(name, fn)

    def evaluate(self, expression: str, variables: Optional[dict] = None) -> Any:
        if variables is None:
            variables = {}
        tree = self._cache.get(expression)        # lock-free read (cache hit)
        if tree is None:
            log.debug("cache MISS %r (parsing + folding)", expression)
            tree = fold(parse(expression))         # parse+fold outside the lock
            with self._lock:
                existing = self._cache.get(expression)
                if existing is not None:
                    tree = existing                # another thread won; reuse
                else:
                    self._cache[expression] = tree
                    if len(self._cache) > self._maxsize:
                        # evict oldest by insertion order (FIFO)
                        oldest = next(iter(self._cache))
                        del self._cache[oldest]
                        log.debug("cache EVICT %r (over maxsize=%d)", oldest, self._maxsize)
        else:
            log.debug("cache HIT  %r", expression)
        result = evaluate_node(tree, variables, self._functions)
        log.debug("evaluate   %r vars=%r -> %r", expression, variables, result)
        return result

    @property
    def cache_size(self) -> int:
        return len(self._cache)

    def clear_cache(self) -> None:
        with self._lock:
            self._cache.clear()
