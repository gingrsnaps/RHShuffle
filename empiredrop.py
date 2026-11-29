"""Independent, read-only EmpireDrop leaderboard integration.

The provider has not published an API contract that we could verify.  Do not
invent a live endpoint: `empiredrop_api_url` must come from EmpireDrop's official
affiliate API documentation.  The HTTP headers and JSON field names are
configurable without touching Shuffle, and no secret goes to the browser.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
import copy
import logging
import re
import threading
import time
from urllib.parse import urlsplit

import requests

from integrations import ProviderError
from race import phase
from race_support import decimal_amount, race_key
from storage import Conflict, StoreError

LOG = logging.getLogger('redhunllef.empiredrop')
MAX_ROWS = 10000
REFERRAL_URL = 'https://empiredrop.com/c/red'


# Names refer to *wager* fields only. Deposits, revenue and affiliate
# commissions are never silently counted as wagers.
DEFAULTS = {
    'api_url': '', 'public_header': 'X-Public-Key',
    'private_header': 'X-Private-Key', 'start_param': 'startTime',
    'end_param': 'endTime', 'code_param': '', 'code_field': 'referralCode',
    'name_field': 'username', 'wager_field': 'totalWagered',
    'currency': 'EUR', 'wager_divisor': '1', 'code_scoped': False,
}
EDITABLE = frozenset(DEFAULTS)
NAME = re.compile(r'^[a-zA-Z][a-zA-Z0-9_-]{0,49}$')
HEADER = re.compile(r'^[a-zA-Z][a-zA-Z0-9-]{0,49}$')


def validate_settings(value):
    """Validate the *admin's* API contract; never accept a key from a form."""
    if not isinstance(value, dict) or set(value) - EDITABLE:
        raise ValueError('Unexpected EmpireDrop configuration field.')
    result = dict(DEFAULTS)
    result.update(value)
    url = str(result['api_url']).strip()
    if url:
        parsed = urlsplit(url)
        if (parsed.scheme != 'https' or parsed.username or parsed.password or
                parsed.port not in (None, 443) or parsed.query or parsed.fragment or
                parsed.hostname not in {'empiredrop.com', 'api.empiredrop.com'} and
                not (parsed.hostname or '').endswith('.empiredrop.com')):
            raise ValueError('API URL must be an official HTTPS EmpireDrop host, without URL credentials or query string.')
    result['api_url'] = url
    for key in ('public_header', 'private_header'):
        if not HEADER.fullmatch(str(result[key])):
            raise ValueError('EmpireDrop header names may contain only letters, numbers and hyphens.')
    if result['public_header'].casefold() == result['private_header'].casefold():
        raise ValueError('Public and private credential headers must be different.')
    for key in ('start_param', 'end_param', 'name_field', 'wager_field', 'code_field'):
        if not NAME.fullmatch(str(result[key])):
            raise ValueError('Invalid EmpireDrop response or query field: ' + key)
    if result['code_param'] and not NAME.fullmatch(str(result['code_param'])):
        raise ValueError('Invalid referral-code query parameter.')
    if result['currency'] not in ('EUR', 'USD'):
        raise ValueError('EmpireDrop currency must be EUR or USD.')
    try:
        divisor = Decimal(str(result['wager_divisor']))
        if not divisor.is_finite() or divisor <= 0 or divisor > 1000000000000:
            raise ValueError
    except (InvalidOperation, ValueError):
        raise ValueError('Wager divisor must be a positive finite number.') from None
    result['code_scoped'] = bool(result['code_scoped'])
    return result


def parse_rows(payload, *, settings=None, currency=None, divisor=None):
    """Normalize *only* red referral wager records to the private Top 15.

    For non-code-scoped responses, each row must carry a referral code. If an
    API guarantees its response is scoped to code red, an administrator can
    expressly configure code_scoped after verifying its official contract.
    Full submitted names stay in the authenticated backend; public masks them.
    """
    options = dict(DEFAULTS)
    options.update(settings or {})
    if currency is not None: options['currency'] = currency
    if divisor is not None: options['wager_divisor'] = divisor
    options = validate_settings(options)
    if isinstance(payload, list):
        rows = payload
    elif isinstance(payload, dict):
        rows = None
        for key in ('data', 'results', 'leaderboard', 'users', 'items', 'referrals'):
            value = payload.get(key)
            if isinstance(value, list):
                rows = value; break
            if isinstance(value, dict):
                for nested in ('rows', 'users', 'items', 'leaderboard', 'data'):
                    if isinstance(value.get(nested), list):
                        rows = value[nested]; break
            if rows is not None: break
    else:
        rows = None
    if not isinstance(rows, list) or len(rows) > MAX_ROWS:
        raise ProviderError('EmpireDrop returned an unsupported leaderboard response.', kind='format')
    valid, code_seen, totals = 0, False, {}
    for row in rows:
        if not isinstance(row, dict): continue
        code = row.get(options['code_field'])
        if code is not None:
            code_seen = True
            if not isinstance(code, str) or code.strip().casefold() != 'red':
                continue
        elif not options['code_scoped']:
            continue  # Never mix other referral codes into the red board.
        name, wager = row.get(options['name_field']), row.get(options['wager_field'])
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 64 or wager is None:
            continue
        try:
            amount = Decimal(str(wager)) / Decimal(str(options['wager_divisor']))
        except (InvalidOperation, ValueError, TypeError, ZeroDivisionError):
            continue
        if not amount.is_finite() or amount < 0 or amount > Decimal('1e18'):
            continue
        name = name.strip(); valid += 1
        # Most affiliate endpoints return one aggregated row per player. To
        # support transaction rows, sum duplicate names rather than overwriting.
        totals[name] = totals.get(name, Decimal(0)) + amount
    if rows and not options['code_scoped'] and not code_seen:
        raise ProviderError('EmpireDrop response has no referral-code field; set code_scoped only after provider confirmation.', kind='format')
    if rows and code_seen and not valid:
        # All rows can legitimately belong to other campaign codes; show empty.
        if any(isinstance(r, dict) and str(r.get(options['code_field'], '')).strip().casefold() == 'red'
               for r in rows):
            raise ProviderError('EmpireDrop response lacks the configured username or wager fields.', kind='format')
    if rows and options['code_scoped'] and not valid:
        raise ProviderError('EmpireDrop response lacks valid wager fields.', kind='format')
    symbol = '€' if options['currency'] == 'EUR' else '$'
    ordered = sorted(totals.items(), key=lambda item: (-item[1], item[0].casefold()))[:15]
    return [dict(rank=i, username=name, wager=symbol + format(amount, ',.2f'))
            for i, (name, amount) in enumerate(ordered, 1)]


class EmpireDropBoard:
    """One minute worker; saved last-good view remains during API outages."""

    def __init__(self, config, store):
        self.config, self.store = config, store
        self.lock = threading.RLock()
        self.stop_event = threading.Event()
        self.thread = None
        self.interval = 60
        self.saved = store.live('empiredrop') or {}
        self.wakeup = threading.Event()
        self.last_manual = 0

    def _settings(self):
        _, admin = self.store.admin()
        return validate_settings({**self.config.empiredrop, **admin.get('empiredrop_api', {})})

    def fetch(self, site):
        settings = self._settings()
        url = settings.get('api_url', '').strip()
        keys = self.config.credentials
        if not url:
            raise ProviderError('EmpireDrop API endpoint is not verified or configured. The referral link remains available.', kind='configuration')
        parsed = urlsplit(url)
        # Keys only ever leave the server over HTTPS to the actual provider.
        if parsed.scheme != 'https' or parsed.username or parsed.password or parsed.port not in (None, 443) or parsed.query or parsed.fragment or not (parsed.hostname == 'empiredrop.com' or (parsed.hostname or '').endswith('.empiredrop.com')):
            raise ProviderError('EmpireDrop API endpoint must use HTTPS on an official empiredrop.com host.', kind='configuration')
        if not keys.get('empiredrop_public_key') or not keys.get('empiredrop_private_key'):
            raise ProviderError('EmpireDrop public/private credentials are missing.', kind='configuration')
        now = int(time.time())
        start, end = int(site['start_time']), min(int(site['end_time']), now)
        if start <= 0 or end <= start:
            raise ProviderError('The race window is not active yet.', kind='window')
        headers = {
            'Accept': 'application/json',
            'User-Agent': 'RedHunllef-EmpireDrop/1.0',
            # Header names must be verified with EmpireDrop's API contract.
            settings.get('public_header', 'X-Public-Key'): keys['empiredrop_public_key'],
            settings.get('private_header', 'X-Private-Key'): keys['empiredrop_private_key'],
        }
        # Do not follow redirects; never forward credential headers to a new host.
        params = {settings['start_param']: start, settings['end_param']: end}
        if settings['code_param']:
            params[settings['code_param']] = 'red'  # Affiliate code, not Shuffle's campaign code.
        try:
            with requests.get(url, params=params, headers=headers, timeout=(5, 20), allow_redirects=False, stream=True) as response:
                status = response.status_code
                if status == 429:
                    raise ProviderError('EmpireDrop is rate limiting the feed.', kind='rate_limit', status=status)
                if status in (401, 403):
                    raise ProviderError('EmpireDrop rejected the API credentials or permissions.', kind='access', status=status)
                if status != 200:
                    raise ProviderError('EmpireDrop returned HTTP ' + str(status), status=status, kind='http')
                body = bytearray()
                for chunk in response.iter_content(65536):
                    body.extend(chunk)
                    if len(body) > 4 * 1024 * 1024:
                        raise ProviderError('EmpireDrop response exceeded 4 MB.', kind='format')
                try:
                    result = __import__('json').loads(body, parse_float=Decimal)
                except (ValueError, UnicodeError):
                    raise ProviderError('EmpireDrop returned invalid JSON.', kind='format') from None
                return parse_rows(result, settings=settings)
        except requests.RequestException:
            raise ProviderError('EmpireDrop could not be reached. Previously verified results remain saved.', kind='connection') from None

    def check(self):
        _, admin = self.store.admin()
        site = admin['site_settings']
        scope = race_key(site)
        now = int(time.time())
        previous = self.store.live('empiredrop') or {}
        if phase(site, now) in ('unconfigured', 'upcoming'):
            next_value = {'scope': scope, 'rows': [], 'updated_at': 0, 'attempt_at': now, 'error': ''}
        else:
            try:
                rows = self.fetch(site)
            except ProviderError as error:
                # Never store a provider response or secrets in an error string.
                next_value = dict(previous) if previous.get('scope') == scope else {'scope': scope, 'rows': [], 'updated_at': 0}
                next_value.update(attempt_at=now, error=str(error)[:240])
                LOG.warning('EmpireDrop check delayed (%s).', error.kind)
            else:
                next_value = {'scope': scope, 'rows': rows, 'updated_at': now, 'attempt_at': now, 'error': ''}
        # A race can change while HTTP is in progress. Never publish rows
        # fetched for an old race into the new race's visible board.
        _, latest_admin = self.store.admin()
        if race_key(latest_admin['site_settings']) != scope:
            return previous
        with self.lock:
            self.store.publish('empiredrop', next_value)
            self.saved = next_value
        return next_value

    def public(self, site):
        scope = race_key(site)
        with self.lock:
            saved = copy.deepcopy(self.saved)
        if saved.get('scope') != scope:
            saved = {'rows': [], 'updated_at': 0, 'error': ''}
        rows = saved.get('rows', [])[:15] if phase(site) not in ('upcoming', 'unconfigured') else []
        error = saved.get('error') or ''
        label = ('Updates delayed · showing last saved results' if error and rows
                 else 'Source unavailable · ' + error if error
                 else 'Updated' if saved.get('updated_at') else 'Waiting for first update')
        return {'rows': [dict(rank=item['rank'], username=item['username'][:2] + '******', wager=item['wager']) for item in rows],
                'label': label[:280], 'updated_at': saved.get('updated_at', 0),
                'currency': self._settings().get('currency', 'EUR'),
                'referral_url': REFERRAL_URL}

    def private_status(self, site):
        """Authenticated admin only; never return keys, provider raw bodies or IPs."""
        state = self.public(site)
        with self.lock:
            snapshot = copy.deepcopy(self.saved)
        state['rows'] = [dict(rank=r['rank'], username=r['username'], wager=r['wager'])
                         for r in snapshot.get('rows', [])] if snapshot.get('scope') == race_key(site) else []
        state['attempt_at'] = snapshot.get('attempt_at', 0)
        state['error'] = snapshot.get('error', '')
        state['code'] = 'red'
        state['keys_configured'] = all(self.config.credentials.get(k) for k in ('empiredrop_public_key','empiredrop_private_key'))
        state['running'] = bool(self.thread and self.thread.is_alive())
        state['configuration'] = self._settings()  # API field names only, never credentials.
        return state

    def request_refresh(self):
        """Queue the worker without letting repeated button clicks flood the API."""
        with self.lock:
            if time.monotonic() - self.last_manual < 15:
                return False
            self.last_manual = time.monotonic()
            self.wakeup.set()
            return True

    def _loop(self):
        # Automatic one-minute checks, plus rate-limited manual wake-ups.
        while not self.stop_event.is_set():
            try:
                self.check()
            except (StoreError, Conflict, ValueError) as error:
                LOG.error('EmpireDrop local update failed: %s', type(error).__name__)
            self.wakeup.wait(self.interval)
            self.wakeup.clear()

    def start(self):
        with self.lock:
            if self.thread is None or not self.thread.is_alive():
                self.thread = threading.Thread(target=self._loop, name='empiredrop-updates', daemon=True)
                self.thread.start()

    def stop(self):
        self.stop_event.set()
        self.wakeup.set()
        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=1)
