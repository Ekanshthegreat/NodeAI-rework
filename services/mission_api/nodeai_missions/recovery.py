"""Observe abandoned leases without sending or retrying robot commands."""
import argparse
import logging
import os
import signal
from threading import Event
from sqlalchemy.exc import SQLAlchemyError
from .store import Store

LOG = logging.getLogger(__name__)


def run(store, stop, interval=5, once=False):
    # One bounded batch per tick, including while draining a large backlog.
    while not stop.is_set():
        try:
            count = store.expire_leases()
        except SQLAlchemyError:
            # Do not log exception text: connection errors can contain credentials.
            LOG.error('Lease recovery could not reach storage; retrying next tick')
            if once:
                return 1
        else:
            if count:
                LOG.info('Marked %d expired dispatches unknown', count)
        if once or stop.wait(interval):
            break
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--once', action='store_true')
    parser.add_argument('--interval', type=int, default=5, help='seconds between batches (1–300)')
    args = parser.parse_args()
    if not 1 <= args.interval <= 300:
        parser.error('--interval must be between 1 and 300')
    url = os.environ.get('NODEAI_DATABASE_URL')
    if not url:
        parser.error('NODEAI_DATABASE_URL is required')
    logging.basicConfig(level=logging.INFO, format='%(levelname)s %(message)s')
    stop = Event()
    for signum in (signal.SIGINT, signal.SIGTERM):
        signal.signal(signum, lambda *_: stop.set())
    store = Store(url)
    try:
        return run(store, stop, args.interval, args.once)
    finally:
        store.engine.dispose()


if __name__ == '__main__':
    raise SystemExit(main())
