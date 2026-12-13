"""Keeps secrets out of anything sent to a client: API keys from the environment, and key-like URL parameters."""
import os
import re

_PARAM = re.compile(r"(?i)((?:api[-_]?key|apikey|key|token|secret|auth)=)[^&\s'\"]+")
_ENV = ("COINGECKO_API_KEY", "JUPITER_API_KEY", "CMC_API_KEY", "OPENAI_API_KEY", "SOLANA_RPC_URL", "BASE_RPC_URL",
        "DATABASE_URL", "CRON_SECRET")


def clean(text: object, limit: int = 120) -> str:
    s = str(text)
    for name in _ENV:
        v = (os.getenv(name) or "").strip()
        if len(v) >= 8:
            s = s.replace(v, "***")
    s = _PARAM.sub(r"\1***", s)
    return s[:limit]
