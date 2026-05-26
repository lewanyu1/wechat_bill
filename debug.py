"""
Debug script — run each step to verify the pipeline.
Usage: python debug.py
"""

import sys
from src.utils.logger import setup_logger

setup_logger(level="DEBUG")


def step1_env():
    """Step 1: Verify imports."""
    print("=" * 50)
    print("Step 1: Environment check")
    print("=" * 50)
    from src.app import App
    from src.core.discover import discover_accounts
    from src.core.decrypt import decrypt_to_tempfile
    from src.core.reader import MessageReader
    from src.core.parser import parse_payment_message
    from src.core.health import check_wechat_process
    print("All imports OK")
    print(f"WeChat running: {check_wechat_process()}")


def step2_discover():
    """Step 2: Discover WeChat accounts."""
    print("\n" + "=" * 50)
    print("Step 2: Account discovery")
    print("=" * 50)
    from src.core.discover import discover_accounts

    accounts = discover_accounts()
    if not accounts:
        print("FAILED: No accounts found. Check wechat_data_dir() in platform.py")
        return None

    for a in accounts:
        print(f"  wxid: {a.wxid}")
        print(f"  data_dir: {a.data_dir}")
        print(f"  msg_db: {a.msg_db_path}  ({a.msg_db_path.stat().st_size if a.msg_db_path.exists() else 'MISSING'} bytes)")
        print(f"  valid: {a.is_valid}")
        print()
    return accounts


def step3_decrypt(account):
    """Step 3: Decrypt database."""
    print("=" * 50)
    print("Step 3: Decryption")
    print("=" * 50)
    from src.core.decrypt import decrypt_to_tempfile
    from src.core.reader import MessageReader

    tmp = decrypt_to_tempfile(account.msg_db_path, account.wxid)
    reader = MessageReader(tmp)

    tables = reader.table_names()
    print(f"Decrypted OK, {len(tables)} tables found:")
    for t in tables:
        print(f"  - {t}")
    return reader, tmp


def step4_schema(reader):
    """Step 4: Inspect table schemas."""
    print("\n" + "=" * 50)
    print("Step 4: Table schemas")
    print("=" * 50)
    for t in reader.table_names():
        print(f"\n  [{t}]")
        for col in reader.table_schema(t):
            print(f"    {col['name']:30s} {col['type']}")


def step5_parse():
    """Step 5: Test payment message parser."""
    print("\n" + "=" * 50)
    print("Step 5: Parser test")
    print("=" * 50)
    from src.core.parser import parse_payment_message

    # Sample WeChat Pay messages — replace with real ones
    samples = [
        "微信支付\n收款金额：¥12.34\n收款方：测试商户\n交易时间：2025-01-15 10:30:00\n交易单号：4200001234567890\n支付方式：零钱",
        "支付凭证\n金额：¥56.78\n商户：另一商户\n交易时间：2025-01-15 11:00:00\n支付方式：银行卡",
    ]

    for i, msg in enumerate(samples):
        result = parse_payment_message(msg)
        print(f"\n  Sample {i + 1}:")
        if result:
            print(f"    amount:  ¥{result.amount_yuan}")
            print(f"    merchant: {result.merchant}")
            print(f"    time:     {result.trade_time}")
            print(f"    trade_no: {result.trade_no}")
            print(f"    method:   {result.payment_method}")
        else:
            print("    FAILED to parse")


def step6_push():
    """Step 6: Test pusher (dry run against configured API)."""
    print("\n" + "=" * 50)
    print("Step 6: Push test")
    print("=" * 50)
    from src.sync.pusher import Pusher
    from src.storage.config import settings

    print(f"API URL: {settings.api_url}")
    print(f"API Key: {'set' if settings.api_key else 'NOT SET'}")

    if not settings.api_key:
        print("SKIP: No API key configured, set WECHAT_COLLECTOR_API_KEY")
        return

    pusher = Pusher()
    test_records = [{
        "amount_yuan": 1.00,
        "merchant": "debug_test",
        "trade_time": "2025-01-01 00:00:00",
        "trade_no": "debug_001",
        "payment_method": "test",
        "remark": "debug",
        "record_id": "debug_001",
    }]
    try:
        pusher.enqueue(test_records)
        pusher.flush()
        print("Push sent — check server response in logs")
    except Exception as e:
        print(f"Push failed (expected if server not running): {e}")
    finally:
        pusher.close()


if __name__ == "__main__":
    step1_env()

    accounts = step2_discover()
    if not accounts:
        sys.exit(1)

    reader, tmp = step3_decrypt(accounts[0])

    step4_schema(reader)

    step5_parse()

    step6_push()

    print("\n" + "=" * 50)
    print("All debug steps complete")
    print("=" * 50)
