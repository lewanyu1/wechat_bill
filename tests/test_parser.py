import pytest

from src.core.parser import (
    WECHAT_PAY_CHATROOM_ID,
    PaymentRecord,
    is_wechat_pay_message,
    parse_payment_message,
)


class TestParsePaymentMessage:
    def test_full_message_all_fields(self, sample_payment_full):
        result = parse_payment_message(sample_payment_full)
        assert result is not None
        assert result.amount_yuan == 12.34
        assert result.merchant == "测试商户"
        assert result.trade_time == "2025-01-15 10:30:00"
        assert result.trade_no == "4200001234567890"
        assert result.payment_method == "零钱"
        assert result.remark == "测试备注"

    def test_minimal_message(self, sample_payment_minimal):
        result = parse_payment_message(sample_payment_minimal)
        assert result is not None
        assert result.amount_yuan == 99.50
        assert result.merchant == "最小商户"
        assert result.trade_time == "2025-06-01 14:00:00"

    def test_all_title_patterns(self, sample_payment_variants):
        for msg in sample_payment_variants:
            result = parse_payment_message(msg)
            assert result is not None, f"Failed to parse: {msg[:20]}"
            assert result.amount_yuan > 0

    def test_amount_with_comma(self):
        msg = "微信支付\n收款金额：¥1,234.56\n收款方：商户\n交易时间：2025-01-01 00:00:00"
        result = parse_payment_message(msg)
        assert result is not None
        assert result.amount_yuan == 1234.56

    def test_amount_without_yuan_sign(self):
        msg = "微信支付\n收款金额：88.88\n收款方：商户\n交易时间：2025-01-01 00:00:00"
        result = parse_payment_message(msg)
        assert result is not None
        assert result.amount_yuan == 88.88

    def test_amount_fallback_pattern(self):
        """When amount label is missing, try bare ¥ pattern."""
        msg = "微信支付\n¥ 66.50\n收款方：商户\n交易时间：2025-01-01 00:00:00"
        result = parse_payment_message(msg)
        assert result is not None
        assert result.amount_yuan == 66.50

    def test_non_payment_returns_none(self, non_payment_messages):
        for msg in non_payment_messages:
            result = parse_payment_message(msg)
            assert result is None, f"Should not parse: {msg[:30]}"

    def test_chatroom_filter_excludes_other(self):
        msg = "微信支付\n金额：¥10.00\n商户：X\n交易时间：2025-01-01 00:00:00"
        result = parse_payment_message(msg, chatroom_id="some_other_chat")
        assert result is None

    def test_chatroom_filter_passes_wechatpay(self):
        msg = "微信支付\n金额：¥10.00\n商户：X\n交易时间：2025-01-01 00:00:00"
        result = parse_payment_message(msg, chatroom_id="weixinpay")
        assert result is not None

    def test_chatroom_filter_case_insensitive(self):
        msg = "微信支付\n金额：¥10.00\n商户：X\n交易时间：2025-01-01 00:00:00"
        result = parse_payment_message(msg, chatroom_id="WeiXinPay")
        assert result is not None

    def test_missing_amount_returns_none(self):
        msg = "微信支付\n收款方：商户\n交易时间：2025-01-01 00:00:00"
        result = parse_payment_message(msg)
        assert result is None

    def test_missing_merchant_returns_none(self):
        msg = "微信支付\n金额：¥10.00\n交易时间：2025-01-01 00:00:00"
        result = parse_payment_message(msg)
        assert result is None

    def test_missing_time_returns_none(self):
        msg = "微信支付\n金额：¥10.00\n商户：X"
        result = parse_payment_message(msg)
        assert result is None

    def test_invalid_amount_returns_none(self):
        msg = "微信支付\n收款金额：¥abc\n收款方：商户\n交易时间：2025-01-01 00:00:00"
        result = parse_payment_message(msg)
        assert result is None

    def test_no_chatroom_id_parses_anyway(self):
        """Without chatroom_id, title match alone should work."""
        msg = "微信支付\n金额：¥10.00\n商户：X\n交易时间：2025-01-01 00:00:00"
        result = parse_payment_message(msg)
        assert result is not None

    def test_payment_method_and_remark_optional(self):
        msg = "微信支付\n金额：¥10.00\n商户：X\n交易时间：2025-01-01 00:00:00"
        result = parse_payment_message(msg)
        assert result is not None
        assert result.payment_method == ""
        assert result.remark == ""

    def test_raw_content_preserved(self, sample_payment_full):
        result = parse_payment_message(sample_payment_full)
        assert result is not None
        assert result.raw_content == sample_payment_full

    def test_payment_record_is_dataclass(self, sample_payment_full):
        result = parse_payment_message(sample_payment_full)
        assert result is not None
        assert isinstance(result, PaymentRecord)
        assert hasattr(result, "amount_yuan")
        assert hasattr(result, "merchant")
        assert hasattr(result, "trade_time")


class TestIsWechatPayMessage:
    def test_payment_message_returns_true(self, sample_payment_full):
        assert is_wechat_pay_message(sample_payment_full) is True

    def test_non_payment_returns_false(self):
        assert is_wechat_pay_message("你好") is False

    def test_chatroom_filter(self):
        assert is_wechat_pay_message("微信支付 金额 ¥1", "weixinpay") is True
        assert is_wechat_pay_message("微信支付 金额 ¥1", "other") is False
