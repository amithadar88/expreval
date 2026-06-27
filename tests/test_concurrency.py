import threading
from expreval import Engine


def test_concurrent_evaluation_is_correct_and_safe():
    e = Engine(cache_maxsize=64)
    errors = []
    results = []

    # Each thread evaluates a mix of shared and unique expressions.
    def worker(tid):
        try:
            for i in range(200):
                # shared expression (heavy cache contention)
                r1 = e.evaluate("a + b * 2", {"a": tid, "b": i})
                assert r1 == tid + i * 2
                # thread-unique expression (forces inserts/evictions)
                expr = f"{tid} * 100 + {i}"
                r2 = e.evaluate(expr, {})
                assert r2 == tid * 100 + i
                results.append((r1, r2))
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(t,)) for t in range(16)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not errors, f"thread errors: {errors[:3]}"
    assert len(results) == 16 * 200
    # cache never exceeds its bound under concurrent inserts
    assert e.cache_size <= 64
