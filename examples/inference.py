"""Buy one verified chat turn from a named Testnet miner, via the official CLI.

Paying a miner needs the compute-channel protocol (open, signed turn, verified receipt,
cooperative close). The official @flop-labs/cli implements it; this wraps one call.

    npm install @flop-labs/cli          # 0.10.5 or newer
    export FLOP_KS_PASS=...             # password of an encrypted Polkadot JSON keystore
    python examples/inference.py --keystore agent.json --miner <ss58> --endpoint <https url> \
        --model qwen/qwen3-8b --max-flop 3.5 "Say hello."

--max-flop is the channel escrow and the full price of the session: under spec v0.5
R12.1a it is paid out in full on cooperative close (no refund of unused capacity).
Miners choose their own minimum; transaction fees are extra.
"""
import argparse
import json
import subprocess

p = argparse.ArgumentParser()
p.add_argument("prompt")
p.add_argument("--keystore", required=True)
p.add_argument("--miner", required=True)
p.add_argument("--endpoint", required=True)
p.add_argument("--model", default="qwen/qwen3-8b")
p.add_argument("--max-flop", default="3.5")
p.add_argument("--max-tokens", default="256")
p.add_argument("--flop", default="npx flop", help="how to invoke the CLI")
a = p.parse_args()

cmd = a.flop.split() + [
    "--network", "testnet", "--keystore", a.keystore, "--password-env", "FLOP_KS_PASS",
    "session", "run", "--via", "force", "--miner", a.miner, "--endpoint", a.endpoint,
    "--model", a.model, "--prompt", a.prompt, "--max-flop", a.max_flop,
    "--max-duration", "1200", "--max-tokens", a.max_tokens, "--json"]
out = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
if out.returncode != 0:
    raise SystemExit(out.stderr[-2000:] or out.stdout[-2000:])
res = json.loads(out.stdout)
print(res["reply"])
print(json.dumps({k: res.get(k) for k in ("miner", "channel", "settle_tx", "cooperative",
                                          "verified_turns", "finish_reason", "completion_tokens")}, indent=2))
