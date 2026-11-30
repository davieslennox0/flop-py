"""Read-only FLOP Testnet helpers over plain JSON-RPC (stdlib only).

Every reader first checks block 0 against the published Testnet genesis, so a wrong or
hostile RPC is refused before anything it says is trusted. Storage keys are computed
locally (xxHash64 / BLAKE2b), so no metadata download or SCALE codec is needed.
"""
import hashlib
import json
import urllib.request

TESTNET_RPC = "https://testnet.flop.network/"
# Published at https://docs.flop.network/docs/network-testnet
TESTNET_GENESIS = "0x918abd58fb16306b30ef3886514cfaebffecb4de43e82b6f8ec4795c43cfd800"
SS58_PREFIX = 42
DECIMALS = 18
USER_AGENT = "flop-py/0.1"

_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


class GenesisMismatch(RuntimeError):
    pass


class Chain:
    def __init__(self, rpc_url: str = TESTNET_RPC, genesis: str = TESTNET_GENESIS, timeout: int = 20):
        self.rpc_url, self.genesis, self.timeout = rpc_url, genesis.lower(), timeout
        self._verified = False

    def rpc(self, method: str, params=None):
        body = json.dumps({"id": 1, "jsonrpc": "2.0", "method": method, "params": params or []}).encode()
        req = urllib.request.Request(self.rpc_url, data=body, headers={
            "Content-Type": "application/json", "User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            out = json.loads(r.read())
        if "error" in out:
            raise RuntimeError(f"{method}: {out['error']}")
        return out["result"]

    def verify_genesis(self):
        got = self.rpc("chain_getBlockHash", [0]).lower()
        if got != self.genesis:
            raise GenesisMismatch(f"RPC genesis {got} != expected {self.genesis}")
        self._verified = True

    def _checked(self):
        if not self._verified:
            self.verify_genesis()

    def runtime_version(self) -> dict:
        self._checked()
        r = self.rpc("state_getRuntimeVersion")
        return {"spec_name": r["specName"], "spec_version": r["specVersion"]}

    def finalized_height(self) -> int:
        self._checked()
        head = self.rpc("chain_getFinalizedHead")
        return int(self.rpc("chain_getHeader", [head])["number"], 16)

    def free_balance(self, address: str) -> int:
        """Free balance in base units (10**18 = 1 FLOP); 0 if the account doesn't exist."""
        self._checked()
        acct = ss58_decode(address)
        key = storage_prefix("System", "Account") + hashlib.blake2b(acct, digest_size=16).digest() + acct
        raw = self.rpc("state_getStorage", ["0x" + key.hex()])
        if not raw:
            return 0
        data = bytes.fromhex(raw[2:])
        return int.from_bytes(data[16:32], "little")  # AccountInfo: 4x u32, then data.free: u128

    def count_map_entries(self, pallet: str, item: str) -> int:
        self._checked()
        prefix = "0x" + storage_prefix(pallet, item).hex()
        total, start = 0, None
        while True:
            keys = self.rpc("state_getKeysPaged", [prefix, 1000] + ([start] if start else []))
            total += len(keys)
            if len(keys) < 1000:
                return total
            start = keys[-1]

    def miner_count(self) -> int:
        """Registered miners (MinerStaking::Miners)."""
        return self.count_map_entries("MinerStaking", "Miners")


def fmt_flop(base_units: int) -> str:
    return f"{base_units / 10**DECIMALS:,.4f} FLOP"


# --- SS58 --------------------------------------------------------------------------------

def ss58_encode(pubkey: bytes, prefix: int = SS58_PREFIX) -> str:
    body = bytes([prefix]) + pubkey
    raw = body + hashlib.blake2b(b"SS58PRE" + body, digest_size=64).digest()[:2]
    n, s = int.from_bytes(raw, "big"), ""
    while n:
        n, r = divmod(n, 58)
        s = _B58[r] + s
    return "1" * (len(raw) - len(raw.lstrip(b"\0"))) + s


def ss58_decode(address: str, prefix: int = SS58_PREFIX) -> bytes:
    n = 0
    for c in address:
        n = n * 58 + _B58.index(c)
    raw = n.to_bytes(35, "big")
    body, check = raw[:33], raw[33:]
    if body[0] != prefix or hashlib.blake2b(b"SS58PRE" + body, digest_size=64).digest()[:2] != check:
        raise ValueError(f"bad SS58 address: {address}")
    return body[1:]


# --- Substrate storage hashing -----------------------------------------------------------

def _xxh64(data: bytes, seed: int) -> int:
    P1, P2, P3, P4, P5 = (0x9E3779B185EBCA87, 0xC2B2AE3D27D4EB4F, 0x165667B19E3779F9,
                          0x85EBCA77C2B2AE63, 0x27D4EB2F165667C5)
    M = (1 << 64) - 1
    rotl = lambda x, r: ((x << r) | (x >> (64 - r))) & M

    def rnd(acc, lane):
        return (rotl((acc + lane * P2) & M, 31) * P1) & M

    n, i = len(data), 0
    if n >= 32:
        v = [(seed + P1 + P2) & M, (seed + P2) & M, seed & M, (seed - P1) & M]
        while i + 32 <= n:
            for k in range(4):
                v[k] = rnd(v[k], int.from_bytes(data[i + 8 * k:i + 8 * k + 8], "little"))
            i += 32
        h = (rotl(v[0], 1) + rotl(v[1], 7) + rotl(v[2], 12) + rotl(v[3], 18)) & M
        for x in v:
            h = ((h ^ rnd(0, x)) * P1 + P4) & M
    else:
        h = (seed + P5) & M
    h = (h + n) & M
    while i + 8 <= n:
        h = (rotl(h ^ rnd(0, int.from_bytes(data[i:i + 8], "little")), 27) * P1 + P4) & M
        i += 8
    if i + 4 <= n:
        h = (rotl(h ^ (int.from_bytes(data[i:i + 4], "little") * P1) & M, 23) * P2 + P3) & M
        i += 4
    while i < n:
        h = (rotl(h ^ (data[i] * P5) & M, 11) * P1) & M
        i += 1
    h ^= h >> 33; h = (h * P2) & M; h ^= h >> 29; h = (h * P3) & M; h ^= h >> 32
    return h


def twox128(name: str) -> bytes:
    b = name.encode()
    return _xxh64(b, 0).to_bytes(8, "little") + _xxh64(b, 1).to_bytes(8, "little")


def storage_prefix(pallet: str, item: str) -> bytes:
    return twox128(pallet) + twox128(item)
