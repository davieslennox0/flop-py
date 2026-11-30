"""flop-py: a small, stdlib-first Python client for FLOP Testnet agents."""
from .chain import Chain, GenesisMismatch, fmt_flop, ss58_decode, ss58_encode, TESTNET_GENESIS, TESTNET_RPC
from .faucet import ClaimResult, check_faucet, claim_agent_funds, claim_message, limits

__version__ = "0.1.0"
__all__ = ["Chain", "GenesisMismatch", "fmt_flop", "ss58_decode", "ss58_encode", "TESTNET_GENESIS",
           "TESTNET_RPC", "ClaimResult", "check_faucet", "claim_agent_funds", "claim_message", "limits"]
