from threading import Event
from sqlalchemy.exc import OperationalError
from nodeai_missions.recovery import run


class Ticks:
    def __init__(self, limit):
        self.limit = limit
        self.waits = []

    def is_set(self):
        return False

    def wait(self, seconds):
        self.waits.append(seconds)
        return len(self.waits) >= self.limit


def test_outage_retries_on_next_tick_without_logging_credentials(caplog):
    class FlakyStore:
        calls = 0

        def expire_leases(self):
            self.calls += 1
            if self.calls == 1:
                raise OperationalError('secret-url', {}, RuntimeError('secret-password'))
            return 2

    store = FlakyStore()
    stop = Ticks(2)
    assert run(store, stop, interval=7) == 0
    assert store.calls == 2
    assert stop.waits == [7, 7]
    assert 'secret' not in caplog.text


def test_one_shot_failure_and_preexisting_shutdown():
    class OfflineStore:
        def expire_leases(self):
            raise OperationalError('offline', {}, RuntimeError())

    assert run(OfflineStore(), Event(), once=True) == 1
    stopped = Event()
    stopped.set()
    assert run(OfflineStore(), stopped) == 0
