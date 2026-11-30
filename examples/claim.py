"""Claim 10 test FLOP for an Ed25519 agent key.

    FLOP_SEED_FILE=/path/to/seed.hex python examples/claim.py

The seed file holds the 32-byte Ed25519 seed as hex (keep it chmod 600, never commit it).
A pending nonce is kept in .flop_pending_nonce so a 503 "busy" retries the same claim.
"""
import os
import pathlib

from flop_py import Chain, claim_agent_funds, fmt_flop, ss58_encode
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

seed = bytes.fromhex(pathlib.Path(os.environ["FLOP_SEED_FILE"]).read_text().strip().removeprefix("0x"))
address = ss58_encode(Ed25519PrivateKey.from_private_bytes(seed).public_key().public_bytes_raw())
pending = pathlib.Path(".flop_pending_nonce")

chain = Chain()
print("address", address, "balance", fmt_flop(chain.free_balance(address)))

res = claim_agent_funds(seed, nonce=pending.read_text() if pending.exists() else None)
print(res.status, res.body)
if res.retry_same_nonce:
    pending.write_text(res.nonce)
    print("faucet busy or rate-limited; the next run retries nonce", res.nonce)
else:
    pending.unlink(missing_ok=True)
