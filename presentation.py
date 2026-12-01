"""Small view models for change review and private recovery status."""
import re

from race import token
from race_support import fmt_et, money

LABELS = {
    'start_time': 'Starts · Eastern Time', 'end_time': 'Ends · Eastern Time',
    'site_name': 'Website name', 'race_title': 'Race title',
    'race_description': 'Description', 'kick_channel_slug': 'Kick channel',
    'campaign_code_filter': 'Campaign filter', 'stream_url': 'Livestream link',
    'sponsor_name': 'Sponsor name', 'sponsor_url': 'Sponsor link',
    'community_name': 'Community label', 'community_url': 'Community link',
    'responsible_gambling_url': 'Responsible play link',
}


def changes(before, after):
    result = []
    for key, label in LABELS.items():
        old, new = before.get(key), after.get(key)
        if old != new:
            display = fmt_et if key.endswith('_time') else lambda v: str(v or 'Not set')
            result.append(dict(label=label, before=display(old), after=display(new)))
    for rank in range(1, 16):
        old, new = before.get('prizes', {}).get(str(rank), '0'), after.get('prizes', {}).get(str(rank), '0')
        if money(old) != money(new):
            result.append(dict(label=f'Place {rank} prize', before=money(old), after=money(new)))
    return result


def admin_fingerprint(admin):
    # Exclude migration fields and background timestamps. Exporting a checkpoint
    # never increments the settings revision or invalidates an open admin form.
    return token({key: admin.get(key) for key in (
        'users', 'secret_key', 'site_settings', 'overrides', 'race_history', 'banned_ips', 'audit_log',
        'empiredrop_race', 'empiredrop_api', 'empiredrop_prizes', 'shuffle_weekly')})


def export_marker(admin, snapshot, empire, generated_at):
    return dict(generated_at=generated_at, admin_token=admin_fingerprint(admin),
                standings_token=token(snapshot.get('last_top15', [])), empire_token=token(empire or {}))


def valid_marker(value):
    if not isinstance(value, dict) or type(value.get('generated_at')) is not int:
        return None
    for key in ('admin_token','standings_token'):
        if not isinstance(value.get(key), str) or not re.fullmatch('[a-f0-9]{20}', value[key]):
            return None
    return value


def checkpoint_status(marker, admin, rows, empire=None):
    marker = valid_marker(marker)
    if not marker:
        return dict(generated_at=0, label='No recovery export recorded', changes=True,
                    details='Download a private recovery checkpoint after important changes.')
    changed = admin_fingerprint(admin) != marker.get('admin_token')
    changed_rows = token(rows[:15]) != marker.get('standings_token')
    changed_empire = token(empire or {}) != marker.get('empire_token')
    notes = ([item for active,item in ((changed,'account or race settings'),
              (changed_rows,'Shuffle standings'),(changed_empire,'EmpireDrop status')) if active])
    return dict(generated_at=marker['generated_at'], changes=bool(notes),
                label='Changes since last export' if notes else 'Checkpoint matches saved progress',
                details=', '.join(notes) if notes else 'No changes since last recovery export.')
