# Projektregeln

- ABSOLUTES VERBOT: Kein echter Handel. Keine Broker-/Börsen-APIs, keine Order-Funktionen,
  keine Broker-Zugangsdaten. Nur Analyse und Papertrading (lokal in SQLite).
  `core/safety.py` und `tests/test_no_live_trading.py` dürfen nicht abgeschwächt werden.
- Texte für den Nutzer auf Deutsch, Zahlen im deutschen Format (1.234,56).
- Jede Erklärung enthält den Hinweis „keine Anlageberatung“.
- Vor Änderungen abschließen: `python -m pytest -q`.
