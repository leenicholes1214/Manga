"""Complete 20-table SQLite relational schema for 漫港 MangaHK."""

from __future__ import annotations

from pathlib import Path

from backend.app.db.connection import db_session, resolve_db_path

SCHEMA_TABLES: tuple[str, ...] = (
    "users",
    "devices",
    "user_sessions",
    "publishers",
    "series",
    "volumes",
    "chapters",
    "pages",
    "coin_wallets",
    "coin_transactions",
    "orders",
    "payment_events",
    "entitlements",
    "subscriptions",
    "rental_tickets",
    "reading_progress",
    "bookmarks",
    "favorites",
    "ratings",
    "comments",
)

SCHEMA_SQL = """
-- 1. USERS (M1 auth, M2 COIAO gate & community, M4 preferences)
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    display_name TEXT NOT NULL,
    locale TEXT NOT NULL DEFAULT 'zh-HK' CHECK (locale IN ('zh-HK', 'en')),
    is_adult_verified INTEGER NOT NULL DEFAULT 0 CHECK (is_adult_verified IN (0, 1)),
    coiao_warning_accepted INTEGER NOT NULL DEFAULT 0 CHECK (coiao_warning_accepted IN (0, 1)),
    adult_verified_at TEXT,
    mtr_safe_mode INTEGER NOT NULL DEFAULT 0 CHECK (mtr_safe_mode IN (0, 1)),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- 2. DEVICES (M1 max 3 active devices per user)
CREATE TABLE IF NOT EXISTS devices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    device_name TEXT NOT NULL,
    device_fingerprint TEXT NOT NULL,
    user_agent TEXT NOT NULL DEFAULT '',
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    last_seen_at TEXT NOT NULL,
    created_at TEXT NOT NULL,
    revoked_at TEXT,
    UNIQUE(user_id, device_fingerprint)
);
CREATE INDEX IF NOT EXISTS idx_devices_user_active ON devices(user_id, is_active);

-- 3. USER SESSIONS (M1 hashed bearer/cookie tokens bound to user + device)
CREATE TABLE IF NOT EXISTS user_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    device_id INTEGER NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL UNIQUE,
    expires_at TEXT NOT NULL,
    revoked_at TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sessions_token_hash ON user_sessions(token_hash);
CREATE INDEX IF NOT EXISTS idx_sessions_device ON user_sessions(device_id);

-- 4. PUBLISHERS (M1 seed, M2 official license card & pluggable feed metadata, M3 creator revenue share)
CREATE TABLE IF NOT EXISTS publishers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    name_zh_hk TEXT NOT NULL,
    name_en TEXT NOT NULL,
    name_ja TEXT NOT NULL,
    territory TEXT NOT NULL DEFAULT 'HK,MO',
    license_prefix TEXT NOT NULL,
    copyright_template TEXT NOT NULL,
    website_url TEXT NOT NULL DEFAULT '',
    feed_endpoint TEXT NOT NULL DEFAULT '',
    creator_revenue_share_pct INTEGER NOT NULL DEFAULT 70 CHECK (creator_revenue_share_pct BETWEEN 0 AND 100),
    created_at TEXT NOT NULL
);

-- 5. SERIES (M1 seed, M2 catalog/search/COIAO, M4 storefront)
-- NOTE: CHECK constraint strictly excludes CLASS_III (Obscene) per HK COIAO Cap. 390!
CREATE TABLE IF NOT EXISTS series (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    publisher_id INTEGER NOT NULL REFERENCES publishers(id),
    title_zh_hk TEXT NOT NULL,
    title_en TEXT NOT NULL,
    title_ja TEXT NOT NULL,
    author_zh_hk TEXT NOT NULL,
    author_en TEXT NOT NULL,
    author_ja TEXT NOT NULL,
    synopsis_zh_hk TEXT NOT NULL,
    synopsis_en TEXT NOT NULL,
    genres_zh_hk TEXT NOT NULL DEFAULT '[]',
    genres_en TEXT NOT NULL DEFAULT '[]',
    demographic TEXT NOT NULL CHECK (demographic IN ('SHONEN', 'SEINEN', 'SHOJO', 'JOSEI')),
    status TEXT NOT NULL CHECK (status IN ('ONGOING', 'COMPLETED', 'HIATUS')),
    coiao_class TEXT NOT NULL CHECK (coiao_class IN ('CLASS_I', 'CLASS_15', 'CLASS_II_18')),
    reading_direction TEXT NOT NULL DEFAULT 'RTL' CHECK (reading_direction IN ('RTL', 'LTR', 'VERTICAL')),
    cover_path TEXT NOT NULL,
    cover_safe_path TEXT NOT NULL,
    license_id TEXT NOT NULL UNIQUE,
    territory TEXT NOT NULL DEFAULT 'HK,MO',
    copyright_notice TEXT NOT NULL,
    simulpub_day TEXT CHECK (simulpub_day IN ('MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT', 'SUN') OR simulpub_day IS NULL),
    simulpub_time_hkt TEXT,
    is_trending INTEGER NOT NULL DEFAULT 0 CHECK (is_trending IN (0, 1)),
    is_editor_pick INTEGER NOT NULL DEFAULT 0 CHECK (is_editor_pick IN (0, 1)),
    is_new_release INTEGER NOT NULL DEFAULT 0 CHECK (is_new_release IN (0, 1)),
    popularity_score INTEGER NOT NULL DEFAULT 100,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_series_slug ON series(slug);
CREATE INDEX IF NOT EXISTS idx_series_publisher ON series(publisher_id);
CREATE INDEX IF NOT EXISTS idx_series_coiao ON series(coiao_class);

-- 6. VOLUMES (M1 seed, M2 catalog, M3 volume purchase)
CREATE TABLE IF NOT EXISTS volumes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    series_id INTEGER NOT NULL REFERENCES series(id) ON DELETE CASCADE,
    volume_number INTEGER NOT NULL,
    title_zh_hk TEXT NOT NULL,
    title_en TEXT NOT NULL,
    isbn_hk TEXT NOT NULL DEFAULT '',
    price_coins INTEGER NOT NULL DEFAULT 280 CHECK (price_coins >= 0),
    price_hkd_cents INTEGER NOT NULL DEFAULT 3800 CHECK (price_hkd_cents >= 0),
    cover_path TEXT NOT NULL DEFAULT '',
    is_back_catalog INTEGER NOT NULL DEFAULT 0 CHECK (is_back_catalog IN (0, 1)),
    published_at TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(series_id, volume_number)
);
CREATE INDEX IF NOT EXISTS idx_volumes_series ON volumes(series_id);

-- 7. CHAPTERS (M1 seed, M2 reader manifest & catalog, M3 unlock/rental/pass)
CREATE TABLE IF NOT EXISTS chapters (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    series_id INTEGER NOT NULL REFERENCES series(id) ON DELETE CASCADE,
    volume_id INTEGER REFERENCES volumes(id) ON DELETE SET NULL,
    chapter_number INTEGER NOT NULL,
    title_zh_hk TEXT NOT NULL,
    title_en TEXT NOT NULL,
    title_ja TEXT NOT NULL DEFAULT '',
    is_free_preview INTEGER NOT NULL DEFAULT 0 CHECK (is_free_preview IN (0, 1)),
    is_back_catalog INTEGER NOT NULL DEFAULT 0 CHECK (is_back_catalog IN (0, 1)),
    wait_for_free_eligible INTEGER NOT NULL DEFAULT 0 CHECK (wait_for_free_eligible IN (0, 1)),
    price_coins INTEGER NOT NULL DEFAULT 50 CHECK (price_coins >= 0),
    price_hkd_cents INTEGER NOT NULL DEFAULT 600 CHECK (price_hkd_cents >= 0),
    page_count INTEGER NOT NULL DEFAULT 0 CHECK (page_count >= 0),
    published_at TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(series_id, chapter_number)
);
CREATE INDEX IF NOT EXISTS idx_chapters_series ON chapters(series_id, chapter_number);
CREATE INDEX IF NOT EXISTS idx_chapters_volume ON chapters(volume_id);

-- 8. PAGES (M1 media generator registers pages here, M2 DRM-lite reader serves scrambled pages)
CREATE TABLE IF NOT EXISTS pages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chapter_id INTEGER NOT NULL REFERENCES chapters(id) ON DELETE CASCADE,
    page_number INTEGER NOT NULL,
    file_path TEXT NOT NULL,
    width INTEGER NOT NULL,
    height INTEGER NOT NULL,
    is_spread INTEGER NOT NULL DEFAULT 0 CHECK (is_spread IN (0, 1)),
    scramble_seed INTEGER NOT NULL,
    sha256 TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    UNIQUE(chapter_id, page_number)
);
CREATE INDEX IF NOT EXISTS idx_pages_chapter ON pages(chapter_id, page_number);

-- 9. COIN WALLETS (M1 created on register/seed, M3 top-up & spend)
CREATE TABLE IF NOT EXISTS coin_wallets (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    balance_coins INTEGER NOT NULL DEFAULT 0 CHECK (balance_coins >= 0),
    updated_at TEXT NOT NULL
);

-- 10. COIN TRANSACTIONS (M3 immutable coin ledger)
CREATE TABLE IF NOT EXISTS coin_transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    delta_coins INTEGER NOT NULL,
    balance_after INTEGER NOT NULL CHECK (balance_after >= 0),
    tx_type TEXT NOT NULL CHECK (tx_type IN ('TOPUP', 'SPEND_CHAPTER', 'SPEND_VOLUME', 'REFUND', 'BONUS')),
    reference_type TEXT,
    reference_id TEXT,
    description_zh_hk TEXT NOT NULL DEFAULT '',
    description_en TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_coin_tx_user ON coin_transactions(user_id, created_at DESC);

-- 11. ORDERS (M3 simulated HK checkout & pluggable PaymentProvider)
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_no TEXT NOT NULL UNIQUE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    item_type TEXT NOT NULL CHECK (item_type IN ('COIN_PACK', 'VOLUME', 'CHAPTER', 'MONTHLY_PASS')),
    item_id TEXT NOT NULL,
    item_title_zh_hk TEXT NOT NULL,
    item_title_en TEXT NOT NULL,
    amount_hkd_cents INTEGER NOT NULL CHECK (amount_hkd_cents >= 0),
    currency TEXT NOT NULL DEFAULT 'HKD',
    payment_method TEXT NOT NULL CHECK (
        payment_method IN ('fps', 'fps_edda', 'payme', 'octopus', 'alipayhk', 'wechatpayhk', 'card')
    ),
    provider TEXT NOT NULL DEFAULT 'simulated_hk',
    status TEXT NOT NULL CHECK (status IN ('PENDING', 'PAID', 'FAILED', 'REFUNDED')),
    idempotency_key TEXT UNIQUE,
    payment_instructions_json TEXT NOT NULL DEFAULT '{}',
    creator_share_hkd_cents INTEGER NOT NULL DEFAULT 0 CHECK (creator_share_hkd_cents >= 0),
    paid_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_orders_user ON orders(user_id, created_at DESC);

-- 12. PAYMENT EVENTS (M3 webhook / fulfillment audit log)
CREATE TABLE IF NOT EXISTS payment_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    event_type TEXT NOT NULL,
    provider TEXT NOT NULL DEFAULT 'simulated_hk',
    external_event_id TEXT UNIQUE,
    payload_json TEXT NOT NULL DEFAULT '{}',
    processed_at TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_payment_events_order ON payment_events(order_id);

-- 13. ENTITLEMENTS (M2 reader checks, M3 grants on purchase/rental)
CREATE TABLE IF NOT EXISTS entitlements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    target_type TEXT NOT NULL CHECK (target_type IN ('CHAPTER', 'VOLUME')),
    target_id INTEGER NOT NULL,
    source TEXT NOT NULL CHECK (source IN ('PURCHASE_COINS', 'PURCHASE_DIRECT', 'RENTAL_TICKET', 'PROMO')),
    order_id INTEGER REFERENCES orders(id) ON DELETE SET NULL,
    granted_at TEXT NOT NULL,
    expires_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_entitlements_lookup ON entitlements(user_id, target_type, target_id);

-- 14. SUBSCRIPTIONS (M1 /auth/me reads, M2 back-catalog pass check, M3 Monthly Pass checkout & cancel)
CREATE TABLE IF NOT EXISTS subscriptions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    plan_code TEXT NOT NULL DEFAULT 'MONTHLY_PASS_HK',
    status TEXT NOT NULL CHECK (status IN ('ACTIVE', 'CANCELING', 'CANCELED', 'EXPIRED')),
    payment_method TEXT NOT NULL CHECK (payment_method IN ('card', 'alipayhk', 'fps_edda')),
    price_hkd_cents INTEGER NOT NULL DEFAULT 5800,
    started_at TEXT NOT NULL,
    current_period_end TEXT NOT NULL,
    cancel_at_period_end INTEGER NOT NULL DEFAULT 0 CHECK (cancel_at_period_end IN (0, 1)),
    canceled_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_subscriptions_user_status ON subscriptions(user_id, status);

-- 15. RENTAL TICKETS (M1 /auth/me availability check, M2 reader check, M3 daily Wait-for-Free 24h ticket)
CREATE TABLE IF NOT EXISTS rental_tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    chapter_id INTEGER NOT NULL REFERENCES chapters(id) ON DELETE CASCADE,
    claimed_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE', 'EXPIRED'))
);
CREATE INDEX IF NOT EXISTS idx_rental_tickets_user ON rental_tickets(user_id, claimed_at DESC);
CREATE INDEX IF NOT EXISTS idx_rental_tickets_chapter ON rental_tickets(user_id, chapter_id, expires_at);

-- 16. READING PROGRESS (M2 library/history & exact-page cross-device resume)
CREATE TABLE IF NOT EXISTS reading_progress (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    series_id INTEGER NOT NULL REFERENCES series(id) ON DELETE CASCADE,
    chapter_id INTEGER NOT NULL REFERENCES chapters(id) ON DELETE CASCADE,
    last_page INTEGER NOT NULL DEFAULT 1 CHECK (last_page >= 1),
    total_pages INTEGER NOT NULL DEFAULT 1 CHECK (total_pages >= 1),
    completed INTEGER NOT NULL DEFAULT 0 CHECK (completed IN (0, 1)),
    updated_at TEXT NOT NULL,
    UNIQUE(user_id, chapter_id)
);
CREATE INDEX IF NOT EXISTS idx_progress_user_updated ON reading_progress(user_id, updated_at DESC);

-- 17. BOOKMARKS (M2 library bookmarks)
CREATE TABLE IF NOT EXISTS bookmarks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    series_id INTEGER NOT NULL REFERENCES series(id) ON DELETE CASCADE,
    chapter_id INTEGER NOT NULL REFERENCES chapters(id) ON DELETE CASCADE,
    page_number INTEGER NOT NULL CHECK (page_number >= 1),
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    UNIQUE(user_id, chapter_id, page_number)
);
CREATE INDEX IF NOT EXISTS idx_bookmarks_user ON bookmarks(user_id, created_at DESC);

-- 18. FAVORITES (M2 library following/favorites)
CREATE TABLE IF NOT EXISTS favorites (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    series_id INTEGER NOT NULL REFERENCES series(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    UNIQUE(user_id, series_id)
);
CREATE INDEX IF NOT EXISTS idx_favorites_user ON favorites(user_id, created_at DESC);

-- 19. RATINGS (M2 community 1-5 star ratings)
CREATE TABLE IF NOT EXISTS ratings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    series_id INTEGER NOT NULL REFERENCES series(id) ON DELETE CASCADE,
    score INTEGER NOT NULL CHECK (score BETWEEN 1 AND 5),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(user_id, series_id)
);
CREATE INDEX IF NOT EXISTS idx_ratings_series ON ratings(series_id);

-- 20. COMMENTS (M2 community spoiler-tagged chapter comments)
CREATE TABLE IF NOT EXISTS comments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    chapter_id INTEGER NOT NULL REFERENCES chapters(id) ON DELETE CASCADE,
    body TEXT NOT NULL,
    is_spoiler INTEGER NOT NULL DEFAULT 0 CHECK (is_spoiler IN (0, 1)),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_comments_chapter ON comments(chapter_id, created_at DESC);
"""


def init_db(db_path: str | Path | None = None) -> Path:
    """Idempotently initialize all 20 SQLite tables and indexes."""
    resolved = resolve_db_path(db_path)
    with db_session(resolved) as conn:
        conn.executescript(SCHEMA_SQL)
    return resolved
