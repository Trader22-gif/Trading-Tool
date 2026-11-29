"""Wächter: Echter Handel ist absolut verboten.

Schlägt fehl, sobald Broker-Bibliotheken oder Order-Funktionen ins Projekt kommen.
"""
import re
from pathlib import Path

from core.safety import BANNED_MODULES, BANNED_PACKAGES, installed_banned_modules

ROOT = Path(__file__).resolve().parent.parent
EXCLUDE = {ROOT / "core" / "safety.py", Path(__file__).resolve()}

ORDER_PATTERNS = [
    r"\bsubmit_order\b", r"\bplace_order\b", r"\bplaceOrder\b", r"\bcreate_order\b",
    r"\bcreate_market_order\b", r"\bcreate_limit_order\b", r"\bnew_order\b",
    r"\border_send\b", r"\bmarket_order\b", r"\blimit_order\b",
    r"api\.alpaca\.markets", r"api\.binance\.com", r"fxtrade\.oanda\.com",
]


def py_files():
    return [p for p in ROOT.rglob("*.py") if p.resolve() not in EXCLUDE and ".venv" not in p.parts]


def test_requirements_have_no_broker_packages():
    reqs = (ROOT / "requirements.txt").read_text().lower()
    names = {re.split(r"[<>=!~\[ ;]", l.strip())[0] for l in reqs.splitlines()
             if l.strip() and not l.startswith("#")}
    assert not names & {p.lower() for p in BANNED_PACKAGES}


def test_no_broker_imports_in_code():
    pat = re.compile(r"^\s*(?:import|from)\s+(" + "|".join(map(re.escape, BANNED_MODULES)) + r")\b",
                     re.M)
    hits = [str(p) for p in py_files() if pat.search(p.read_text(encoding="utf-8"))]
    assert not hits, f"Broker-Import gefunden: {hits}"


def test_no_order_functions_in_code():
    pat = re.compile("|".join(ORDER_PATTERNS))
    hits = [str(p) for p in py_files() if pat.search(p.read_text(encoding="utf-8"))]
    assert not hits, f"Order-Code gefunden: {hits}"


def test_paper_module_has_no_network():
    src = (ROOT / "core" / "paper.py").read_text(encoding="utf-8")
    for mod in ["requests", "urllib", "http", "socket", "httpx", "aiohttp", "yfinance", "websocket"]:
        assert not re.search(rf"^\s*(import|from)\s+{mod}\b", src, re.M)


def test_no_broker_library_installed():
    assert installed_banned_modules() == []
