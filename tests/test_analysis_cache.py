from app import analysis_cache as cache


def test_cache_limits_and_expiry(monkeypatch):
    key = cache.remember('test', ['A'], [['0001']])
    assert cache.lookup('other', key) is None
    assert cache.lookup('test', key) == (['A'], [['0001']])
    monkeypatch.setattr(cache, 'monotonic', lambda: float('inf'))
    assert cache.lookup('test', key) is None
    cache.forget('test')
    monkeypatch.setattr(cache, 'LIMIT', 1)
    assert cache.remember('test', ['A'], [['0001']]) is None
