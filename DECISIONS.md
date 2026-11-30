# Registro decisioni

## 2026-11-30 — Impostazione iniziale del repo demo

### Lettura PDF: pdfplumber
- **Scelta:** `pdfplumber` (testo + tabelle rigate).
- **Alternative scartate:** `pypdf` (ordine del testo meno affidabile, niente tabelle);
  `PyMuPDF` (licenza AGPL, scomoda per lavori a clienti con repo MIT);
  `camelot` / `tabula` (richiedono Ghostscript / Java).

### Estrazione basata su etichette, non su template per fornitore
- **Scelta:** un solo estrattore generico che cerca etichette note (`Total`, `Totale fattura`,
  `Amount due`, ...) all'inizio di riga, e righe di dettaglio da tabella (colonne mappate per
  nome dell'intestazione) con fallback testuale.
- **Alternativa scartata:** un template per layout. Più preciso sui campioni, ma non dimostra
  la capacità di gestire layout nuovi, che è il messaggio per il cliente. Resta l'opzione
  consigliata (e citata nel README) per clienti con pochi fornitori fissi.
- **Dettagli:** il separatore decimale si deduce per documento (conteggio `,dd` vs `.dd`);
  un importo deve avere due decimali, così righe come `Tax ID: XX-0000000` non vengono lette
  come IVA; date numeriche lette giorno-prima.

### Importi con Decimal
- **Scelta:** `Decimal` in estrazione e validazione; conversione a float solo nella cella Excel.
- **Motivo:** evitare errori di arrotondamento nei confronti fra somme.

### Validazione: stati espliciti, niente scarti silenziosi
- **Scelta:** quattro stati (`OK`, `MISMATCH`, `INCOMPLETE`, `ERROR`) + testo dei problemi
  con la differenza calcolata. Tolleranza di 0,01. Controllo extra qty × prezzo = importo
  per ogni riga.
- **CLI:** exit code 0 anche con anomalie (sono un risultato, non un crash); `--strict` per
  exit code 1, utile in automazione.

### Excel: openpyxl
- **Scelta:** `openpyxl`.
- **Alternative scartate:** `pandas` (pesante, non serve per due fogli); `xlsxwriter` (solo
  scrittura: openpyxl serve anche nei test per rileggere l'output, quindi una dipendenza in meno).

### CLI: argparse
- **Scelta:** `argparse` della stdlib. **Scartati:** `click` / `typer` (dipendenza in più per
  un solo comando).

### Fatture di esempio: fpdf2, generate da script
- **Scelta:** `fpdf2` come dipendenza solo `dev`; 8 PDF in 3 layout (inglese/USD con griglia,
  italiano/EUR con griglia e colonna codice, inglese/GBP senza griglia), di cui 2 volutamente
  sbagliate. Data di creazione fissa → PDF identici a ogni rigenerazione.
- **Alternative scartate:** `reportlab` (API più verbosa del necessario), `weasyprint`
  (dipendenze di sistema).
- **Verità per i test:** lo script scrive `samples/expected.json` con i valori effettivamente
  stampati. Limite noto: test ed esempi nascono dalla stessa fonte; un errore nel generatore
  si propagherebbe a entrambi (mitigato dai test unitari su parser e validazione scritti a mano).

### Screenshot dell'Excel
- **Scelta:** lasciato come `TODO(Salvatore)` nel README.
- **Motivo:** nessun modo affidabile e non invasivo di catturare Excel dal terminale (servirebbe
  aprire Excel in GUI e dare permessi di registrazione schermo). Nel README c'è intanto la
  tabella con i valori reali prodotti dalla CLI.
- **Aggiornamento:** screenshot fatti a mano da Salvatore e aggiunti come
  `docs/excel-invoices.png` e `docs/excel-summary.png`.

## 2026-11-30 — Secondo giro: robustezza e funzioni in più

### Totali cercati solo nel "blocco totali"
- **Problema:** una riga di dettaglio come "Tax advisory 1 100.00 100.00" veniva sommata all'IVA;
  "Net cabling ..." chiudeva in anticipo la lettura delle righe nei layout senza griglia.
- **Scelta:** IVA e totale si cercano solo dal testo che parte dall'ultima riga dell'imponibile;
  nelle righe di dettaglio si prova prima il formato "qty prezzo importo", poi le etichette.
- **Alternative scartate:** accettare come totale solo righe con un unico importo (rompe le
  fatture italiane "IVA 22% su 1.000,00 220,00"); cercare per posizione nella pagina (lega il
  codice al layout).

### Più aliquote IVA
- **Scelta:** si usa la riga "Totale IVA"/"Total VAT" se c'è, altrimenti si sommano tutte le righe
  IVA. L'aliquota (colonna "VAT %") si riporta solo se è unica.

### Nuovi controlli: aliquota e duplicati
- **Aliquota:** se c'è un'unica aliquota, l'IVA deve esserne la percentuale sull'imponibile
  (tolleranza 0,01).
- **Duplicati:** stesso fornitore (normalizzato) + stesso numero già visto nel lotto → stato
  `DUPLICATE` sulla seconda occorrenza; se la fattura ha già un problema più grave resta
  `MISMATCH`/`ERROR` con il duplicato aggiunto fra i problemi.

### Excel: foglio Summary e link ai PDF
- **Summary:** conteggio per stato e totali per valuta **solo delle fatture OK** (le altre sono
  contate a parte come "Flagged"): un totale che include fatture sbagliate sarebbe fuorviante.
- **Link:** il nome file apre il PDF; percorso relativo, così funziona se si sposta la cartella
  insieme all'Excel.

### Test fuzz con fatture casuali
- **Scelta:** 60 fatture casuali (seed fissi, quindi ripetibili) generate con gli stessi layout
  di esempio; l'estrazione deve restituire esattamente i valori stampati.
- **Alternativa scartata:** `hypothesis` — più potente, ma una dipendenza in più per un beneficio
  marginale qui. Verificato che il test è utile: togliendo la correzione del "blocco totali"
  fallivano 21 casi su 60.
- **Limite:** i casi casuali usano i tre layout noti, quindi non provano layout nuovi.

### Qualità: ruff e CI
- `ruff` (lint + formattazione) come dipendenza solo di sviluppo; GitHub Actions su Python
  3.11/3.12/3.13 con lint, test, smoke test della CLI e controllo che `samples/expected.json`
  sia allineato al generatore (non i PDF byte per byte: cambierebbero con versioni diverse di fpdf2).
- La CI non è ancora stata eseguita su GitHub (il repo non è pubblicato).
