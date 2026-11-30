"""Trading-Analyse-Tool – nur Analyse und Papertrading.

Start:  streamlit run app.py
Echter Handel ist ausgeschlossen (siehe core/safety.py).
"""
from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

try:
    from zoneinfo import ZoneInfo
    TZ = ZoneInfo("Europe/Berlin")
except Exception:  # noqa: BLE001
    TZ = None


def now_de() -> datetime:
    return datetime.now(TZ) if TZ else datetime.now()

import pandas as pd
import streamlit as st

from core import backup, daily, fundamentals, journal, watchlist
from core.charts import price_chart
from core.config import load_config
from core.data import fetch_yahoo, load_prices, yahoo_reachable
from core.db import connect
from core.explain import explain
from core.indicators import add_indicators
from core.paper import PaperAccount
from core.safety import LiveTradingForbidden, assert_no_live_trading
from core.signals import analyze, position_state, score_series

st.set_page_config(page_title="Trading-Analyse", page_icon="📈", layout="wide")

try:
    assert_no_live_trading()
except LiveTradingForbidden as e:
    st.error(str(e))
    st.stop()

cfg = load_config()
con = connect()
account = PaperAccount(con)
watchlist.seed_from_config(con, cfg)
watchlist.fill_isins_from_config(con, cfg)
SYMBOLS = {s["symbol"]: s for s in watchlist.load(con)}
ICON = {"LONG": "▲ LONG", "SHORT": "▼ SHORT", "NEUTRAL": "● NEUTRAL"}


def de(x: float, nd: int = 2, sign: bool = False) -> str:
    return f"{x:{'+' if sign else ''},.{nd}f}".replace(",", "X").replace(".", ",").replace("X", ".")


@st.cache_data(ttl=900, show_spinner="Lade Kursdaten …")
def get_data(symbol: str, period: str):
    pdata = load_prices(symbol, period)
    return pdata.df, pdata.source


@st.cache_data(ttl=900, show_spinner=False)
def get_many(symbols: tuple[str, ...], period: str = "2y") -> dict:
    """Lädt viele Werte parallel. Ergebnis je Symbol: (df, source) oder Fehlertext."""
    def one(sym):
        try:
            p = load_prices(sym, period)
            return sym, (p.df, p.source)
        except Exception as e:  # noqa: BLE001
            return sym, str(e)
    with ThreadPoolExecutor(max_workers=8) as ex:
        return dict(ex.map(one, symbols))


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def get_infos(symbols: tuple[str, ...]) -> dict:
    """Analysten, Termine, Kennzahlen, Nachrichten – parallel, 6 Std. zwischengespeichert."""
    with ThreadPoolExecutor(max_workers=6) as ex:
        return dict(zip(symbols, ex.map(fundamentals.fetch, symbols)))


@st.cache_data(ttl=900, show_spinner=False)
def data_stamp() -> datetime:
    """Zeitpunkt, zu dem der aktuelle Datenstand geladen wurde (gleiche Laufzeit wie der Kurs-Cache)."""
    return now_de()


def go_details(sym: str):
    st.session_state["page"] = "Chart & Analyse"
    st.session_state["chart_sym"] = sym


def get_analysis(symbol: str, period: str = "2y"):
    df, source = get_data(symbol, period)
    ind = add_indicators(df)
    a = analyze(symbol, ind, cfg)
    return ind, a, source


def md_escape(text: str) -> str:
    """Fremden Text (Nachrichten) sicher in Markdown einsetzen."""
    for ch in "\\`*_{}[]()<>#+|!~$":
        text = text.replace(ch, "\\" + ch)
    return text


def isin_of(sym: str) -> str | None:
    return SYMBOLS.get(sym, {}).get("isin")


def isin_txt(sym: str) -> str:
    i = isin_of(sym)
    return f"ISIN {i}" if i else "ISIN fehlt"


def explain_for(a) -> "object":
    ex = explain(a)
    ex.isin = isin_of(a.symbol)
    return ex


def label(sym: str) -> str:
    s = SYMBOLS.get(sym, {})
    return f"{s.get('name', sym)} ({sym})"


# --- Seitenleiste ------------------------------------------------------------
st.sidebar.title("📈 Trading-Analyse")
page = st.sidebar.radio("Bereich", ["Heute", "Chart & Analyse", "Papertrading", "Protokoll",
                                   "Watchlist"], key="page")
if st.sidebar.button("🔄 Jetzt aktualisieren", width="stretch",
                     help="Kurse, Signale, Analysten und Nachrichten neu laden"):
    for fn in (get_data, get_many, get_infos, data_stamp):
        fn.clear()
    from core import data as _data
    _data._REACH.update(ok=None, checked=0.0)
    st.toast("Daten werden neu geladen …", icon="🔄")
st.sidebar.caption(f"Datenstand: {data_stamp():%d.%m.%Y, %H:%M} Uhr · "
                   "erneuert sich sonst automatisch alle 15 Min.")
st.sidebar.caption("Nur Analyse und Papertrading mit virtuellem Geld. "
                   "Echter Handel ist in diesem Tool gesperrt.")


with st.sidebar.expander("💾 Sicherung"):
    st.caption("Online-Hosting kann gespeicherte Daten bei Neustarts löschen. "
               "Lade regelmäßig eine Sicherung herunter.")
    st.download_button("Sicherung herunterladen", backup.export_json(con).encode("utf-8"),
                       file_name="trading-tool-sicherung.json", mime="application/json")
    up = st.file_uploader("Sicherung einspielen", type=["json"])
    if up is not None and st.button("Einspielen (ersetzt alle Daten)"):
        try:
            n = backup.import_json(con, up.getvalue())
            st.success(f"Wiederhergestellt: {n['positions']} Position(en), {n['analyses']} Analyse(n). "
                       "Seite wird neu geladen …")
            st.rerun()
        except (ValueError, KeyError) as e:
            st.error(f"Sicherung ungültig: {e}")


def demo_warning(source: str):
    if source == "demo":
        st.warning("Yahoo Finance ist nicht erreichbar – angezeigt werden **Demo-Daten** "
                   "(zufällig erzeugt). Die Analyse ist dann nur ein Funktionstest.", icon="⚠️")


# --- Heute: Tagesbericht + Übersicht ----------------------------------------
def event_card(e: daily.Event, verb: str, fi: fundamentals.Info | None = None, signal: str = ""):
    with st.container(border=True):
        top = st.columns([5, 2])
        chg = e.change_pct
        seit = f" · seitdem {de(chg, 1, True)} %" if chg is not None and e.days_ago > 0 else ""
        top[0].markdown(f"**{label(e.symbol)}** · `{isin_txt(e.symbol)}`  \n{verb} {e.when} "
                        f"({e.date:%d.%m.}) · Kurs {de(e.price_now)}{seit}")
        top[1].button("Details", key=f"det_{e.kind}_{e.symbol}", on_click=go_details, args=(e.symbol,))
        info = []
        if e.reasons:
            info.append("Gründe: " + ", ".join(e.reasons[:3]))
        if e.stop is not None:
            info.append(f"Stop-Loss ≈ {de(e.stop)} · Ziel ≈ {de(e.target)}")
        if info:
            st.caption(" · ".join(info))
        if fi is not None:
            line = fundamentals.short_line(fi, e.price_now)
            if line:
                st.caption("📊 " + line)
            for h in fundamentals.checks(fi, signal, e.price_now):
                if h.level == "warnung":
                    st.markdown(f"⚠️ {h.text}")


if page == "Heute":
    st.header(f"Tagesbericht vom {now_de():%d.%m.%Y}")
    with st.spinner(f"Analysiere {len(SYMBOLS)} Werte …"):
        data = get_many(tuple(SYMBOLS), "2y")
    results, errors, any_demo = {}, {}, False
    for sym in SYMBOLS:
        d = data.get(sym)
        if isinstance(d, str) or d is None:
            errors[sym] = d or "keine Daten"
            continue
        df, source = d
        try:
            ind = add_indicators(df)
            results[sym] = (ind, analyze(sym, ind, cfg), source)
            any_demo |= source == "demo"
        except Exception as e:  # noqa: BLE001
            errors[sym] = str(e)
    if any_demo:
        demo_warning("demo")

    report = daily.build_report([(a, SYMBOLS[s]["name"]) for s, (_, a, _) in results.items()],
                                account.open_positions())
    st.caption(f"Signale der letzten {daily.WINDOW} Handelstage für {len(results)} Werte. "
               "Neueste zuerst.")
    ev_syms = tuple(sorted({e.symbol for e in report.kauf_long + report.einstieg_short + report.verkauf}))
    with st.spinner("Lade Analysten, Termine und Nachrichten …"):
        infos = get_infos(ev_syms) if ev_syms else {}

    st.subheader(f"▲ Kaufsignale Long ({len(report.kauf_long)})")
    for e in report.kauf_long:
        event_card(e, "Kaufsignal", infos.get(e.symbol), "LONG")
    if not report.kauf_long:
        st.write("Zurzeit keine neuen Kaufsignale.")

    st.subheader(f"▼ Einstiegssignale Short ({len(report.einstieg_short)})")
    for e in report.einstieg_short:
        event_card(e, "Short-Signal", infos.get(e.symbol), "SHORT")
    if not report.einstieg_short:
        st.write("Zurzeit keine neuen Short-Signale.")

    st.subheader(f"✕ Verkaufssignale ({len(report.verkauf)})")
    for e in report.verkauf:
        event_card(e, "Long verkaufen –" if e.kind == daily.VERKAUF_LONG else "Short eindecken –",
                   infos.get(e.symbol), "")
    if not report.verkauf:
        st.write("Zurzeit keine Verkaufssignale.")

    if account.open_positions():
        st.subheader(f"🔔 Deine Papertrading-Positionen ({len(report.alerts)} mit Handlungsbedarf)")
        for al in report.alerts:
            st.warning(f"**{label(al.symbol)}** ({al.side}, {isin_txt(al.symbol)}): {al.text}")
        if not report.alerts:
            st.write("Alle offenen Positionen passen zum aktuellen Signal.")

    st.caption("📊 = Zusatzinfos von Yahoo Finance (Analysten, Kursziel, Termine). "
               "⚠️ = Zusatzinfo widerspricht dem Signal oder erhöht das Risiko.")
    st.caption("Kaufsignal = Score steigt über +2,5 · Short-Signal = Score fällt unter −2,5 · "
               "Verkaufssignal = ein bestehendes Signal endet, weil der Score auf 0 zurückgeht. "
               "Automatische technische Auswertung – keine Anlageberatung.")
    if errors:
        with st.expander(f"⚠️ {len(errors)} Werte konnten nicht geladen werden"):
            for sym, err in errors.items():
                st.write(f"{label(sym)}: {err}")

    st.divider()
    st.subheader("Alle Werte")
    present = [g for g in watchlist.GROUPS if any(m["grp"] == g for m in SYMBOLS.values())]
    grp = st.radio("Gruppe", ["Alle"] + present, horizontal=True)
    only_signals = st.toggle("Nur LONG/SHORT-Signale zeigen")
    rows = []
    for sym, meta in SYMBOLS.items():
        if grp != "Alle" and meta["grp"] != grp:
            continue
        if sym in errors:
            rows.append({"Wert": label(sym), "ISIN": isin_of(sym) or "–", "Signal": f"⚠️ {errors[sym]}",
                         "Gruppe": meta["grp"]})
            continue
        ind, a, _ = results[sym]
        if only_signals and a.signal == "NEUTRAL":
            continue
        prev = ind["Close"].iloc[-2]
        ev = a.events
        seit = f"{ev.since:%d.%m.%Y}" if ev and a.signal != "NEUTRAL" else ""
        rows.append({
            "Wert": label(sym), "ISIN": isin_of(sym) or "–", "Signal": ICON[a.signal], "Seit": seit, "Score": de(a.score, 1, True),
            "Kurs": de(a.close), "Tag %": de((a.close / prev - 1) * 100) + " %",
            "RSI": de(a.values.get("rsi", float("nan")), 0),
            "Gründe": ", ".join(f"{'↑' if d > 0 else '↓'} {r.name}" for r, d in a.hits),
            "Gruppe": meta["grp"], "Stand": a.date.strftime("%d.%m.%Y"),
        })
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    st.caption("▲ LONG = steigende Kurse wahrscheinlicher · ▼ SHORT = fallende Kurse "
               "wahrscheinlicher · ● NEUTRAL = keine klare Richtung. Details unter „Chart & Analyse“.")
    if st.button("Alle Analysen ins Protokoll schreiben"):
        n = 0
        for sym, (_, a, source) in results.items():
            journal.log_analysis(con, a, explain_for(a), source)
            n += 1
        st.success(f"{n} Analysen protokolliert.")

# --- Chart & Analyse ---------------------------------------------------------
elif page == "Chart & Analyse":
    c1, c2 = st.columns([3, 1])
    if st.session_state.get("chart_sym") not in SYMBOLS:
        st.session_state.pop("chart_sym", None)
    sym = c1.selectbox("Wert", list(SYMBOLS), format_func=label, key="chart_sym")
    period = c2.selectbox("Zeitraum", ["1y", "2y", "5y"], index=1,
                          format_func={"1y": "1 Jahr", "2y": "2 Jahre", "5y": "5 Jahre"}.get)
    try:
        ind, a, source = get_analysis(sym, period)
    except Exception as e:  # noqa: BLE001
        st.error(f"Analyse nicht möglich: {e}")
        st.stop()
    demo_warning(source)
    ex = explain_for(a)

    _, score, _ = score_series(ind, cfg)
    sigs = position_state(score, cfg)
    dark = st.get_option("theme.base") == "dark"
    st.plotly_chart(price_chart(ind, sigs, label(sym), dark=dark), width="stretch")

    st.subheader(ex.headline)
    entry = SYMBOLS.get(sym, {"symbol": sym})
    if entry.get("isin"):
        ci = st.columns([2, 3])
        ci[0].code(entry["isin"], language=None)
        ci[1].caption("ISIN zum Ordern bei deiner Bank (Knopf rechts im Feld kopiert sie). "
                      "Vor der Order Name und ISIN im Depot vergleichen.")
    note = watchlist.order_note(entry)
    if note:
        st.info(note, icon="ℹ️")
    m = st.columns(4)
    m[0].metric("Kurs", de(a.close))
    m[1].metric("Score", de(a.score, 1, True), help="Summe der gewichteten Regeln")
    m[2].metric("RSI", de(a.values.get("rsi", 0), 1))
    m[3].metric("Stand", a.date.strftime("%d.%m.%Y"))
    st.write(ex.summary)
    l, r = st.columns(2)
    with l:
        st.markdown("**Spricht für steigende Kurse**")
        for t in ex.reasons_up or ["Kein Indikator."]:
            st.markdown(f"- {t}")
    with r:
        st.markdown("**Spricht für fallende Kurse**")
        for t in ex.reasons_down or ["Kein Indikator."]:
            st.markdown(f"- {t}")
    st.markdown("**Wie verhalten?**")
    for t in ex.behaviour:
        st.markdown(f"- {t}")
    st.caption(ex.disclaimer)

    fi = get_infos((sym,)).get(sym) or fundamentals.Info(sym)
    hints = fundamentals.checks(fi, a.signal, a.close)
    ex.hints = [h.text for h in hints]
    st.subheader("Weitere Informationen")
    if fi.error and not (fi.kind or fi.news):
        st.info("Zusatzinformationen von Yahoo Finance sind gerade nicht abrufbar.", icon="ℹ️")
    for h in hints:
        (st.warning if h.level == "warnung" else st.info)(h.text, icon=h.icon)
    cols = st.columns(2)
    with cols[0]:
        st.markdown("**Analysten**")
        if fi.has_analysts:
            lines = []
            if fi.rating_de:
                lines.append(f"Konsens: **{fi.rating_de}** ({fi.analysts} Analysten"
                             + (f", Note {de(fi.rating_mean, 1)} von 1 = Starker Kauf bis 5 = Verkaufen)"
                                if fi.rating_mean is not None else ")"))
            up = fundamentals.upside(fi, a.close)
            if up is not None:
                spanne = (f" (Spanne {de(fi.target_low)}–{de(fi.target_high)})"
                          if fi.target_low and fi.target_high else "")
                lines.append(f"Mittleres Kursziel: **{de(fi.target_mean)}** {fi.currency or ''}, "
                             f"{de(up, 1, True)} % zum aktuellen Kurs{spanne}")
            for ln in lines:
                st.markdown(f"- {ln}")
        else:
            st.write("Keine Analystendaten (bei ETFs, Rohstoffen und kleineren Werten üblich).")
        st.markdown("**Termine**")
        termine = []
        if fi.earnings_date:
            termine.append(f"Nächste Quartalszahlen: {fi.earnings_date:%d.%m.%Y}")
        if fi.ex_dividend_date:
            termine.append(f"Nächster Ex-Dividenden-Tag: {fi.ex_dividend_date:%d.%m.%Y}")
        for t in termine or ["Keine bevorstehenden Termine bekannt."]:
            st.markdown(f"- {t}")
    with cols[1]:
        st.markdown("**Kennzahlen**")
        kz = []
        if fi.is_etf:
            if fi.fund_size:
                kz.append(f"Fondsvolumen: {de(fi.fund_size / 1e9, 1)} Mrd. {fi.currency or ''}")
            if fi.expense_pct is not None:
                kz.append(f"Laufende Kosten (TER): {de(fi.expense_pct, 2)} % pro Jahr")
        else:
            if fi.market_cap:
                kz.append(f"Börsenwert: {de(fi.market_cap / 1e9, 1)} Mrd. {fi.currency or ''}")
            if fi.pe is not None:
                kz.append(f"KGV (letzte 12 Monate): {de(fi.pe, 1)}"
                          + (f" · erwartet: {de(fi.forward_pe, 1)}" if fi.forward_pe else ""))
            if fi.revenue_growth is not None:
                kz.append(f"Umsatzwachstum: {de(fi.revenue_growth * 100, 1, True)} % zum Vorjahr")
            if fi.earnings_growth is not None:
                kz.append(f"Gewinnwachstum: {de(fi.earnings_growth * 100, 1, True)} % zum Vorjahr")
            if fi.debt_to_equity is not None:
                kz.append(f"Verschuldung: {de(fi.debt_to_equity, 0)} % des Eigenkapitals")
            if fi.dividend_rate:
                kz.append(f"Dividende: {de(fi.dividend_rate)} {fi.currency or ''} je Aktie und Jahr "
                          f"(≈ {de(fi.dividend_rate / a.close * 100, 1)} % Rendite)")
        for k in kz or ["Keine Kennzahlen verfügbar."]:
            st.markdown(f"- {k}")
    st.markdown("**Aktuelle Nachrichten**")
    if fi.news:
        for n in fi.news:
            wann = f"{n.published:%d.%m.%Y}" if n.published else ""
            title = md_escape(n.title)
            text = f"[{title}]({n.link})" if n.link else title
            st.markdown(f"- {text}  \n  *{md_escape(n.source)} · {wann}*")
    else:
        st.write("Keine aktuellen Nachrichten gefunden.")
    st.caption("Quelle: Yahoo Finance. Analystenmeinungen und Nachrichten können sich irren und "
               "sind oft schon im Kurs enthalten – keine Anlageberatung.")

    b1, b2 = st.columns(2)
    if b1.button("Analyse ins Protokoll schreiben"):
        journal.log_analysis(con, a, ex, source)
        st.success("Gespeichert.")
    if ex.plan:
        with b2.expander(f"Papertrade eröffnen ({ex.plan.side}, virtuelles Geld)"):
            qty = st.number_input("Stückzahl", min_value=0.01, value=1.0, step=1.0)
            stop = st.number_input("Stop-Loss", value=round(ex.plan.stop, 2))
            target = st.number_input("Kursziel", value=round(ex.plan.target, 2))
            st.caption(f"Benötigt {de(qty * a.close)} von {de(account.cash)} virtuellem Guthaben.")
            if st.button("Papertrade eröffnen"):
                try:
                    account.open(sym, ex.plan.side, qty, a.close, stop, target,
                                 note=ex.headline)
                    st.success("Papertrade eröffnet – siehe „Papertrading“.")
                except ValueError as e:
                    st.error(str(e))

# --- Papertrading ------------------------------------------------------------
elif page == "Papertrading":
    st.header("Papertrading (virtuelles Geld)")
    st.info("Hier wird nur simuliert. Es werden keine echten Orders gesendet – "
            "das Tool hat keinerlei Broker-Anbindung.", icon="🛡️")
    opens = account.open_positions()
    prices = {}
    for p in opens:
        try:
            prices[p["symbol"]] = float(get_data(p["symbol"], "1y")[0]["Close"].iloc[-1])
        except Exception:  # noqa: BLE001
            pass
    for pid, why, pnl in account.check_stops(prices):
        st.toast(f"Position {pid} geschlossen ({why}): {de(pnl)}")
    opens = account.open_positions()

    eq = account.equity(prices)
    m = st.columns(3)
    m[0].metric("Depotwert", de(eq), f"{de((eq / account.start_cash - 1) * 100)} %")
    m[1].metric("Freies Guthaben", de(account.cash))
    m[2].metric("Startkapital", de(account.start_cash))

    st.subheader("Offene Positionen")
    if not opens:
        st.write("Keine offenen Positionen. Eröffnen unter „Chart & Analyse“ oder hier:")
    for p in opens:
        price = prices.get(p["symbol"], p["entry"])
        pnl = account.pnl(p["side"], p["qty"], p["entry"], price)
        with st.container(border=True):
            top = st.columns([4, 1])
            pfeil = "▲" if p["side"] == "LONG" else "▼"
            top[0].markdown(f"**{pfeil} {label(p['symbol'])}** · `{isin_txt(p['symbol'])}` · "
                            f"{p['side']} · {de(p['qty'])} Stk.  \n"
                            f"G/V **{de(pnl)}** ({de(pnl / (p['qty'] * p['entry']) * 100)} %)")
            if top[1].button("Schließen", key=f"close{p['id']}"):
                account.close(p["id"], price)
                st.rerun()
            stop = de(p["stop"]) if p["stop"] else "–"
            ziel = de(p["target"]) if p["target"] else "–"
            st.caption(f"Einstieg {de(p['entry'])} · Aktuell {de(price)} · Stop {stop} · Ziel {ziel}")

    with st.expander("Manuell eröffnen"):
        c = st.columns(4)
        sym = c[0].selectbox("Wert", list(SYMBOLS), format_func=label, key="msym")
        side = c[1].selectbox("Richtung", ["LONG", "SHORT"])
        qty = c[2].number_input("Stückzahl", min_value=0.01, value=1.0, key="mqty")
        if c[3].button("Eröffnen"):
            try:
                price = float(get_data(sym, "1y")[0]["Close"].iloc[-1])
                account.open(sym, side, qty, price, note="manuell")
                st.rerun()
            except ValueError as e:
                st.error(str(e))

    st.subheader("Abgeschlossene Positionen")
    closed = account.closed_positions()
    if closed:
        df = pd.DataFrame([dict(r) for r in closed])
        wins = (df["pnl"] > 0).mean() * 100
        st.write(f"{len(df)} Trades · Trefferquote {de(wins, 0)} % · Summe G/V {de(df['pnl'].sum())}")
        st.dataframe(df[["symbol", "side", "qty", "entry", "exit", "pnl", "close_reason",
                         "opened_at", "closed_at"]], hide_index=True, width="stretch")
    with st.expander("Konto zurücksetzen"):
        start = st.number_input("Neues Startkapital", min_value=100.0, value=10_000.0, step=1000.0)
        if st.button("Alles löschen und neu starten"):
            account.reset(start)
            st.rerun()

# --- Protokoll ---------------------------------------------------------------
elif page == "Protokoll":
    st.header("Protokoll der Analysen")
    sym = st.selectbox("Filter", ["Alle"] + list(SYMBOLS),
                       format_func=lambda s: s if s == "Alle" else label(s))
    df = journal.entries(con, None if sym == "Alle" else sym)
    if df.empty:
        st.write("Noch keine Einträge. Analysen speichern unter „Heute“ oder „Chart & Analyse“.")
    else:
        current = {}
        for s in df["symbol"].unique():
            try:
                current[s] = float(get_data(s, "1y")[0]["Close"].iloc[-1])
            except Exception:  # noqa: BLE001
                pass
        ev = journal.evaluate(df, current)
        rated = ev["richtig"].dropna()
        if len(rated):
            st.metric("Trefferquote der LONG/SHORT-Signale bisher",
                      f"{de(rated.astype(bool).mean() * 100, 0)} %", help=f"{len(rated)} bewertete Signale")
        show = ev[["created_at", "symbol", "signal", "score", "close", "kurs_jetzt",
                   "veraenderung_%", "richtig", "source"]]
        st.dataframe(show, hide_index=True, width="stretch")
        pick = st.selectbox("Eintrag ansehen", ev["id"],
                            format_func=lambda i: f"#{i} {ev.loc[ev['id'] == i, 'symbol'].iloc[0]} "
                                                  f"{ev.loc[ev['id'] == i, 'created_at'].iloc[0]}")
        row = ev[ev["id"] == pick].iloc[0]
        st.markdown("**Gründe:** " + ", ".join(
            f"{x['regel']} ({x['richtung']})" for x in json.loads(row["reasons"])))
        st.text(row["explanation"])
        st.download_button("Protokoll als CSV", ev.to_csv(index=False).encode("utf-8"),
                           "protokoll.csv", "text/csv")

# --- Watchlist ---------------------------------------------------------------
else:
    st.header("Watchlist bearbeiten")
    with st.form("add", clear_on_submit=True):
        st.markdown("**Wert hinzufügen**")
        c = st.columns([2, 3, 2])
        sym_in = c[0].text_input("Symbol (Yahoo)", placeholder="z.B. TSLA, BAS.DE, SI=F")
        name_in = c[1].text_input("Name (optional)", placeholder="z.B. Tesla")
        grp_in = c[2].selectbox("Gruppe", watchlist.GROUPS, index=watchlist.GROUPS.index("Sonstige"))
        isin_in = st.text_input("ISIN (empfohlen, zum Ordern)", placeholder="z.B. US88160R1014",
                                max_chars=14)
        st.caption("Symbole findest du auf finance.yahoo.com über die Suche (oben steht das Kürzel). "
                   "Deutsche Werte an Xetra enden auf .DE, z.B. Siemens = SIE.DE.")
        if st.form_submit_button("Hinzufügen"):
            sym = watchlist.normalize(sym_in)
            try:
                if not sym:
                    raise ValueError("Bitte ein Symbol angeben.")
                if watchlist.contains(con, sym):
                    raise ValueError(f"„{sym}“ ist schon in der Watchlist.")
                watchlist.clean_isin(isin_in)  # Prüfziffer vor dem Yahoo-Check
                checked = True
                try:
                    fetch_yahoo(sym, period="5d")
                except Exception:  # noqa: BLE001
                    if yahoo_reachable():
                        raise ValueError(f"„{sym}“ wurde bei Yahoo Finance nicht gefunden. "
                                         "Bitte Schreibweise prüfen.") from None
                    checked = False
                watchlist.add(con, sym, name_in, grp_in, isin_in)
                if checked:
                    st.toast(f"„{sym}“ hinzugefügt.", icon="✅")
                else:
                    st.toast(f"„{sym}“ hinzugefügt, konnte aber nicht geprüft werden "
                             "(Yahoo Finance nicht erreichbar).", icon="⚠️")
                st.rerun()
            except ValueError as e:
                st.error(str(e))

    ohne = sum(1 for m in SYMBOLS.values() if not m.get("isin"))
    st.caption(f"{len(SYMBOLS)} Werte, davon {ohne} ohne ISIN. ISIN direkt im Feld ändern (wird geprüft). "
               "Die ISIN findest du in deiner Banking-App oder auf justetf.com bzw. boerse-frankfurt.de. "
               "Tipp: Watchlist gehört zur Sicherung (Seitenleiste).")
    for g in watchlist.GROUPS:
        items = [m for m in SYMBOLS.values() if m["grp"] == g]
        if not items:
            continue
        with st.expander(f"{g} ({len(items)})", expanded=False):
            for m in items:
                c = st.columns([4, 3, 1])
                c[0].write(f"{m['name']} · `{m['symbol']}`")
                new_isin = c[1].text_input("ISIN", value=m.get("isin") or "", key=f"isin_{m['symbol']}",
                                           label_visibility="collapsed", placeholder="ISIN fehlt",
                                           max_chars=14)
                if (new_isin.strip().upper() or None) != (m.get("isin") or None):
                    try:
                        watchlist.set_isin(con, m["symbol"], new_isin)
                        st.toast(f"ISIN für {m['name']} gespeichert.", icon="✅")
                        st.rerun()
                    except ValueError as e:
                        c[1].error(str(e))
                if c[2].button("Entfernen", key=f"rm_{m['symbol']}"):
                    watchlist.remove(con, m["symbol"])
                    st.rerun()
