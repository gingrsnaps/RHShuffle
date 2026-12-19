"""Atomic UTF-8 file storage. No database service, SQL runtime, or setup command.

One small JSON document holds current state. A process lock serializes writers,
including a brief local deployment overlap. Writes use fsync + atomic replace;
a failed write never publishes a partial leaderboard. Keep one App Platform instance.
"""
from contextlib import contextmanager
import copy
import json
import logging
import os
from pathlib import Path
import secrets
import re
from decimal import Decimal
import tempfile
import threading
import time

from werkzeug.security import check_password_hash, generate_password_hash
from race_support import read_json, clean_snapshots, race_key, canonical_site, decimal_amount
from store_schema import upgrade_store
from race import empty
from presentation import valid_marker
from weekly_history import clean_history
from telemetry import Measurements
from empiredrop import (schedule as empire_schedule, scope_id as empire_scope,
                       validate_settings as empire_settings, validate_prize_settings,
                       prize_announcement, prize_public)
from race_support import fmt_et

LOG = logging.getLogger("redhunllef")
EMPIRE_HISTORY_LIMIT = 24
EMPIRE_ROWS_LIMIT = 100


class StoreError(RuntimeError):
    pass


class Conflict(StoreError):
    pass


def encode(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def atomic_json(path, value):
    """Create the replacement beside its target so rename stays atomic."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as output:
            output.write(encode(value))
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
        if os.name != "nt":
            directory = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


class Store:
    def __init__(self, config):
        self.config, self.key, self.pg = config, config.state_key, False
        self.path = config.state_path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.cached, self.stamp = None, None
        self.measurements = Measurements()
        self._probe, self._probe_until = None, 0
        self.initialize()

    @contextmanager
    def _file_lock(self):
        # The lock file is separate from the atomically replaced state file.
        with open(str(self.path) + ".lock", "a+b") as handle:
            if os.name == "nt":
                import msvcrt
                handle.seek(0, os.SEEK_END)
                if not handle.tell():
                    handle.write(b"0"); handle.flush()
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX)
            try:
                yield
            finally:
                if os.name == "nt":
                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    fcntl.flock(handle, fcntl.LOCK_UN)

    def _remember(self, value):
        # We just committed these exact bytes. Avoid re-parsing them on the next
        # poll while still noticing another process's atomic replacement.
        stat = self.path.stat()
        self.cached = value
        self.stamp = (stat.st_mtime_ns, stat.st_size, stat.st_ino)

    def _disk(self):
        if not self.path.exists():
            if self.cached is not None:
                raise StoreError("The saved state file is missing. Restore it; accounts were not reset.")
            return None
        stat = self.path.stat()
        stamp = (stat.st_mtime_ns, stat.st_size, stat.st_ino)
        if stamp != self.stamp:
            value = read_json(self.path)
            if (not isinstance(value, dict) or value.get("format") != 1 or value.get("key") != self.key
                    or type(value.get("revision")) is not int or value["revision"] < 1
                    or not isinstance(value.get("admin"), dict) or not isinstance(value.get("live"), dict)):
                raise StoreError("The saved state file is invalid. It was not overwritten.")
            self.cached, self.stamp = value, stamp
        return self.cached

    @contextmanager
    def connection(self, transaction=False):
        """Existing call sites use this as a transaction, not a SQL connection."""
        started = time.perf_counter()
        waited, copied, written, size = 0, None, None, 0
        with self.lock:
            try:
                with self._file_lock():
                    waited = (time.perf_counter()-started)*1000
                    current = self._disk()
                    copying = time.perf_counter()
                    value = copy.deepcopy(current) if transaction else current
                    copied = (time.perf_counter()-copying)*1000 if transaction else None
                    yield value
                    if transaction and value != current:
                        writing = time.perf_counter()
                        atomic_json(self.path, value)
                        self._remember(value)
                        written = (time.perf_counter()-writing)*1000
                    size = self.stamp[1] if self.stamp else 0
            except (Conflict, ValueError, RuntimeError):
                raise
            except OSError as exc:
                self.measurements.failed('store_io_error')
                self._probe_until = 0
                LOG.error("STORAGE Local file operation failed (%s).", type(exc).__name__)
                raise StoreError("Local storage could not be read or written. Check free space and the data folder permissions; keep your saved file.") from None
            finally:
                self.measurements.transaction(waited, copied, written, size)

    def readiness(self):
        """Probe local state and a tiny temporary write, at most once per 15s.

        Never rewrite community state as a health check. Upstream availability
        does not determine whether this application can serve its users.
        """
        with self.lock:
            if self._probe and time.monotonic() < self._probe_until:
                return dict(self._probe)
            try:
                with self._file_lock():
                    if self._disk() is None:
                        raise StoreError('Missing saved state')
                    with tempfile.TemporaryFile(dir=self.path.parent) as check:
                        check.write(b'ready\n')
                        check.flush()
                        os.fsync(check.fileno())
                ok, message = True, 'Local save checked. Keep a private recovery export outside this server.'
            except (OSError, ValueError, RuntimeError):
                ok, message = False, 'Check data-folder permissions, free disk space and runtime logs. Existing state was not reset.'
                self.measurements.failed('store_probe_failed')
            self._probe = dict(ok=ok, checked_at=int(time.time()), message=message)
            self._probe_until = time.monotonic() + 15
            return dict(self._probe)

    def initialize(self):
        with self.lock, self._file_lock():
            existing = self._disk()
            if existing is not None:
                updated = self.upgraded_document(existing)
                if not existing['admin'].get('users'):
                    raise StoreError('Saved account store contains no accounts. It was not replaced.')
                # Honor explicit RESET_BOOTSTRAP_PASSWORD / reset_bootstrap_password_on_start
                # and automatically heal a broken v2 placeholder password if present.
                repaired_login = self._maybe_repair_bootstrap_login(updated)
                if updated != existing or repaired_login:
                    # Persist a complete pre-migration recovery before touching
                    # accounts, schedules, or any provider cache.
                    reason = 'bootstrap-password-repair' if repaired_login else 'recommended-defaults-migration'
                    self.backup_in(updated, reason, existing)
                    # History-only preservation does not invalidate an admin
                    # draft or an in-flight provider request for unchanged dates.
                    if updated['admin'] != existing['admin']:
                        updated['revision'] += 1
                    atomic_json(self.path, updated)
                    self._remember(updated)
                    LOG.info('STORAGE Updated saved configuration; accounts and previous snapshots preserved.')
                LOG.info('ACCOUNTS Existing accounts and provider state loaded from JSON.')
                return
            value = self._import_sqlite()
            if value is None:
                legacy, source = None, "first-run defaults"
                for path in (self.config.recovery, self.config.legacy, self.config.seed):
                    if path.is_file():
                        legacy, source = read_json(path), path.name
                        break
                if legacy is None:
                    legacy = dict(version=7, users={self.config.superadmin: dict(
                        pw_hash=generate_password_hash(self.config.bootstrap_password), auth_version=1)},
                        secret_key=secrets.token_hex(32), site_settings=self.config.site)
                admin, _ = upgrade_store(legacy, self.config.site, {}, empire_defaults=self.config.empiredrop)
                weekly = clean_history(admin.pop('weekly_history', None))
                retired = admin.pop('retired_gameplay', {})
                if not isinstance(retired, dict):
                    raise ValueError('The retired gameplay recovery archive must be an object.')
                for name in ('redpoints', 'community_boss', 'community_boss_avatar'):
                    if name in admin:
                        retired.setdefault(name, admin.pop(name))
                marker = valid_marker(admin.pop("recovery_export", None))
                if not admin["users"]:
                    raise StoreError("Saved account store contains no accounts. The original was not replaced.")
                snapshots = clean_snapshots(admin.pop("leaderboard_snapshots"), race_key(admin["site_settings"]))
                admin.pop("health", None)
                admin["superadmin"] = self.config.superadmin
                saved = empty(admin["site_settings"])
                saved.update(rows=snapshots["last_top15"], previous_top=snapshots["prev_top15"],
                             updated_at=snapshots["updated_at"] or 0, snapshot_only=bool(snapshots["last_top15"]),
                             count=len(snapshots["last_top15"]), warning="Only the saved Top 15 is available until Shuffle responds." if snapshots["last_top15"] else "")
                saved["source"] = [dict(username=r["username"], weighted=r["original_weighted_wager"],
                                        raw=r["raw_wager"], row_count=r["row_count"]) for r in saved["rows"]]
                value = dict(format=1, key=self.key, revision=1, admin=admin, live={"shuffle": saved, "weekly_history":weekly},
                             retired_gameplay=retired, checkpoint=marker, recoveries=[])
                self.import_empire_saved(admin, value["live"])
                self.import_empire_history(admin, value)
                if self.empire_selection(legacy) != self.empire_selection(admin):
                    self.archive_empire_in(value, value['live'].get('empiredrop'), legacy,
                                           reason='recommended-race-migration')
                elif (value['live'].get('empiredrop') and
                      value['live']['empiredrop'].get('scope') != self.empire_selection(admin)[0]):
                    self.archive_empire_in(value, value['live']['empiredrop'], legacy,
                                           reason='provider-period-advanced')
                self.backup_in(value, "before-rebuild-import", {"admin": legacy, "source": source})
                LOG.info("MIGRATION Imported %s; original accounts and prior race data preserved.", source)
            atomic_json(self.path, value)
            self._remember(value)
            LOG.info("STORAGE JSON save ready. No SQL or extra service is used.")

    def upgraded_document(self, existing):
        """Normalize the admin schema while keeping one authoritative live cache.

        Old JSON builds wrote an obsolete leaderboard_snapshots field back into
        admin on startup. Dates could then change while that field kept the old
        scope, making the next startup fail. Import it once, preserve superseded
        copies, and keep current standings exclusively in live.shuffle.
        """
        updated = copy.deepcopy(existing)
        admin, _ = upgrade_store(existing['admin'], self.config.site, {}, empire_defaults=self.config.empiredrop)
        legacy = admin.pop('leaderboard_snapshots')
        admin.pop('health', None)
        site = admin['site_settings']
        old = updated['live'].get('shuffle')
        if old is None:
            restored = empty(site)
            checked = clean_snapshots(legacy, race_key(site))
            restored.update(rows=checked['last_top15'], previous_top=checked['prev_top15'],
                updated_at=checked['updated_at'] or 0,
                snapshot_only=bool(checked['last_top15']), count=len(checked['last_top15']))
            restored['source'] = [dict(username=r['username'], weighted=r['original_weighted_wager'],
                raw=r['raw_wager'], row_count=r['row_count']) for r in restored['rows']]
            updated['live']['shuffle'] = restored
        elif old.get('key') != race_key(site):
            # Scope is checked before displaying a cache. Keep mismatched data
            # for recovery without assigning it to the newly selected dates.
            admin.setdefault('detached_snapshots', []).append(dict(
                provider='shuffle', snapshot=copy.deepcopy(old),
                reason='provider_scope_changed', preserved_at=int(time.time())))
            previous_site = canonical_site(existing['admin']['site_settings'], self.config.site)
            if old.get('key') == race_key(previous_site):
                captured = dict(race_key=old['key'], last_top15=copy.deepcopy(old.get('rows', [])[:15]),
                    prev_top15=copy.deepcopy(old.get('previous_top', [])[:15]),
                    updated_at=old.get('updated_at') or None)
                checked = clean_snapshots(captured, race_key(previous_site))
                archive = next((entry for entry in reversed(admin['race_history'])
                    if race_key(entry['site_settings']) == race_key(previous_site)), None)
                if archive is None:
                    admin['race_history'].append(dict(site_settings=previous_site,
                        overrides=copy.deepcopy(existing['admin'].get('overrides', {})),
                        leaderboard_snapshots=checked, archived_at=int(time.time())))
                elif not archive.get('leaderboard_snapshots', {}).get('last_top15'):
                    archive['leaderboard_snapshots'] = checked
            updated['live']['shuffle'] = empty(site)
        elif legacy.get('last_top15') and legacy != dict(
                race_key=old.get('key'), last_top15=old.get('rows', [])[:15],
                prev_top15=old.get('previous_top', [])[:15], updated_at=old.get('updated_at') or None):
            admin.setdefault('detached_snapshots', []).append(dict(
                leaderboard_snapshots=legacy, reason='replaced_legacy_cache', preserved_at=int(time.time())))
        self.import_empire_saved(admin, updated['live'])
        if isinstance(updated['live'].get('empiredrop'), dict):
            updated['live']['empiredrop'] = self.sanitize_empire_snapshot_prize(
                admin, updated['live']['empiredrop'], reason='invalid_saved_prize')
        self.import_empire_history(admin, updated)
        if self.empire_selection(existing['admin']) != self.empire_selection(admin):
            self.archive_empire_in(updated, updated['live'].get('empiredrop'), existing['admin'],
                                   reason='recommended-race-migration')
        elif (updated['live'].get('empiredrop') and
              updated['live']['empiredrop'].get('scope') != self.empire_selection(admin)[0]):
            # A server can be offline at the monthly boundary. Preserve the
            # previous confirmed period before the first new provider request.
            self.archive_empire_in(updated, updated['live']['empiredrop'], existing['admin'],
                                   reason='provider-period-advanced')
        if 'retired_gameplay' in admin:
            recovered = admin.pop('retired_gameplay')
            if not isinstance(recovered, dict):
                raise ValueError('The retired gameplay recovery archive must be an object.')
            archive = updated.setdefault('retired_gameplay', {})
            if not isinstance(archive, dict):
                raise ValueError('Saved retired gameplay archive must be an object.')
            for name, document in recovered.items():
                archive.setdefault(name, document)
        for field in ('boss', 'avatar', 'gaming'):
            if field in updated:
                archive = updated.setdefault('retired_gameplay', {})
                if not isinstance(archive, dict):
                    raise StoreError('An existing legacy archive has an invalid format. Original state untouched.')
                archive.setdefault(field, updated.pop(field))
        # If upgrading an existing state that has no saved EmpireDrop rewards yet,
        # adopt bundled private/settings.json empiredrop_prizes ONLY when the race
        # slug and dates match exactly (never overwrites explicit admin choices).
        default_ed_prizes = getattr(self.config, 'empiredrop_default_prizes', None)
        if default_ed_prizes and 'empiredrop_prizes' not in admin:
            try:
                checked_prizes = validate_prize_settings(default_ed_prizes)
                period = empire_schedule(admin)
                slug = (admin.get('empiredrop_api') or {}).get('race_slug', '')
                if (checked_prizes
                        and checked_prizes.get('race_slug') == slug
                        and checked_prizes.get('start_time') == period['start_time']
                        and checked_prizes.get('end_time') == period['end_time']):
                    admin['empiredrop_prizes'] = checked_prizes
            except ValueError:
                pass
        updated['admin'] = admin
        return updated

    @staticmethod
    def import_empire_saved(admin, live):
        """Restore an exported provider cache once, preserving its original scope.

        Invalid or superseded copies remain inert recovery material. They never
        replace an existing live cache, and no provider request is made here.
        """
        snapshot = admin.pop('empiredrop_saved', None)
        if snapshot is None:
            return
        if isinstance(snapshot, dict):
            snapshot = Store.sanitize_empire_snapshot_prize(admin, snapshot, reason='invalid_recovered_prize')
        valid = isinstance(snapshot, dict)
        try:
            if not valid or not isinstance(snapshot.get('scope'), str) or not re.fullmatch('[a-f0-9]{24}', snapshot['scope']):
                raise ValueError
            rows = snapshot.get('rows')
            if not isinstance(rows, list) or len(rows) > EMPIRE_ROWS_LIMIT:
                raise ValueError
            for field in ('updated_at', 'attempt_at'):
                stamp = snapshot.get(field, 0)
                if type(stamp) is not int or not 0 <= stamp <= int(time.time()) + 300:
                    raise ValueError
            seen = set()
            for row in rows:
                if (not isinstance(row, dict) or type(row.get('rank')) is not int
                        or not 1 <= row['rank'] <= EMPIRE_ROWS_LIMIT or row['rank'] in seen
                        or not isinstance(row.get('username'), str) or not 1 <= len(row['username']) <= 128
                        or not isinstance(row.get('wager'), str) or len(row['wager']) > 64
                        or ('provider_id' in row and not isinstance(row['provider_id'], str))):
                    raise ValueError
                seen.add(row['rank'])
                if row['wager'].startswith('$'):
                    decimal_amount(row['wager'], limit=Decimal('100000000000000000000'))
            signature = snapshot.get('source_signature')
            if signature is not None and (not isinstance(signature, str) or not re.fullmatch('[a-f0-9]{64}', signature)):
                raise ValueError
        except (ValueError, TypeError):
            valid = False
        if valid and 'empiredrop' not in live:
            live['empiredrop'] = copy.deepcopy(snapshot)
        elif snapshot != live.get('empiredrop'):
            archive = admin.setdefault('detached_snapshots', [])
            if not isinstance(archive, list):
                raise ValueError('Saved snapshot archive must be an array.')
            archive.append(dict(provider='empiredrop', snapshot=copy.deepcopy(snapshot),
                reason='recovered_cache_superseded' if valid else 'invalid_recovery_cache',
                preserved_at=int(time.time())))
            if not valid:
                LOG.warning('STORAGE Preserved an invalid EmpireDrop recovery cache outside active standings.')

    def empire_selection(self, admin):
        """Selection identity excludes credentials and unrelated admin settings."""
        options = admin.get('empiredrop_api') or {}
        if not isinstance(options, dict):
            raise ValueError('Saved EmpireDrop connection settings must be an object.')
        selected = empire_settings({**self.config.empiredrop, **options})['race_slug']
        return empire_scope(empire_schedule(admin)), selected

    @staticmethod
    def empire_identity(snapshot, admin=None, defaults=None):
        """A historical race is its provider identity and exact date window."""
        value = snapshot or {}
        options = (admin or {}).get('empiredrop_api') or {}
        if not isinstance(options, dict):
            options = {}
        slug = (value['race_slug'] if 'race_slug' in value else
                options.get('race_slug', (defaults or {}).get('race_slug', ''))) or ''
        return value.get('scope'), str(slug)

    @staticmethod
    def checked_empire_prize(snapshot):
        """Validate optional announcement metadata against the snapshot itself."""
        record = validate_prize_settings(snapshot.get('prize_announcement'))
        if record and (record['race_slug'] != snapshot.get('race_slug')
                       or empire_scope(record) != snapshot.get('scope')):
            raise ValueError('EmpireDrop prize announcement belongs to another race or date window.')
        return record

    @staticmethod
    def sanitize_empire_snapshot_prize(admin, snapshot, *, reason):
        """Keep invalid legacy prize metadata inert without discarding valid rows."""
        result = copy.deepcopy(snapshot)
        if 'prize_announcement' not in result:
            return result
        try:
            result['prize_announcement'] = Store.checked_empire_prize(result)
        except (ValueError, TypeError):
            detached = admin.setdefault('detached_empiredrop_prizes', [])
            if not isinstance(detached, list):
                raise ValueError('The detached EmpireDrop prize archive must be an array.')
            evidence = dict(scope=result.get('scope'), race_slug=result.get('race_slug'),
                            prize_announcement=copy.deepcopy(result['prize_announcement']), reason=reason)
            if evidence not in detached:
                detached.append(evidence)
            # Explicit emptiness also prevents later archival from replacing
            # unknown historical terms with a current administrator setting.
            result['prize_announcement'] = {}
        return result

    @staticmethod
    def valid_empire_snapshot(snapshot, *, confirmed=False):
        """Check bounded recovery/cache structure without inventing verification."""
        try:
            if (not isinstance(snapshot, dict) or not isinstance(snapshot.get('scope'), str)
                    or not re.fullmatch('[a-f0-9]{24}', snapshot['scope'])):
                return False
            if confirmed and (type(snapshot.get('updated_at')) is not int or snapshot['updated_at'] <= 0):
                return False
            for key in ('updated_at', 'attempt_at'):
                stamp = snapshot.get(key, 0)
                if type(stamp) is not int or not 0 <= stamp <= 4102444799:
                    return False
            rows = snapshot.get('rows')
            if not isinstance(rows, list) or len(rows) > EMPIRE_ROWS_LIMIT:
                return False
            seen = set()
            for row in rows:
                if (not isinstance(row, dict) or type(row.get('rank')) is not int
                        or not 1 <= row['rank'] <= EMPIRE_ROWS_LIMIT or row['rank'] in seen
                        or not isinstance(row.get('username'), str) or not 1 <= len(row['username']) <= 128
                        or not isinstance(row.get('wager'), str) or not 1 <= len(row['wager']) <= 64
                        or ('provider_id' in row and not isinstance(row['provider_id'], str))):
                    return False
                seen.add(row['rank'])
                if row['wager'].startswith('$'):
                    decimal_amount(row['wager'], limit=Decimal('100000000000000000000'))
            signature = snapshot.get('source_signature')
            if signature is not None and (not isinstance(signature, str) or not re.fullmatch('[a-f0-9]{64}', signature)):
                return False
            if 'prize_announcement' in snapshot:
                Store.checked_empire_prize(snapshot)
            slug = snapshot.get('race_slug', '')
            return isinstance(slug, str) and len(slug) <= 128
        except (ValueError, TypeError):
            return False

    def empire_archive_record(self, snapshot, admin=None, *, reason='race-replaced', archived_at=None):
        if not self.valid_empire_snapshot(snapshot, confirmed=True):
            return None
        scope, slug = self.empire_identity(snapshot, admin, self.config.empiredrop)
        start, end = snapshot.get('start_time'), snapshot.get('end_time')
        if not (type(start) is int and type(end) is int and 0 < start < end <= 4102444799
                and empire_scope({'start_time': start, 'end_time': end}) == scope):
            start = end = None
            if isinstance(admin, dict):
                period = empire_schedule(admin, snapshot['updated_at'])
                if empire_scope(period) == scope:
                    start, end = period['start_time'], period['end_time']
        record = dict(scope=scope, race_slug=slug, updated_at=snapshot['updated_at'],
                      archived_at=int(time.time()) if archived_at is None else archived_at,
                      reason=str(reason)[:80], status='last_confirmed',
                      snapshot=copy.deepcopy(snapshot))
        # Older caches omitted these fields. Enrich only the archived copy with
        # metadata we can prove, so a later recovery does not guess from a new race.
        record['snapshot'].setdefault('race_slug', slug)
        for key in ('provider_name', 'source_mode', 'currency', 'source_currency',
                    'fx_note', 'fx_rate', 'fx_date', 'provider_start_et', 'provider_end_et'):
            if key in snapshot:
                record[key] = copy.deepcopy(snapshot[key])
        if start is not None:
            record.update(start_time=start, end_time=end)
            record['snapshot'].setdefault('start_time', start)
            record['snapshot'].setdefault('end_time', end)
            record.setdefault('provider_start_et', fmt_et(start))
            record.setdefault('provider_end_et', fmt_et(end))
        if ('prize_announcement' not in record['snapshot'] and isinstance(admin, dict)
                and start is not None):
            # Only a newly archived live cache may inherit the previous admin's
            # exact matching announcement. Recovery history is passed no admin.
            announcement = prize_announcement(admin, {'start_time': start, 'end_time': end}, slug)
            if announcement:
                record['snapshot']['prize_announcement'] = announcement
        record['prize_pool'] = prize_public(record['snapshot'].get('prize_announcement'))
        return record

    @staticmethod
    def merge_empire_archive(conn, record):
        """Idempotent bounded append; a newer confirmed copy wins for one race."""
        records = conn.setdefault('empiredrop_history', [])
        identity = (record['scope'], record['race_slug'])
        for index, existing in enumerate(records):
            if (existing['scope'], existing['race_slug']) == identity:
                if record['updated_at'] <= existing['updated_at']:
                    return
                records[index] = record
                break
        else:
            records.append(record)
        records.sort(key=lambda row: (row['archived_at'], row['updated_at'], row['scope'], row['race_slug']))
        del records[:-EMPIRE_HISTORY_LIMIT]

    def archive_empire_in(self, conn, snapshot, admin=None, *, reason='race-replaced'):
        record = self.empire_archive_record(snapshot, admin, reason=reason)
        if record is not None:
            self.merge_empire_archive(conn, record)

    def import_empire_history(self, admin, conn):
        """Restore history independently of settings and never replace newer data."""
        existing = conn.get('empiredrop_history', [])
        recovered = admin.pop('empiredrop_history', [])
        if not isinstance(existing, list) or not isinstance(recovered, list):
            raise ValueError('The EmpireDrop history recovery archive must be an array.')
        conn['empiredrop_history'] = []
        for entry in existing + recovered:
            record = None
            if isinstance(entry, dict):
                stamp = entry.get('archived_at')
                if type(stamp) is int and 0 <= stamp <= 4102444799:
                    snapshot = entry.get('snapshot')
                    if isinstance(snapshot, dict):
                        snapshot = self.sanitize_empire_snapshot_prize(
                            admin, snapshot, reason='invalid_archived_prize')
                    record = self.empire_archive_record(snapshot, None,
                        reason=entry.get('reason', 'recovery-import'), archived_at=stamp)
            if record is None:
                # Retain unknown/invalid material inert instead of silently
                # replacing an active provider cache or dropping recovery data.
                detached = admin.setdefault('detached_empiredrop_history', [])
                if not isinstance(detached, list):
                    raise ValueError('The detached EmpireDrop archive must be an array.')
                if entry not in detached:
                    detached.append(copy.deepcopy(entry))
            else:
                self.merge_empire_archive(conn, record)

    def _maybe_repair_bootstrap_login(self, document):
        """Repair or explicitly reset the Superadmin password without losing any data."""
        if not self.config.bootstrap_password:
            return False
        admin = document.get('admin', {})
        users = admin.get('users', {})
        if not isinstance(users, dict):
            return False
        target = next((k for k in users if k.casefold() == self.config.superadmin.casefold()), None)
        should_reset = getattr(self.config, 'reset_bootstrap_password', False)
        broken_v2 = (
            getattr(self.config, 'repair_bootstrap_login', False)
            and target is not None
            and self.config.bootstrap_password != 'local-dev-bootstrap-only'
            and check_password_hash(users[target].get('pw_hash', ''), 'local-dev-bootstrap-only')
        )
        missing_super = getattr(self.config, 'repair_bootstrap_login', False) and target is None and not users
        if not (should_reset or broken_v2 or missing_super):
            return False
        key = target or self.config.superadmin
        record = users.get(key) or dict(auth_version=0, created_at=int(time.time()))
        record.update(
            pw_hash=generate_password_hash(self.config.bootstrap_password),
            auth_version=int(record.get('auth_version', 1)) + 1,
        )
        users[key] = record
        admin['superadmin'] = key
        LOG.info('ACCOUNTS Superadmin credentials synchronized for %s.', key)
        return True

    def reset_superadmin_password(self, new_password, username=None):
        """CLI-safe atomic Superadmin password reset with automatic recovery backup."""
        if not isinstance(new_password, str) or not 8 <= len(new_password) <= 256:
            raise ValueError('Password must be 8–256 characters.')
        with self.connection(transaction=True) as conn:
            self.backup_in(conn, 'before-cli-password-reset', copy.deepcopy(conn))
            users = conn['admin'].setdefault('users', {})
            desired = username or conn['admin'].get('superadmin') or self.config.superadmin
            key = next((k for k in users if k.casefold() == desired.casefold()), desired)
            record = users.get(key) or dict(auth_version=0, created_at=int(time.time()))
            record.update(
                pw_hash=generate_password_hash(new_password),
                auth_version=int(record.get('auth_version', 1)) + 1,
            )
            users[key] = record
            conn['admin']['superadmin'] = key
            conn['revision'] += 1
            return key

    def public_empire_history(self):
        """Strictly sanitized public archive of completed EmpireDrop races (no provider_id)."""
        records = self.empire_history(raw=False)
        public = []
        for rec in records:
            rows = []
            for r in rec.get('rows', [])[:25]:
                name = str(r.get('username') or '')
                masked = (name[:2] + '******') if len(name) >= 2 else (name[:1] + '******')
                rows.append(dict(
                    rank=r.get('rank'),
                    source_rank=r.get('source_rank', r.get('rank')),
                    username=masked,
                    wager=r.get('wager', '—'),
                ))
            public.append(dict(
                scope=rec.get('scope', ''),
                race_slug=rec.get('race_slug', ''),
                provider_name=rec.get('provider_name') or rec.get('race_slug') or 'EmpireDrop Race',
                start_et=rec.get('provider_start_et') or fmt_et(rec.get('start_time', 0)),
                end_et=rec.get('provider_end_et') or fmt_et(rec.get('end_time', 0)),
                updated_et=fmt_et(rec.get('updated_at', 0)) if rec.get('updated_at') else 'Archived',
                prize_pool=rec.get('prize_pool') or {},
                rows=rows,
                count=len(rows),
            ))
        return public

    def empire_history(self, raw=False):
        """Private history projection; public standings never include this data."""
        with self.connection() as conn:
            records = copy.deepcopy(conn.get('empiredrop_history', []))
        if raw:
            return records
        result = []
        fields = ('scope', 'race_slug', 'provider_name', 'start_time', 'end_time',
                  'provider_start_et', 'provider_end_et', 'currency', 'source_currency',
                  'source_mode', 'fx_note', 'fx_rate', 'fx_date', 'updated_at', 'archived_at', 'prize_pool')
        for record in reversed(records):
            summary = {key: record[key] for key in fields if key in record}
            summary.update(status='last_confirmed', last_success=record['updated_at'],
                rows=[{**{key: row[key] for key in ('rank', 'source_rank', 'username', 'wager') if key in row},
                       'provider_id': row.get('provider_id', '')}
                      for row in record['snapshot'].get('rows', [])])
            result.append(summary)
        return result

    def validate_empire_commit(self, snapshot, admin):
        """Accept only a confirmed USD snapshot for the candidate saved selection."""
        if not self.valid_empire_snapshot(snapshot, confirmed=True):
            raise ValueError('The verified EmpireDrop snapshot is invalid. Validate the draft again.')
        scope, selected = self.empire_selection(admin)
        period = empire_schedule(admin)
        slug = snapshot.get('race_slug')
        if (snapshot['scope'] != scope or not isinstance(slug, str) or not slug
                or (selected and selected != slug)
                or snapshot.get('currency') != 'USD'
                or any(not row['wager'].startswith('$') for row in snapshot['rows'])
                or snapshot.get('error') or snapshot.get('error_kind')
                or any(key in snapshot and snapshot[key] != period[key] for key in ('start_time', 'end_time'))):
            raise ValueError('The verified EmpireDrop snapshot does not match the saved race. Validate the draft again.')
        if ('prize_announcement' in snapshot and self.checked_empire_prize(snapshot) !=
                prize_announcement(admin, period, slug)):
            raise ValueError('The EmpireDrop snapshot and saved prize announcement differ. Validate the draft again.')

    def _import_sqlite(self):
        """One-time, read-only bridge from the previous release. Never delete it."""
        path = self.config.db_path
        if not path.is_file():
            return None
        import sqlite3  # Standard library, used only for the old-save import.
        try:
            with sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True) as old:
                old.execute("BEGIN")
                row = old.execute("SELECT revision,document FROM rh_admin WHERE name=?", (self.key,)).fetchone()
                if not row:
                    raise StoreError("The previous local save has no matching account record. It was not replaced.")
                admin = json.loads(row[1])
                if not admin.get('users'):
                    raise StoreError('The previous local save has no accounts. It was not replaced.')
                tables = {r[0] for r in old.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                value = dict(format=1, key=self.key, revision=row[0], admin=admin,
                             live={r[0]: json.loads(r[1]) for r in old.execute("SELECT service,document FROM rh_live WHERE name=?", (self.key,))},
                             recoveries=[])
                archive = {}
                for field, table in (("boss", "rh_boss"), ("avatar", "rh_boss_avatar"), ("checkpoint", "rh_checkpoint")):
                    row = old.execute(f"SELECT document FROM {table} WHERE name=?", (self.key,)).fetchone() if table in tables else None
                    if field == 'checkpoint': value['checkpoint'] = json.loads(row[0]) if row else None
                    elif row: archive[field] = json.loads(row[0])
                if archive: value['retired_gameplay'] = archive
                if 'rh_recovery' in tables:
                    for reason, created, document in old.execute("SELECT reason,created,document FROM rh_recovery WHERE name=? ORDER BY created DESC LIMIT 10", (self.key,)):
                        self.backup_in(value, reason, json.loads(document), created=created)
        except (sqlite3.Error, ValueError) as exc:
            raise StoreError("The old local save could not be imported. Keep it intact; no default accounts or race data replaced it.") from exc
        value = self.upgraded_document(value)
        LOG.info("MIGRATION Previous SQLite save imported into JSON; old file left intact. New writes use JSON only.")
        return value

    def admin(self):
        with self.connection() as value:
            return value['revision'], copy.deepcopy(value['admin'])

    def read_service(self, service):
        """Read settings revision and provider cache from one consistent document."""
        with self.connection() as value:
            return value['revision'], copy.deepcopy(value['admin']), copy.deepcopy(value['live'].get(service))

    def avatar(self, conn):
        return copy.deepcopy(conn.get('avatar'))

    def avatar_in(self, conn, value):
        conn['avatar'] = copy.deepcopy(value)

    def checkpoint(self, marker=None):
        if marker is not None:
            marker = valid_marker(marker)
            if marker is None: raise ValueError("Invalid recovery export metadata.")
        with self.connection(transaction=marker is not None) as value:
            if marker is not None: value['checkpoint'] = marker
            return copy.deepcopy(value.get('checkpoint'))

    def live(self, service):
        with self.connection() as value:
            return copy.deepcopy(value['live'].get(service))

    def live_in(self, conn, service, value, *, previous_admin=None):
        if service == 'empiredrop':
            if 'prize_announcement' in value:
                self.checked_empire_prize(value)
            old = conn['live'].get(service)
            before = conn['admin'] if previous_admin is None else previous_admin
            # A new period, a new selected race, or loss of confirmation must
            # not destroy the previous confirmed standings. Ordinary failed
            # refreshes retain updated_at and therefore do not add history.
            if (self.empire_identity(old, before, self.config.empiredrop) !=
                    self.empire_identity(value, conn['admin'], self.config.empiredrop)
                    or (old and old.get('updated_at', 0) and not value.get('updated_at'))):
                self.archive_empire_in(conn, old, before, reason='provider-window-replaced')
        conn['live'][service] = copy.deepcopy(value)

    def publish(self, service, value, expected_revision=None):
        with self.connection(transaction=True) as conn:
            if expected_revision is not None and conn['revision'] != expected_revision:
                raise Conflict("Race settings changed during the provider check; a new check is queued.")
            self.live_in(conn, service, value)

    def save(self, value, revision, *, snapshot=None, empire_snapshot=None, backup_reason=None):
        with self.connection(transaction=True) as conn:
            if conn['revision'] != revision:
                raise Conflict("Another administrator saved changes. Reload and review before saving again.")
            saved_admin = copy.deepcopy(value)
            if 'empiredrop_prizes' in saved_admin:
                saved_admin['empiredrop_prizes'] = validate_prize_settings(saved_admin['empiredrop_prizes'])
            if empire_snapshot is not None:
                self.validate_empire_commit(empire_snapshot, saved_admin)
            if backup_reason:
                self.backup_in(conn, backup_reason, {'admin': conn['admin'], 'live': conn['live'],
                    'empiredrop_history': conn.get('empiredrop_history', [])})
            saved_admin.pop('leaderboard_snapshots', None)
            saved_admin.pop('health', None)
            previous_admin = conn['admin']
            if self.empire_selection(previous_admin) != self.empire_selection(saved_admin):
                self.archive_empire_in(conn, conn['live'].get('empiredrop'), previous_admin,
                                       reason='published-selection-changed')
            conn['admin'], conn['revision'] = saved_admin, revision + 1
            if snapshot is not None: self.live_in(conn, 'shuffle', snapshot)
            if empire_snapshot is not None:
                self.live_in(conn, 'empiredrop', empire_snapshot, previous_admin=previous_admin)
        return revision + 1

    def backup_in(self, conn, reason, document, *, created=None):
        # Local recovery copies are bounded and are NOT a remote backup service.
        created = int(time.time()) if created is None else created
        folder = self.path.parent / 'recovery'
        name = f"{created}-{secrets.token_hex(8)}.json"
        atomic_json(folder / name, dict(reason=reason, created=created, document=document))
        records = conn.setdefault('recoveries', [])
        records.append(dict(file=name, reason=reason, created=created))
        conn['recoveries'] = records[-10:]
        # Retain a few additional files so a failed parent commit never deletes
        # a recovery file still referenced by the committed state.
        for path in sorted(folder.glob('*.json'), key=lambda p: p.stat().st_mtime_ns, reverse=True)[20:]:
            path.unlink(missing_ok=True)

    @contextmanager
    def job(self, service):
        """Coalesce provider work during a brief local process overlap."""
        if service not in {'shuffle', 'kick', 'weekly_history', 'empiredrop'}:
            raise ValueError('Unknown background service.')
        with open(str(self.path) + '.' + service + '.job.lock', 'a+b') as handle:
            acquired = False
            try:
                if os.name == 'nt':
                    import msvcrt
                    handle.seek(0, os.SEEK_END)
                    if not handle.tell():
                        handle.write(b'0'); handle.flush()
                    handle.seek(0)
                    try:
                        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                        acquired = True
                    except OSError:
                        pass
                else:
                    import fcntl
                    try:
                        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        acquired = True
                    except BlockingIOError:
                        pass
                yield acquired
            finally:
                if acquired:
                    if os.name == 'nt':
                        handle.seek(0)
                        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
                    else:
                        fcntl.flock(handle, fcntl.LOCK_UN)

    def close_job(self):
        pass

    def close(self):
        pass
