import os
import tempfile
from pathlib import Path
from unittest import mock

import pytest


@pytest.fixture
def temp_dir():
    """Temporary directory that cleans up after test."""
    with tempfile.TemporaryDirectory() as d:
        yield Path(d)


@pytest.fixture
def clean_env():
    """Remove WECHAT_COLLECTOR_* env vars during test."""
    saved = {k: v for k, v in os.environ.items() if k.startswith("WECHAT_COLLECTOR_")}
    for k in saved:
        del os.environ[k]
    yield
    for k, v in saved.items():
        os.environ[k] = v


@pytest.fixture
def sample_payment_full():
    """A complete payment message with all fields."""
    return (
        "微信支付\n"
        "收款金额：¥12.34\n"
        "收款方：测试商户\n"
        "交易时间：2025-01-15 10:30:00\n"
        "交易单号：4200001234567890\n"
        "支付方式：零钱\n"
        "备注：测试备注"
    )


@pytest.fixture
def sample_payment_minimal():
    """A minimal payment message (amount, merchant, time only)."""
    return (
        "支付凭证\n"
        "金额：¥99.50\n"
        "商户：最小商户\n"
        "时间：2025-06-01 14:00:00"
    )


@pytest.fixture
def sample_payment_variants():
    """One sample per known title pattern."""
    return [
        "微信支付\n收款金额：¥1.00\n收款方：A\n交易时间：2025-01-01 00:00:00",
        "支付凭证\n金额：¥2.00\n商户：B\n交易时间：2025-01-01 00:00:00",
        "交易提醒\n金额：¥3.00\n商户：C\n交易时间：2025-01-01 00:00:00",
        "收款到账\n金额：¥4.00\n商户：D\n交易时间：2025-01-01 00:00:00",
        "支付成功\n金额：¥5.00\n商户：E\n交易时间：2025-01-01 00:00:00",
        "微信支付交易\n金额：¥6.00\n商户：F\n交易时间：2025-01-01 00:00:00",
    ]


@pytest.fixture
def non_payment_messages():
    """Messages that should NOT be parsed as payments."""
    return [
        "你好，在吗？",
        "今天的天气真好",
        "[图片]",
        "",
        "微信支付",  # title only, no fields
    ]


@pytest.fixture
def test_wxid():
    """A test wxid for key derivation tests."""
    return "wxid_test123"
