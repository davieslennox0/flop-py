from flop_py.chain import ss58_decode, ss58_encode, storage_prefix, twox128
from flop_py.faucet import claim_message


def test_twox128_known_values():
    assert twox128("System").hex() == "26aa394eea5630e07c48ae0c9558cef7"
    assert storage_prefix("System", "Account").hex().endswith("b99d880ec681799c0cf30e8886371da9")


def test_ss58_roundtrip():
    alice = "5GrwvaEF5zXb26Fz9rcQpDWS57CtERHpNehXCPcNoHGKutQY"
    assert ss58_encode(ss58_decode(alice)) == alice


def test_claim_message_format():
    m = claim_message("5Addr", "123")
    assert m == "flop-faucet-agent/v1|0x918abd58fb16306b30ef3886514cfaebffecb4de43e82b6f8ec4795c43cfd800|5Addr|123"
