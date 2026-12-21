"""Dynamic opaque-box test fixtures for 漫港 MangaHK E2E tests.

All catalog/commerce discovery happens strictly via public HTTP API contracts.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any, Optional

from tests.e2e.http_client import ApiClient, extract_error_text, extract_field, extract_list


def _is_adult_class(coiao_class: Any) -> bool:
    val = str(coiao_class or "").upper()
    return "CLASS_II" in val or "18" in val


def _is_truthy(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return val != 0
    if isinstance(val, str):
        return val.strip().lower() in {"1", "true", "yes"}
    return False


def register_fresh_user(
    base_url: str,
    *,
    device_name: str = "Web-Chrome-1",
    verify_adult: bool = False,
    password: str = "MangaHK!Pass2026",
    auth_mode: str = "bearer",
    display_name: Optional[str] = None,
) -> tuple[ApiClient, dict[str, Any], dict[str, str]]:
    """Register a brand-new isolated user and return (client, auth_payload, credentials)."""
    uid = uuid.uuid4().hex[:12]
    email = f"e2e_{uid}@mangahk.test"
    name = display_name or f"HKReader_{uid[:6]}"
    creds = {
        "email": email,
        "password": password,
        "display_name": name,
        "device_name": device_name,
    }
    client = ApiClient(base_url, auth_mode=auth_mode)
    resp = client.post("/api/auth/register", json_body=creds)
    if resp.status_code not in (200, 201):
        raise AssertionError(
            f"register_fresh_user failed ({resp.status_code}): {extract_error_text(resp)}"
        )
    payload = resp.json()
    if not isinstance(payload, dict):
        raise AssertionError(f"Expected JSON dict from register, got: {resp.text[:200]}")

    token = extract_field(payload, "token", "access_token")
    if auth_mode == "bearer":
        if not token:
            raise AssertionError(f"Register response missing bearer token: {payload}")
        client.set_bearer(str(token))

    if verify_adult:
        v_resp = client.post(
            "/api/auth/verify-adult",
            json_body={"confirm_age_18": True, "coiao_warning_accepted": True},
        )
        if v_resp.status_code != 200:
            raise AssertionError(
                f"verify_adult failed ({v_resp.status_code}): {extract_error_text(v_resp)}"
            )

    return client, payload, creds


@dataclass
class CatalogDiscovery:
    """Dynamically discovered catalog entities for opaque-box E2E tests."""

    all_series: list[dict[str, Any]] = field(default_factory=list)
    series_details: dict[str, dict[str, Any]] = field(default_factory=dict)
    safe_series: Optional[dict[str, Any]] = None
    adult_series: Optional[dict[str, Any]] = None
    free_preview_chapter: Optional[dict[str, Any]] = None
    adult_free_preview_chapter: Optional[dict[str, Any]] = None
    paid_back_catalog_chapter: Optional[dict[str, Any]] = None
    paid_new_release_chapter: Optional[dict[str, Any]] = None
    paid_chapter_any: Optional[dict[str, Any]] = None
    paid_volume: Optional[dict[str, Any]] = None
    paid_volume_chapters: list[dict[str, Any]] = field(default_factory=list)


def _normalize_chapter(ch: dict[str, Any], series_summary: dict[str, Any]) -> dict[str, Any]:
    norm = dict(ch)
    norm["id"] = extract_field(ch, "id", "chapter_id")
    norm["series_id"] = extract_field(ch, "series_id") or extract_field(
        series_summary, "id", "series_id"
    )
    norm["series_slug"] = extract_field(ch, "series_slug") or extract_field(
        series_summary, "slug", "series_slug"
    )
    norm["coiao_class"] = extract_field(ch, "coiao_class", "age_rating") or extract_field(
        series_summary, "coiao_class", "age_rating"
    )
    norm["is_free_preview"] = _is_truthy(
        extract_field(ch, "is_free_preview", "is_free", default=False)
    )
    norm["is_back_catalog"] = _is_truthy(
        extract_field(ch, "is_back_catalog", "back_catalog", default=False)
    )
    norm["coin_price"] = int(extract_field(ch, "coin_price", "price_coins", default=0) or 0)
    norm["volume_id"] = extract_field(ch, "volume_id")
    return norm


def discover_catalog(base_url: str) -> CatalogDiscovery:
    """Discover seeded series, chapters, volumes, and COIAO classes via public API."""
    client = ApiClient(base_url, auth_mode="none")
    resp = client.get("/api/catalog/series")
    if resp.status_code != 200:
        raise AssertionError(
            f"GET /api/catalog/series failed ({resp.status_code}): {extract_error_text(resp)}"
        )
    series_list = extract_list(resp.json(), "items", "series", "results")
    if not series_list:
        raise AssertionError("Catalog returned 0 series; expected seeded MangaHK catalog.")

    disc = CatalogDiscovery(all_series=series_list)

    for s in series_list:
        slug = extract_field(s, "slug", "series_slug")
        if not slug:
            continue
        detail_resp = client.get(f"/api/catalog/series/{slug}")
        if detail_resp.status_code != 200:
            continue
        detail = detail_resp.json()
        if not isinstance(detail, dict):
            continue
        disc.series_details[str(slug)] = detail

        s_obj = detail.get("series") if isinstance(detail.get("series"), dict) else s
        coiao = extract_field(s_obj, "coiao_class", "age_rating")
        is_adult = _is_adult_class(coiao)

        if is_adult and disc.adult_series is None:
            disc.adult_series = detail
        elif not is_adult and disc.safe_series is None:
            disc.safe_series = detail

        chapters = [
            _normalize_chapter(c, s_obj)
            for c in extract_list(detail, "chapters")
            if isinstance(c, dict)
        ]
        volumes = [v for v in extract_list(detail, "volumes") if isinstance(v, dict)]

        for ch in chapters:
            is_free = ch["is_free_preview"] or ch["coin_price"] == 0
            if is_adult:
                if is_free and disc.adult_free_preview_chapter is None:
                    disc.adult_free_preview_chapter = ch
            else:
                if is_free and disc.free_preview_chapter is None:
                    disc.free_preview_chapter = ch
                if not is_free:
                    if disc.paid_chapter_any is None:
                        disc.paid_chapter_any = ch
                    if ch["is_back_catalog"] and disc.paid_back_catalog_chapter is None:
                        disc.paid_back_catalog_chapter = ch
                    if not ch["is_back_catalog"] and disc.paid_new_release_chapter is None:
                        disc.paid_new_release_chapter = ch

        # Fallback: if no paid chapters on safe series, consider paid chapters on adult series too
        if disc.paid_chapter_any is None:
            for ch in chapters:
                if not (ch["is_free_preview"] or ch["coin_price"] == 0):
                    disc.paid_chapter_any = ch
                    break

        if not is_adult and disc.paid_volume is None and volumes:
            for vol in volumes:
                vol_id = extract_field(vol, "id", "volume_id")
                vol_price = int(
                    extract_field(vol, "coin_price", "price_coins", "price_hkd", default=0) or 0
                )
                vol_chs = [c for c in chapters if c.get("volume_id") == vol_id]
                if vol_id is not None and (vol_price > 0 or any(not c["is_free_preview"] for c in vol_chs)):
                    norm_vol = dict(vol)
                    norm_vol["id"] = vol_id
                    norm_vol["series_slug"] = slug
                    norm_vol["series_id"] = extract_field(s_obj, "id", "series_id")
                    disc.paid_volume = norm_vol
                    disc.paid_volume_chapters = vol_chs
                    break

    return disc


@dataclass
class CommerceDiscovery:
    """Dynamically discovered HKD coin packs and Monthly Pass plan."""

    raw: dict[str, Any] = field(default_factory=dict)
    coin_packs: list[dict[str, Any]] = field(default_factory=list)
    cheapest_coin_pack: Optional[dict[str, Any]] = None
    largest_coin_pack: Optional[dict[str, Any]] = None
    monthly_pass: Optional[dict[str, Any]] = None
    monthly_pass_id: Optional[str] = None


def discover_commerce(base_url: str) -> CommerceDiscovery:
    """Discover HKD coin packs and Monthly Pass plan via GET /api/commerce/packages."""
    client = ApiClient(base_url, auth_mode="none")
    resp = client.get("/api/commerce/packages")
    if resp.status_code != 200:
        raise AssertionError(
            f"GET /api/commerce/packages failed ({resp.status_code}): {extract_error_text(resp)}"
        )
    payload = resp.json()
    if not isinstance(payload, dict):
        raise AssertionError(f"Expected JSON dict from /api/commerce/packages, got: {resp.text[:200]}")

    packs = extract_list(payload, "coin_packs", "packs", "coins")
    norm_packs: list[dict[str, Any]] = []
    for p in packs:
        if not isinstance(p, dict):
            continue
        item = dict(p)
        item["id"] = extract_field(p, "id", "pack_id", "item_id", "code")
        item["price_hkd"] = float(extract_field(p, "price_hkd", "hkd", "price", default=0) or 0)
        item["coins"] = int(extract_field(p, "coins", "coin_amount", "base_coins", default=0) or 0)
        item["bonus_coins"] = int(extract_field(p, "bonus_coins", "bonus", default=0) or 0)
        item["total_coins"] = int(
            extract_field(p, "total_coins", default=item["coins"] + item["bonus_coins"])
            or (item["coins"] + item["bonus_coins"])
        )
        norm_packs.append(item)

    norm_packs.sort(key=lambda x: x["price_hkd"])

    mp = payload.get("monthly_pass") or payload.get("subscription_plan") or payload.get("pass")
    if isinstance(mp, list) and mp:
        mp = mp[0]
    mp_id: Optional[str] = None
    if isinstance(mp, dict):
        raw_id = extract_field(mp, "id", "plan_id", "item_id", "code")
        mp_id = str(raw_id) if raw_id is not None else "monthly_pass"

    return CommerceDiscovery(
        raw=payload,
        coin_packs=norm_packs,
        cheapest_coin_pack=norm_packs[0] if norm_packs else None,
        largest_coin_pack=norm_packs[-1] if norm_packs else None,
        monthly_pass=mp if isinstance(mp, dict) else None,
        monthly_pass_id=mp_id,
    )
