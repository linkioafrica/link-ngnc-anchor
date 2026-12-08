"""Run: .venv/bin/python app/integrations/test_validation.py (no database or Django settings needed)."""
import importlib.util
import pathlib
from decimal import Decimal
from types import SimpleNamespace

from django.core.exceptions import BadRequest

spec = importlib.util.spec_from_file_location(
    "validation", pathlib.Path(__file__).with_name("validation.py")
)
v = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)


class FakeTx(SimpleNamespace):
    STATUS = SimpleNamespace(incomplete="incomplete", pending_user_transfer_start="pending_user_transfer_start")
    MEMO_TYPES = SimpleNamespace(text="text")


GOOD = {"hashed": "aGVsbG8xMjM0NQ==", "externalId": "12345678901", "account": "0123456789 Access Bank"}


def run(kind, **params):
    tx = FakeTx(status="incomplete")
    v.apply_interactive_values(tx, {**GOOD, **params}, kind)
    return tx


def rejects(kind, **params):
    try:
        run(kind, **params)
    except BadRequest:
        return True
    return False


# Honest flows: fee computed here; a client-sent amount_fee is ignored.
tx = run("withdraw", amount="20000", amount_fee="-5000000")
assert (tx.amount_in, tx.amount_fee, tx.amount_out) == (20000, 760, 19240)
assert tx.to_address == GOOD["account"] and tx.memo_type == "text"
tx = run("deposit", amount="10000", amount_fee="-100000000")
assert (tx.amount_fee, tx.amount_out) == (Decimal("150.00"), Decimal("9850.00"))
assert run("deposit", amount="4999").amount_fee == 0
assert run("deposit", amount="100000").amount_fee == Decimal("1850.00")
# Real production withdrawals are often fractional (full-balance withdrawals).
tx = run("withdraw", amount="42799.13")
assert tx.amount_out == Decimal("42039.13")
assert run("withdraw", amount="15000.1234567").amount_in == Decimal("15000.1234567")

# Every bad value from the security report, plus format checks.
for bad in ["NaN", "1e22", "Infinity", "-100", "1", "100", "0.00000001", "10000.12345678", "", None, "abc"]:
    assert rejects("deposit", amount=bad), bad
    assert rejects("withdraw", amount=bad), bad
assert rejects("withdraw", amount="14999.99")
assert rejects("deposit", amount="2000001")
assert rejects("deposit", amount="5000", hashed="x'</script><script>window.__xss=1</script>")
assert rejects("deposit", amount="5000", hashed="A" * 60)
assert rejects("deposit", amount="5000", externalId="abc")
assert rejects("withdraw", amount="20000", account="0123456789 <b>x</b>")

# Re-running complete after submission is refused.
tx = FakeTx(status="pending_anchor")
try:
    v.apply_interactive_values(tx, {**GOOD, "amount": "20000"}, "withdraw")
    raise AssertionError("status guard missing")
except BadRequest:
    pass

print("ok")
