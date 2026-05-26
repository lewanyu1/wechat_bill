import re
from dataclasses import dataclass, field
from typing import Any

from loguru import logger


# Chatroom ID for 「微信支付」official account — may vary by WeChat version
WECHAT_PAY_CHATROOM_ID = "weixinpay"

# Known message type indicators for payment notifications
PAYMENT_TITLE_PATTERNS = [
    r"微信支付",
    r"支付凭证",
    r"交易提醒",
    r"收款到账",
    r"支付成功",
    r"微信支付凭证",
    r"微信支付交易",
]


@dataclass
class PaymentRecord:
    amount_yuan: float
    merchant: str
    trade_time: str
    trade_no: str
    payment_method: str = ""
    remark: str = ""
    raw_content: str = ""
    extra: dict[str, Any] = field(default_factory=dict)


def _extract_by_pattern(content: str, pattern: str, group: int = 1) -> str:
    m = re.search(pattern, content)
    return m.group(group).strip() if m else ""


def parse_payment_message(content: str, chatroom_id: str = "") -> PaymentRecord | None:
    """Attempt to parse a WeChat Pay message. Returns None if content doesn't match."""
    if chatroom_id and WECHAT_PAY_CHATROOM_ID not in chatroom_id.lower():
        return None

    has_title = any(re.search(p, content) for p in PAYMENT_TITLE_PATTERNS)
    if not has_title:
        return None

    amount = _extract_by_pattern(content, r"(?:收款金额|金额|付款金额)[：:]\s*¥?\s*([\d,]+\.?\d*)")
    if not amount:
        amount = _extract_by_pattern(content, r"¥\s*([\d,]+\.?\d+)")

    merchant = _extract_by_pattern(content, r"(?:收款方|商户|收款账户|付款方)[：:]\s*(.+)")
    trade_time = _extract_by_pattern(content, r"(?:交易时间|支付时间|时间)[：:]\s*(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2})")
    trade_no = _extract_by_pattern(content, r"(?:交易单号|订单号|流水号)[：:]\s*(\w+)")
    payment_method = _extract_by_pattern(content, r"(?:支付方式|付款方式)[：:]\s*(.+)")
    remark = _extract_by_pattern(content, r"(?:备注|附言)[：:]\s*(.+)")

    if not amount or not merchant or not trade_time:
        logger.debug(f"Incomplete payment info — amount={amount}, merchant={merchant}, time={trade_time}")
        return None

    try:
        amount_val = float(amount.replace(",", ""))
    except ValueError:
        logger.warning(f"Cannot parse amount: {amount}")
        return None

    return PaymentRecord(
        amount_yuan=amount_val,
        merchant=merchant,
        trade_time=trade_time,
        trade_no=trade_no,
        payment_method=payment_method,
        remark=remark,
        raw_content=content,
    )


def is_wechat_pay_message(content: str, chatroom_id: str = "") -> bool:
    """Quick check whether a message looks like a WeChat Pay notification."""
    if chatroom_id and WECHAT_PAY_CHATROOM_ID not in chatroom_id.lower():
        return False
    return any(re.search(p, content) for p in PAYMENT_TITLE_PATTERNS)
