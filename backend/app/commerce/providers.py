"""Pluggable HK PaymentProvider interface, SimulatedHKPaymentProvider, and StripeHKAdapter stub."""

from __future__ import annotations

import hashlib
import os
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

ALL_HK_PAYMENT_METHODS: tuple[dict[str, Any], ...] = (
    {
        "code": "fps",
        "name_zh_hk": "轉數快 FPS",
        "name_en": "FPS (Faster Payment System)",
        "supports_recurring": False,
        "one_time_only": True,
        "badge": "0% 手續費 · 即時到賬",
    },
    {
        "code": "fps_edda",
        "name_zh_hk": "轉數快自動轉賬 (FPS eDDA)",
        "name_en": "FPS eDDA Direct Debit",
        "supports_recurring": True,
        "one_time_only": False,
        "badge": "支援月費通行證",
    },
    {
        "code": "payme",
        "name_zh_hk": "PayMe (HSBC)",
        "name_en": "PayMe by HSBC",
        "supports_recurring": False,
        "one_time_only": True,
        "badge": "僅限單次付款",
    },
    {
        "code": "octopus",
        "name_zh_hk": "八達通 Octopus",
        "name_en": "Octopus App / Card",
        "supports_recurring": False,
        "one_time_only": True,
        "badge": "僅限單次付款",
    },
    {
        "code": "alipayhk",
        "name_zh_hk": "AlipayHK 支付寶香港",
        "name_en": "AlipayHK",
        "supports_recurring": True,
        "one_time_only": False,
        "badge": "支援單次及月費",
    },
    {
        "code": "wechatpayhk",
        "name_zh_hk": "WeChat Pay HK 微信支付香港",
        "name_en": "WeChat Pay HK",
        "supports_recurring": False,
        "one_time_only": True,
        "badge": "僅限單次付款",
    },
    {
        "code": "card",
        "name_zh_hk": "信用卡 / 扣賬卡 (Visa / Mastercard)",
        "name_en": "Credit / Debit Card (HKD)",
        "supports_recurring": True,
        "one_time_only": False,
        "badge": "支援單次及月費",
    },
)

SUPPORTED_PAYMENT_METHOD_CODES: frozenset[str] = frozenset(m["code"] for m in ALL_HK_PAYMENT_METHODS)
RECURRING_PAYMENT_METHOD_CODES: frozenset[str] = frozenset(
    m["code"] for m in ALL_HK_PAYMENT_METHODS if m["supports_recurring"]
)


@dataclass(frozen=True)
class PaymentExecutionResult:
    provider: str
    status: str  # "PAID" | "FAILED" | "PENDING"
    external_event_id: str
    payment_instructions: dict[str, Any]


class PaymentProvider(ABC):
    """Pluggable payment provider abstraction for HK gateways."""

    name: str

    def supports_method(self, payment_method: str) -> bool:
        return payment_method in SUPPORTED_PAYMENT_METHOD_CODES

    def supports_recurring(self, payment_method: str) -> bool:
        return payment_method in RECURRING_PAYMENT_METHOD_CODES

    @abstractmethod
    def execute_payment(
        self,
        *,
        order_no: str,
        amount_hkd_cents: int,
        payment_method: str,
        item_title_zh_hk: str,
        item_title_en: str,
        simulate_outcome: str = "SUCCESS",
    ) -> PaymentExecutionResult:
        """Create and (for simulated mode) resolve a payment."""


class SimulatedHKPaymentProvider(PaymentProvider):
    """Realistic simulated HK payment provider (FPS QR, PayMe, Octopus, AlipayHK, WeChat Pay HK, Card)."""

    name = "simulated_hk"

    def execute_payment(
        self,
        *,
        order_no: str,
        amount_hkd_cents: int,
        payment_method: str,
        item_title_zh_hk: str,
        item_title_en: str,
        simulate_outcome: str = "SUCCESS",
    ) -> PaymentExecutionResult:
        amount_hkd = f"{amount_hkd_cents / 100:.2f}"
        ref_hash = hashlib.sha256(f"{order_no}:{payment_method}:{amount_hkd}".encode("utf-8")).hexdigest()[:12].upper()
        outcome = (simulate_outcome or "SUCCESS").strip().upper()
        status = "FAILED" if outcome == "FAILED" else "PAID"
        external_event_id = f"sim_evt_{order_no}_{ref_hash}"

        instructions: dict[str, Any] = {
            "provider": self.name,
            "payment_method": payment_method,
            "currency": "HKD",
            "amount_hkd": amount_hkd,
            "reference_code": f"MHK-{ref_hash}",
            "merchant_name": "漫港正版漫畫有限公司 (MangaHK Ltd.)",
            "simulated": True,
            "outcome": status,
        }

        if payment_method == "fps":
            emv_payload = (
                f"00020101021226380012hk.com.hkicl0210168888880052045999"
                f"5303344540{len(amount_hkd):02d}{amount_hkd}5802HK5911MANGAHK LTD"
                f"62160512{ref_hash}6304A1B2"
            )
            instructions.update(
                {
                    "fps_id": "16888888",
                    "fps_merchant_name": "MANGAHK LIMITED",
                    "qr_payload": emv_payload,
                    "display_zh_hk": f"請使用銀行 App 掃描轉數快 FPS 二維碼支付 HK${amount_hkd}（參考編號：MHK-{ref_hash}）",
                    "display_en": f"Scan the HK FPS QR code with your banking app to pay HK${amount_hkd} (Ref: MHK-{ref_hash})",
                }
            )
        elif payment_method == "fps_edda":
            instructions.update(
                {
                    "edda_mandate_id": f"EDDA-HK-{ref_hash}",
                    "display_zh_hk": f"已建立轉數快電子直接付款授權 (eDDA)，每月自動扣款 HK${amount_hkd}",
                    "display_en": f"FPS eDDA recurring direct debit mandate authorized for HK${amount_hkd}/month",
                }
            )
        elif payment_method == "payme":
            instructions.update(
                {
                    "paylink_url": f"https://payme.hsbc.example.invalid/mangahk/{order_no}",
                    "qr_payload": f"PAYME:HKD:{amount_hkd}:{order_no}",
                    "display_zh_hk": f"打開 HSBC PayMe 確認單次付款 HK${amount_hkd}",
                    "display_en": f"Open HSBC PayMe to confirm one-time payment of HK${amount_hkd}",
                }
            )
        elif payment_method == "octopus":
            instructions.update(
                {
                    "octopus_ref": f"OCT-{ref_hash}",
                    "qr_payload": f"OCTOPUS:HKD:{amount_hkd}:{order_no}",
                    "display_zh_hk": f"使用八達通 App 或拍卡完成單次付款 HK${amount_hkd}",
                    "display_en": f"Complete one-time payment of HK${amount_hkd} via Octopus App or card tap",
                }
            )
        elif payment_method == "alipayhk":
            instructions.update(
                {
                    "wallet_deep_link": f"alipayhk://pay?order={order_no}&amount={amount_hkd}",
                    "qr_payload": f"ALIPAYHK:HKD:{amount_hkd}:{order_no}",
                    "display_zh_hk": f"使用 AlipayHK 支付寶香港確認付款 HK${amount_hkd}",
                    "display_en": f"Confirm HK${amount_hkd} payment in AlipayHK",
                }
            )
        elif payment_method == "wechatpayhk":
            instructions.update(
                {
                    "wallet_deep_link": f"weixin://hkpay?order={order_no}&amount={amount_hkd}",
                    "qr_payload": f"WECHATPAYHK:HKD:{amount_hkd}:{order_no}",
                    "display_zh_hk": f"使用 WeChat Pay HK 確認單次付款 HK${amount_hkd}",
                    "display_en": f"Confirm one-time HK${amount_hkd} payment in WeChat Pay HK",
                }
            )
        else:  # card
            instructions.update(
                {
                    "card_brand": "Visa / Mastercard (HKD)",
                    "three_ds_status": "AUTHENTICATED" if status == "PAID" else "DECLINED",
                    "display_zh_hk": f"信用卡 3DS 安全驗證{'成功' if status == 'PAID' else '失敗'}（HK${amount_hkd}）",
                    "display_en": f"Card 3DS verification {'succeeded' if status == 'PAID' else 'declined'} (HK${amount_hkd})",
                }
            )

        return PaymentExecutionResult(
            provider=self.name,
            status=status,
            external_event_id=external_event_id,
            payment_instructions=instructions,
        )


class StripeHKAdapter(PaymentProvider):
    """Pluggable Stripe HK adapter stub ready for live Stripe HK Keys (Cards, AlipayHK, WeChat Pay)."""

    name = "stripe_hk"

    def __init__(self, api_key: str | None = None) -> None:
        self.api_key = api_key or os.environ.get("STRIPE_SECRET_KEY", "").strip()

    def is_configured(self) -> bool:
        return bool(self.api_key)

    def execute_payment(
        self,
        *,
        order_no: str,
        amount_hkd_cents: int,
        payment_method: str,
        item_title_zh_hk: str,
        item_title_en: str,
        simulate_outcome: str = "SUCCESS",
    ) -> PaymentExecutionResult:
        if not self.is_configured():
            raise RuntimeError(
                "StripeHKAdapter is not configured. Set STRIPE_SECRET_KEY to enable live Stripe HK checkout."
            )
        raise NotImplementedError("Live Stripe HK API call requires external network access.")


def get_payment_provider(provider_name: str | None = None) -> PaymentProvider:
    name = (provider_name or os.environ.get("MANGAHK_PAYMENT_PROVIDER", "simulated_hk")).strip().lower()
    if name == "stripe_hk":
        return StripeHKAdapter()
    return SimulatedHKPaymentProvider()
