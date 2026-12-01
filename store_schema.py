"""Non-destructive document validation shared by startup and migration tools."""
from __future__ import annotations
import copy
import secrets
import time
from race_support import (STORE_VERSION, canonical_site, clean_overrides, clean_snapshots, integer, race_key, validate_site,
                          SHUFFLE_NOV24_START, SHUFFLE_DEC01_END, LEGACY_BUNDLED_SHUFFLE, is_shuffle_week, empty_snapshots)
from weekly_history import clean_history
from empiredrop import (DEFAULT_RACE, VERIFIED_CURRENT_RACE, CURRENT_RACE_SLUG,
                        schedule as empire_schedule, validate_prize_settings)

CALENDAR_MIGRATION = "calendar_defaults_20261129"
EMPIRE_CURRENT_MIGRATION = "empiredrop_verified_race_20261201"


def upgrade_store(value, defaults, health_defaults, *, empire_defaults=None):
    """Upgrade additively and preserve password hashes, settings, and history."""
    if not isinstance(value, dict):
        raise ValueError("The admin store must contain a JSON object.")
    original = copy.deepcopy(value)
    store = copy.deepcopy(value)
    if 'weekly_history' in store:
        store['weekly_history'] = clean_history(store['weekly_history'])
    version = integer(store.get("version"))
    if version > STORE_VERSION:
        raise RuntimeError("This admin store belongs to a newer application version.")
    users = store.setdefault("users", {})
    if not isinstance(users, dict):
        raise RuntimeError("Admin accounts are malformed. Restore a verified recovery copy.")
    seen = set()
    for username, record in users.items():
        if not isinstance(record, dict) or not isinstance(record.get("pw_hash"), str):
            raise RuntimeError("An admin account is malformed. The original store is unchanged.")
        folded = username.casefold()
        if folded in seen:
            raise RuntimeError("Duplicate case-insensitive admin usernames need offline resolution before upgrade.")
        seen.add(folded)
        record.setdefault("auth_version", 1)
    secret = str(store.get("secret_key") or "")
    if version < 3 or len(secret) < 32 or secret.upper().startswith(("REPLACE_", "GENERATED_")):
        store["secret_key"] = secrets.token_hex(32)
    raw_site = store.get("site_settings", {})
    if not isinstance(raw_site, dict):
        raise ValueError("Saved race settings must be an object; they were not replaced with defaults.")
    site = canonical_site(raw_site, defaults)
    original_site = copy.deepcopy(site)
    migrations = store.setdefault('migrations', {})
    if not isinstance(migrations, dict):
        raise ValueError("Saved migration metadata must be an object.")
    # Repair known bundled test dates once. After that, every deliberately
    # saved custom window survives both restarts and future upgrades.
    repaired_calendar = (not migrations.get(CALENDAR_MIGRATION) and
                         (site['start_time'], site['end_time']) in LEGACY_BUNDLED_SHUFFLE)
    if repaired_calendar:
        site['start_time'], site['end_time'] = SHUFFLE_NOV24_START, SHUFFLE_DEC01_END
    migrations[CALENDAR_MIGRATION] = True
    errors = validate_site(site)
    if errors:
        raise RuntimeError("Saved race settings need correction: " + "; ".join(errors.values()))
    store["site_settings"] = site
    # Adopt the verified current provider race once for untouched old defaults.
    # An administrator's unrelated custom calendar or explicit source always wins.
    if not migrations.get(EMPIRE_CURRENT_MIGRATION):
        previous_race = copy.deepcopy(store.get('empiredrop_race'))
        previous_api = copy.deepcopy(store.get('empiredrop_api'))
        api = previous_api if isinstance(previous_api, dict) else {}
        effective_slug = str(api.get('race_slug', (empire_defaults or {}).get('race_slug', '')) or '').strip()
        audit = store.get('audit_log', [])
        edited = isinstance(audit, list) and any(isinstance(item, dict) and
            item.get('action') in {'empiredrop_schedule', 'empiredrop_source', 'empiredrop_bind', 'empiredrop_publish',
                                  'save_empiredrop_schedule', 'save_empiredrop_config'} for item in audit)
        missing = not isinstance(previous_race, dict) or not previous_race
        monthly = (isinstance(previous_race, dict) and previous_race.get('mode', 'monthly') == 'monthly' and
                   previous_race.get('day', 28) == 28 and previous_race.get('hour', 18) == 18)
        old_weekly = isinstance(previous_race, dict) and previous_race.get('mode') == 'weekly'
        old_fixed = (isinstance(previous_race, dict) and previous_race.get('mode') == 'custom' and
                     previous_race.get('start_time') == 1795906800 and previous_race.get('end_time') == 1798498800)
        adopt = not effective_slug and not edited and (missing or monthly or old_weekly or old_fixed)
        evidence = store.setdefault('migration_evidence', {})
        if not isinstance(evidence, dict):
            raise ValueError('Saved migration evidence must be an object.')
        evidence[EMPIRE_CURRENT_MIGRATION] = dict(
            applied=adopt, recorded_at=int(time.time()),
            previous_race=previous_race, previous_api=previous_api,
            effective_source_slug=effective_slug,
            reason=('untouched_provider_mismatch' if adopt else 'explicit_source' if effective_slug
                    else 'administrator_edit' if edited else 'custom_calendar'))
        if adopt:
            store['empiredrop_race'] = copy.deepcopy(VERIFIED_CURRENT_RACE)
            store['empiredrop_api'] = {**api, 'race_slug': CURRENT_RACE_SLUG}
        migrations[EMPIRE_CURRENT_MIGRATION] = True
    # The monthly template remains available as an intentional future/reset choice.
    # Once the marker exists, no restart changes a subsequently saved schedule.
    if not isinstance(store.get('empiredrop_race'), dict) or not store.get('empiredrop_race'):
        store['empiredrop_race'] = copy.deepcopy(DEFAULT_RACE)
    elif store['empiredrop_race'].get('mode') == 'weekly':
        store['empiredrop_race'] = copy.deepcopy(DEFAULT_RACE)
    empire_schedule(store)  # Validate the independent monthly/custom calendar.
    if 'empiredrop_prizes' in store:
        # Prize announcements belong to their own explicit provider window.
        # Validation never changes the Shuffle pool or assigns dates to them.
        store['empiredrop_prizes'] = validate_prize_settings(store['empiredrop_prizes'])
    store.setdefault('shuffle_weekly', is_shuffle_week(site['start_time'], site['end_time']))
    if type(store['shuffle_weekly']) is not bool:
        raise ValueError('Shuffle weekly mode must be true or false.')
    store.setdefault('settings_revision', 1)
    store.setdefault("data_revision", 1)
    for field in ("settings_revision", "data_revision"):
        if isinstance(store[field], bool) or not isinstance(store[field], int) or store[field] < 1:
            raise ValueError("Saved revision counters must be positive integers.")
    store.setdefault("overrides", {})
    store["overrides"] = clean_overrides(store["overrides"])
    store.setdefault("race_history", [])
    store.setdefault("audit_log", [])
    store.setdefault("banned_ips", [])
    for key in ("race_history", "audit_log", "banned_ips"):
        if not isinstance(store[key], list):
            raise RuntimeError("Saved " + key + " has an invalid format.")
    for entry in store["race_history"]:
        if not isinstance(entry, dict) or not isinstance(entry.get("site_settings"), dict):
            raise ValueError("An archived race has invalid settings.")
        archived_site = canonical_site(entry["site_settings"], defaults)
        if validate_site(archived_site):
            raise ValueError("An archived race has invalid dates, prizes, or links.")
        clean_overrides(entry.get("overrides", {}))
        clean_snapshots(entry.get("leaderboard_snapshots", {}), race_key(archived_site))
    health = store.setdefault("health", {})
    if not isinstance(health, dict):
        raise RuntimeError("Saved health data has an invalid format.")
    for key, default in health_defaults.items():
        health.setdefault(key, default)
    if "http://" in str(health.get("last_error") or "") or "https://" in str(health.get("last_error") or ""):
        health["last_error"] = "Previous external-service error redacted during migration."
    snapshots = store.setdefault("leaderboard_snapshots", {})
    if not isinstance(snapshots, dict):
        raise ValueError("Saved leaderboard snapshots must be an object.")
    snapshots.setdefault("last_top15", snapshots.get("last_top11") or [])
    snapshots.setdefault("prev_top15", snapshots.get("prev_top11") or [])
    snapshots.setdefault("updated_at", None)
    # An unkeyed old snapshot belongs to the dates that were actually saved
    # beside it, before the one-time calendar repair.
    snapshots.setdefault("race_key", race_key(original_site))
    snapshot_at = snapshots.get('updated_at')
    predates_schedule = (type(snapshot_at) is int and snapshot_at > 0 and
                         snapshot_at < original_site['start_time'] and
                         bool(snapshots.get('last_top15') or snapshots.get('prev_top15')))
    if snapshots['race_key'] != race_key(site) or predates_schedule:
        # Earlier builds kept a redundant admin snapshot after changing dates.
        # Preserve it as detached history; it must neither block startup nor
        # acquire the new race's key and masquerade as current standings.
        archive = store.setdefault('detached_snapshots', [])
        if not isinstance(archive, list):
            raise ValueError('Saved snapshot archive must be an array.')
        archive.append(dict(leaderboard_snapshots=copy.deepcopy(snapshots),
                            reason='snapshot_predates_schedule' if predates_schedule else 'schedule_changed',
                            preserved_at=int(time.time())))
        if repaired_calendar and not predates_schedule and snapshots['race_key'] == race_key(original_site):
            clean_snapshots(snapshots, race_key(original_site))
            store['race_history'].append(dict(site_settings=original_site,
                overrides=copy.deepcopy(store['overrides']),
                leaderboard_snapshots=copy.deepcopy(snapshots),
                archived_at=int(time.time())))
            store['overrides'] = {}
        snapshots = store['leaderboard_snapshots'] = empty_snapshots(race_key(site))
    # Preserve unknown legacy fields, but validate every active snapshot.
    clean_snapshots(snapshots, race_key(site))
    health["last_success"] = health.get("last_success") or snapshots.get("updated_at") or 0
    store.pop("payout_status", None)
    store["version"] = STORE_VERSION
    store.setdefault("updated_at", int(time.time()))
    return store, store != original
