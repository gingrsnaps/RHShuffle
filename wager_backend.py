"""RedHunllef's sole launch command: python wager_backend.py.

App construction has no provider requests or hidden worker startup. The main
function binds one production server, then starts its provider jobs once.
"""
from collections import deque
import copy
import csv
from datetime import timedelta
from decimal import Decimal
from functools import wraps
import io
import hashlib
import hmac
import ipaddress
import json
import logging
import re
import secrets
import signal
import sys
import threading
import time

from flask import Flask, Response, abort, flash, g, jsonify, redirect, render_template, request, session, url_for
from flask.sessions import SecureCookieSessionInterface
from itsdangerous import BadSignature, URLSafeSerializer, URLSafeTimedSerializer
from werkzeug.exceptions import BadRequest, HTTPException
from werkzeug.security import check_password_hash, generate_password_hash

from config import Config, RELEASE
from presentation import changes, checkpoint_status, export_marker
from store_schema import upgrade_store
from race import calculate, empty, phase, token
from race_support import shuffle_week
from race_support import (DEFAULT_PRIZES, WEIGHTING_RULES, TEXT_LIMITS, URL_FIELDS,
                          canonical_site, clean_overrides, clean_snapshots, csv_text,
                          decimal_amount, eastern_epoch, empty_snapshots, fmt_et,
                          local_input, money, money_input, race_key, validate_site)
from runtime import Runtime
from storage import Conflict, StoreError
from empiredrop import (validate_settings, normalize_race_link, source_url,
                       schedule as empire_schedule, DEFAULT_RACE, VERIFIED_CURRENT_RACE,
                       CURRENT_RACE_SLUG, CURRENT_RACE_URL, draft_prizes, prize_public, prize_inputs)
from integrations import ProviderError
from telemetry import Measurements, health_view

LOG = logging.getLogger("redhunllef")
TABS = {"overview":"Overview", "shuffle":"Shuffle", "empiredrop":"EmpireDrop", "race":"Shuffle race", "players":"Shuffle players", "settings":"Settings"}


def account(users, name):
    return next(((k, v) for k, v in users.items() if k.casefold() == str(name).casefold()), (None, None))


def filtered(rows, edits, args):
    view, query, order = args.get("view", "top"), args.get("q", "").strip()[:64], args.get("sort", "rank")
    values = edits if view == "overrides" else rows[:15] if view == "top" else rows
    values = [r for r in values if query.casefold() in r["username"].casefold()]
    if order == "name":
        values = sorted(values, key=lambda r: (r["username"].casefold(), r["username"]))
    elif order == "raw":
        values = sorted(values, key=lambda r: (-decimal_amount(r.get("raw_wager") or 0), r["username"].casefold()))
    return values


def create_app(root=None, testing=False):
    config = Config(root)
    runtime = Runtime(config)
    app = Flask(__name__)
    app.config.update(TESTING=testing, SECRET_KEY=config.secret or runtime.admin["secret_key"],
                      MAX_CONTENT_LENGTH=8 * 1024 * 1024, SESSION_COOKIE_HTTPONLY=True,
                      SESSION_COOKIE_SAMESITE="Lax", PERMANENT_SESSION_LIFETIME=timedelta(hours=12))
    app.extensions["runtime"] = runtime
    app.extensions["settings"] = config
    measurements = app.extensions['measurements'] = Measurements()
    review_signer = URLSafeTimedSerializer(app.secret_key, salt="race-review-v1")
    failures, previews, access_log = {}, {}, deque(maxlen=150)
    empire_previews = {}
    auth_lock = threading.Lock()
    dummy_hash = generate_password_hash(secrets.token_hex(16))
    # Shipped assets are UTF-8. Never use the host's default text encoding:
    # Windows CP1252 cannot decode some Unicode characters in the browser code.
    assets = token([
        (p.name, p.read_text(encoding="utf-8"))
        for p in sorted((config.root / "static").glob("*"))
        if p.suffix in {".css", ".js"}
    ])

    class Cookies(SecureCookieSessionInterface):
        def get_cookie_secure(self, app):
            if config.secure_cookie in {"0", "false", "never"}:
                return False
            # Prevent broken local login when PORT is set in dev over plain HTTP.
            host = (request.host or "").split(":", 1)[0].lower()
            if not request.is_secure and host in {"localhost", "127.0.0.1", "::1"} and not getattr(config, "secure_cookie_explicit", False):
                return False
            if config.secure_cookie in {"1", "true", "always"}:
                return True
            return request.is_secure
    app.session_interface = Cookies()

    def csrf():
        return session.setdefault("csrf", secrets.token_urlsafe(32))

    def wants_json():
        """Keep fetch failures machine-readable; native pages still render HTML."""
        return request.accept_mimetypes.best == "application/json" or request.path in {
            "/data", "/public-state", "/history-state", "/config", "/stream", "/admin/status", "/admin/empiredrop/status", "/admin/diagnostics", "/admin/health-report", "/healthz", "/readyz",
            "/admin/empiredrop/preview", "/admin/empiredrop/publish", "/admin/empiredrop/test",
            "/admin/empiredrop/races", "/admin/schedule-defaults"
        }

    def json_error(message, status, code=None):
        body = dict(ok=False, error=message, status=status, release=RELEASE,
                    request_id=getattr(g, 'request_id', ''), code=code or 'http_'+str(status))
        return jsonify(body), status

    def require_csrf():
        expected = session.get('csrf')
        supplied = request.headers.get('X-CSRF-Token') or request.form.get('csrf', '')
        # A missing session token must never match a known fallback value.
        # Reject malformed Unicode cleanly before constant-time ASCII comparison.
        if (not isinstance(expected, str) or not expected or not expected.isascii() or
            not isinstance(supplied, str) or not supplied or not supplied.isascii() or
            not secrets.compare_digest(supplied, expected)):
            abort(400, description="This form expired. Reload the page and try again.")

    def protected(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            if not g.user:
                if request.path.endswith(("status", "diagnostics", ".csv", "backup")) or wants_json():
                    return jsonify(error="Your session expired. Sign in again.", login_url=url_for("login")), 401
                return redirect(url_for("login"))
            return fn(*args, **kwargs)
        return wrapped

    @app.before_request
    def before():
        g.began, g.user, g.superadmin = time.perf_counter(), None, False
        g.request_id = secrets.token_hex(8)
        # App Platform supplies the visitor address in DO-Connecting-IP. Never
        # trust this header on a directly exposed/local server.
        address = request.headers.get("DO-Connecting-IP") if config.proxy else request.remote_addr
        try:
            g.client_ip = str(ipaddress.ip_address(address))
        except (ValueError, TypeError):
            g.client_ip = None
        if request.path.startswith("/admin"):
            g.revision, g.admin = runtime.sync()
            name, record = account(g.admin["users"], session.get("user"))
            if name and record.get("auth_version", 1) == session.get("auth_version"):
                g.user = name
                g.superadmin = name.casefold() == g.admin.get("superadmin", config.superadmin).casefold()
            if request.endpoint == 'recovery_preview' and g.superadmin:
                # A complete community export can exceed an ordinary form or
                # avatar. Only authenticated Superadmins get this larger limit.
                request.max_content_length = 64 * 1024 * 1024
        if request.path not in {"/healthz", "/readyz"} and g.client_ip in runtime.admin.get("banned_ips", []):
            abort(403, description="Access from this address has been disabled.")

    @app.after_request
    def after(response):
        response.headers['X-Request-ID'] = getattr(g, 'request_id', '')
        elapsed = (time.perf_counter()-g.began)*1000
        if request.endpoint not in {'static', 'health', 'ready'}:
            measurements.request(request.endpoint, response.status_code, elapsed)
        if response.status_code >= 500:
            LOG.error('REQUEST id=%s route=%s status=%s elapsed_ms=%.1f',
                      g.request_id, request.endpoint or 'unmatched', response.status_code, elapsed)
        response.headers.update({"X-Content-Type-Options":"nosniff", "X-Frame-Options":"DENY",
            "Referrer-Policy":"strict-origin-when-cross-origin", "X-RedHunllef-Release":RELEASE,
            "Permissions-Policy":"camera=(), microphone=(), geolocation=(), payment=()",
            "Cross-Origin-Opener-Policy":"same-origin",
            "Content-Security-Policy":"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data: blob:; connect-src 'self'; manifest-src 'self'; frame-src https://player.kick.com; frame-ancestors 'none'; base-uri 'self'; form-action 'self'",
            "Cache-Control":"public, max-age=31536000, immutable" if request.path.startswith("/static/") and request.args.get("v") == assets else "no-store"})
        if request.is_secure:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        if request.path in {"/public-state", "/history-state", "/api/v1/history/empiredrop"} and response.status_code in {200, 304}:
            response.headers["Cache-Control"] = "public, no-cache"
        if request.path.startswith("/admin"):
            response.headers["X-Robots-Tag"] = "noindex, nofollow"
        if request.path not in {"/data", "/public-state", "/history-state", "/config", "/stream", "/admin/status", "/healthz", "/readyz"} and not request.path.startswith("/static/"):
            with auth_lock:
                access_log.appendleft(dict(time=int(time.time()), method=request.method, path=request.path[:120], status=response.status_code,
                                           ip=g.client_ip, ms=round((time.perf_counter()-g.began)*1000)))
        return response

    @app.context_processor
    def context():
        return dict(release=RELEASE, asset_version=assets, csrf=csrf, money=money, fmt_et=fmt_et,
                    local_input=local_input, tabs=TABS, weighting=WEIGHTING_RULES,
                    local_storage=not runtime.store.pg, hosted_local=config.production and not runtime.store.pg, discord_configured=bool(config.discord_webhook_url))

    @app.errorhandler(StoreError)
    def storage_error(error):
        LOG.error("STORAGE %s", str(error))
        if wants_json():
            return json_error(str(error), 503)
        return render_template("error.html", title="Connection interrupted", message=str(error)), 503

    @app.errorhandler(HTTPException)
    def page_error(error):
        LOG.warning("HTTP %s %s returned %s (%s).", request.method, request.endpoint or "unmatched route", error.code, error.name)
        if wants_json():
            return json_error(error.description, error.code, getattr(error, 'problem_code', None))
        return render_template("error.html", title="Page unavailable" if error.code == 404 else "Request could not be completed",
                               message=error.description), error.code

    @app.errorhandler(500)
    def internal_error(error):
        if wants_json():
            return json_error("The backend could not complete this request. Check the runtime logs and try again.", 500)
        return render_template("error.html", title="Something interrupted this request", message="Reload and try again. Existing saved data remains in place."), 500

    @app.get("/")
    def index():
        return render_template("index.html", data=public_snapshot())

    @app.get('/history')
    def public_history():
        # This request reads saved snapshots only; it never calls upstream providers.
        shuffle_hist = runtime.history.public(request.args.get('week'))
        empire_hist = runtime.store.public_empire_history()
        return render_template('history.html', data=runtime.public(),
                               history=shuffle_hist, empire_history=empire_hist,
                               hall_of_fame=runtime.hall_of_fame(shuffle_hist, empire_hist))

    @app.get('/history-state')
    def history_state():
        payload = dict(release=RELEASE, **runtime.history.public(request.args.get('week')))
        server_time = payload.get('server_time', int(time.time()))
        stable = {k: v for k, v in payload.items() if k != 'server_time'}
        response = jsonify(payload)
        response.set_etag(token(stable))
        response.headers['X-Server-Time'] = str(server_time)
        return response.make_conditional(request)

    @app.get('/api/v1/history/empiredrop')
    def public_empire_history_api():
        records = runtime.store.public_empire_history()
        payload = dict(release=RELEASE, records=records)
        response = jsonify(payload)
        response.set_etag(token(payload))
        return response.make_conditional(request)

    @app.post('/admin/history/refresh')
    @protected
    def refresh_history():
        require_csrf()
        runtime.history.request_refresh()
        if runtime.started:
            runtime.history.start()
        LOG.info('HISTORY Admin queued completed-week checks; provider retry windows remain enforced.')
        return admin_saved('History check queued. Saved results stay visible; provider retry times still apply.',
                           'overview', 'historyConnection')

    def public_snapshot():
        value = runtime.public()
        return value

    @app.get("/public-state")
    def public_state():
        # The representation excludes the moving clock, so its strong ETag
        # really describes identical bytes. Both 200 and 304 carry fresh time.
        value = public_snapshot()
        server_time = value.pop("server_time")
        response = jsonify(value)
        response.set_etag(token(value))
        response.headers["X-Server-Time"] = str(server_time)
        return response.make_conditional(request)

    @app.get("/data")
    def data():
        return jsonify(runtime.public())

    @app.get("/config")
    def public_config():
        return jsonify(runtime.public()["site"])

    @app.get("/stream")
    def stream():
        return jsonify(runtime.public()["stream"])

    @app.get("/healthz")
    def health():
        return jsonify(ok=True, release=RELEASE)

    @app.get("/readyz")
    def ready():
        check = runtime.store.readiness()
        return jsonify(ok=check['ok'], release=RELEASE, checked_at=check['checked_at']), 200 if check['ok'] else 503

    def recovery_status():
        with runtime.lock:
            return checkpoint_status(runtime.store.checkpoint(), runtime.admin, runtime.shuffle["rows"], runtime.empiredrop.public())

    def render_admin(tab=None, draft=None, errors=None, confirm_race=False, restore=None, status=200,
                     change_review=None, review_token=None, recovery_review=None):
        if status >= 400 and wants_json():
            return json_error(' '.join((errors or {}).values()) or 'This change could not be saved.', status)
        tab = tab or request.args.get("tab", "overview")
        if tab not in TABS:
            tab = "overview"
        values = runtime.status()
        values['health'] = health_view(runtime, measurements, values)
        values["checkpoint"] = recovery_status() if g.superadmin else None
        visible = filtered(values["rows"], values["edits"], request.args)
        form = copy.deepcopy(g.admin["site_settings"])
        form.update(start_et=local_input(form["start_time"]), end_et=local_input(form["end_time"]))
        form.update({"prize_"+k: v for k, v in form["prizes"].items()})
        if draft:
            form.update(draft)
        receipt = session.pop('admin_receipt', None) if request.method == 'GET' else None
        if receipt and (receipt.get('user') != g.user or receipt.get('tab') != tab or time.time()-receipt.get('at', 0) > 120):
            receipt = None
        return render_template("admin.html", data=values, tab=tab, form=form, errors=errors or {},
                               revision=(draft or {}).get("revision", g.revision), admin=g.admin, user=g.user,
                               superadmin=g.superadmin, participants=visible, confirm_race=confirm_race, restore=restore,
                               access_log=list(access_log), defaults=DEFAULT_PRIZES, limit=config.limit,
                               change_review=change_review, review_token=review_token,
                               recovery_review=recovery_review, admin_receipt=receipt,
                               empire_admin=runtime.empiredrop.private_status(g.admin['site_settings']),
                               empire_current_preset=dict(race_link=CURRENT_RACE_URL, mode='custom',
                                   start_input=local_input(VERIFIED_CURRENT_RACE['start_time']),
                                   end_input=local_input(VERIFIED_CURRENT_RACE['end_time'])),
                               empire_api_token=hashlib.sha256(json.dumps(g.admin.get('empiredrop_api',{}),sort_keys=True).encode()).hexdigest()[:24],
                               shuffle_current_start=local_input(shuffle_week()[0]),
                               shuffle_current_end=local_input(shuffle_week()[1])), status

    def admin_saved(message, tab, target):
        """A receipt is created only after the state commit succeeds.

        JSON writes redirect once to the native page; invalid writes stay in the
        original form so the browser can retain drafts and selected upload files.
        Never save passwords or form bodies in a receipt or log.
        """
        session['admin_receipt'] = dict(message=message, user=g.user, tab=tab,
                                        target=target, at=int(time.time()))
        destination = url_for('login', tab=tab, _anchor='feedback-'+target)
        if wants_json():
            return jsonify(ok=True, message=message, redirect=destination, release=RELEASE)
        return redirect(destination, 303)

    @app.route("/admin", methods=["GET", "POST"])
    @app.route("/admin/login", methods=["GET", "POST"])
    def login():
        if request.method == "GET":
            return render_admin() if g.user else render_template("login.html", error="")
        require_csrf()
        name, password = request.form.get("username", "").strip()[:64], request.form.get("password", "")
        key = g.client_ip or request.remote_addr or "unknown"
        with auth_lock:
            cutoff = time.monotonic() - 600
            for ip in list(failures):
                failures[ip] = [t for t in failures[ip] if t > cutoff]
                if not failures[ip]:
                    del failures[ip]
            if len(failures) >= 2000 and key not in failures:
                return render_template("login.html", error="Too many sign-in attempts. Please try again later."), 429
            if len(failures.get(key, [])) >= 5:
                return render_template("login.html", error="Too many sign-in attempts. Wait ten minutes and try again."), 429
            failures.setdefault(key, []).append(time.monotonic())
        canonical, record = account(g.admin["users"], name)
        valid = check_password_hash(record["pw_hash"] if record else dummy_hash, password[:256])
        if not valid or not canonical or len(password) > 256:
            return render_template("login.html", error="The username or password is incorrect."), 401
        with auth_lock:
            failures.pop(key, None)
        session.clear()
        session.update(user=canonical, auth_version=record.get("auth_version", 1), csrf=secrets.token_urlsafe(32))
        session.permanent = True
        LOG.info("ADMIN Sign-in successful.")
        return redirect(url_for("login", tab="overview"), 303)

    @app.post("/admin/logout")
    def logout():
        require_csrf()
        session.clear()
        return redirect(url_for("login"), 303)

    @app.get("/admin/status")
    @protected
    def status():
        value = runtime.status()
        value['health'] = health_view(runtime, measurements, value)
        value["checkpoint"] = recovery_status() if g.superadmin else None
        value['empiredrop'] = runtime.empiredrop.private_status()
        value['shuffle_weekly'] = g.admin.get('shuffle_weekly', False)
        value['schedule_defaults'] = schedule_defaults_value()
        rows, edits = value.pop("rows"), value.pop("edits")
        # Only standings tabs need player rows. Shuffle always shows race rank;
        # search and sort filters apply only to the separate player manager.
        tab = request.args.get("tab", "players")
        if tab == "shuffle":
            value["participants"] = rows[:15]
        elif tab == "players":
            value["participants"] = filtered(rows, edits, request.args)
        if request.args.get("code_red") != "1":
            value.pop("red", None)
        return jsonify(value)

    def schedule_defaults_value():
        start, end = shuffle_week()
        monthly = empire_schedule({'empiredrop_race': DEFAULT_RACE})
        return dict(shuffle=dict(start_input=local_input(start), end_input=local_input(end),
                    start_et=fmt_et(start), end_et=fmt_et(end)), empiredrop=monthly)

    @app.get('/admin/schedule-defaults')
    @protected
    def schedule_defaults():
        return jsonify(ok=True, **schedule_defaults_value())

    def empire_draft(body):
        """One canonical draft for preview and atomic source/calendar publication."""
        if not isinstance(body, dict):
            raise ValueError('Submit a race link and schedule.')
        options = validate_settings({'race_slug': normalize_race_link(body.get('race_link', body.get('race_slug', '')))})
        mode = body.get('mode', 'custom')
        if mode == 'monthly':
            calendar = copy.deepcopy(DEFAULT_RACE)
        elif mode == 'custom':
            start, end = eastern_epoch(body.get('start_et')), eastern_epoch(body.get('end_et'))
            if not 0 < start < end <= 4102444799 or not 60 <= end-start <= 90*86400:
                raise ValueError('EmpireDrop custom dates must cover between 1 minute and 90 days.')
            calendar = dict(mode='custom', start_time=start, end_time=end)
        else:
            raise ValueError('Choose a valid EmpireDrop schedule mode.')
        return options, calendar, empire_schedule({'empiredrop_race': calendar})

    def empire_preview_response(body):
        supplied_token = str(body.get('settings_token') or '')
        current_token = runtime.empiredrop.configuration_token(g.admin)
        if supplied_token and not hmac.compare_digest(supplied_token, current_token):
            return json_error('Published EmpireDrop settings changed. Review the current values before validating this draft.', 409, 'conflict')
        try:
            options, calendar, period = empire_draft(body)
            prize_inputs(body)
            before_signature = runtime.empiredrop._signature(options)
            inspection = runtime.empiredrop.inspect_draft(options, period)
            if before_signature != runtime.empiredrop._signature(options):
                raise Conflict('The connection changed while validating. Validate the draft again.')
            prizes = draft_prizes(body, g.admin, period, inspection['provider_race']['race_slug'])
            capacity = inspection['metadata']['provider_rows_limit']
            if any(int(rank) > capacity and amount > 0 for rank, amount in prizes['rewards_minor'].items()):
                raise ValueError('This provider race has fewer positions than the paid places. Set unavailable places to 0.')
            matched = inspection['comparison']['matches']
            now = time.time()
            ticket = None
            if matched:
                ticket = secrets.token_urlsafe(32)
                with auth_lock:
                    for old in list(empire_previews):
                        if empire_previews[old]['expires'] <= now:
                            del empire_previews[old]
                    if len(empire_previews) >= 30:
                        raise ValueError('Too many pending race previews. Wait a few minutes and validate again.')
                    empire_previews[ticket] = dict(user=g.user, expires=now+300,
                        settings_token=current_token, signature=before_signature,
                        options=options, calendar=calendar, prizes=prizes, inspection=inspection)
            return jsonify(ok=True, publishable=matched, validation_token=ticket,
                settings_token=current_token,
                message=('Race, dates, USD prize settings and standings reviewed. Ready to publish together.' if matched else
                         'Race found. Its dates differ from the draft. Use the provider dates or select a matching race.'),
                provider_race=inspection['provider_race'], schedule=period, prize_pool=prize_public(prizes),
                qualified_players=inspection['qualified_players'], rows_limit=inspection['metadata']['provider_rows_limit'],
                rows=[{k:r[k] for k in ('rank', 'source_rank', 'username', 'provider_id', 'wager')}
                      for r in inspection['rows']],
                comparison=inspection['comparison'], checked_at=inspection['checked_at'])
        except (ValueError, Conflict, ProviderError) as exc:
            code = 'conflict' if isinstance(exc, Conflict) else getattr(exc, 'kind', 'validation')
            return jsonify(ok=False, error=str(exc)[:300], message=str(exc)[:300], code=code,
                kind=code, observed_race=copy.deepcopy(runtime.empiredrop.observed_race),
                request_id=g.request_id), 409 if isinstance(exc, Conflict) else 422

    @app.post('/admin/empiredrop/preview')
    @protected
    def empire_preview():
        require_csrf()
        if not g.superadmin:
            abort(403)
        body = request.get_json(silent=True) if request.is_json else request.form.to_dict()
        if not isinstance(body, dict):
            return json_error('Submit a valid race draft.', 422, 'validation')
        return empire_preview_response(body)

    @app.post('/admin/empiredrop/publish')
    @protected
    def empire_publish():
        require_csrf()
        if not g.superadmin:
            abort(403)
        body = request.get_json(silent=True) if request.is_json else request.form.to_dict()
        if not isinstance(body, dict):
            return json_error('Validate the race draft before publishing.', 422, 'validation')
        try:
            identifier = str(body.get('validation_token') or '')
            with auth_lock:
                preview = copy.deepcopy(empire_previews.get(identifier))
            if not preview or preview['expires'] <= time.time() or preview['user'] != g.user:
                raise Conflict('This validation expired or belongs to another session. Validate the draft again.')
            with config.credential_lock:
                current_token = runtime.empiredrop.configuration_token(g.admin)
                if (body.get('settings_token') != current_token or preview['settings_token'] != current_token
                        or preview['signature'] != runtime.empiredrop._signature(preview['options'])):
                    raise Conflict('The published race or connection changed. Validate the current draft again.')
                candidate = copy.deepcopy(g.admin)
                candidate['empiredrop_api'] = copy.deepcopy(preview['options'])
                candidate['empiredrop_race'] = copy.deepcopy(preview['calendar'])
                candidate['empiredrop_prizes'] = copy.deepcopy(preview['prizes'])
                stamp = int(time.time())
                candidate['updated_at'] = stamp
                period = empire_schedule(candidate)
                candidate['audit_log'].append(dict(ts_et=fmt_et(stamp), admin_user=g.user,
                    action='empiredrop_publish', detail=(preview['inspection']['provider_race']['race_slug']+' · '+
                        period['start_et']+' → '+period['end_et']+' · '+period['mode']+' · USD prize pool '+
                        prize_public(preview['prizes'])['formatted']+' · '+
                        ('10 placement rewards set' if preview['prizes']['rewards_minor'] else 'placement rewards not announced'))))
                candidate['audit_log'] = candidate['audit_log'][-250:]
                snapshot = runtime.empiredrop.verified_snapshot(preview['inspection'], candidate)
                runtime.commit(candidate, g.revision, reason='before-verified-empiredrop-publication', empire_snapshot=snapshot)
            with auth_lock:
                empire_previews.pop(identifier, None)
            state = runtime.empiredrop.private_status()
            return jsonify(ok=True, message='EmpireDrop race, dates, USD prizes and verified standings published together.',
                           state=state, settings_token=state['configuration_token'], release=RELEASE)
        except (ValueError, Conflict) as exc:
            return json_error(str(exc), 409 if isinstance(exc, Conflict) else 422,
                              'conflict' if isinstance(exc, Conflict) else 'validation')

    @app.get('/admin/empiredrop/status')
    @protected
    def empire_admin_status():
        """Protected provider diagnostics; a public request can never read names."""
        return jsonify(runtime.empiredrop.private_status(g.admin['site_settings']))

    @app.post('/admin/empiredrop/refresh')
    @protected
    def empire_admin_refresh():
        """Queue an independent worker check; do not claim success when queued."""
        require_csrf()
        if runtime.started:
            queued = runtime.empiredrop.request_refresh()
            message = ('EmpireDrop refresh requested; check status for the confirmed result.' if queued
                       else 'A refresh was requested recently; the 15-second limit is still active.')
        else:
            return json_error('The EmpireDrop worker is not running. Start the application with python wager_backend.py.', 503, 'worker_stopped')
        return admin_saved(message, 'empiredrop', 'empireRefresh')

    @app.post('/admin/empiredrop/test')
    @protected
    def empire_admin_test():
        """Compatibility read: submitted drafts are tested; no data is published."""
        require_csrf()
        if not g.superadmin:
            abort(403)
        body = request.get_json(silent=True) if request.is_json else request.form.to_dict()
        body = body if isinstance(body, dict) else {}
        if not any(k in body for k in ('race_link', 'race_slug', 'mode', 'start_et', 'end_et')):
            current = runtime.empiredrop.private_status()
            body = dict(race_link=current['configuration']['race_slug'], mode=current['schedule']['mode'],
                        start_et=current['schedule']['start_input'], end_et=current['schedule']['end_input'],
                        settings_token=current['configuration_token'])
        return empire_preview_response(body)

    @app.post('/admin/empiredrop/races')
    @protected
    def empire_admin_races():
        """List the partner's RUNNING races on an explicit admin request."""
        require_csrf()
        if not g.superadmin:
            abort(403)
        try:
            body = request.get_json(silent=True) if request.is_json else request.form.to_dict()
            period = empire_draft(body)[2] if isinstance(body, dict) and 'mode' in body else empire_schedule(g.admin)
            result = runtime.empiredrop.race_choices(period)
            return jsonify(ok=True,races=result)
        except (ProviderError, ValueError) as exc:
            return jsonify(ok=False,kind=getattr(exc, 'kind', 'validation'),message=str(exc)[:220]),422

    @app.post('/admin/empiredrop/schedule')
    @protected
    def empire_admin_schedule():
        require_csrf()
        if not g.superadmin:
            abort(403)
        return json_error('Use the combined race editor: validate the race link and dates, then publish them together. No settings changed.', 409, 'editor_updated')

    @app.post('/admin/empiredrop/keys')
    @protected
    def empire_admin_keys():
        """Update the server-side private file, never store credentials in admin JSON."""
        require_csrf()
        if not g.superadmin:
            abort(403)
        try:
            changed = config.replace_empiredrop_keys(request.form.get('empiredrop_public_key',''),
                                                     request.form.get('empiredrop_private_key',''))
            if changed:
                runtime.empiredrop.configuration_changed()
            return admin_saved('EmpireDrop credentials saved. A new provider check is queued.' if changed
                               else 'No new credential was entered; existing keys remain unchanged.',
                               'empiredrop', 'empireKeys')
        except (ValueError, OSError) as exc:
            return render_admin('empiredrop', errors={'empiredrop':'Credential update failed: ' +
                                ('Check that private settings are writable.' if isinstance(exc,OSError) else str(exc))}, status=422)

    @app.post('/admin/empiredrop/config')
    @protected
    def empire_admin_config():
        require_csrf()
        if not g.superadmin:
            abort(403)
        return json_error('Use the combined race editor: validate the race link and dates, then publish them together. No settings changed.', 409, 'editor_updated')

    @app.get("/admin/diagnostics")
    @protected
    def diagnostics():
        value = runtime.status()
        empire = runtime.empiredrop.private_status()
        safe = dict(diagnostics=value["diagnostics"], jobs=value["jobs"], freshness=value["freshness"],
                    history=value['history'], generated_at=int(time.time()),
                    empiredrop={key: empire.get(key) for key in (
                        'updated_at', 'changed_at', 'attempt_at', 'error', 'error_kind', 'http_status',
                        'next_action', 'next_check', 'checking', 'running', 'effective_interval',
                        'schedule', 'provider_race', 'observed_race', 'rows_limit', 'source_url',
                        'currency', 'source_currency', 'fx_note', 'next_period_policy', 'prize_pool')})
        return Response(json.dumps(safe, indent=2), mimetype="application/json",
                        headers={"Content-Disposition":"attachment; filename=redhunllef-diagnostics.json"})

    @app.get('/admin/health-report')
    @protected
    def health_report():
        # All fields are chosen by health_view. Never dump runtime/state objects.
        return jsonify(health_view(runtime, measurements, runtime.status()))

    def safe_backup():
        with runtime.lock:
            saved, current = runtime.shuffle, runtime.admin
            return dict(backup_version=4, generated_at=int(time.time()), site_settings=copy.deepcopy(current["site_settings"]),
                        shuffle_weekly=False,
                        overrides=copy.deepcopy(current["overrides"]), race_history=copy.deepcopy(current["race_history"]),
                        leaderboard_snapshots=dict(race_key=saved["key"], last_top15=copy.deepcopy(saved["rows"][:15]),
                                                   prev_top15=copy.deepcopy(saved.get("previous_top", [])), updated_at=saved["updated_at"]))

    @app.get("/admin/backup")
    @protected
    def backup():
        return Response(json.dumps(safe_backup(), indent=2), mimetype="application/json",
                        headers={"Content-Disposition":"attachment; filename=redhunllef-race-backup.json"})

    @app.get("/admin/recovery-backup")
    @protected
    def recovery_backup():
        """One consistent account, schedule, provider and inactive-archive checkpoint."""
        if not g.superadmin:
            abort(403)
        with runtime.lock, runtime.store.connection(transaction=True) as conn:
            value = copy.deepcopy(conn['admin'])
            saved = conn['live']['shuffle']
            value['leaderboard_snapshots'] = dict(race_key=saved['key'], last_top15=copy.deepcopy(saved['rows'][:15]),
                prev_top15=copy.deepcopy(saved.get('previous_top', [])), updated_at=saved['updated_at'])
            value['empiredrop_saved'] = copy.deepcopy(conn['live'].get('empiredrop'))
            value['weekly_history'] = copy.deepcopy(conn['live'].get('weekly_history'))
            value['retired_gameplay'] = copy.deepcopy(conn.get('retired_gameplay', {}))
            value['empiredrop_history'] = copy.deepcopy(conn.get('empiredrop_history', []))
            marker = export_marker(conn['admin'], value['leaderboard_snapshots'], value['empiredrop_saved'], int(time.time()))
            value['recovery_export'] = marker
            conn['checkpoint'] = marker
        return Response(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False), mimetype='application/json',
                        headers={'Content-Disposition':'attachment; filename=recovery.seed.json'})

    @app.post("/admin/recovery-preview")
    @protected
    def recovery_preview():
        require_csrf()
        if not g.superadmin: abort(403)
        try:
            upload = request.files.get('recovery')
            if not upload: raise ValueError('Choose a private recovery JSON file.')
            value, _ = upgrade_store(json.load(upload), config.site, {}, empire_defaults=config.empiredrop)
            if not value['users']: raise ValueError('The recovery file has no administrator accounts.')
            snapshot = value.get('leaderboard_snapshots') or {}
            review = dict(accounts=len(value['users']), overrides=len(value['overrides']),
                          history=len(value['race_history']), rows=len(snapshot.get('last_top15',[])),
                          start=fmt_et(value['site_settings']['start_time']), end=fmt_et(value['site_settings']['end_time']),
                          empire=bool(value.get('empiredrop_saved')))
            with runtime.store.connection() as conn:
                before = conn['admin']['users']
                review['comparison'] = dict(accounts_before=len(before),
                    accounts_added=sorted(set(value['users']) - set(before)),
                    accounts_removed=sorted(set(before) - set(value['users'])))
            return render_admin('settings', recovery_review=review)
        except (ValueError, RuntimeError, UnicodeDecodeError) as exc:
            return render_admin('settings', errors={'recovery':str(exc)}, status=422)

    @app.get("/admin/empiredrop/export.csv")
    @protected
    def export_empiredrop():
        state = runtime.empiredrop.private_status(g.admin["site_settings"])
        pool = state.get("prize_pool") or {}
        rewards = pool.get("rewards") if pool.get("rewards_configured") and pool.get("currency") == "USD" else {}
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(["position", "provider_rank", "username", "provider_id", "wager_usd", "place_reward_usd", "race_slug", "last_confirmed_et", "status"])
        slug = (state.get("provider_race") or {}).get("race_slug") or (state.get("configuration") or {}).get("race_slug") or ""
        confirmed = fmt_et(state.get("updated_at")) if state.get("updated_at") else "Unconfirmed"
        for row in state.get("rows", []):
            src_rank = row.get("source_rank", row.get("rank"))
            writer.writerow([
                row.get("rank", ""), src_rank, csv_text(row.get("username", "")),
                csv_text(row.get("provider_id", "")), row.get("wager", ""),
                rewards.get(str(src_rank), ""), csv_text(slug), confirmed, state.get("label", ""),
            ])
        return Response("\ufeff" + output.getvalue(), mimetype="text/csv",
                        headers={"Content-Disposition": "attachment; filename=redhunllef-empiredrop-standings.csv"})

    @app.post("/admin/discord/post")
    @protected
    def post_discord_recap():
        require_csrf()
        if not config.discord_webhook_url:
            return json_error("Set DISCORD_WEBHOOK_URL in environment variables to enable Discord announcements.", 422, "configuration")
        provider = request.form.get("provider", "shuffle")
        public = runtime.public()
        try:
            if provider == "empiredrop":
                ed = public["empiredrop"]
                top = ed.get("rows", [])[:5]
                lines = [f"**#{r.get('source_rank', r['rank'])}** `{r['username']}` — **{r['wager']}**" for r in top] or ["No confirmed wagers yet."]
                runtime.providers.discord_webhook(
                    config.discord_webhook_url,
                    "EmpireDrop Wager Race Update · Code Red",
                    "\n".join(lines),
                    fields=[
                        ("Prize Pool", ed.get("prize_pool", {}).get("formatted", "Not announced"), True),
                        ("Window (ET)", f"{ed['schedule']['start_et']} → {ed['schedule']['end_et']}", False),
                    ],
                )
            else:
                top = public.get("rows", [])[:5]
                lines = [f"**#{r['rank']}** `{r['username']}` — **{r['wager']}**" for r in top] or ["No confirmed wagers yet."]
                runtime.providers.discord_webhook(
                    config.discord_webhook_url,
                    "Shuffle Wager Race Update · Code Red",
                    "\n".join(lines),
                    fields=[
                        ("Prize Pool", public["site"].get("total_prize", "—"), True),
                        ("Window (ET)", f"{public['site']['start_et']} → {public['site']['end_et']}", False),
                    ],
                )
            return admin_saved("Posted formatted standings update to Discord.", "settings", "configurationDetails")
        except ProviderError as exc:
            return render_admin("settings", errors={"form": str(exc)}, status=422)

    @app.get("/admin/export.csv")
    @protected
    def export():
        value = runtime.status()
        rows = filtered(value["rows"], value["edits"], request.args)
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(["rank", "username", "weighted_wager", "original_weighted_wager", "raw_wager", "prize", "source", "last_source_update_et", "data_state"])
        for row in rows:
            writer.writerow([row["rank"] or "", csv_text(row["username"]), row["weighted_wager"], row["original_weighted_wager"],
                             row["raw_wager"], value["site"]["prizes"].get(str(row["rank"]), ""), row["source"],
                             fmt_et(value["freshness"]["updated_at"]), value["freshness"]["state"]])
        return Response("\ufeff" + output.getvalue(), mimetype="text/csv",
                        headers={"Content-Disposition":"attachment; filename=redhunllef-" + value["freshness"]["state"] + ".csv"})

    def validate_backup(upload):
        try:
            value = json.load(upload)
        except (ValueError, UnicodeDecodeError):
            raise ValueError("Choose a valid JSON backup.") from None
        if not isinstance(value, dict) or value.get("backup_version") not in {1, 2, 3, 4}:
            raise ValueError("This backup version is not supported.")
        if not isinstance(value.get("site_settings"), dict):
            raise ValueError("The backup has no valid race settings.")
        site = canonical_site(value["site_settings"], config.site)
        if validate_site(site):
            raise ValueError("The backup contains invalid dates, prizes, or links.")
        overrides = clean_overrides(value.get("overrides", {}))
        snapshots = clean_snapshots(value.get("leaderboard_snapshots", {}), race_key(site))
        history = value.get("race_history", [])
        if not isinstance(history, list):
            raise ValueError("Race history must be a list.")
        for entry in history:
            if not isinstance(entry, dict) or not isinstance(entry.get("site_settings"), dict):
                raise ValueError("An archived race is invalid.")
            old_site = canonical_site(entry["site_settings"], config.site)
            if validate_site(old_site):
                raise ValueError("An archived race has invalid settings.")
            clean_overrides(entry.get("overrides", {}))
            clean_snapshots(entry.get("leaderboard_snapshots", {}), race_key(old_site))
        weekly = value.get('shuffle_weekly', False)
        if type(weekly) is not bool:
            raise ValueError('The backup has an invalid weekly recurrence setting.')
        return dict(site_settings=site, overrides=overrides, leaderboard_snapshots=snapshots,
                    race_history=history, shuffle_weekly=False)

    @app.post("/admin/action")
    @protected
    def action():
        require_csrf()
        action_name, tab = request.form.get("action"), request.form.get("tab", "overview")
        if action_name == "refresh":
            name = request.form.get("service") or None
            if name not in {None, "shuffle", "kick"}:
                abort(400)
            receipt = runtime.request_refresh(name)
            LOG.info("REFRESH Check requested for %s; provider retry delays still apply.", name or "Shuffle and Kick")
            if wants_json():
                return jsonify(ok=True, message="Refresh queued. Its progress and result appear below.",
                               **receipt, jobs=runtime.job_status()), 202
            flash("Check requested. Results update automatically.")
            return redirect(url_for("login", tab=tab), 303)
        try:
            expected = int(request.form.get("revision", "0"))
            if expected != g.revision:
                raise Conflict("Another administrator changed saved settings. Reload and review your edits.")
            candidate, snapshot, reason, detail = copy.deepcopy(g.admin), None, None, "Changes saved."
            if action_name == "save_race":
                site = copy.deepcopy(candidate["site_settings"])
                site.update({k: request.form.get(k, "").strip() for k in (*TEXT_LIMITS, *URL_FIELDS, "kick_channel_slug")})
                errors = {}
                for key in ("start", "end"):
                    try:
                        site[key + "_time"] = eastern_epoch(request.form.get(key + "_et"))
                    except ValueError as exc:
                        errors[key + "_et"] = str(exc)
                site["prizes"] = {str(n): request.form.get("prize_" + str(n), "") for n in range(1, 16)}
                errors.update(validate_site(site))
                if errors:
                    return render_admin("race", dict(request.form), errors, status=422)
                site["prizes"] = {k: str(money_input(v)) for k, v in site["prizes"].items()}
                changed_race = race_key(site) != race_key(candidate["site_settings"])
                review = changes(candidate["site_settings"], site)
                expected_review = dict(user=g.user, revision=expected, site=site)
                try:
                    confirmed = request.form.get("confirm_race") == "yes" and review_signer.loads(request.form.get("review_token", ""), max_age=900) == expected_review
                except BadSignature:
                    confirmed = False
                if review and not confirmed:
                    return render_admin("race", dict(request.form), confirm_race=True, change_review=review,
                                        review_token=review_signer.dumps(expected_review))
                if changed_race:
                    old = safe_backup()
                    if candidate["site_settings"]["start_time"]:
                        candidate["race_history"].append({k: old[k] for k in ("site_settings", "overrides", "leaderboard_snapshots")} | {"archived_at":int(time.time())})
                    candidate["overrides"], reason = {}, "before-race-change"
                candidate["site_settings"] = site
                # Every published period is fixed, including Tuesday weeks.
                # Only an explicit reviewed save may select another period.
                candidate['shuffle_weekly'] = False
                snapshot = empty(site) if changed_race else calculate(runtime.shuffle, candidate, config)
                detail = "Race published. A fresh check is queued for the saved dates; watch its progress below."
            elif action_name == "override":
                name, amount = request.form.get("username", "").strip(), request.form.get("amount", "").strip()
                if not name or len(name) > 64:
                    raise ValueError("Enter the exact full username, up to 64 characters.")
                if amount:
                    candidate["overrides"][name] = str(money_input(amount))
                else:
                    candidate["overrides"].pop(name, None)
                snapshot = calculate(runtime.shuffle, candidate, config)
                detail = f"Override saved for {name}: {money(candidate['overrides'][name])}." if amount else f"Override removed for {name}; source weighting restored."
            elif action_name in {"add_account", "remove_account", "reset_password", "password"}:
                if action_name != "password" and not g.superadmin:
                    abort(403)
                name = request.form.get("username", "").strip() if action_name != "password" else g.user
                canonical, record = account(candidate["users"], name)
                if action_name == "remove_account":
                    if not canonical or canonical.casefold() == candidate.get("superadmin", config.superadmin).casefold():
                        raise ValueError("The protected Superadmin account cannot be removed.")
                    del candidate["users"][canonical]
                    reason = "before-account-removal"
                else:
                    password = request.form.get("new_password", "")
                    if not 12 <= len(password) <= 256 or password != request.form.get("confirm_password"):
                        raise ValueError("Use matching passwords with 12–256 characters.")
                    if action_name == "add_account":
                        if canonical or not re.fullmatch(r"[A-Za-z0-9_]{3,32}", name):
                            raise ValueError("Choose an unused username with 3–32 letters, numbers, or underscores.")
                        canonical, record = name, dict(auth_version=0, created_at=int(time.time()))
                    elif not record:
                        raise ValueError("That account does not exist.")
                    if action_name == "password" and not check_password_hash(record["pw_hash"], request.form.get("current_password", "")[:256]):
                        raise ValueError("The current password is incorrect.")
                    record.update(pw_hash=generate_password_hash(password), auth_version=record.get("auth_version", 1) + 1)
                    candidate["users"][canonical] = record
                    reason = "before-password-change" if action_name != "add_account" else None
                detail = f"Account updated: {name}. Removed or reset accounts lose their previous sessions."
            elif action_name == "preview_restore":
                upload = request.files.get("backup")
                if not upload:
                    raise ValueError("Choose a backup file.")
                value = validate_backup(upload)
                identifier = secrets.token_urlsafe(32)
                with auth_lock:
                    for key in list(previews):
                        if previews[key]["expires"] < time.time():
                            del previews[key]
                    if len(previews) >= 20:
                        raise ValueError("Too many pending restores. Wait ten minutes and try again.")
                    previews[identifier] = dict(value=value, user=g.user, expires=time.time()+600, revision=expected)
                return render_admin("settings", restore=dict(token=identifier, start=fmt_et(value["site_settings"]["start_time"]),
                                    end=fmt_et(value["site_settings"]["end_time"]), rows=len(value["leaderboard_snapshots"]["last_top15"]),
                                    overrides=len(value["overrides"]), history=len(value["race_history"]),
                                    changes=changes(g.admin["site_settings"], value["site_settings"])))
            elif action_name == "restore":
                with auth_lock:
                    preview = previews.get(request.form.get("restore_token"))
                    if not preview or preview["expires"] < time.time() or preview["user"] != g.user or preview["revision"] != expected:
                        raise ValueError("Restore preview expired or settings changed. Review the backup again.")
                    value = copy.deepcopy(preview["value"])
                candidate.update({k: value[k] for k in ("site_settings", "overrides", "race_history", "shuffle_weekly")})
                saved = value["leaderboard_snapshots"]
                snapshot = empty(candidate["site_settings"])
                snapshot.update(rows=saved["last_top15"], previous_top=saved["prev_top15"], updated_at=saved["updated_at"] or 0,
                                count=len(saved["last_top15"]), snapshot_only=bool(saved["last_top15"]),
                                source=[dict(username=r["username"], weighted=r["original_weighted_wager"], raw=r["raw_wager"], row_count=r["row_count"]) for r in saved["last_top15"]])
                reason, detail = "before-restore", "Backup restored. Accounts preserved; a private recovery copy was saved."
            elif action_name in {"ban_ip", "unban_ip"}:
                ip = str(ipaddress.ip_address(request.form.get("ip", "")))
                if action_name == "ban_ip" and ip == g.client_ip:
                    raise ValueError("You cannot block the address you are using.")
                candidate["banned_ips"] = sorted(set(candidate["banned_ips"]) | {ip}) if action_name == "ban_ip" else [x for x in candidate["banned_ips"] if x != ip]
            elif action_name == "clear_audit":
                if not g.superadmin:
                    abort(403)
                candidate["audit_log"], reason = [], "before-clearing-audit"
            elif action_name == "clear_access":
                with auth_lock:
                    access_log.clear()
            else:
                raise ValueError("This action is not supported.")
            candidate["updated_at"] = int(time.time())
            candidate["audit_log"].append(dict(ts_et=fmt_et(candidate["updated_at"]), admin_user=g.user, action=action_name, detail=detail))
            candidate["audit_log"] = candidate["audit_log"][-250:]
            runtime.commit(candidate, expected, snapshot=snapshot, reason=reason)
            if action_name in {"password", "reset_password"}:
                _, current = account(candidate["users"], g.user)
                session["auth_version"] = current["auth_version"]
            if action_name in {"save_race", "restore"}:
                runtime.request_refresh()
                LOG.info("RACE Published revision %s: %s -> %s; fresh provider checks queued.", runtime.revision,
                         fmt_et(candidate["site_settings"]["start_time"]), fmt_et(candidate["site_settings"]["end_time"]))
            LOG.info("ADMIN %s completed.", action_name)
            if action_name == 'save_race':
                detail = f"Race saved: {candidate['site_settings']['race_title']}. {fmt_et(site['start_time'])} → {fmt_et(site['end_time'])}. Fresh source check queued."
            target = {'save_race':'raceForm', 'override':'override', 'password':'accountSecurity',
                      'add_account':'accounts', 'remove_account':'accounts', 'reset_password':'accounts',
                      'restore':'backups'}.get(action_name, 'accessControls')
            return admin_saved(detail, tab if tab in TABS else 'overview', target)
        except (ValueError, Conflict) as exc:
            return render_admin(tab, dict(request.form) if tab == "race" else None,
                                errors={"form":str(exc)}, status=409 if isinstance(exc, Conflict) else 422)

    return app


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        from release_check import check_release
        checked = check_release(strict='--check' in sys.argv)
        if not checked['ok']:
            raise RuntimeError('Release check failed: '+'; '.join(checked['problems']))
        for warning in checked['warnings']:
            LOG.warning('RELEASE %s', warning)
        if '--check' in sys.argv:
            LOG.info('RELEASE Checked %s Python modules and %s templates. No accounts or game state changed.', checked['python_modules'], checked['templates'])
            return 0
        if '--reset-password' in sys.argv:
            import getpass
            cfg = Config()
            from storage import Store
            st = Store(cfg)
            try:
                pw = getpass.getpass(f"Enter new password for Superadmin ({cfg.superadmin}, min 12 chars): ")
                confirm = getpass.getpass("Confirm new password: ")
                if pw != confirm or len(pw) < 12:
                    raise ValueError("Passwords must match and be at least 12 characters.")
                account_name = st.reset_superadmin_password(pw)
                LOG.info("ACCOUNTS Password reset for %s. A pre-change recovery backup was saved.", account_name)
                return 0
            finally:
                st.close()
        app = create_app()
        config, runtime = app.extensions["settings"], app.extensions["runtime"]
        from waitress import create_server
        options = dict(host="0.0.0.0", port=config.port, threads=6, ident="RedHunllef", expose_tracebacks=False,
                       max_request_body_size=64*1024*1024, channel_timeout=60, clear_untrusted_proxy_headers=True)
        if config.proxy:
            # App Platform is the only trusted ingress. Do not enable this on
            # a directly exposed host. Waitress applies proxy interpretation once.
            options.update(trusted_proxy="*", trusted_proxy_count=1,
                           trusted_proxy_headers={"x-forwarded-proto", "x-forwarded-for"})
        server = create_server(app, **options)
        LOG.info("START RedHunllef %s listening on 0.0.0.0:%s; storage=%s.", RELEASE, config.port, "local JSON")
        LOG.info('HEALTH /healthz checks the process; /readyz checks local reads and writes. Provider delays appear separately in Admin Overview.')
        LOG.info("SITE Two leaderboard providers with independent updates and administration.")
        if not runtime.store.pg:
            LOG.info("STORAGE Local file ready; no external database is required.")
            if config.production:
                LOG.warning("STORAGE On App Platform, local changes are lost on redeploy/container replacement. Download the private recovery file from Settings after important changes.")
        for key, details in config.diagnostics().items():
            LOG.info("CONFIG %s: %s (%s).", key, "configured" if details["configured"] else "missing", details["source"])
        LOG.info("RACE Saved window: %s → %s. State=%s.", fmt_et(runtime.admin["site_settings"]["start_time"]),
                 fmt_et(runtime.admin["site_settings"]["end_time"]), phase(runtime.admin["site_settings"]))
        def shutdown(*_):
            raise KeyboardInterrupt
        signal.signal(signal.SIGTERM, shutdown)
        runtime.start()
        try:
            server.run()
        finally:
            runtime.stop()
            server.close()
            runtime.store.close()
        return 0
    except KeyboardInterrupt:
        return 0
    except (StoreError, ValueError, RuntimeError) as exc:
        LOG.error("STARTUP %s", str(exc))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
