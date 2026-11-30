# Trading-Analyse-Tool (privat)

Analysiert Aktien, ETFs und Gold: Charts, Long-/Short-Signale aus technischen
Indikatoren, verständliche Erklärung (wann und warum steigend/fallend, wie verhalten),
Protokoll aller Analysen und **Papertrading mit virtuellem Geld**.

> **Echter Handel ist ausgeschlossen.** Das Tool hat keine Broker-Anbindung und kann
> keine Orders senden. Startet nicht, wenn Broker-Bibliotheken installiert sind, und
> ein Test schlägt fehl, falls jemand Order-Code hinzufügt.
> Die Auswertungen sind **keine Anlageberatung**.

## Installation (einmalig)

Voraussetzung: Python 3.10 oder neuer (https://www.python.org/downloads/ – unter Windows
beim Installieren „Add Python to PATH“ anhaken).

ZIP entpacken, im Ordner `trading-tool` ein Terminal öffnen und:

Windows:
```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

macOS / Linux:
```
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Starten

```
streamlit run app.py
```
Der Browser öffnet sich mit http://localhost:8501. (Vorher ggf. wieder `activate` wie oben.)

## Bedienung

- **Heute** (Startseite) – Tagesbericht: neue ▲ Kaufsignale Long, ▼ Einstiegssignale Short und
  ✕ Verkaufssignale (Long verkaufen / Short eindecken) der letzten 5 Handelstage, dazu
  Papertrading-Positionen mit Handlungsbedarf. Darunter alle Werte der Watchlist mit Signal.
- **Chart & Analyse** – Kerzenchart mit Durchschnitten (20/50/200), Bollinger-Bändern,
  Signal-Pfeilen, RSI und MACD; darunter die Erklärung mit Einstieg, Stop-Loss und Kursziel.
  Von hier aus lässt sich die Analyse protokollieren oder ein Papertrade eröffnen.
  Darunter **„Weitere Informationen“** von Yahoo Finance: Analysten-Konsens und Kursziel,
  nächste Quartalszahlen und Dividendentermine, Kennzahlen (KGV, Wachstum, Verschuldung;
  bei ETFs Volumen und Kosten) und aktuelle Nachrichten mit Quelle. Widerspricht etwas dem
  Signal oder erhöht das Risiko (z.B. Quartalszahlen in wenigen Tagen), erscheint ein ⚠️-Hinweis.
  Das technische Signal selbst wird dadurch nicht verändert.
- **Papertrading** – virtuelles Konto (Start 10.000), offene/geschlossene Positionen,
  Stop-Loss und Ziel werden beim Öffnen der Seite automatisch geprüft.
- **Protokoll** – alle gespeicherten Analysen mit Begründung; Vergleich mit der
  Kursentwicklung seitdem und Trefferquote; Export als CSV.

## ISIN zum Ordern

Zu jedem Wert zeigt das Tool die **ISIN** (Startseite, Tabelle, Chart-Seite mit Kopier-Knopf,
Papertrading). Damit findest du bei deiner Bank genau das richtige Wertpapier. Das Tool selbst
ordert nie. Vor jeder Order Name und ISIN im Depot vergleichen. Sonderfälle: Gold-Future (`GC=F`)
hat keine ISIN (stattdessen z.B. Xetra-Gold), US-ETFs wie SPY sind für Privatanleger in der EU meist
nicht kaufbar. ISINs lassen sich auf der Watchlist-Seite ergänzen oder ändern (mit Prüfziffer-Kontrolle).

## Aktualisieren

Kurse und Signale erneuern sich automatisch alle 15 Minuten. Mit **„🔄 Jetzt aktualisieren“** in der
Seitenleiste lädt die App sofort alles neu (Kurse, Signale, Analysten, Nachrichten).

## Watchlist bearbeiten

Seite **„Watchlist“** in der App: Werte hinzufügen (Yahoo-Kürzel, z.B. `TSLA`, `SIE.DE`, `SI=F`)
oder entfernen. Neue Kürzel werden bei Yahoo geprüft. Die Watchlist gehört zur Sicherung.
In der Übersicht lässt sich nach Gruppe filtern (Aktien DE, Aktien US, ETFs, Gold & Rohstoffe).

## Anpassen: `config/watchlist.yaml`

- **Start-Watchlist**: wird nur beim allerersten Start übernommen, danach gilt die App-Watchlist.
- **Schwellen**: ab welchem Score ein LONG/SHORT-Signal entsteht.
- **Eigene Strategien**: Bedingungen wie `[rsi, "<", 30]` oder `[close, ">", sma200]`.

## So entsteht das Signal

| Regel | Punkte | ▲ steigend | ▼ fallend |
|---|---|---|---|
| Kurs vs. 200-Tage-Linie | 1 | darüber | darunter |
| Ausrichtung 20/50/200 | 1 | 20 > 50 > 200 | 20 < 50 < 200 |
| Golden/Death Cross (letzte 10 Tage) | 2 | 50 kreuzt 200 nach oben | nach unten |
| RSI | 1 | unter 30 | über 70 |
| MACD-Kreuzung (letzte 3 Tage) | 1,5 | über Signallinie | darunter |
| Bollinger-Bänder | 1 | unter unterem Band | über oberem Band |
| Ausbruch 20-Tage-Spanne | 1,5 | über 20-Tage-Hoch | unter 20-Tage-Tief |
| eigene Strategien | frei | | |

Einstieg: Summe ≥ 2,5 → Kaufsignal LONG, ≤ −2,5 → Einstiegssignal SHORT.
Ausstieg (Verkaufssignal): ein LONG endet erst, wenn die Summe auf 0 oder darunter fällt (nichts spricht mehr dafür),
ein SHORT, wenn sie auf 0 oder darüber steigt. Diese „Hysterese“ verhindert ständiges Hin- und
Herspringen. Alle Schwellen stehen in `config/watchlist.yaml` unter `signal`.
Stop-Loss = 2 × ATR (durchschnittliche Tagesschwankung), Ziel = nächster Widerstand/Unterstützung.

## Demo-Modus

Ist Yahoo Finance nicht erreichbar, zeigt das Tool zufällig erzeugte **Demo-Daten** mit
deutlichem Warnhinweis an. Dann sind die Signale nur ein Funktionstest.

## Tests

```
python -m pytest -q
```

## Daten

Protokoll und Papertrading liegen in `data/trading_tool.sqlite`. Löschen = Neustart.

## Online auf dem iPad (Streamlit Community Cloud)

1. In Safari https://share.streamlit.io öffnen → „Continue with GitHub“.
2. „Create app“ → „Deploy a public app from GitHub“ bzw. eigenes Repository wählen:
   Repository `trading-tool`, Branch `main`, Datei `app.py`.
3. Unter „Advanced settings“ Python 3.12 wählen → „Deploy“. Der erste Start dauert einige Minuten.
4. In den App-Einstellungen („Sharing“) prüfen, dass nur du Zugriff hast.
5. In Safari: Teilen-Symbol → „Zum Home-Bildschirm“ – dann startet das Tool wie eine App.

Hinweise:
- Wird die App einige Tage nicht genutzt, schläft sie ein; beim Öffnen auf „Wake up“ tippen.
- Gespeicherte Daten können bei Neustarts verloren gehen: In der Seitenleiste unter
  „💾 Sicherung“ regelmäßig eine Sicherung herunterladen und bei Bedarf wieder einspielen.
