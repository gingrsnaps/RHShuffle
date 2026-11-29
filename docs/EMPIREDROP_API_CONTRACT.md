# EmpireDrop official API v2.0.1 — implementation notes

Based on `docs/empiredrop-openapi.yaml`, the original user-supplied official v2.0.1 schema from November 11, 2026. This is the spec that defines actual endpoint paths and payloads.

* Running partner races: `GET https://api.empiredrop.com/api/v1/affiliate-partner/races`; response has `races[]` but no rankings; scheduled and finished races are not listed.
* Selected race: `GET https://api.empiredrop.com/api/v1/affiliate-partner/races/{slug}`; response has `race` and `ranking[]`.
* Headers: `X-Public-Key`, `X-Private-Key`. Server-only, HTTPS only, redirects disabled, 4 MB maximum response.
* The race's `type` must be `WAGER` and `engine` must be `RANKING`. Deposits and raffle tickets do not count as wagers.
* Each `ranking[]` entry has `rank`, `total`, `unit`, and `user.{hash_id,name}`. `total` is in minor currency units; divide by 100 for EUR/USD displayed amounts.
* `race.start_date`, `race.end_date` are the actual provider window. If they do not match the local EmpireDrop window, do not show those results under the wrong dates. End-date last second-of-hour tolerance permitted.
* Player `user.name` may already be anonymized. Do not invent a full username for admins.
* Respect `race.cache_duration`; at least 90 seconds between normal checks, with provider cache as lower bound when available.
* The referral code `red` is the affiliate signup link; this API is scoped by partner credentials, not an invented `referralCode` per-row field.
* API payload is validated and normalized using only a full race snapshot; failures preserve the previous confirmed snapshot.

The documented deprecated `/api/v1/race/affiliates/{publicKey}` endpoint IS supported as the default compatibility path when no slug is saved. It takes the explicitly saved UTC `start_timestamp`/`end_timestamp` and authenticates with `X-Private-Key` while the public key is in the path. This restores independently selectable monthly dates; the endpoint may later be retired by EmpireDrop. Switching to the modern slug API requires a selected matching race.

**USD display:** race amounts reported as EUR are converted using a dated EUR→USD reference rate provided by `https://api.frankfurter.dev/v2/rate/eur/usd`. The backend caches rates, records the original currency and reference rate, and never treats EUR as USD without conversion. Both public and private leaderboards display USD. No affiliate credentials go to Frankfurter.
