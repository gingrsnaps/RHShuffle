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
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import hashlib
import json
import logging
import re
import threading
import time
from urllib.parse import urlsplit

import requests

from integrations import ProviderError
from race_support import EASTERN, fmt_et, local_input

LOG = logging.getLogger('redhunllef.empiredrop')
CODE = 'red'
REFERRAL_URL = 'https://empiredrop.com/c/red'
MAX_ROWS = 10000
MAX_PAGES = 20

# Requested fixed EmpireDrop race. Both dates fall in EST (UTC-05:00).
# No Shuffle settings are consulted, and these defaults are only used when a
# saved EmpireDrop schedule has never been explicitly configured.
DEFAULT_RACE = {'mode': 'monthly', 'day': 28, 'hour': 18}

# Legacy fields are accepted to migrate older saved admin settings. Only the
# documented race_slug and fixed API contract are used for live requests.
DEFAULTS = {
    'api_url': '', 'public_header': 'X-Public-Key', 'private_header': 'X-Private-Key',
    'start_param': 'startTime', 'end_param': 'endTime', 'code_param': '',
    'code_field': 'referralCode', 'name_field': 'username', 'user_id_field': '',
    'wager_field': 'totalWagered', 'currency': 'EUR', 'wager_divisor': '1',
    'code_scoped': False, 'record_mode': 'player_total', 'transaction_id_field': '',
    'pagination_mode': 'none', 'cursor_param': 'cursor', 'next_cursor_field': 'nextCursor',
    'verified_contract': False, 'race_slug': '',
}
EDITABLE = frozenset(DEFAULTS)
FIELD = re.compile(r'^[a-zA-Z][a-zA-Z0-9_-]{0,49}$')
SLUG = re.compile(r'^[a-z0-9][a-z0-9-]{0,127}$')
API_ROOT = 'https://api.empiredrop.com/api/v1/affiliate-partner/races'
LEGACY_ROOT = 'https://api.empiredrop.com/api/v1/race/affiliates/'
FX_URL = 'https://api.frankfurter.dev/v2/rate/eur/usd'
FX_TTL = 12*3600
FX_MAX_AGE = 7*86400
HEADER = re.compile(r'^[a-zA-Z][a-zA-Z0-9-]{0,49}$')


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
    """Detect stale EmpireDrop form edits without blocking unrelated admin saves.

    Use the actual saved schedule including mode, not the general admin revision:
    another admin changing Shuffle prizes must not invalidate EmpireDrop edits.
    """
    period = schedule(admin, now)
    parts = [period['mode'], period['start_time'], period['end_time'], CODE]
    return hashlib.sha256(json.dumps(parts).encode('ascii')).hexdigest()[:24]


def scope_id(site):
    payload = [site['start_time'], site['end_time'], CODE]
    return hashlib.sha256(json.dumps(payload).encode('ascii')).hexdigest()[:24]


def validate_settings(value):
    """Validate a user-approved provider contract without accepting any keys."""
    if not isinstance(value, dict) or set(value) - EDITABLE:
        raise ValueError('Unexpected EmpireDrop configuration field.')
    result = {**DEFAULTS, **value}
    url = str(result['api_url']).strip()
    if url:
        p = urlsplit(url)
        if (p.scheme != 'https' or not p.hostname or p.hostname != 'empiredrop.com'
            and not p.hostname.endswith('.empiredrop.com') or p.username or p.password
            or p.port not in (None, 443) or p.query or p.fragment or not p.path.startswith('/')):
            raise ValueError('Official API URL must use HTTPS on an empiredrop.com host without credentials or query.')
    result['api_url'] = url
    result['race_slug'] = str(result.get('race_slug', '')).strip()
    if result['race_slug'] and not SLUG.fullmatch(result['race_slug']):
        raise ValueError('EmpireDrop race slug must contain only lowercase letters, digits and hyphens.')
    for key in ('public_header', 'private_header'):
        if not HEADER.fullmatch(str(result[key])):
            raise ValueError('Invalid EmpireDrop credential header name.')
    if result['public_header'].casefold() == result['private_header'].casefold():
        raise ValueError('Credential headers must be different.')
    # Never let the configuration overwrite sensitive HTTP control headers.
    prohibited = {'authorization', 'host', 'cookie', 'set-cookie', 'content-length',
                  'connection', 'location', 'transfer-encoding', 'proxy-authorization'}
    if any(result[k].casefold() in prohibited for k in ('public_header', 'private_header')):
        raise ValueError('Use the provider-documented API credential headers.')
    for key in ('start_param', 'end_param', 'code_field', 'name_field', 'wager_field',
                'cursor_param', 'next_cursor_field'):
        if not FIELD.fullmatch(str(result[key])):
            raise ValueError('Invalid EmpireDrop query/response field: ' + key)
    for key in ('code_param', 'user_id_field', 'transaction_id_field'):
        if result[key] and not FIELD.fullmatch(str(result[key])):
            raise ValueError('Invalid EmpireDrop optional field: ' + key)
    if len({result['start_param'], result['end_param'], result['code_param'] or '__none__'}) != 3:
        raise ValueError('Date and referral-code query parameters must differ.')
    if result['currency'] not in ('EUR', 'USD'):
        raise ValueError('Currency must be EUR or USD, as documented by the provider.')
    try:
        divisor = Decimal(str(result['wager_divisor']))
        if not divisor.is_finite() or not 0 < divisor <= 10**12:
            raise ValueError
    except (InvalidOperation, ValueError):
        raise ValueError('Wager divisor must be a finite positive number.') from None
    if result['record_mode'] not in ('player_total', 'transactions'):
        raise ValueError('Record mode must be aggregated player totals or individual transactions.')
    if result['record_mode'] == 'transactions' and not result['transaction_id_field']:
        raise ValueError('Transaction responses require a unique transaction identifier field.')
    if result['pagination_mode'] not in ('none', 'cursor'):
        raise ValueError('Choose no pagination or provider-verified cursor pagination.')
    if result['pagination_mode'] == 'cursor' and result['cursor_param'] in (result['start_param'], result['end_param'], result['code_param']):
        raise ValueError('Cursor parameter must not overwrite other query parameters.')
    for key in ('code_scoped', 'verified_contract'):
        result[key] = value.get(key) is True  # never interpret the string "false" as true
    return result


def extract_page(payload):
    """Accept known safe envelope shapes, not arbitrary nested number fields."""
    if isinstance(payload, list):
        return payload, None
    if not isinstance(payload, dict):
        raise ProviderError('EmpireDrop returned an unsupported JSON object.', kind='format')
    rows = None
    for key in ('data', 'results', 'leaderboard', 'users', 'items', 'referrals'):
        candidate = payload.get(key)
        if isinstance(candidate, list):
            rows = candidate; break
        if isinstance(candidate, dict):
            for inner in ('rows', 'users', 'items', 'leaderboard', 'data'):
                if isinstance(candidate.get(inner), list):
                    rows = candidate[inner]; break
        if rows is not None:
            break
    if rows is None and isinstance(payload.get('rows'), list):
        rows = payload['rows']
    if rows is None:
        raise ProviderError('EmpireDrop response lacks a valid list of wager records.', kind='format')
    return rows, payload


def parse_rows(payload, *, settings=None, currency=None, divisor=None):
    """Filter to referral `red` and normalize verified wager amounts.

    Aggregated player totals are deduplicated by maximum value, NOT summed.
    Only proven transaction rows with unique transaction IDs are ever summed.
    """
    opts = {**DEFAULTS, **(settings or {})}
    if currency is not None: opts['currency'] = currency
    if divisor is not None: opts['wager_divisor'] = divisor
    opts = validate_settings(opts)
    rows, _ = extract_page(payload)
    if len(rows) > MAX_ROWS:
        raise ProviderError('EmpireDrop returned too many records.', kind='format')
    totals, display_names, seen_transactions = {}, {}, set()
    matched_code, valid = False, 0
    for row in rows:
        if not isinstance(row, dict):
            continue
        code = row.get(opts['code_field'])
        if code is None:
            if not opts['code_scoped']:
                continue
        elif not isinstance(code, str) or code.strip().casefold() != CODE:
            continue
        matched_code = True
        name, amount = row.get(opts['name_field']), row.get(opts['wager_field'])
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 64 or amount is None or isinstance(amount, bool):
            continue
        try:
            wager = Decimal(str(amount)) / Decimal(str(opts['wager_divisor']))
        except (InvalidOperation, ValueError, TypeError, ZeroDivisionError):
            continue
        if not wager.is_finite() or wager < 0 or wager > Decimal('1e18'):
            continue
        user_id = row.get(opts['user_id_field']) if opts['user_id_field'] else None
        identity = str(user_id).strip() if isinstance(user_id, (str, int)) and not isinstance(user_id, bool) and str(user_id).strip() else name.strip().casefold()
        if opts['record_mode'] == 'transactions':
            tx = row.get(opts['transaction_id_field'])
            if not isinstance(tx, (str, int)) or isinstance(tx, bool) or not str(tx).strip():
                raise ProviderError('A transaction is missing its unique identifier.', kind='format')
            if str(tx) in seen_transactions:
                continue
            seen_transactions.add(str(tx))
            totals[identity] = totals.get(identity, Decimal(0)) + wager
        else:
            totals[identity] = max(totals.get(identity, Decimal(0)), wager)
        display_names.setdefault(identity, name.strip())
        valid += 1
    if rows and matched_code and not valid:
        raise ProviderError('EmpireDrop red records lack valid username or wager fields.', kind='format')
    if rows and not opts['code_scoped'] and not matched_code and not any(
            isinstance(r, dict) and opts['code_field'] in r for r in rows):
        raise ProviderError('Referral field missing; do not show unverified referral results.', kind='format')
    symbol = '€' if opts['currency'] == 'EUR' else '$'
    winners = sorted(totals, key=lambda key: (-totals[key], display_names[key].casefold()))[:15]
    return [dict(rank=i, username=display_names[key], wager=symbol + format(totals[key], ',.2f'))
            for i, key in enumerate(winners, 1)]


class EmpireDropBoard:
    def __init__(self, config, store):
        self.config, self.store = config, store
        self.lock, self.stop_event, self.wakeup = threading.RLock(), threading.Event(), threading.Event()
        self.thread, self.interval = None, 90
        self.saved = store.live('empiredrop') or {}
        self.fx_cache = {k:self.saved.get(k) for k in ('fx_rate','fx_date','fx_checked_at') if self.saved.get(k) is not None}
        self.last_manual, self.queued_at, self.checking, self.next_check = 0.0, 0, False, 0

    def _settings(self):
        _, admin = self.store.admin()
        return validate_settings({**self.config.empiredrop, **admin.get('empiredrop_api', {})})

    def _schedule(self, now=None):
        _, admin = self.store.admin()
        return schedule(admin, now)

    def _auth_headers(self):
        keys = self.config.credentials
        if not keys.get('empiredrop_public_key') or not keys.get('empiredrop_private_key'):
            raise ProviderError('EmpireDrop public and private API keys are not configured.', kind='configuration')
        return {'Accept': 'application/json', 'User-Agent': 'RedHunllef-EmpireDrop/3.0',
                'X-Public-Key': keys['empiredrop_public_key'],
                'X-Private-Key': keys['empiredrop_private_key']}

    def _request(self, url, *, params=None, legacy=False):
        """Send only documented requests to the literal EmpireDrop HTTPS API.

        Legacy partner windows use the public identifier in the URL, plus the
        private key header. New races use BOTH key headers. Never redirect.
        """
        keys = self.config.credentials
        if legacy:
            public = keys.get('empiredrop_public_key','')
            if not public or not re.fullmatch(r'[A-Za-z0-9_-]{10,160}', public):
                raise ProviderError('EmpireDrop public API key is missing or invalid.', kind='configuration')
            if url != LEGACY_ROOT + public:
                raise ProviderError('Unsupported legacy EmpireDrop API path.', kind='configuration')
            if not keys.get('empiredrop_private_key'):
                raise ProviderError('EmpireDrop private API key is missing.', kind='configuration')
            headers = {'Accept':'application/json', 'User-Agent':'RedHunllef-EmpireDrop/4.0',
                       'X-Private-Key':keys['empiredrop_private_key']}
            if not isinstance(params, dict) or set(params) != {'start_timestamp','end_timestamp'}:
                raise ProviderError('Legacy date-range parameters were not provided.',kind='configuration')
        else:
            if url != API_ROOT and not (url.startswith(API_ROOT + '/') and SLUG.fullmatch(url[len(API_ROOT)+1:])):
                raise ProviderError('Unsupported EmpireDrop API path.',kind='configuration')
            headers = self._auth_headers()
            if params:
                raise ProviderError('The new partner API does not accept arbitrary race dates.',kind='configuration')
        try:
            with requests.get(url, params=params, headers=headers, timeout=(5,20),
                              allow_redirects=False, stream=True) as response:
                status=response.status_code
                if status == 429:
                    raise ProviderError('EmpireDrop rate limit (HTTP 429); delaying retry.',kind='rate_limit',status=status)
                if status in (401,403):
                    raise ProviderError('EmpireDrop rejected API credentials or permitted server IP (HTTP '+str(status)+').',kind='access',status=status)
                if status in (404,410):
                    raise ProviderError('Requested EmpireDrop endpoint or race is unavailable (HTTP '+str(status)+').',kind='not_found',status=status)
                if status != 200:
                    raise ProviderError('EmpireDrop returned HTTP '+str(status)+'.',kind='http',status=status)
                raw=bytearray()
                for chunk in response.iter_content(65536):
                    raw.extend(chunk)
                    if len(raw)>4*1024*1024:
                        raise ProviderError('EmpireDrop response exceeded 4 MB.',kind='format')
                try:
                    return json.loads(raw)
                except (ValueError,UnicodeError,TypeError):
                    raise ProviderError('EmpireDrop returned invalid JSON.',kind='format') from None
        except requests.RequestException:
            raise ProviderError('EmpireDrop could not be reached; last confirmed standings retained.',kind='connection') from None

    def _usd_rate(self):
        """Get a reference FX rate once per 12h; reuse recent saved rate on outage.

        Only the fixed Frankfurter endpoint is called (without EmpireDrop keys).
        Never label an EUR amount USD without an actual exchange rate.
        """
        now=int(time.time())
        old=self.fx_cache
        def usable(max_age):
            try:
                rate=Decimal(str(old['fx_rate']))
                return rate.is_finite() and 0 < rate < 100 and 0 <= now-int(old['fx_checked_at'])<=max_age
            except (KeyError,ValueError,TypeError,InvalidOperation): return False
        if usable(FX_TTL):
            return Decimal(str(old['fx_rate'])),old['fx_date'],int(old['fx_checked_at'])
        try:
            response=requests.get(FX_URL,timeout=(4,8),allow_redirects=False,headers={'Accept':'application/json'})
            if response.status_code!=200: raise ValueError('reference service unavailable')
            payload=response.json()
            if not isinstance(payload,dict) or str(payload.get('base','')).upper()!='EUR' or str(payload.get('quote','')).upper()!='USD':
                raise ValueError('unexpected exchange rate pair')
            rate=Decimal(str(payload.get('rate')))
            asof=str(payload.get('date',''))
            if not rate.is_finite() or not Decimal('0.2') < rate < Decimal('5') or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',asof):
                raise ValueError('invalid exchange rate')
            self.fx_cache={'fx_rate':str(rate),'fx_date':asof,'fx_checked_at':now}
            return rate,asof,now
        except (requests.RequestException,ValueError,TypeError,InvalidOperation):
            if usable(FX_MAX_AGE):
                return Decimal(str(old['fx_rate'])),old['fx_date'],int(old['fx_checked_at'])
            raise ProviderError('USD conversion rate is unavailable; awaiting verified EUR→USD rate.',kind='currency') from None

    def _as_usd(self, rows, metadata):
        """Convert documented minor-unit totals to USD without changing rank."""
        original=metadata.get('currency')
        if original not in ('USD','EUR'):
            raise ProviderError('Unsupported EmpireDrop provider currency.',kind='currency')
        rate,asof,checked=(Decimal(1),'',int(time.time())) if original=='USD' else self._usd_rate()
        result=[]
        for item in rows:
            cents=item.get('native_minor')
            if type(cents) is not int or cents<0:
                raise ProviderError('EmpireDrop returned an unsupported amount.',kind='format')
            amount=(Decimal(cents)*rate/100).quantize(Decimal('0.01'),rounding=ROUND_HALF_UP)
            result.append({**item,'wager':'$'+format(amount,',.2f')})
        metadata={**metadata,'currency':'USD','source_currency':original,
                  'fx_rate':str(rate),'fx_date':asof,'fx_checked_at':checked,
                  'fx_note':('Native USD amounts' if original=='USD' else
                             'EUR→USD reference rate '+str(rate)+' · '+asof+' · Frankfurter')}
        return result,metadata

    def _legacy_details(self,site):
        """Deprecated but documented API: exact arbitrary time-range leaderboard.

        This is the compatibility behavior used before races gained slugs. It
        allows independent admin dates without pretending a race's own window
        matches those dates; clearly identify the source as legacy.
        """
        public=self.config.credentials.get('empiredrop_public_key','')
        payload=self._request(LEGACY_ROOT+public, legacy=True,
                              params={'start_timestamp':site['start_time'],'end_timestamp':site['end_time']})
        if not isinstance(payload,dict) or not isinstance(payload.get('ranking'),list):
            raise ProviderError('Legacy EmpireDrop response is missing ranking[].',kind='format')
        ranked=payload['ranking']
        if len(ranked)>MAX_ROWS:
            raise ProviderError('EmpireDrop ranking is too large.',kind='format')
        rows=[]; seen=set(); origin=None
        for item in ranked:
            if not isinstance(item,dict) or not isinstance(item.get('user'),dict):
                raise ProviderError('Legacy EmpireDrop record is invalid.',kind='format')
            user=item['user']; uid=user.get('hash_id'); name=user.get('name')
            rank,total,unit=item.get('rank'),item.get('total'),str(item.get('currency','')).upper()
            if (not isinstance(uid,str) or not uid or uid in seen or len(uid)>160 or
                not isinstance(name,str) or not name.strip() or len(name)>128 or
                type(rank) is not int or rank<1 or type(total) is not int or total<0 or
                unit not in ('EUR','USD')):
                raise ProviderError('Legacy EmpireDrop record has invalid rank, total, identity or currency.',kind='format')
            if origin is None: origin=unit
            if unit != origin: raise ProviderError('Mixed currencies in EmpireDrop legacy ranking.',kind='format')
            seen.add(uid)
            rows.append(dict(source_rank=rank,username=name.strip(),provider_id=uid,native_minor=total))
        rows.sort(key=lambda x:(x['source_rank'],x['username'].casefold()))
        for i,row in enumerate(rows,1): row['rank']=i
        cache=payload.get('cache_duration',90)
        cache=max(90,min(3600,cache)) if type(cache) is int else 90
        metadata=dict(currency=origin or 'USD',source_mode='legacy_date_range',
                      race_slug='',provider_name='Affiliate date-range leaderboard',
                      provider_start_et=fmt_et(site['start_time']),provider_end_et=fmt_et(site['end_time']),
                      provider_active=True,provider_rows_limit=len(rows),cache_duration=cache)
        return self._as_usd(rows[:15],metadata)

    def list_races(self):
        """Read currently running partner races; never returns rankings or keys."""
        data = self._request(API_ROOT)
        if not isinstance(data, dict) or not isinstance(data.get('races'), list):
            raise ProviderError('Partner races response is missing races[].', kind='format')
        races = []
        for race in data['races'][:100]:
            if isinstance(race, dict) and isinstance(race.get('slug'), str) and SLUG.fullmatch(race['slug']):
                races.append({k: race.get(k) for k in ('slug','name','type','engine','start_date','end_date','currency','cache_duration','ranks_limit')})
        return races

    @staticmethod
    def _epoch(value):
        if not isinstance(value, str):
            raise ProviderError('EmpireDrop race has no documented UTC date.', kind='format')
        try:
            return int(datetime.fromisoformat(value.replace('Z','+00:00')).timestamp())
        except (ValueError, OverflowError):
            raise ProviderError('EmpireDrop returned an invalid race timestamp.', kind='format') from None

    @classmethod
    def _dates_match(cls, race, site):
        begin = cls._epoch(race.get('start_date'))
        end = cls._epoch(race.get('end_date'))
        # The contract states end_date is the LAST second of an hour; a locally
        # configured 18:00 cutoff can therefore differ by 3599 seconds.
        return abs(begin - site['start_time']) <= 60 and abs(end - site['end_time']) <= 3600

    @classmethod
    def _parse_detail(cls, payload, site):
        if not isinstance(payload, dict) or not isinstance(payload.get('race'), dict):
            raise ProviderError('EmpireDrop detail response has no race object.', kind='format')
        race = payload['race']
        if race.get('type') != 'WAGER' or race.get('engine') != 'RANKING':
            raise ProviderError('Selected EmpireDrop race is not a WAGER/RANKING race; deposit or raffle totals are not wagers.', kind='race_type')
        if not cls._dates_match(race, site):
            raise ProviderError('EmpireDrop provider race dates differ from your saved EmpireDrop window; select the matching provider race slug or correct its schedule.', kind='schedule')
        ranking = payload.get('ranking')
        if not isinstance(ranking, list) or len(ranking) > MAX_ROWS:
            raise ProviderError('EmpireDrop ranking[] is missing or too large.', kind='format')
        currency = str(race.get('currency','')).upper()
        if currency not in ('EUR','USD'):
            raise ProviderError('EmpireDrop race currency is unsupported; no currency conversion was assumed.', kind='format')
        symbol = {'EUR':'€','USD':'$'}[currency]
        rows, seen_ids = [], set()
        for item in ranking:
            if not isinstance(item, dict) or not isinstance(item.get('user'), dict):
                raise ProviderError('EmpireDrop ranking contains an invalid player.', kind='format')
            identity, name = item['user'].get('hash_id'), item['user'].get('name')
            rank, total, unit = item.get('rank'), item.get('total'), item.get('unit')
            if (not isinstance(identity, str) or not identity or len(identity)>160 or
                not isinstance(name, str) or not name.strip() or len(name)>128 or
                type(rank) is not int or rank < 1 or type(total) is not int or total < 0 or
                unit != currency or identity in seen_ids):
                raise ProviderError('EmpireDrop returned an invalid or duplicated ranking player.', kind='format')
            seen_ids.add(identity)
            value = Decimal(total) / 100  # Contract: currency amounts are MINOR units.
            rows.append(dict(source_rank=rank, username=name.strip(), provider_id=identity,
                             wager=symbol + format(value, ',.2f'),native_minor=total))
        rows.sort(key=lambda item:(item['source_rank'],item['username'].casefold()))
        # Tied provider players share rank; render each in its own visual slot
        # without losing players in a Map keyed by the provider rank.
        for position, item in enumerate(rows, 1):
            item['rank'] = position
        cache = race.get('cache_duration', 90)
        cache = max(90, min(3600, cache)) if type(cache) is int else 90
        details = dict(race_slug=race.get('slug',''), provider_name=str(race.get('name') or '')[:120],
                       provider_start_et=fmt_et(cls._epoch(race['start_date'])),
                       provider_end_et=fmt_et(cls._epoch(race['end_date'])),
                       currency=currency, cache_duration=cache,
                       provider_active=race.get('is_active',True),
                       provider_rows_limit=race.get('ranks_limit',0),source_mode='partner_race')
        return rows[:15], details

    def fetch_details(self, site):
        """Explicit slug -> modern API; no slug -> documented arbitrary-range API.

        The modern API is preferred once the admin selects a matching race slug;
        legacy preserves older code-red leaderboards and customizable dates.
        """
        options=self._settings()
        slug=options.get('race_slug','')
        if not slug:
            try:
                return self._legacy_details(site)
            except ProviderError as first:
                if first.kind not in ('not_found','http'):
                    raise
                # Legacy is deprecated. If retired, discover exactly one active
                # matching race through the new API instead of fabricating data.
                candidates=[race for race in self.list_races()
                            if race.get('type')=='WAGER' and race.get('engine')=='RANKING'
                            and self._dates_match(race,site)]
                if len(candidates)!=1:
                    raise ProviderError('Legacy affiliate period endpoint is unavailable. Set an official race slug in the EmpireDrop admin panel.',kind='configuration') from None
                slug=candidates[0]['slug']
        if not SLUG.fullmatch(slug):
            raise ProviderError('EmpireDrop race slug contains invalid characters.',kind='configuration')
        payload=self._request(API_ROOT+'/'+slug)
        rows,metadata=self._parse_detail(payload,site)
        if metadata['race_slug']!=slug:
            raise ProviderError('EmpireDrop returned an unexpected race slug.',kind='format')
        return self._as_usd(rows,metadata)

    def fetch(self, site):
        """Compatibility for manual connection checks (does not save rankings)."""
        rows, _ = self.fetch_details(site)
        return rows

    def check(self):
        now = int(time.time())
        site = self._schedule(now)
        scope = scope_id(site)
        with self.lock:
            self.checking = True
        try:
            old = self.store.live('empiredrop') or {}
            if old.get('scope') != scope:
                old = {'scope':scope, 'rows':[], 'updated_at':0}
            try:
                rows, metadata = self.fetch_details(site)
            except ProviderError as error:
                next_value = {**old, 'attempt_at':now, 'error':str(error)[:220], 'error_kind':error.kind}
                LOG.warning('EmpireDrop check did not finish (%s).', error.kind)
                if error.kind == 'rate_limit':
                    self.interval = min(3600, max(300, self.interval*2))
                elif error.kind in ('connection', 'http'):
                    self.interval = min(900, max(90, self.interval*2))
            else:
                # On a completed race the provider no longer serves ranking[].
                # Retain the last confirmed standings instead of erasing history.
                if not rows and not metadata['provider_active'] and old.get('rows'):
                    next_value = {**old, **metadata, 'attempt_at':now, 'error':'Race closed; preserved last confirmed standings.', 'error_kind':'closed'}
                else:
                    next_value = {'scope':scope, 'rows':rows, 'updated_at':now,
                                  'attempt_at':now, 'error':'', 'error_kind':'', **metadata}
                self.interval = max(90, metadata['cache_duration'])
            # Do not overwrite a newly changed schedule while HTTP was in flight.
            if scope_id(self._schedule()) != scope:
                return old
            with self.lock:
                self.store.publish('empiredrop', next_value)
                self.saved = next_value
            return next_value
        finally:
            with self.lock:
                self.checking = False

    def _visible(self, site):
        with self.lock:
            value = copy.deepcopy(self.saved)
        if value.get('scope') != scope_id(site):
            value = {'rows':[], 'updated_at':0, 'attempt_at':0, 'error':'', 'error_kind':''}
        # An older release may have cached EUR-formatted totals. Never label
        # those as USD after upgrading. Retain the original saved JSON intact
        # and wait for a verified USD re-fetch/conversion.
        if any(not isinstance(row,dict) or not str(row.get('wager','')).startswith('$')
               for row in value.get('rows', [])):
            value = {**value,'rows':[],
                     'error':'Saved values are in an older currency format; refresh to verify USD totals.',
                     'error_kind':'currency_migration'}
        return value

    def public(self, unused_shuffle_site=None):
        site = self._schedule()
        saved = self._visible(site)
        rows = saved.get('rows', [])[:15]
        error = saved.get('error', '')
        label = ('Updates delayed · last verified results' if error and rows else
                 'Source unavailable · ' + error if error else
                 'Updated' if saved.get('updated_at') else 'Awaiting verified EmpireDrop data')
        _, current_admin = self.store.admin()
        return {'rows':[{'rank':r['rank'], 'username':r['username'][:2]+'******', 'wager':r['wager'],
                         'id':hashlib.sha256((str(current_admin['secret_key'])+scope_id(site)+r.get('provider_id',r['username'].casefold())).encode('utf-8')).hexdigest()[:16],
                         'source_rank':r.get('source_rank',r['rank'])}
                        for r in rows],
                'label':label[:260], 'updated_at':saved.get('updated_at',0),
                'currency':'USD', 'source_currency':saved.get('source_currency',''),
                'fx_note':saved.get('fx_note','USD · waiting for verified data'),
                'referral_url':REFERRAL_URL,
                'provider_race':{k:saved.get(k) for k in ('race_slug','provider_name','provider_start_et','provider_end_et','cache_duration','provider_rows_limit','source_mode','source_currency','fx_date','fx_rate')},
                'schedule':{k:site[k] for k in ('start_time','end_time','start_et','end_et','mode')},
                'code':CODE, 'next_check':self.next_check}

    def private_status(self, unused_shuffle_site=None):
        site, opts = self._schedule(), self._settings()
        snapshot = self._visible(site)
        state = self.public()
        state.update(rows=[{'rank':r['rank'], 'source_rank':r.get('source_rank',r['rank']),
                            'username':r['username'], 'wager':r['wager']} for r in snapshot.get('rows',[])],
                     attempt_at=snapshot.get('attempt_at',0), error=snapshot.get('error',''),
                     error_kind=snapshot.get('error_kind',''), configuration=opts,
                     schedule={**state['schedule'], 'start_input':site['start_input'], 'end_input':site['end_input'],
                               'token':schedule_token(self.store.admin()[1])},
                     configured={key:{'configured':bool(self.config.credentials.get(key)),
                                      'source':self.config.sources.get(key,'missing'),
                                      'masked':('••••'+self.config.credentials[key][-4:] if self.config.credentials.get(key) else '')}
                                 for key in ('empiredrop_public_key','empiredrop_private_key')},
                     running=bool(self.thread and self.thread.is_alive()),
                     effective_interval=self.interval,
                     checking=self.checking, queued_at=self.queued_at)
        return state

    def request_refresh(self):
        with self.lock:
            if time.monotonic() - self.last_manual < 15:
                return False
            self.last_manual, self.queued_at = time.monotonic(), int(time.time())
            self.wakeup.set()
            return True

    def _loop(self):
        while not self.stop_event.is_set():
            try:
                self.check()
            except Exception:
                LOG.exception('EmpireDrop local worker failure (no credential data logged).')
            self.next_check = int(time.time() + self.interval)
            self.wakeup.wait(self.interval)
            self.wakeup.clear()

    def start(self):
        with self.lock:
            if self.thread is None or not self.thread.is_alive():
                self.stop_event.clear()
                self.thread = threading.Thread(target=self._loop, name='empiredrop-updates', daemon=True)
                self.thread.start()

    def stop(self):
        self.stop_event.set(); self.wakeup.set()
        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=1)
