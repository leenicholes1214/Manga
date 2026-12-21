"""Idempotent seed data for 漫港 MangaHK (publishers, 4 HK series, volumes, chapters, demo user)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from backend.app.db.connection import db_session, utc_now_iso
from backend.app.db.schema import init_db

PUBLISHERS_SEED: tuple[dict[str, Any], ...] = (
    {
        "code": "KONICHI_HK",
        "name_zh_hk": "光日漫畫出版（香港）",
        "name_en": "Konichi Manga Publishing HK",
        "name_ja": "光日漫畫出版株式会社",
        "territory": "HK,MO",
        "license_prefix": "MHK-KN-2026",
        "copyright_template": "© {year} {author_ja} / 光日漫畫出版株式会社 · 香港及澳門地區正版數碼授權（漫港 MangaHK）",
        "website_url": "https://konichi-hk.example.invalid",
        "feed_endpoint": "https://feeds.example.invalid/konichi/hk-mo/v1/catalog.json",
        "creator_revenue_share_pct": 72,
    },
    {
        "code": "SHINKAI_HK",
        "name_zh_hk": "新海漫畫社（港澳授權）",
        "name_en": "Shinkai Comics HK",
        "name_ja": "新海コミック社",
        "territory": "HK,MO",
        "license_prefix": "MHK-SK-2026",
        "copyright_template": "© {year} {author_ja} / 新海コミック社 · 港澳獨家正版中文數碼發行（漫港 MangaHK）",
        "website_url": "https://shinkai-hk.example.invalid",
        "feed_endpoint": "https://feeds.example.invalid/shinkai/hk-mo/v1/catalog.json",
        "creator_revenue_share_pct": 70,
    },
    {
        "code": "TSUKIYO_HK",
        "name_zh_hk": "月夜文庫（香港）",
        "name_en": "Tsukiyo Bunko HK",
        "name_ja": "月夜文庫出版",
        "territory": "HK,MO",
        "license_prefix": "MHK-TY-2026",
        "copyright_template": "© {year} {author_ja} / 月夜文庫出版 · 根據香港《淫褻及不雅物品管制條例》正版分級發行",
        "website_url": "https://tsukiyo-hk.example.invalid",
        "feed_endpoint": "https://feeds.example.invalid/tsukiyo/hk-mo/v1/catalog.json",
        "creator_revenue_share_pct": 75,
    },
)

SERIES_SEED: tuple[dict[str, Any], ...] = (
    {
        "slug": "neon-kowloon-blade",
        "publisher_code": "KONICHI_HK",
        "title_zh_hk": "霓虹九龍刃",
        "title_en": "Neon Kowloon Blade",
        "title_ja": "ネオン九龍ブレード",
        "author_zh_hk": "陳嵐影",
        "author_en": "Ran-Ying Chan",
        "author_ja": "陳嵐影",
        "synopsis_zh_hk": "在霓虹閃耀的近未來九龍城夜空下，年輕劍士阿嵐手持古傳維港光刃，對抗吞噬城市記憶的數碼幻影，守護香港人的最後一條霓虹街。",
        "synopsis_en": "Beneath the glowing neon skies of a near-future Kowloon, young swordsman Aran wields an ancestral harbour blade against digital phantoms erasing Hong Kong's memories.",
        "genres_zh_hk": ["動作", "熱血", "賽博龐克", "香港本土"],
        "genres_en": ["Action", "Shonen", "Cyberpunk", "Hong Kong"],
        "demographic": "SHONEN",
        "status": "ONGOING",
        "coiao_class": "CLASS_I",
        "reading_direction": "RTL",
        "license_id": "MHK-KN-2026-0001",
        "territory": "HK,MO",
        "simulpub_day": "MON",
        "simulpub_time_hkt": "23:00",
        "is_trending": 1,
        "is_editor_pick": 1,
        "is_new_release": 1,
        "popularity_score": 980,
        "chapters": [
            ("第一話：維港霓虹下的拔刀", "Ch. 1: Draw the Blade Under Victoria Neon", "第1話 ヴィクトリアのネオン抜刀"),
            ("第二話：旺角天橋的殘影", "Ch. 2: Afterimage on Mong Kok Footbridge", "第2話 旺角歩道橋の残像"),
            ("第三話：深水埗老匠的鍛造爐", "Ch. 3: The Sham Shui Po Forge", "第3話 深水埗の老鍛冶師"),
            ("第四話：尖沙咀海傍決戰", "Ch. 4: Showdown at Tsim Sha Tsui Promenade", "第4話 尖沙咀プロムナード決戦"),
            ("第五話：天星渡輪的黎明（日本同步連載）", "Ch. 5: Dawn on the Star Ferry (Simulpub)", "第5話 スターフェリーの夜明け"),
        ],
    },
    {
        "slug": "tramway-sakura-diary",
        "publisher_code": "SHINKAI_HK",
        "title_zh_hk": "叮叮車與櫻花日記",
        "title_en": "Tramway & Sakura Diary",
        "title_ja": "トラムと桜の日記",
        "author_zh_hk": "林小櫻",
        "author_en": "Sakura Lam",
        "author_ja": "林小桜",
        "synopsis_zh_hk": "由京都移居香港灣仔的插畫系女生小櫻，每天乘搭電車「叮叮」穿越銅鑼灣與中環，在茶餐廳奶茶香與海風之間寫下暖心青春日記。",
        "synopsis_en": "Illustration student Sakura moves from Kyoto to Wan Chai, riding the iconic HK tram 'Ding Ding' daily while sketching heartfelt stories over milk tea and harbour breezes.",
        "genres_zh_hk": ["日常", "治癒", "青春", "美食"],
        "genres_en": ["Slice of Life", "Healing", "Romance", "Food"],
        "demographic": "SHOJO",
        "status": "ONGOING",
        "coiao_class": "CLASS_I",
        "reading_direction": "RTL",
        "license_id": "MHK-SK-2026-0002",
        "territory": "HK,MO",
        "simulpub_day": "WED",
        "simulpub_time_hkt": "22:00",
        "is_trending": 1,
        "is_editor_pick": 1,
        "is_new_release": 0,
        "popularity_score": 920,
        "chapters": [
            ("第一話：叮叮車上層的第一個座位", "Ch. 1: Front Seat on the Upper Deck", "第1話 トラム二階の特等席"),
            ("第二話：冰室熱奶茶與菠蘿油", "Ch. 2: Hot Milk Tea & Pineapple Bun", "第2話 氷室のミルクティーとパイナップルパン"),
            ("第三話：春雨中的灣仔老書店", "Ch. 3: Old Bookshop in Wan Chai Spring Rain", "第3話 春雨の湾仔古書店"),
            ("第四話：維園黃昏的速寫本", "Ch. 4: Sketchbook at Victoria Park Dusk", "第4話 ヴィクトリア公園の夕暮れ"),
            ("第五話：開往堅尼地城的末班電車", "Ch. 5: Last Tram to Kennedy Town", "第5話 ケネディタウン行き最終電車"),
        ],
    },
    {
        "slug": "harbour-phantom-casebook",
        "publisher_code": "KONICHI_HK",
        "title_zh_hk": "維港怪異事件簿",
        "title_en": "Harbour Phantom Casebook",
        "title_ja": "ヴィクトリア港怪異事件簿",
        "author_zh_hk": "霧島誠",
        "author_en": "Makoto Kirishima",
        "author_ja": "霧島誠",
        "synopsis_zh_hk": "港鐵深夜收車後的神秘月台、霧鎖太平山的無名鐘樓——日港混血偵探霧島在維多利亞港兩岸追查都市傳說背後的真相。",
        "synopsis_en": "Ghost platforms after the last MTR train and a fog-shrouded bell tower on The Peak—detective Kirishima unravels supernatural urban legends across Victoria Harbour.",
        "genres_zh_hk": ["懸疑", "推理", "都市怪談", "青年"],
        "genres_en": ["Mystery", "Supernatural", "Thriller", "Seinen"],
        "demographic": "SEINEN",
        "status": "ONGOING",
        "coiao_class": "CLASS_15",
        "reading_direction": "RTL",
        "license_id": "MHK-KN-2026-0003",
        "territory": "HK,MO",
        "simulpub_day": "FRI",
        "simulpub_time_hkt": "23:30",
        "is_trending": 1,
        "is_editor_pick": 0,
        "is_new_release": 1,
        "popularity_score": 890,
        "chapters": [
            ("第一話：午夜零時的隱藏月台", "Ch. 1: The Hidden Platform at Midnight", "第1話 午前零時の隠しホーム"),
            ("第二話：霧鎖山頂的停擺鐘樓", "Ch. 2: The Stopped Clocktower in Peak Fog", "第2話 霧のピーク時計塔"),
            ("第三話：中環半山電梯的回音", "Ch. 3: Echoes on the Mid-Levels Escalator", "第3話 ミッドレベルズの残響"),
            ("第四話：油麻地舊戲院的膠片鬼影", "Ch. 4: Phantom Reel at Yau Ma Tei Cinema", "第4話 油麻地旧映画館の影"),
            ("第五話：維港海霧中的第七艘船", "Ch. 5: The Seventh Ship in Harbour Fog", "第5話 霧の中の七隻目の船"),
        ],
    },
    {
        "slug": "midnight-shinjuku-noir",
        "publisher_code": "TSUKIYO_HK",
        "title_zh_hk": "深夜新宿暗影錄",
        "title_en": "Midnight Shinjuku Noir",
        "title_ja": "深夜新宿ノワール",
        "author_zh_hk": "黒澤零",
        "author_en": "Rei Kurosawa",
        "author_ja": "黒澤零",
        "synopsis_zh_hk": "暴雨夜的新宿歌舞伎町與香港上環暗巷交錯，退役情報員在黑白硬派冷峻畫風下追尋一段跨國懸案。（香港第二類不雅物品分級示範作品，只限18歲或以上讀者）",
        "synopsis_en": "Rain-slicked Shinjuku backstreets intertwine with Sheung Wan alleys as a retired operative investigates a cross-border noir conspiracy. (COIAO Class II 18+ gated demonstration title.)",
        "genres_zh_hk": ["黑色電影", "成人懸疑", "犯罪推理", "硬派青年"],
        "genres_en": ["Noir", "Mature Mystery", "Crime", "Seinen"],
        "demographic": "SEINEN",
        "status": "COMPLETED",
        "coiao_class": "CLASS_II_18",
        "reading_direction": "RTL",
        "license_id": "MHK-TY-2026-0004",
        "territory": "HK,MO",
        "simulpub_day": "SAT",
        "simulpub_time_hkt": "00:00",
        "is_trending": 0,
        "is_editor_pick": 1,
        "is_new_release": 1,
        "popularity_score": 845,
        "chapters": [
            ("第一話：暴雨夜的新宿站南口", "Ch. 1: Shinjuku South Exit in Pouring Rain", "第1話 豪雨の新宿南口"),
            ("第二話：上環古董店的黑色密碼", "Ch. 2: Black Cipher in Sheung Wan", "第2話 上環骨董店の暗号"),
            ("第三話：霓虹倒影裡的雙面證人", "Ch. 3: Double Witness in Neon Reflections", "第3話 ネオンの二重証人"),
            ("第四話：天台對峙與未寄出的信", "Ch. 4: Rooftop Standoff & Unsent Letter", "第4話 屋上の対峙"),
            ("第五話：終章——黎明前的靜默", "Ch. 5: Epilogue — Silence Before Dawn", "第5話 夜明け前の静寂"),
        ],
    },
)

DEMO_USER_EMAIL = "demo@mangahk.hk"
DEMO_USER_PASSWORD = "MangaHK2026!"
DEMO_USER_DISPLAY_NAME = "阿明 (HK Reader)"
DEMO_USER_INITIAL_COINS = 300


def seed_database(db_path: str | Path | None = None) -> dict[str, int]:
    """Idempotently seed publishers, 4 HK manga series, 8 volumes, 20 chapters, and demo user."""
    resolved = init_db(db_path)
    now = utc_now_iso()

    with db_session(resolved) as conn:
        # 1. Seed publishers
        publisher_ids: dict[str, int] = {}
        for pub in PUBLISHERS_SEED:
            conn.execute(
                """
                INSERT OR IGNORE INTO publishers (
                    code, name_zh_hk, name_en, name_ja, territory,
                    license_prefix, copyright_template, website_url,
                    feed_endpoint, creator_revenue_share_pct, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    pub["code"],
                    pub["name_zh_hk"],
                    pub["name_en"],
                    pub["name_ja"],
                    pub["territory"],
                    pub["license_prefix"],
                    pub["copyright_template"],
                    pub["website_url"],
                    pub["feed_endpoint"],
                    pub["creator_revenue_share_pct"],
                    now,
                ),
            )
            row = conn.execute("SELECT id FROM publishers WHERE code = ?", (pub["code"],)).fetchone()
            assert row is not None
            publisher_ids[pub["code"]] = int(row["id"])

        # 2. Seed series, volumes, and chapters
        series_ids: dict[str, int] = {}
        first_chapter_by_slug: dict[str, int] = {}
        volume_count = 0
        chapter_count = 0

        for idx, item in enumerate(SERIES_SEED, start=1):
            pub_code = item["publisher_code"]
            pub_meta = next(p for p in PUBLISHERS_SEED if p["code"] == pub_code)
            copyright_notice = pub_meta["copyright_template"].format(
                year=2026,
                author_ja=item["author_ja"],
            )
            cover_path = f"covers/{item['slug']}.png"
            cover_safe_path = f"covers/{item['slug']}_safe.png"

            conn.execute(
                """
                INSERT OR IGNORE INTO series (
                    slug, publisher_id, title_zh_hk, title_en, title_ja,
                    author_zh_hk, author_en, author_ja,
                    synopsis_zh_hk, synopsis_en,
                    genres_zh_hk, genres_en, demographic, status, coiao_class,
                    reading_direction, cover_path, cover_safe_path,
                    license_id, territory, copyright_notice,
                    simulpub_day, simulpub_time_hkt,
                    is_trending, is_editor_pick, is_new_release,
                    popularity_score, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item["slug"],
                    publisher_ids[pub_code],
                    item["title_zh_hk"],
                    item["title_en"],
                    item["title_ja"],
                    item["author_zh_hk"],
                    item["author_en"],
                    item["author_ja"],
                    item["synopsis_zh_hk"],
                    item["synopsis_en"],
                    json.dumps(item["genres_zh_hk"], ensure_ascii=False),
                    json.dumps(item["genres_en"], ensure_ascii=False),
                    item["demographic"],
                    item["status"],
                    item["coiao_class"],
                    item["reading_direction"],
                    cover_path,
                    cover_safe_path,
                    item["license_id"],
                    item["territory"],
                    copyright_notice,
                    item["simulpub_day"],
                    item["simulpub_time_hkt"],
                    item["is_trending"],
                    item["is_editor_pick"],
                    item["is_new_release"],
                    item["popularity_score"],
                    now,
                    now,
                ),
            )
            srow = conn.execute("SELECT id FROM series WHERE slug = ?", (item["slug"],)).fetchone()
            assert srow is not None
            series_id = int(srow["id"])
            series_ids[item["slug"]] = series_id

            # Two volumes per series: Vol 1 (back catalog, Ch 1-4) and Vol 2 (new release, Ch 5)
            volumes_spec = (
                (1, f"{item['title_zh_hk']} 第1卷", f"{item['title_en']} Vol. 1", f"978-988-2026-0{idx}-1", 280, 3800, 1, "2026-06-01T00:00:00Z"),
                (2, f"{item['title_zh_hk']} 第2卷", f"{item['title_en']} Vol. 2", f"978-988-2026-0{idx}-2", 320, 4200, 0, "2026-12-01T00:00:00Z"),
            )
            vol_ids: dict[int, int] = {}
            for vol_num, v_zh, v_en, isbn, v_coins, v_cents, is_bc, pub_at in volumes_spec:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO volumes (
                        series_id, volume_number, title_zh_hk, title_en,
                        isbn_hk, price_coins, price_hkd_cents, cover_path,
                        is_back_catalog, published_at, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (series_id, vol_num, v_zh, v_en, isbn, v_coins, v_cents, cover_path, is_bc, pub_at, now),
                )
                vrow = conn.execute(
                    "SELECT id FROM volumes WHERE series_id = ? AND volume_number = ?",
                    (series_id, vol_num),
                ).fetchone()
                assert vrow is not None
                vol_ids[vol_num] = int(vrow["id"])
                volume_count += 1

            # Five chapters per series covering all monetization paths
            chapter_rules = (
                # (ch_num, vol_num, is_free_preview, is_back_catalog, wait_for_free, price_coins, price_hkd_cents, pub_at)
                (1, 1, 1, 0, 0, 0, 0, "2026-05-01T00:00:00Z"),
                (2, 1, 1, 0, 0, 0, 0, "2026-05-08T00:00:00Z"),
                (3, 1, 0, 1, 1, 50, 600, "2026-05-15T00:00:00Z"),
                (4, 1, 0, 1, 1, 50, 600, "2026-05-22T00:00:00Z"),
                (5, 2, 0, 0, 0, 80, 900, "2026-12-10T00:00:00Z"),
            )
            for (ch_num, vol_num, is_free, is_bc, wff, c_coins, c_cents, pub_at), (t_zh, t_en, t_ja) in zip(
                chapter_rules, item["chapters"]
            ):
                conn.execute(
                    """
                    INSERT OR IGNORE INTO chapters (
                        series_id, volume_id, chapter_number,
                        title_zh_hk, title_en, title_ja,
                        is_free_preview, is_back_catalog, wait_for_free_eligible,
                        price_coins, price_hkd_cents, page_count,
                        published_at, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
                    """,
                    (
                        series_id,
                        vol_ids[vol_num],
                        ch_num,
                        t_zh,
                        t_en,
                        t_ja,
                        is_free,
                        is_bc,
                        wff,
                        c_coins,
                        c_cents,
                        pub_at,
                        now,
                    ),
                )
                crow = conn.execute(
                    "SELECT id FROM chapters WHERE series_id = ? AND chapter_number = ?",
                    (series_id, ch_num),
                ).fetchone()
                assert crow is not None
                if ch_num == 1:
                    first_chapter_by_slug[item["slug"]] = int(crow["id"])
                chapter_count += 1

        # 3. Seed demo user + wallet + initial welcome bonus transaction (only if user doesn't exist yet)
        existing_demo = conn.execute(
            "SELECT id FROM users WHERE email = ?",
            (DEMO_USER_EMAIL,),
        ).fetchone()
        if existing_demo is None:
            from backend.app.auth.service import hash_password

            pw_hash = hash_password(DEMO_USER_PASSWORD)
            cur = conn.execute(
                """
                INSERT INTO users (
                    email, password_hash, display_name, locale,
                    is_adult_verified, coiao_warning_accepted, adult_verified_at,
                    mtr_safe_mode, created_at, updated_at
                ) VALUES (?, ?, ?, 'zh-HK', 0, 0, NULL, 0, ?, ?)
                """,
                (DEMO_USER_EMAIL, pw_hash, DEMO_USER_DISPLAY_NAME, now, now),
            )
            demo_user_id = int(cur.lastrowid)
            conn.execute(
                "INSERT INTO coin_wallets (user_id, balance_coins, updated_at) VALUES (?, ?, ?)",
                (demo_user_id, DEMO_USER_INITIAL_COINS, now),
            )
            conn.execute(
                """
                INSERT INTO coin_transactions (
                    user_id, delta_coins, balance_after, tx_type,
                    reference_type, reference_id, description_zh_hk, description_en, created_at
                ) VALUES (?, ?, ?, 'BONUS', 'SEED', 'DEMO_WELCOME', ?, ?, ?)
                """,
                (
                    demo_user_id,
                    DEMO_USER_INITIAL_COINS,
                    DEMO_USER_INITIAL_COINS,
                    "漫港 MangaHK 新會員正版支持迎新漫幣",
                    "MangaHK Welcome Coins for Legal Manga Support",
                    now,
                ),
            )
        else:
            demo_user_id = int(existing_demo["id"])
            conn.execute(
                "INSERT OR IGNORE INTO coin_wallets (user_id, balance_coins, updated_at) VALUES (?, ?, ?)",
                (demo_user_id, DEMO_USER_INITIAL_COINS, now),
            )

        # 4. Seed initial ratings & spoiler-tagged comments (idempotent)
        initial_ratings = (
            ("neon-kowloon-blade", 5),
            ("tramway-sakura-diary", 5),
            ("harbour-phantom-casebook", 4),
        )
        for slug, score in initial_ratings:
            conn.execute(
                """
                INSERT OR IGNORE INTO ratings (user_id, series_id, score, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (demo_user_id, series_ids[slug], score, now, now),
            )

        ch1_id = first_chapter_by_slug["neon-kowloon-blade"]
        existing_comments = conn.execute(
            "SELECT COUNT(*) AS cnt FROM comments WHERE user_id = ? AND chapter_id = ?",
            (demo_user_id, ch1_id),
        ).fetchone()
        if existing_comments is not None and int(existing_comments["cnt"]) == 0:
            conn.execute(
                """
                INSERT INTO comments (user_id, chapter_id, body, is_spoiler, created_at, updated_at)
                VALUES (?, ?, ?, 0, ?, ?)
                """,
                (
                    demo_user_id,
                    ch1_id,
                    "畫風好有香港味道！支持正版漫畫，翻譯自然流暢。",
                    now,
                    now,
                ),
            )
            conn.execute(
                """
                INSERT INTO comments (user_id, chapter_id, body, is_spoiler, created_at, updated_at)
                VALUES (?, ?, ?, 1, ?, ?)
                """,
                (
                    demo_user_id,
                    ch1_id,
                    "劇透：跨頁維港拔刀嗰幕原來係阿嵐師父留低嘅光刃機關！",
                    now,
                    now,
                ),
            )

    return {
        "publishers": len(PUBLISHERS_SEED),
        "series": len(SERIES_SEED),
        "volumes": volume_count,
        "chapters": chapter_count,
    }
