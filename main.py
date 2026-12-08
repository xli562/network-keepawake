import os
import random
import shutil
import subprocess
import time
from http.client import HTTPException
from pathlib import Path
from urllib.request import Request, urlopen

from xlogging import LOG_FILE_PATH, logger


REPO_ROOT = Path(__file__).resolve().parent
URLS_PATH = REPO_ROOT / 'urls.txt'
REQUEST_TIMEOUT = 30
SYNC_INTERVAL = 6 * 60 * 60
SYNC_RETRY_DELAY = 5 * 60
MIN_DELAY = 10
MAX_DELAY = 30 * 60
MEAN_DELAY = 5 * 60
USER_AGENTS = (
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
    '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:128.0) '
    'Gecko/20100101 Firefox/128.0',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
    '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 '
    '(KHTML, like Gecko) Version/18.1 Safari/605.1.15',
)


def access_page(url: str) -> None:
    """Stream the URL to the null device and log the result."""
    request = Request(url, headers={'User-Agent': random.choice(USER_AGENTS)})
    try:
        with urlopen(request, timeout=REQUEST_TIMEOUT) as response:
            with open(os.devnull, 'wb') as sink:
                shutil.copyfileobj(response, sink)
    except (OSError, HTTPException, ValueError):
        logger.info('Access failed,  url = {}', url)
    else:
        logger.info('Access success, url = {}', url)


def next_delay() -> float:
    """Return an exponential interarrival time within the delay bounds."""
    delay = random.expovariate(1 / MEAN_DELAY)
    while not MIN_DELAY <= delay <= MAX_DELAY:
        delay = random.expovariate(1 / MEAN_DELAY)
    return delay


def run_git(*args: str) -> str:
    """Run Git with the given arguments in the repo and return its stdout."""
    result = subprocess.run(
        ['git', *args], cwd=REPO_ROOT, check=True, timeout=120,
        stdout=subprocess.PIPE, stdin=subprocess.DEVNULL, text=True,
        env={**os.environ, 'GIT_TERMINAL_PROMPT': '0'},
    )
    return result.stdout.strip()


def sync_repo() -> bool:
    """Commit changed access logs and return whether the push to origin succeeded."""
    try:
        branch = run_git('symbolic-ref', 'HEAD')
        logger.complete()
        log_path = str(LOG_FILE_PATH)
        if run_git('status', '--porcelain', '--', log_path):
            run_git('add', '--', log_path)
            run_git('commit', '--only', '-m', 'Update access log', '--', log_path)
        run_git('push', 'origin', f'HEAD:{branch}')
    except (OSError, subprocess.SubprocessError) as exc:
        logger.warning('Git sync failed, {}', exc)
        return False
    return True


def main() -> None:
    """Load the URL list and run probes and Git syncs until interrupted."""
    urls = [
        line for line in URLS_PATH.read_text(encoding='utf-8').splitlines()
        if line and not line.startswith('#')
    ]
    next_access = time.monotonic()
    next_sync = next_access
    while True:
        now = time.monotonic()
        if now >= next_sync:
            synced = sync_repo()
            interval = SYNC_INTERVAL if synced else SYNC_RETRY_DELAY
            next_sync = time.monotonic() + interval
        if time.monotonic() >= next_access:
            access_page(random.choice(urls))
            next_access = time.monotonic() + next_delay()
        time.sleep(max(0, min(next_access, next_sync) - time.monotonic()))


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        logger.complete()
