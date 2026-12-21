# AI Trading Tower

Ein privates Experiment für BTC/EUR-Paper-Trading. Kein Echtgeld, keine Exchange-API-Keys, kein Hebel. Startkapital: 10.000 virtuelle EUR. Öffentlicher Kraken-Kurs, modellierte Gebühren und Slippage; keine echten Orders.

## Aktueller Stand
- Regelbasierter Markt-, Strategie-, Risiko-, Trader-, Manager- und Audit-Zyklus.
- Zwei optionale Groq-KI-Rollen (Research und Risiko) analysieren Kursdaten, maximal zwei Anfragen pro Zyklus. Sie haben keinen Orderzugriff. Backtester und Optimierer bleiben offline. Schlüssel ausschließlich als GitHub Actions Secret GROQ_API_KEY einstellen.
- Die Strategie benötigt zunächst 12 Kursbeobachtungen. Die kleine Beispielstrategie ist ein technischer Funktionstest, keine nachgewiesene profitable Strategie.
- HTML-Pixelbüro als erster Prototyp. Es verwendet ausschließlich den letzten gespeicherten Zustand; Figuren werden nicht als aktiv ausgegeben, wenn sie nicht laufen.
- Kein permanenter Server und noch kein Webhosting. GitHub Actions ist für einen stündlichen Lauf zur Minute 17 (UTC) eingerichtet; Ausführung kann verspätet sein oder bei ausgeschöpfter Freigrenze ausfallen. Das Actions-Budget bleibt bei 0 USD. Maximal zwei KI-Anfragen pro Zyklus, keine bezahlten Upgrades. Manueller Start weiterhin möglich.

## Testen
`cd tower && python3 -m unittest -v`

`python3 tower/engine.py` führt einen Zyklus mit echtem öffentlichen Marktpreis aus. Der virtuelle Kontostand wird in `tower/state.json` gespeichert. Die Datei enthält keine Schlüssel.

Für eine lokale Vorschau: `python3 -m http.server 8000` aus dem Repository und `http://localhost:8000/tower/office.html` öffnen. Das ist optional und kein dauerhaftes Hosting.
