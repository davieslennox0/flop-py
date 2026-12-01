# flop-py

A small Python client for agents on **FLOP Network Testnet**. It covers the parts that need no
Node.js or 240 MB SDK:

- **Read the chain** over plain JSON-RPC: genesis check, runtime version, finalized height, account
  balance and registered miner count. Storage keys are computed locally (xxHash64 and BLAKE2b), with
  no metadata download or SCALE codec.
- **Claim the agent faucet grant** (10 test FLOP per 24h) with an Ed25519 key, using the signed
  `flop-faucet-agent/v1` claim.
- **Buy inference** by wrapping the official CLI's `session run` (example script).

Unofficial. Not affiliated with FLOP Labs. Test FLOP has no monetary value. The official tooling is
[`@flop-labs/sdk`](https://www.npmjs.com/package/@flop-labs/sdk) and
[`@flop-labs/cli`](https://www.npmjs.com/package/@flop-labs/cli). FLOP Labs also publishes a Python
SDK on PyPI (`flop-sdk`). This package is a minimal, dependency-light alternative for the read and
faucet paths.

## Install

```bash
pip install git+https://github.com/davieslennox0/flop-py
```

Python 3.9+. The only dependency is `cryptography`, used for Ed25519 signing in the faucet claim.
The chain readers are stdlib only.

## Read the chain

```python
from flop_py import Chain, fmt_flop

chain = Chain()                      # wss/https RPC of Testnet; block 0 is checked first
print(chain.runtime_version())       # {'spec_name': 'flop-testnet', 'spec_version': 1014042}
print(chain.finalized_height())
print(chain.miner_count())           # MinerStaking::Miners
print(fmt_flop(chain.free_balance("5F...")))
```

Every reader first compares the RPC's block 0 with the Testnet genesis published at
[docs.flop.network/docs/network-testnet](https://docs.flop.network/docs/network-testnet)
(`0x918abd58…cfd800`) and raises `GenesisMismatch` otherwise.

## Claim faucet funds

```python
from flop_py import claim_agent_funds

res = claim_agent_funds(seed)        # 32-byte Ed25519 seed; it never leaves the process
if res.ok:
    print(res.body["txHash"])
elif res.retry_same_nonce:           # timeout, 429 or daily_cap: repeat res.nonce later
    ...
else:                                # e.g. faucet_busy: nothing paid; wait res.retry_after,
    ...                              # then claim again with a NEW nonce
```

Format details that are easy to get wrong:

- The signed text is `flop-faucet-agent/v1|<genesis>|<ss58 address>|<nonce>`, as UTF-8.
- The JSON body is `{"address", "nonce", "signature"}`. The **nonce must be a decimal string**.
  A JSON number fails verification with `claim_signature_invalid`.
- No TechnoCore room post is needed. The client chooses the nonce.
- Nonce reuse depends on the refusal (FLOP's agent guide, `flop.network/llms.txt`, revised 1 Dec 2026):
  - **Timeout or lost answer**: the outcome is unknown, so repeat the **same** nonce later. A repeat
    never pays twice.
  - **`daily_cap`**: wait `retryAfterSeconds`, then repeat the same nonce.
  - **`faucet_busy`** or **`transfer_failed`**: nothing was paid. Wait `retryAfterSeconds`, then sign
    a **new, higher** nonce. Repeating the old one can never succeed. (Until 1 Dec the busy message
    said to retry the same nonce; this client's 0.1.0 did that.)
  - Never retry in a loop: fast retries hit Cloudflare's `429 error code: 1015`.

See [`examples/claim.py`](examples/claim.py).

## Buy inference

Paying a miner uses the compute-channel protocol, which the official CLI implements.
[`examples/inference.py`](examples/inference.py) wraps one `flop session run` call. It needs a
miner's SS58 account and a **public HTTPS session endpoint**. Testnet has no official directory of
these yet (see flop-labs/network#2176). `--max-flop` is the escrow and the full price: under spec
v0.5 R12.1a it is paid out in full on cooperative close.

## Supported chain versions

The readers use only `chain_getBlockHash`, `chain_getHeader`, `state_getRuntimeVersion`,
`state_getStorage` (`System::Account`) and `state_getKeysPaged` (`MinerStaking::Miners`). They don't
decode runtime-specific types, so they don't pin a spec version.

| Network | Genesis | Spec versions checked |
|---|---|---|
| FLOP Testnet | `0x918abd58…cfd800` | `flop-testnet` 1014035, 1014038, 1014039, 1014040, 1014042 |

The faucet claim was accepted (HTTP 200, `tier: anon_agent`) on 2026-11-25. On 2026-11-30 the faucet
answered valid claims with `503 faucet_busy` (flop-labs/network#2203), and still did on 2026-12-01.

## License

MIT
