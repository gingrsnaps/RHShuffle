"""EmpireDrop-only, read-only affiliate standings.

Uses the supplied EmpireDrop Partner Public API v2.0.1 OpenAPI contract:
  GET https://api.empiredrop.com/api/v1/affiliate-partner/races
  GET https://api.empiredrop.com/api/v1/affiliate-partner/races/{slug}
with X-Public-Key and X-Private-Key. The provider's race determines the wager
window; a local date field never changes the provider's race. We reject dates
that don't match to prevent a mislabeled leaderboard. Never follow redirects.
"""
from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import hashlib
import json
import logging
import re
import threading
import time
from urllib.parse import urlsplit

import requests

from integrations import ProviderError, retry_delay
from race_support import EASTERN, fmt_et, local_input

LOG = logging.getLogger('redhunllef.empiredrop')
CODE = 'red'
REFERRAL_URL = 'https://empiredrop.com/c/red'
MAX_ROWS = 10000

# Requested fixed EmpireDrop race. Both dates fall in EST (UTC-05:00).
# No Shuffle settings are consulted, and these defaults are only used when a
# saved EmpireDrop schedule has never been explicitly configured.
DEFAULT_RACE = {'mode': 'monthly', 'day': 28, 'hour': 18}
CURRENT_RACE_SLUG = '2000-code-red-leaderboard-7582tql1zt'
VERIFIED_CURRENT_RACE = {'mode': 'custom', 'start_time': 1796068800, 'end_time': 1798675200}
CURRENT_RACE_URL = REFERRAL_URL + '/' + CURRENT_RACE_SLUG
CURRENT_PRIZE_POOL_MINOR = 200000
MAX_PRIZE_POOL_MINOR = 100_000_000_000  # USD 1 billion; reject unbounded admin input.
PRIZE_PLACES = 10

# The current partner contract is fixed. Old generic field mappings are only
# accepted as migration input; none of them can change a live request.
API_ROOT = 'https://api.empiredrop.com/api/v1/affiliate-partner/races'
DEFAULTS = {'api_url': API_ROOT, 'race_slug': '', 'currency': 'USD'}
EDITABLE = frozenset(DEFAULTS)
RETIRED_SETTINGS = frozenset({
    'public_header', 'private_header', 'start_param', 'end_param', 'code_param',
    'code_field', 'name_field', 'user_id_field', 'wager_field', 'wager_divisor',
    'code_scoped', 'record_mode', 'transaction_id_field', 'pagination_mode',
    'cursor_param', 'next_cursor_field', 'verified_contract',
})
SLUG = re.compile(r'^[a-z0-9][a-z0-9-]{0,127}$')
FX_URL = 'https://api.frankfurter.dev/v2/rate/eur/usd'
FX_TTL = 12 * 3600
FX_MAX_AGE = 7 * 86400

NEXT_ACTIONS = {
    'configuration': 'Add the provider-issued keys in the API credentials section.',
    'access': 'Check the EmpireDrop key permissions and allowed server IP in its partner dashboard.',
    'no_race': 'Open race selection in the editor. The provider needs a wager race matching the selected dates.',
    'ambiguous': 'Choose the intended race in the editor, validate its details, and publish.',
    'schedule': 'Compare the website and provider dates in the editor, then validate and publish matching details.',
    'race_type': 'Select a WAGER race using the RANKING engine.',
    'not_found': 'Use automatic selection, or select an available race from the current provider list.',
    'rate_limit': 'No action needed. The next check will respect the provider retry time.',
    'connection': 'The provider could not be reached. The worker will retry automatically.',
    'timeout': 'The provider took too long to respond. The worker will retry automatically.',
    'http': 'The provider returned an error. Existing confirmed results remain saved.',
    'format': 'The provider response did not match its documented contract. Check again or contact the provider.',
    'currency': 'USD conversion is temporarily unavailable. A native USD provider race avoids conversion.',
    'closed': 'This provider race is closed. Last confirmed standings remain available.',
    'source_changed': 'A new provider check is queued for the saved selection.',
    'currency_migration': 'Wait for the first successful check to verify USD totals.',
    'source_migration': 'Wait for the first successful check through the current partner API.',
}


def current_week(now=None):
    """Tue 18:00 ET to Tue 18:00 ET, including both DST transitions."""
    local = datetime.fromtimestamp(int(time.time() if now is None else now), EASTERN)
    days = (local.weekday() - 1) % 7
    beginning = local.date() - timedelta(days=days)
    start = datetime(beginning.year, beginning.month, beginning.day, 18, tzinfo=EASTERN)
    if local < start:
        beginning -= timedelta(days=7)
        start = datetime(beginning.year, beginning.month, beginning.day, 18, tzinfo=EASTERN)
    end_day = beginning + timedelta(days=7)
    end = datetime(end_day.year, end_day.month, end_day.day, 18, tzinfo=EASTERN)
    return int(start.timestamp()), int(end.timestamp())


def current_month(now=None, day=28, hour=18):
    """Recurring calendar month, 28th at 6 PM ET to next 28th at 6 PM ET.

    Compute each endpoint in America/New_York separately. A monthly race is
    not a fixed 30-day period, and DST transitions must not shift wall time.
    """
    moment = datetime.fromtimestamp(int(time.time() if now is None else now), EASTERN)
    if type(day) is not int or not 1 <= day <= 28 or type(hour) is not int or not 0 <= hour <= 23:
        raise ValueError('Invalid monthly EmpireDrop anchor.')
    start = datetime(moment.year, moment.month, day, hour, tzinfo=EASTERN)
    if moment < start:
        year, month = (moment.year - 1, 12) if moment.month == 1 else (moment.year, moment.month - 1)
        start = datetime(year, month, day, hour, tzinfo=EASTERN)
    year, month = (start.year + 1, 1) if start.month == 12 else (start.year, start.month + 1)
    end = datetime(year, month, day, hour, tzinfo=EASTERN)
    return int(start.timestamp()), int(end.timestamp())


def schedule(admin, now=None):
    """EmpireDrop calendar is independent from Shuffle, including public state."""
    saved = admin.get('empiredrop_race')
    if not isinstance(saved, dict) or not saved:
        saved = DEFAULT_RACE
    mode = saved.get('mode', 'monthly')
    if mode == 'custom':
        start, end = int(saved.get('start_time', 0)), int(saved.get('end_time', 0))
        if not 0 < start < end <= 4102444799:
            raise ValueError('Invalid saved EmpireDrop schedule.')
    elif mode in ('monthly', 'weekly'):
        # Legacy weekly was an incorrect EmpireDrop option; treat it as the
        # requested monthly 28th-to-28th schedule without changing Shuffle.
        mode = 'monthly'
        day, hour = int(saved.get('day', 28)), int(saved.get('hour', 18))
        start, end = current_month(now, day=day, hour=hour)
    else:
        raise ValueError('Invalid saved EmpireDrop schedule mode.')
    return dict(start_time=start, end_time=end, mode=mode,
                start_et=fmt_et(start), end_et=fmt_et(end),
                start_input=local_input(start), end_input=local_input(end), code=CODE)


def schedule_token(admin, now=None):
    """Compare saved schedule choices, independent of polling and month rollover."""
    saved = admin.get('empiredrop_race') or DEFAULT_RACE
    if saved.get('mode') == 'custom':
        parts = ['custom', int(saved.get('start_time', 0)), int(saved.get('end_time', 0))]
    else:
        parts = ['monthly', int(saved.get('day', 28)), int(saved.get('hour', 18))]
    return hashlib.sha256(json.dumps(parts).encode('ascii')).hexdigest()[:24]


def scope_id(site):
    payload = [site['start_time'], site['end_time'], CODE]
    return hashlib.sha256(json.dumps(payload).encode('ascii')).hexdigest()[:24]


def validate_settings(value):
    """Migrate obsolete knobs to the one supported, modern partner contract."""
    if not isinstance(value, dict) or set(value) - EDITABLE - RETIRED_SETTINGS:
        raise ValueError('Unexpected EmpireDrop configuration field.')
    slug = normalize_race_link(value.get('race_slug'))
    return {**DEFAULTS, 'race_slug': slug}


def normalize_race_link(value):
    """Accept one official code-red race URL or a documented race slug."""
    text = str(value or '').strip()
    if not text:
        return ''
    if '://' in text:
        parsed = urlsplit(text)
        if (parsed.scheme != 'https' or parsed.netloc.lower() != 'empiredrop.com'
                or parsed.username or parsed.password or not parsed.path.startswith('/c/red/')):
            raise ValueError('Use an https://empiredrop.com/c/red/ race link or an official race slug.')
        text = parsed.path[len('/c/red/'):].rstrip('/')
    if not SLUG.fullmatch(text):
        raise ValueError('Use an official EmpireDrop race link or slug containing lowercase letters, digits and hyphens.')
    return text


def source_url(slug):
    return REFERRAL_URL + '/' + slug if slug else REFERRAL_URL


def parse_prize_amount(value):
    """An explicit USD amount in whole cents; blank means not announced."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if isinstance(value, bool) or not isinstance(value, (str, int, Decimal)):
        raise ValueError('Enter a USD amount with at most two decimal places.')
    text = str(value).strip()
    if text.startswith('$'):
        text = text[1:].strip()
    if not re.fullmatch(r'(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]{1,2})?', text) or len(text) > 30:
        raise ValueError('Enter a nonnegative USD amount with at most two decimal places.')
    minor = int(Decimal(text.replace(',', '')) * 100)
    if minor > MAX_PRIZE_POOL_MINOR:
        raise ValueError('The USD prize amount is too large.')
    return minor


def validate_prize_settings(value):
    """Keep an operator's USD announcement separate from provider prize currency."""
    if value is None or (isinstance(value, dict) and not value):
        return {}
    allowed = {'race_slug', 'start_time', 'end_time', 'currency', 'pool_minor', 'basis', 'rewards_minor'}
    if not isinstance(value, dict) or set(value) - allowed:
        raise ValueError('EmpireDrop prize settings must be a scoped USD announcement.')
    slug, start, end = value.get('race_slug'), value.get('start_time'), value.get('end_time')
    pool, rewards = value.get('pool_minor'), value.get('rewards_minor', {})
    if (not isinstance(slug, str) or not SLUG.fullmatch(slug)
            or type(start) is not int or type(end) is not int or not 0 < start < end <= 4102444799
            or value.get('currency') != 'USD' or value.get('basis') != 'admin_announced'
            or (pool is not None and (type(pool) is not int or not 0 <= pool <= MAX_PRIZE_POOL_MINOR))):
        raise ValueError('EmpireDrop prize settings contain an invalid source, period, or USD amount.')
    if not isinstance(rewards, dict):
        raise ValueError('EmpireDrop placement rewards must be an object.')
    if rewards:
        if set(rewards) != {str(rank) for rank in range(1, PRIZE_PLACES + 1)}:
            raise ValueError('Set a USD reward for every place from 1 to 10; use 0 for an unpaid place.')
        if any(type(amount) is not int or not 0 <= amount <= MAX_PRIZE_POOL_MINOR for amount in rewards.values()):
            raise ValueError('Each placement reward must be a nonnegative USD amount.')
        if pool is None or sum(rewards.values()) != pool:
            raise ValueError('The ten placement rewards must add up exactly to the announced USD prize pool.')
    return dict(race_slug=slug, start_time=start, end_time=end, currency='USD', pool_minor=pool,
                basis='admin_announced', rewards_minor={str(rank): rewards[str(rank)]
                    for rank in range(1, PRIZE_PLACES + 1)} if rewards else {})


def prize_announcement(admin, site=None, race_slug=None):
    """Resolve only the published source and exact period, never an unrelated pool."""
    site = site or schedule(admin)
    slug = (admin.get('empiredrop_api', {}).get('race_slug', '') if race_slug is None else race_slug)
    saved = validate_prize_settings(admin.get('empiredrop_prizes'))
    if (saved and saved['race_slug'] == slug and saved['start_time'] == site['start_time']
            and saved['end_time'] == site['end_time']):
        return saved
    # The user confirmed this advertised USD pool. The API's total_prizes and
    # prizes[].amount use a different currency; never relabel those as dollars.
    if (slug == CURRENT_RACE_SLUG and site['start_time'] == VERIFIED_CURRENT_RACE['start_time']
            and site['end_time'] == VERIFIED_CURRENT_RACE['end_time']):
        return dict(race_slug=slug, start_time=site['start_time'], end_time=site['end_time'], currency='USD',
                    pool_minor=CURRENT_PRIZE_POOL_MINOR, basis='admin_announced', rewards_minor={})
    return {}


def prize_public(value):
    value = validate_prize_settings(value)
    pool, rewards = value.get('pool_minor'), value.get('rewards_minor', {})
    dollars = lambda amount: Decimal(amount) / 100
    return dict(announced=pool is not None, amount=f'{dollars(pool):.2f}' if pool is not None else '',
                formatted=f'${dollars(pool):,.2f}' if pool is not None else 'Not announced',
                currency='USD', basis=value.get('basis', ''), race_slug=value.get('race_slug', ''),
                start_time=value.get('start_time', 0), end_time=value.get('end_time', 0),
                rewards_configured=bool(rewards),
                rewards={rank: f'${dollars(amount):,.2f}' for rank, amount in rewards.items()},
                rewards_amount={rank: f'{dollars(amount):.2f}' for rank, amount in rewards.items()},
                allocated_amount=f'{dollars(sum(rewards.values())):.2f}',
                allocated_formatted=f'${dollars(sum(rewards.values())):,.2f}',
                paid_places=sum(amount > 0 for amount in rewards.values()) if rewards else None)


def prize_inputs(body):
    """Reject malformed/incomplete money fields before spending a provider call."""
    result = {}
    if 'prize_pool_usd' in body:
        result['pool_minor'] = parse_prize_amount(body['prize_pool_usd'])
    if 'prize_rewards_usd' in body:
        submitted = body['prize_rewards_usd']
        if not isinstance(submitted, dict) or set(submitted) - {str(rank) for rank in range(1, PRIZE_PLACES + 1)}:
            raise ValueError('Submit placement rewards for positions 1 to 10.')
        parsed = {rank: parse_prize_amount(amount) for rank, amount in submitted.items()}
        rewards = {} if all(amount is None for amount in parsed.values()) else parsed
        if rewards and (set(rewards) != {str(rank) for rank in range(1, PRIZE_PLACES + 1)}
                        or any(amount is None for amount in rewards.values())):
            raise ValueError('Set a USD reward for every place from 1 to 10; use 0 for an unpaid place.')
        if rewards and 'pool_minor' in result and sum(rewards.values()) != result['pool_minor']:
            raise ValueError('The ten placement rewards must add up exactly to the announced USD prize pool.')
        result['rewards_minor'] = rewards
    return result


def draft_prizes(body, admin, site, slug):
    """Validate the submitted announcement before it becomes a publish ticket."""
    current = prize_announcement(admin, site, slug)
    fields = prize_inputs(body)
    pool = fields.get('pool_minor', current.get('pool_minor'))
    rewards = fields.get('rewards_minor', current.get('rewards_minor', {}))
    return validate_prize_settings(dict(race_slug=slug, start_time=site['start_time'], end_time=site['end_time'],
        currency='USD', pool_minor=pool, basis='admin_announced', rewards_minor=rewards))


class EmpireDropBoard:
    def __init__(self, config, store):
        self.config, self.store = config, store
        self.lock = threading.RLock()
        self.stop_event, self.wakeup = threading.Event(), threading.Event()
        self.local = threading.local()
        self.thread, self.interval = None, 90
        self.saved = store.live('empiredrop') or {}
        self.fx_cache = {k: self.saved.get(k) for k in ('fx_rate', 'fx_date', 'fx_checked_at')
                         if self.saved.get(k) is not None}
        self.resolved = {}
        self.last_manual, self.queued_at, self.checking, self.next_check = 0.0, 0, False, 0
        self.not_before = 0
        self.retry_until = 0
        self.observed_race = copy.deepcopy(self.saved.get('observed_race') or {})
        self.preview_cache = {}

    def configuration_token(self, admin=None):
        if admin is None:
            _, admin = self.store.admin()
        content = [schedule_token(admin), self._signature(self._settings(admin)),
                   validate_prize_settings(admin.get('empiredrop_prizes'))]
        return hashlib.sha256(json.dumps(content).encode()).hexdigest()[:32]

    def _settings(self, admin=None):
        if admin is None:
            _, admin = self.store.admin()
        return validate_settings({**self.config.empiredrop, **admin.get('empiredrop_api', {})})

    def _schedule(self, now=None):
        _, admin = self.store.admin()
        return schedule(admin, now)

    def _keys(self):
        guard = getattr(self.config, 'credential_lock', None)
        if guard is None:
            return dict(self.config.credentials)
        with guard:
            return dict(self.config.credentials)

    def _signature(self, options=None):
        keys = self._keys()
        values = [ (options or self._settings())['race_slug'],
                   keys.get('empiredrop_public_key', ''), keys.get('empiredrop_private_key', '') ]
        return hashlib.sha256(json.dumps(values).encode()).hexdigest()

    def _auth_headers(self):
        keys = self._keys()
        if not keys.get('empiredrop_public_key') or not keys.get('empiredrop_private_key'):
            raise ProviderError('EmpireDrop public and private API keys are not configured.', kind='configuration')
        return {'Accept': 'application/json', 'User-Agent': 'RedHunllef-EmpireDrop/5.0',
                'X-Public-Key': keys['empiredrop_public_key'],
                'X-Private-Key': keys['empiredrop_private_key']}

    def _request(self, url):
        """Current documented endpoints only. Keys are headers, never URL data."""
        if url != API_ROOT and not (url.startswith(API_ROOT + '/') and SLUG.fullmatch(url[len(API_ROOT)+1:])):
            raise ProviderError('Unsupported EmpireDrop API path.', kind='configuration')
        self.local.http_status = None
        if time.time() < self.retry_until:
            raise ProviderError('EmpireDrop retry window is active; the next check is scheduled.',
                                kind='rate_limit', status=429, retry_after=max(1, int(self.retry_until-time.time())))
        try:
            with requests.get(url, headers=self._auth_headers(), timeout=(5, 20),
                              allow_redirects=False, stream=True) as response:
                code = response.status_code
                self.local.http_status = code
                retry = retry_delay(response.headers.get('Retry-After'))
                if code == 429:
                    self.retry_until = max(self.retry_until, int(time.time())+max(90, retry))
                    raise ProviderError('EmpireDrop rate limit (HTTP 429); retry scheduled automatically.',
                                        kind='rate_limit', status=code, retry_after=retry)
                if code in (401, 403):
                    raise ProviderError('EmpireDrop rejected the API keys or allowed server IP (HTTP '+str(code)+').',
                                        kind='access', status=code)
                if code in (404, 410):
                    raise ProviderError('The selected EmpireDrop race is unavailable (HTTP '+str(code)+').',
                                        kind='not_found', status=code)
                if code != 200:
                    if retry:
                        self.retry_until = max(self.retry_until, int(time.time())+retry)
                    raise ProviderError('EmpireDrop returned HTTP '+str(code)+'.',
                                        kind='http', status=code, retry_after=retry)
                raw, deadline = bytearray(), time.monotonic() + 30
                for chunk in response.iter_content(65536):
                    raw.extend(chunk)
                    if len(raw) > 4*1024*1024 or time.monotonic() > deadline:
                        raise ProviderError('EmpireDrop response exceeded its size or time allowance.', kind='format')
                try:
                    return json.loads(raw)
                except (ValueError, UnicodeError, TypeError):
                    raise ProviderError('EmpireDrop returned invalid JSON.', kind='format') from None
        except requests.Timeout:
            raise ProviderError('EmpireDrop timed out. Last confirmed standings remain saved.', kind='timeout') from None
        except requests.RequestException:
            raise ProviderError('EmpireDrop could not be reached. Last confirmed standings remain saved.', kind='connection') from None

    def _usd_rate(self):
        """Cache a dated reference rate. Never turn an unverified EUR value into USD."""
        now = int(time.time())
        old = dict(self.fx_cache)
        def valid_rate(value, checked_age):
            try:
                rate = Decimal(str(value['fx_rate']))
                checked = int(value['fx_checked_at'])
                date = datetime.strptime(str(value['fx_date']), '%Y-%m-%d').replace(tzinfo=timezone.utc)
                age_days = (datetime.fromtimestamp(now, timezone.utc).date() - date.date()).days
                return (rate.is_finite() and Decimal('0.2') < rate < Decimal('5')
                        and 0 <= now-checked <= checked_age and 0 <= age_days <= 7)
            except (KeyError, ValueError, TypeError, InvalidOperation, OverflowError):
                return False
        if valid_rate(old, FX_TTL):
            return Decimal(str(old['fx_rate'])), old['fx_date'], int(old['fx_checked_at'])
        try:
            with requests.get(FX_URL, timeout=(4, 8), allow_redirects=False,
                              headers={'Accept': 'application/json'}, stream=True) as response:
                if response.status_code != 200:
                    raise ValueError('Reference service unavailable')
                raw, deadline = bytearray(), time.monotonic()+12
                for chunk in response.iter_content(8192):
                    raw.extend(chunk)
                    if len(raw) > 65536 or time.monotonic() > deadline:
                        raise ValueError('Oversized reference response')
                payload = json.loads(raw)
            if (not isinstance(payload, dict) or str(payload.get('base', '')).upper() != 'EUR'
                    or str(payload.get('quote', '')).upper() != 'USD'):
                raise ValueError('Unexpected exchange pair')
            candidate = dict(fx_rate=str(payload.get('rate')), fx_date=payload.get('date'), fx_checked_at=now)
            if not valid_rate(candidate, FX_TTL):
                raise ValueError('Invalid or out-of-date reference')
            self.fx_cache = candidate
            return Decimal(candidate['fx_rate']), candidate['fx_date'], now
        except (requests.RequestException, ValueError, TypeError, InvalidOperation):
            if valid_rate(old, FX_MAX_AGE):
                return Decimal(str(old['fx_rate'])), old['fx_date'], int(old['fx_checked_at'])
            raise ProviderError('A current EUR-to-USD reference rate is unavailable. Last verified USD results remain saved.',
                                kind='currency') from None

    def _as_usd(self, rows, metadata):
        original = metadata.get('currency')
        if original not in ('USD', 'EUR'):
            raise ProviderError('Unsupported EmpireDrop provider currency.', kind='currency')
        if not rows:
            return [], {**metadata, 'currency': 'USD', 'source_currency': original,
                        'fx_note': 'USD · no wagers in the provider response'}
        rate, asof, checked = (Decimal(1), '', int(time.time())) if original == 'USD' else self._usd_rate()
        result = []
        for item in rows:
            cents = item.get('native_minor')
            if type(cents) is not int or not 0 <= cents <= 10**20:
                raise ProviderError('EmpireDrop returned an unsupported amount.', kind='format')
            amount = (Decimal(cents)*rate/100).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
            result.append({**item, 'wager': '$'+format(amount, ',.2f')})
        return result, {**metadata, 'currency': 'USD', 'source_currency': original,
                        'fx_rate': str(rate), 'fx_date': asof, 'fx_checked_at': checked,
                        'fx_note': ('Native USD amounts' if original == 'USD' else
                                    'EUR to USD · reference '+str(rate)+' · '+asof+' · Frankfurter')}

    def list_races(self):
        """Only running races are returned by the provider's discovery endpoint."""
        data = self._request(API_ROOT)
        if not isinstance(data, dict) or not isinstance(data.get('races'), list) or len(data['races']) > MAX_ROWS:
            raise ProviderError('Partner races response is missing a bounded races list.', kind='format')
        races, seen = [], set()
        for race in data['races']:
            if not isinstance(race, dict) or not isinstance(race.get('slug'), str) or not SLUG.fullmatch(race['slug']):
                continue
            if race['slug'] in seen:
                continue
            seen.add(race['slug'])
            races.append({k: race.get(k) for k in ('slug', 'name', 'type', 'engine', 'start_date',
                          'end_date', 'currency', 'cache_duration', 'ranks_limit', 'is_active')})
        return races

    @staticmethod
    def _epoch(value):
        if not isinstance(value, str):
            raise ProviderError('EmpireDrop race has no documented UTC date.', kind='format')
        try:
            parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
            if parsed.tzinfo is None or parsed.utcoffset() is None or parsed.microsecond:
                raise ValueError
            return int(parsed.timestamp())
        except (ValueError, OverflowError, OSError):
            raise ProviderError('EmpireDrop returned an invalid or timezone-free race timestamp.', kind='format') from None

    @classmethod
    def _dates_match(cls, race, site):
        begin, end = cls._epoch(race.get('start_date')), cls._epoch(race.get('end_date'))
        # Provider end is inclusive (xx:59:59); our countdown uses the exclusive cutoff.
        return begin == site['start_time'] and end in (site['end_time'], site['end_time']-1)

    @classmethod
    def provider_metadata(cls, race):
        if not isinstance(race, dict) or not isinstance(race.get('slug'), str) or not SLUG.fullmatch(race['slug']):
            raise ProviderError('EmpireDrop returned an invalid race identifier.', kind='format')
        begin, final = cls._epoch(race.get('start_date')), cls._epoch(race.get('end_date'))
        # The current contract uses the last second of an hour. Normalize that
        # final included second to the equivalent exclusive countdown boundary.
        end = final + 1 if final % 3600 == 3599 else final
        if begin <= 0 or end <= begin:
            raise ProviderError('EmpireDrop returned an invalid race window.', kind='format')
        cache = race.get('cache_duration', 90)
        cache = max(90, cache) if type(cache) is int and 0 <= cache <= 86400 else 90
        limit = race.get('ranks_limit', 10)
        if type(limit) is not int or not 1 <= limit <= 1000:
            raise ProviderError('EmpireDrop returned an invalid ranking capacity.', kind='format')
        number = race.get('number')
        return dict(race_slug=race['slug'], provider_name=str(race.get('name') or '')[:120],
                    provider_number=number if type(number) is int and number > 0 else None,
                    provider_start_et=fmt_et(begin), provider_end_et=fmt_et(end),
                    start_time=begin, end_time=end, provider_end_time=final,
                    start_input=local_input(begin), end_input=local_input(end),
                    currency=str(race.get('currency', '')).upper(), cache_duration=cache,
                    provider_rows_limit=limit, provider_active=race.get('is_active', True),
                    type=race.get('type'), engine=race.get('engine'))

    def observe(self, payload):
        if not isinstance(payload, dict):
            raise ProviderError('EmpireDrop returned an invalid race response.', kind='format')
        metadata = self.provider_metadata(payload.get('race'))
        metadata['observed_at'] = int(time.time())
        self.local.observed_race = metadata
        with self.lock:
            self.observed_race = copy.deepcopy(metadata)
        return metadata

    def inspect_draft(self, options, site, *, history_only=False):
        """Read the actual draft; retain observed dates even on a mismatch.

        A preview never publishes settings or live rows. Identical inspections
        reuse the provider's advertised cache instead of spending rate limits.
        """
        slug = options['race_slug']
        if history_only and not slug:
            raise ValueError('Enter an official EmpireDrop race link or race ID.')
        if not slug:
            matches = [r for r in self.list_races() if self._matches(r, site)]
            chosen = self._preferred(matches)
            if not matches:
                raise ProviderError('No running wager race matches these draft dates. Paste a race link to inspect its actual dates.', kind='no_race')
            if chosen is None:
                raise ProviderError('Several races match the draft. Choose the intended race.', kind='ambiguous')
            slug = chosen['slug']
        key = (slug, self._signature(options))
        with self.lock:
            cached = copy.deepcopy(self.preview_cache.get(key))
        if cached and time.time() < cached['expires']:
            payload, checked_at = cached['payload'], cached['checked_at']
        else:
            payload = self._request(API_ROOT + '/' + slug)
            checked_at = int(time.time())
        if history_only:
            # Looking up an old race must never replace the editor's observed dates.
            observed = self.provider_metadata(payload.get('race') if isinstance(payload, dict) else None)
            if observed['end_time'] > int(time.time()):
                raise ValueError('This race has not ended. Only completed races can be added to history.')
            if checked_at < observed['end_time']:
                raise ValueError('The cached ranking predates the cutoff. Retry after the provider cache expires.')
        else:
            observed = self.observe(payload)
        if observed['race_slug'] != slug:
            raise ProviderError('EmpireDrop returned a different race identifier.', kind='format')
        actual = {'start_time': observed['start_time'], 'end_time': observed['end_time']}
        rows, metadata = self._parse_detail(payload, actual)
        rows, metadata = self._as_usd(rows, metadata)
        metadata['source_mode'] = 'selected_race' if options['race_slug'] else 'automatic_discovery'
        with self.lock:
            self.preview_cache = {k:v for k,v in self.preview_cache.items() if v['expires'] > time.time()}
            if len(self.preview_cache) >= 20:
                self.preview_cache.pop(next(iter(self.preview_cache)))
            self.preview_cache[key] = {'payload': copy.deepcopy(payload), 'checked_at': checked_at,
                                       'expires': checked_at + observed['cache_duration']}
        if history_only:
            site = actual
        matches = self._dates_match(payload['race'], site)
        return dict(provider_race=observed, rows=rows, metadata=metadata, checked_at=checked_at,
                    qualified_players=len(rows), comparison=dict(matches=matches,
                        start_delta_seconds=actual['start_time']-site['start_time'],
                        end_delta_seconds=actual['end_time']-site['end_time']))

    def retrieve_history(self, link, admin, revision):
        """Fetch a finished partner race by ID without changing the published race."""
        options = validate_settings({'race_slug': link})
        signature = self._signature(options)
        inspection = self.inspect_draft(options, None, history_only=True)
        if not inspection['rows']:
            raise ValueError('EmpireDrop returned no ranked players. Existing history was kept.')
        if signature != self._signature(options):
            raise ValueError('The EmpireDrop connection changed. Retry with the new connection.')
        meta, checked = inspection['metadata'], inspection['checked_at']
        slug = meta['race_slug']
        snapshot = dict(meta, scope=scope_id(meta), source_signature=signature,
                        rows=inspection['rows'], updated_at=checked, attempt_at=checked,
                        changed_at=checked, error='', error_kind='', http_status=200,
                        prize_announcement=prize_announcement(admin, meta, slug))
        self.store.save_empire_history(snapshot, revision)
        return slug + '.' + snapshot['scope'], len(snapshot['rows'])

    def verified_snapshot(self, inspection, admin):
        site, options = schedule(admin), self._settings(admin)
        stamp = inspection['checked_at']
        metadata = inspection['metadata']
        observed = inspection['provider_race']
        if (site['start_time'], site['end_time']) != (observed['start_time'], observed['end_time']):
            raise ValueError('The reviewed provider window no longer matches the selected schedule.')
        return dict(**metadata, scope=scope_id(site), source_signature=self._signature(options),
                    rows=copy.deepcopy(inspection['rows']), updated_at=stamp, attempt_at=stamp,
                    changed_at=stamp, error='', error_kind='', http_status=200,
                    observed_race=copy.deepcopy(observed),
                    prize_announcement=prize_announcement(admin, site, observed['race_slug']))

    def accepted_snapshot(self, value):
        """Adopt an already committed atomic publication without refetching."""
        with self.lock:
            self.saved = copy.deepcopy(value)
            self.observed_race = copy.deepcopy(value.get('observed_race') or {})
            self.resolved.clear()
            self.interval = max(90, value.get('cache_duration', 90))
            self.not_before = max(self.retry_until, value.get('updated_at', 0)+self.interval)
            self.next_check = self.not_before
            self.wakeup.set()

    @classmethod
    def _matches(cls, race, site):
        if (race.get('type') != 'WAGER' or race.get('engine') != 'RANKING'
                or race.get('is_active') is False or str(race.get('currency', '')).upper() not in ('EUR', 'USD')):
            return False
        try:
            return cls._dates_match(race, site)
        except ProviderError:
            return False

    @staticmethod
    def _preferred(candidates):
        native = [r for r in candidates if str(r.get('currency', '')).upper() == 'USD']
        return native[0] if len(native) == 1 else candidates[0] if len(candidates) == 1 else None

    def race_choices(self, site=None):
        site = site or self._schedule()
        choices = []
        for race in self.list_races():
            row = {**race, 'compatible': race.get('type') == 'WAGER' and race.get('engine') == 'RANKING',
                   'matches_schedule': False, 'recommended': False, 'start_et': '', 'end_et': ''}
            try:
                row.update(matches_schedule=self._dates_match(race, site),
                           start_et=fmt_et(self._epoch(race.get('start_date'))),
                           end_et=fmt_et(self._epoch(race.get('end_date')) +
                               (1 if self._epoch(race.get('end_date')) % 3600 == 3599 else 0)))
            except ProviderError:
                pass
            choices.append(row)
        preferred = self._preferred([r for r in choices if self._matches(r, site)])
        if preferred:
            preferred['recommended'] = True
        return choices

    @classmethod
    def _parse_detail(cls, payload, site):
        if not isinstance(payload, dict) or not isinstance(payload.get('race'), dict):
            raise ProviderError('EmpireDrop detail response has no race object.', kind='format')
        race = payload['race']
        if race.get('type') != 'WAGER' or race.get('engine') != 'RANKING':
            raise ProviderError('The selected race is not a WAGER/RANKING race.', kind='race_type')
        if not cls._dates_match(race, site):
            raise ProviderError('The provider race dates differ from the saved EmpireDrop dates. Compare both windows in admin.',
                                kind='schedule')
        ranking = payload.get('ranking')
        if not isinstance(ranking, list) or len(ranking) > MAX_ROWS:
            raise ProviderError('EmpireDrop ranking is missing or too large.', kind='format')
        currency = str(race.get('currency', '')).upper()
        if currency not in ('EUR', 'USD'):
            raise ProviderError('EmpireDrop race currency is unsupported.', kind='format')
        if 'is_active' in race and not isinstance(race['is_active'], bool):
            raise ProviderError('EmpireDrop race activity flag is invalid.', kind='format')
        rows, seen_ids = [], set()
        for item in ranking:
            if not isinstance(item, dict) or not isinstance(item.get('user'), dict):
                raise ProviderError('EmpireDrop ranking contains an invalid player.', kind='format')
            identity, name = item['user'].get('hash_id'), item['user'].get('name')
            rank, total, unit = item.get('rank'), item.get('total'), item.get('unit')
            if (not isinstance(identity, str) or not identity.strip() or len(identity) > 160
                    or not isinstance(name, str) or not name.strip() or len(name) > 128
                    or type(rank) is not int or rank < 1 or type(total) is not int or not 0 <= total <= 10**20
                    or unit != currency or identity in seen_ids):
                raise ProviderError('EmpireDrop returned an invalid or duplicated ranking player.', kind='format')
            seen_ids.add(identity)
            rows.append(dict(source_rank=rank, username=name.strip(), provider_id=identity, native_minor=total))
        rows.sort(key=lambda row: (row['source_rank'], row['username'].casefold(), row['provider_id']))
        for position, row in enumerate(rows, 1):
            row['rank'] = position
        metadata = cls.provider_metadata(race)
        metadata.update(start_time=site['start_time'], end_time=site['end_time'],
                        provider_end_et=fmt_et(site['end_time']))
        return rows[:min(100, metadata['provider_rows_limit'])], metadata

    def fetch_details(self, site):
        """Automatic modern discovery is the default; an explicit slug is optional."""
        options = self._settings()
        signature = self._signature(options)
        key = (scope_id(site), signature)
        explicit = options['race_slug']
        cached = self.resolved.get(key)
        if not cached and self.saved.get('scope') == key[0] and self.saved.get('source_signature') == signature:
            cached = self.saved.get('race_slug')
        slug = explicit or cached
        for attempt in range(2):
            if not slug:
                matches = [r for r in self.list_races() if self._matches(r, site)]
                chosen = self._preferred(matches)
                if not matches:
                    raise ProviderError('No running WAGER/RANKING race matches the saved EmpireDrop dates. Open Available races in admin.',
                                        kind='no_race')
                if chosen is None:
                    raise ProviderError('Several wager races match the saved dates. Choose the intended race in Advanced connection settings.',
                                        kind='ambiguous')
                slug = chosen['slug']
            try:
                payload = self._request(API_ROOT+'/'+slug)
                self.observe(payload)
                rows, metadata = self._parse_detail(payload, site)
                if metadata['race_slug'] != slug:
                    raise ProviderError('EmpireDrop returned a different race identifier.', kind='format')
            except ProviderError as exc:
                if cached and not explicit and not attempt and exc.kind in ('not_found', 'schedule', 'race_type'):
                    self.resolved.pop(key, None)
                    cached, slug = None, None
                    continue
                raise
            self.resolved = {key: slug}
            metadata['source_mode'] = 'selected_race' if explicit else 'automatic_discovery'
            return self._as_usd(rows, metadata)
        raise ProviderError('No matching provider race is available.', kind='no_race')

    def fetch(self, site):
        rows, _ = self.fetch_details(site)
        return rows

    def check(self):
        # Import locally: storage's schema migration imports this module.
        from storage import Conflict
        now = int(time.time())
        revision, admin = self.store.admin()
        site, options = schedule(admin, now), self._settings(admin)
        scope, signature = scope_id(site), self._signature(options)
        with self.lock:
            if self.checking:
                return copy.deepcopy(self.saved)
            self.checking = True
            self.next_check = 0
        try:
            old = self.store.live('empiredrop') or {}
            if old.get('scope') != scope:
                old = {'scope': scope, 'rows': [], 'updated_at': 0}
            # A different key or explicit race is a different source, even within one month.
            if old.get('source_signature') and old['source_signature'] != signature:
                old = {'scope': scope, 'rows': [], 'updated_at': 0}
            self.local.http_status = None
            self.local.observed_race = None
            try:
                if now < site['start_time']:
                    next_value = {**old, 'scope': scope, 'source_signature': signature,
                                  'error': '', 'error_kind': '', 'state': 'upcoming'}
                    self.interval = min(90, max(1, site['start_time']-now))
                else:
                    rows, metadata = self.fetch_details(site)
                    finished = int(time.time())
                    if (not rows and old.get('rows') and old.get('race_slug') == metadata['race_slug']
                            and (not metadata['provider_active'] or finished >= site['end_time'])):
                        next_value = {**old, 'provider_active': False, 'attempt_at': finished,
                                      'error': 'Race closed; last confirmed standings retained.', 'error_kind': 'closed',
                                      'http_status': 200}
                    else:
                        changed = rows != old.get('rows')
                        next_value = {'scope': scope, 'source_signature': signature, 'rows': rows,
                                      'updated_at': finished, 'attempt_at': finished,
                                      'changed_at': finished if changed else old.get('changed_at', finished),
                                      'error': '', 'error_kind': '', 'http_status': 200,
                                      'observed_race': copy.deepcopy(self.local.observed_race or {}), **metadata}
                    self.interval = max(90, metadata['cache_duration'])
            except ProviderError as exc:
                next_value = {**old, 'scope': scope, 'source_signature': signature, 'attempt_at': int(time.time()),
                              'error': str(exc)[:300], 'error_kind': exc.kind, 'http_status': exc.status}
                if self.local.observed_race:
                    next_value['observed_race'] = copy.deepcopy(self.local.observed_race)
                if exc.kind == 'rate_limit':
                    self.interval = min(3600, max(300, self.interval*2))
                elif exc.kind in ('connection', 'http', 'timeout'):
                    self.interval = min(900, max(90, self.interval*2))
                else:
                    self.interval = 90
                self.interval = max(self.interval, exc.retry_after or 0)
                if exc.kind == 'rate_limit' or exc.retry_after:
                    # Provider retry limits outlive an admin edit or a rejected publish.
                    self.retry_until = max(self.retry_until, int(time.time())+self.interval)
                    self.not_before = max(self.not_before, self.retry_until)
                    self.next_check = self.not_before
                LOG.warning('EmpireDrop check incomplete (%s, HTTP %s).', exc.kind, exc.status or 'none')
            # Carry the same scoped USD announcement into recovery/history. A
            # provider failure does not remove an already announced prize pool.
            selected = options['race_slug'] or next_value.get('race_slug', '')
            confirmed_scope = (next_value.get('race_slug') == selected
                and next_value.get('start_time') == site['start_time']
                and next_value.get('end_time') == site['end_time'])
            next_value['prize_announcement'] = prize_announcement(admin, site, selected) if confirmed_scope else {}
            latest_revision, latest = self.store.admin()
            if (latest_revision != revision or scope_id(schedule(latest)) != scope
                    or self._signature(self._settings(latest)) != signature):
                self.wakeup.set()
                return copy.deepcopy(self.saved)
            try:
                # Atomic compare-and-publish prevents an admin save racing this final check.
                self.store.publish('empiredrop', next_value, expected_revision=revision)
            except Conflict:
                self.wakeup.set()
                return copy.deepcopy(self.saved)
            with self.lock:
                self.saved = next_value
                self.not_before = int(time.time()) + self.interval
                # A different period is a different query; the old race's
                # cache must not postpone discovering the new monthly race.
                if site['mode'] == 'monthly' and site['end_time'] > time.time():
                    self.not_before = min(self.not_before, site['end_time'])
                self.not_before = max(self.not_before, self.retry_until)
                self.next_check = self.not_before
            return copy.deepcopy(next_value)
        finally:
            with self.lock:
                self.checking = False

    def _visible(self, site, admin=None):
        if admin is None:
            _, admin = self.store.admin()
        with self.lock:
            value = copy.deepcopy(self.saved)
        if value.get('scope') != scope_id(site):
            return {'rows': [], 'updated_at': 0, 'attempt_at': 0, 'error': '', 'error_kind': ''}
        if value.get('source_mode') == 'legacy_date_range':
            return {**value, 'rows': [], 'updated_at': 0, 'error': 'Verifying the current partner source.',
                    'error_kind': 'source_migration'}
        if value.get('source_signature') and value['source_signature'] != self._signature(self._settings(admin)):
            return {'rows': [], 'updated_at': 0, 'error': 'Checking the saved provider selection.',
                    'error_kind': 'source_changed'}
        if any(not isinstance(row, dict) or not str(row.get('wager', '')).startswith('$')
               for row in value.get('rows', [])):
            return {**value, 'rows': [], 'updated_at': 0,
                    'error': 'Saved values use an older currency format. Checking verified USD totals.',
                    'error_kind': 'currency_migration'}
        return value

    def public(self, unused_shuffle_site=None):
        _, admin = self.store.admin()
        now = time.time()
        site = schedule(admin, now)
        saved = self._visible(site, admin)
        return self._public_view(admin, site, saved, now)

    def _public_view(self, admin, site, saved, now):
        """Project source, dates, standings and prizes from one admin snapshot."""
        raw_limit = saved.get('provider_rows_limit')
        rows_limit = min(100, max(1, raw_limit)) if type(raw_limit) is int else 10
        rows = saved.get('rows', [])[:rows_limit]
        error = saved.get('error', '')
        phase = 'upcoming' if now < site['start_time'] else 'finished' if now >= site['end_time'] else 'active'
        if phase == 'upcoming':
            rows = []
        label = ('Race starts soon' if phase == 'upcoming' else
                 'Race closed · last confirmed results' if saved.get('error_kind') == 'closed' and rows else
                 'Updates delayed · last confirmed results' if error and rows else
                 'Updates delayed · checking the provider' if error else
                 'Completed race · last confirmed results' if phase == 'finished' and rows else
                 'Updated' if saved.get('updated_at') else 'Awaiting verified EmpireDrop data')
        selected = self._settings(admin)['race_slug'] or saved.get('race_slug', '')
        return {'rows': [{'rank': row['rank'], 'username': row['username'][:2]+'******', 'wager': row['wager'],
                          'id': hashlib.sha256((str(admin['secret_key'])+scope_id(site)+
                                row.get('provider_id', row['username'].casefold())).encode()).hexdigest()[:16],
                          'source_rank': row.get('source_rank', row['rank'])} for row in rows],
                'label': label, 'updated_at': saved.get('updated_at', 0), 'changed_at': saved.get('changed_at', 0),
                'currency': 'USD', 'source_currency': saved.get('source_currency', ''),
                'fx_note': saved.get('fx_note', 'USD · waiting for verified data'), 'referral_url': REFERRAL_URL,
                'source_url': source_url(selected), 'rows_limit': rows_limit,
                'prize_pool': prize_public(prize_announcement(admin, site, selected)),
                'provider_race': {k: saved.get(k) for k in ('race_slug', 'provider_name', 'provider_number', 'provider_start_et',
                    'provider_end_et', 'cache_duration', 'provider_rows_limit', 'source_mode', 'source_currency',
                    'fx_date', 'fx_rate')},
                'schedule': {k: site[k] for k in ('start_time', 'end_time', 'start_et', 'end_et', 'mode')},
                'code': CODE, 'next_check': self.next_check, 'state': phase}

    def history_entries(self, now=None):
        if not hasattr(self.store, 'empire_history'):
            return []
        entries = self.store.empire_history(completed_at=int(time.time() if now is None else now))
        for entry in entries:
            entry['verified_usd'] = (entry.get('currency') == 'USD'
                and entry.get('source_mode') in ('automatic_discovery', 'selected_race')
                and all(row['wager'].startswith('$') for row in entry['rows']))
            entry['public_ready'] = bool(entry['completed'] and entry['verified_usd']
                                         and SLUG.fullmatch(entry['race_slug']))
        return entries

    def public_history(self, selected=None):
        """Allowlist public fields. Never send archive snapshots or player IDs."""
        races, chosen, players = [], None, []
        for entry in self.history_entries():
            slug = entry['race_slug']
            if not entry['public_ready']:
                continue
            pool = entry['prize_pool']
            item = dict(id=entry['id'], race_slug=slug, source_url=source_url(slug),
                        name=entry.get('provider_name') or slug, number=entry.get('provider_number'),
                        start_time=entry['start_time'], end_time=entry['end_time'],
                        start_et=fmt_et(entry['start_time']), end_et=fmt_et(entry['end_time']),
                        updated_at=entry['updated_at'], updated_et=fmt_et(entry['updated_at']),
                        count=len(entry['rows']), prize_pool=pool['formatted'],
                        rewards_known=pool['rewards_configured'])
            races.append(item)
            if chosen is None and (not selected or selected in (item['id'], slug)):
                chosen = item
                for row in entry['rows']:
                    source = row.get('source_rank')
                    rank = source if type(source) is int and source > 0 else row['rank']
                    players.append(dict(rank=rank, username=row['username'][:2] + '******',
                                        wager=row['wager'], prize=pool['rewards'].get(str(rank), '—')))
        return dict(provider='empiredrop', races=races,
                    selected=dict(chosen, rows=players) if chosen else None,
                    missing=bool(selected and not chosen))

    def private_status(self, unused_shuffle_site=None):
        _, admin = self.store.admin()
        now = time.time()
        site, opts = schedule(admin, now), self._settings(admin)
        saved = self._visible(site, admin)
        state = self._public_view(admin, site, saved, now)
        keys = self._keys()
        state.update(rows=[{'rank': r['rank'], 'source_rank': r.get('source_rank', r['rank']),
                            'username': r['username'], 'provider_id': r.get('provider_id', ''),
                            'wager': r['wager']} for r in saved.get('rows', [])],
                     attempt_at=saved.get('attempt_at', 0), error=saved.get('error', ''),
                     error_kind=saved.get('error_kind', ''), http_status=saved.get('http_status'),
                     next_action=NEXT_ACTIONS.get(saved.get('error_kind'), ''),
                     configuration=opts, configuration_token=self.configuration_token(admin),
                     observed_race=copy.deepcopy(self.observed_race or saved.get('observed_race') or {}),
                     history=self.history_entries(now),
                     next_period_policy=('This selected race stays published when it ends. Choose and verify the next race.'
                         if site['mode'] == 'custom' else
                         'Monthly dates advance automatically; a selected race must match each new period.' if opts['race_slug'] else
                         'Discover the next running race matching the monthly template.'),
                     schedule={**state['schedule'], 'start_input': site['start_input'], 'end_input': site['end_input'],
                               'token': schedule_token(admin)},
                     configured={key: {'configured': bool(keys.get(key)),
                                       'source': self.config.sources.get(key, 'missing'),
                                       'masked': '••••'+keys[key][-4:] if keys.get(key) else ''}
                                 for key in ('empiredrop_public_key', 'empiredrop_private_key')},
                     running=bool(self.thread and self.thread.is_alive()), effective_interval=self.interval,
                     checking=self.checking, queued_at=self.queued_at)
        return state

    def request_refresh(self):
        with self.lock:
            if self.last_manual and time.monotonic()-self.last_manual < 15:
                return False
            self.last_manual, self.queued_at = time.monotonic(), int(time.time())
            self.wakeup.set()
            return True

    def configuration_changed(self):
        # New dates/selection need a new query, but keep an active provider retry window.
        with self.lock:
            self.resolved.clear()
            self.not_before = self.retry_until if self.retry_until > time.time() else 0
            self.next_check = self.not_before
            self.queued_at = int(time.time())
            self.wakeup.set()

    def _loop(self):
        while not self.stop_event.is_set():
            now = time.time()
            self.not_before = max(self.not_before, self.retry_until)
            if now < self.not_before:
                self.next_check = int(self.not_before)
                self.wakeup.wait(min(60, self.not_before-now))
                self.wakeup.clear()
                continue
            try:
                self.check()
            except Exception:
                # Keep worker alive without logging responses, keys, or arbitrary exception bodies.
                LOG.error('EmpireDrop local worker error; a retry is scheduled.')
                self.not_before = int(time.time())+90
                self.next_check = self.not_before
            if self.not_before <= time.time():
                self.not_before = int(time.time())+1

    def start(self):
        with self.lock:
            if self.thread is None or not self.thread.is_alive():
                self.stop_event.clear()
                self.thread = threading.Thread(target=self._loop, name='empiredrop-updates', daemon=True)
                self.thread.start()

    def stop(self):
        self.stop_event.set()
        self.wakeup.set()
        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=1)

