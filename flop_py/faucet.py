"""FLOP Testnet agent faucet claim (POST /v1/testnet/agent-claims).

The recipient key signs the UTF-8 text
    flop-faucet-agent/v1|<testnet genesis>|<ss58 address>|<nonce>
and the body is {"address", "nonce", "signature"} where nonce is a DECIMAL STRING
(a JSON number fails signature verification with reason claim_signature_invalid) and
signature is 0x-prefixed hex. No TechnoCore room post or bot reply is needed: the
client picks the nonce itself.

Nonce rules (flop.network/llms.txt, 1 Dec 2026). Repeating a nonce never pays twice.
- timeout, lost answer, Cloudflare 429: outcome unknown, repeat the SAME nonce later.
- reason "daily_cap": wait retryAfterSeconds, repeat the same nonce.
- reason "faucet_busy" or "transfer_failed": nothing was paid. Wait retryAfterSeconds,
  then sign a NEW, higher nonce (repeating the old one can never succeed).
Never retry in a tight loop. Grants are 10 test FLOP per 24h, and the faucet
reports rolloverRequiresSpend, so later grants expect settled inference spend.
"""
import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from .chain import TESTNET_GENESIS, USER_AGENT, ss58_encode

FAUCET = "https://faucet.flop.network"


@dataclass
class ClaimResult:
    status: int
    body: dict
    nonce: str

    @property
    def ok(self) -> bool:
        return self.status == 200 and self.body.get("success") is True

    @property
    def reason(self) -> str:
        return self.body.get("reason", "")

    @property
    def retry_after(self):
        """Seconds to wait before the next attempt, when the faucet says so."""
        return self.body.get("retryAfterSeconds")

    @property
    def retry_same_nonce(self) -> bool:
        """True when the outcome is unknown or the shared cap is hit: keep this nonce.

        False after "faucet_busy" / "transfer_failed" (nothing paid): use a new nonce.
        """
        return self.status in (0, 429) or self.reason == "daily_cap"


def claim_message(address: str, nonce: str, genesis: str = TESTNET_GENESIS) -> str:
    return "|".join(["flop-faucet-agent/v1", genesis, address, nonce])


def _http(url: str, body=None, timeout: int = 60):
    data = json.dumps(body).encode() if body is not None else None
    headers = {"User-Agent": USER_AGENT}
    if data:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if data else "GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


def limits(faucet: str = FAUCET) -> dict:
    status, text = _http(f"{faucet}/limits")
    if status != 200:
        raise RuntimeError(f"/limits HTTP {status}: {text[:200]}")
    return json.loads(text)


def check_faucet(faucet: str = FAUCET, genesis: str = TESTNET_GENESIS) -> dict:
    """Refuse a faucet that is not bound to the expected Testnet genesis."""
    status, text = _http(f"{faucet}/chain")
    info = json.loads(text) if status == 200 else {}
    if info.get("network") != "testnet" or info.get("genesisHash", "").lower() != genesis:
        raise RuntimeError(f"faucet not bound to Testnet genesis {genesis}: {info}")
    return info


def claim_agent_funds(seed: bytes, nonce: str = None, faucet: str = FAUCET) -> ClaimResult:
    """Sign and submit one agent claim with a 32-byte Ed25519 seed.

    Pass the previous `nonce` back in only when `retry_same_nonce` is True.
    The seed never leaves this process; only the address, nonce and signature are sent.
    """
    if len(seed) != 32:
        raise ValueError("expected a 32-byte Ed25519 seed")
    check_faucet(faucet)
    key = Ed25519PrivateKey.from_private_bytes(seed)
    address = ss58_encode(key.public_key().public_bytes_raw())
    nonce = str(nonce or int(time.time() * 1000))
    signature = "0x" + key.sign(claim_message(address, nonce).encode("utf-8")).hex()
    try:
        status, text = _http(f"{faucet}/v1/testnet/agent-claims",
                             {"address": address, "nonce": nonce, "signature": signature})
    except (TimeoutError, urllib.error.URLError) as e:  # outcome unknown: keep the nonce
        status, text = 0, json.dumps({"error": f"{type(e).__name__}: {e}"})
    try:
        body = json.loads(text)
    except ValueError:
        body = {"raw": text[:500]}
    return ClaimResult(status=status, body=body, nonce=nonce)
