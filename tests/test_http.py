import httpx
import pytest

from earnings_sentiment.http import HttpClient, RateLimiter


class FakeClock:
    def __init__(self):
        self.now = 0.0
        self.sleeps = []

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


def test_rate_limiter_spaces_out_calls():
    clock = FakeClock()
    limiter = RateLimiter(per_second=4, clock=clock, sleep=clock.sleep)
    for _ in range(5):
        limiter.wait()
    # 5 calls at 4 per second must take at least 1 second.
    assert clock.now == pytest.approx(1.0)


def _client(tmp_path, handler):
    return HttpClient(
        user_agent="test test@example.com",
        cache_dir=tmp_path,
        requests_per_second=1000,
        transport=httpx.MockTransport(handler),
        sleep=lambda _s: None,
    )


def test_second_request_comes_from_cache(tmp_path):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(200, content=b"hello")

    client = _client(tmp_path, handler)
    assert client.get("https://example.com/a") == b"hello"
    assert client.get("https://example.com/a") == b"hello"
    assert len(calls) == 1


def test_user_agent_is_sent(tmp_path):
    seen = {}

    def handler(request):
        seen["ua"] = request.headers["User-Agent"]
        return httpx.Response(200, content=b"ok")

    _client(tmp_path, handler).get("https://example.com/b")
    assert seen["ua"] == "test test@example.com"


def test_empty_user_agent_is_refused(tmp_path):
    with pytest.raises(ValueError):
        HttpClient(user_agent=" ", cache_dir=tmp_path)


def test_retries_after_rate_limit_error(tmp_path):
    responses = iter([httpx.Response(429), httpx.Response(200, content=b"ok")])
    client = _client(tmp_path, lambda request: next(responses))
    assert client.get("https://example.com/c") == b"ok"


def test_gives_up_on_not_found(tmp_path):
    client = _client(tmp_path, lambda request: httpx.Response(404))
    with pytest.raises(httpx.HTTPStatusError):
        client.get("https://example.com/d")


def test_expired_cache_is_refetched(tmp_path):
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(200, content=b"v")

    client = _client(tmp_path, handler)
    client.get("https://example.com/e")
    client.get("https://example.com/e", max_age_seconds=-1)
    assert len(calls) == 2
