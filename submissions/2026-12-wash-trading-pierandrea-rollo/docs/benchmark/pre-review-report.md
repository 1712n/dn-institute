# Indagine su possibili scambi artificiali e account coordinati

**Dataset:** una settimana di esecuzioni, singola pair secondo la consegna. **Analisi:** 27 dicembre 2026. **Stato:** indagine locale riproducibile; nessuna PR pubblicata o email inviata.

## Conclusione e priorità

I dati contengono **due pattern che giustificano un approfondimento per possibile wash trading o trading coordinato**: una rete di dieci account con circolazione interna ricorrente e la coppia 58–8240 con scambi periodici e quantità bilateralmente compensate. Le evidenze sono comportamentali: **non dimostrano proprietà comune, intenzione manipolativa o una quantità accertata di wash trading**.

| Priorità | Soggetti | Evidenza principale | Valutazione |
| --- | --- | --- | --- |
| Alta — WT01 / G02 | 248, 1515, 1818, 2935, 4476, 6435, 6524, 7375, 9812, 10189 | 1.623 esecuzioni interne; circa 67,86% del turnover base dei membri interno; saldi individuali interni piccoli; cicli temporali con quantità compatibili | Segnali convergenti di attività coordinata o volume circolare; spiegazioni legittime da verificare |
| Alta — WT02 / G04 | 58, 8240 | 474 scambi reciproci il 24–25 settembre; 468 vicini ai confini di cinque minuti; tutte le quantità abbinate a operazioni opposte entro un'ora | Pattern bilaterale organizzato; causalità e controllo comune non stabiliti |
| Validazione della fonte — DQ01 | 1997 | 202 esecuzioni, acquisti e vendite compensati, un solo timestamp | Forte ambiguità di batching/duplicazione; non classificabile come sequenza di round trip |
| Contesto / confronto — CT01 | G01, tredici account attivi | Oltre 16 milioni di unità quote di scambi interni, ma conteggio vicino al riferimento condizionale | Il volume elevato da solo non discrimina il sospetto |

Le esecuzioni interne dei due gruppi prioritari ammontano complessivamente a **2.618.878,68693 unità quote**, circa **0,6101%** del controvalore del mercato osservato. Questo è il **perimetro delle relazioni prioritarie**, comprende potenziale trading legittimo e **non è una stima del volume manipolato**. I gruppi sono disgiunti; non si sommano i risultati di matching sovrapposti fra metodi o finestre.

Risultati strutturati: [findings.csv](outputs/investigation/findings.csv). Evidenze complete per i tre casi principali: [priority_executions.csv](outputs/investigation/priority_executions.csv). La [mappa interattiva](outputs/trader-map.html) include le viste dei gruppi e il pulsante «Gruppo di 10 account».

## Fonte, integrità e perimetro

L'originale proviene dal [dataset collegato alla challenge](https://github.com/1712n/dn-institute/issues/1236). SHA-256: `4de240c561fbc8c87d929693bb0c2d849a7a4dc10607b1103d2ba1c05d2f4414`.

| Misura | Valore |
| --- | ---: |
| Periodo dei timestamp forniti | 21–27 settembre 2026 |
| Esecuzioni | 634.866 |
| Account distinti | 10.631 |
| Relazioni bilaterali distinte | 109.283 |
| Volume base, ogni esecuzione una volta | 45.302.999,9 |
| Controvalore quote, ogni esecuzione una volta | 429.234.828,53669 |
| Righe non valide secondo i controlli di normalizzazione | 0 |
| Maker ID uguale a taker ID | 0 |
| Occorrenze identiche oltre la prima | 6.696 |

Asset, exchange e fuso orario non sono specificati nelle colonne. I controvalori sono **unità quote**, senza attribuzione di USD/EUR/USDT. Le differenze temporali usano i timestamp senza fuso della fonte; nessuna conversione UTC. I campi originali sono conservati e i riferimenti alle righe includono l'intestazione come riga 1. Le tabelle investigative aggiungono zeri frazionari per rappresentazione a nanosecondi, senza affermare una precisione di misura aggiuntiva.

Le quantità della fonte sono rappresentabili esattamente in decimi e i prezzi in decimillesimi: il codice ne verifica la precisione e usa **interi scalati** per quantità, controvalori e allocazioni. Le statistiche e i grafici usano numeri in virgola mobile. Nessuna riga è eliminata nell'analisi principale.

## Metodo e copertura

### Ricerca sull'intero universo, poi analisi dei candidati

Sono profilati tutti gli account e tutte le relazioni osservate, con acquisti/vendite, ruoli, concentrazione bilaterale, attività temporale e matching reciproco. Un saldo base nullo sull'intera settimana non è considerato sufficiente: **522 dei 1.949 account con almeno 30 fill**, circa il 26,8%, soddisfano questa condizione.

Il grafo esplorativo delle relazioni reciproche include una coppia se:

- ha almeno 10 esecuzioni;
- lo squilibrio `|acquisti_a − acquisti_b| / quantità_coppia` è al massimo 20%;
- il rapporto fra volume della coppia e turnover base di **ciascuno** dei due account è almeno 3%.

Le 47 relazioni selezionate formano sei componenti connesse disgiunte, G01–G06, per 34 account. Sono **gruppi candidati**, non entità già identificate. Questa è una scelta di screening adattata al dataset, non una replica della procedura SCC del paper di riferimento.

Separatamente, 12 coppie diventano piste individuali: quattro con almeno 30 fill, squilibrio al massimo 5% e concentrazione reciproca almeno 10%; altre otto con almeno 30 fill, almeno 10 timestamp distinti e almeno 50% della quantità bilateralmente abbinabile entro 60 secondi. Le soglie sono esplorative e non calibrate su etichette di frode.

### Matching delle quantità e ordine temporale

Per ogni coppia si esegue un matching **FIFO a capacità limitata** in entrambe le direzioni, entro 1, 10, 60, 300, 3.600 e 86.400 secondi. Le porzioni di quantità già consumate non vengono riutilizzate nello stesso run. La quota abbinata conta entrambe le gambe, dividendo per il volume totale della coppia.

Nei sei gruppi si cercano inoltre triangoli seller→buyer con tempi strettamente crescenti e durata massima di 60, 300 o 3.600 secondi. L'algoritmo online alloca quantità residue alle tre gambe, senza riusarle entro gruppo/scenario/finestra. È greedy e dipende dall'ordine: **non trova necessariamente tutti i cicli né massimizza il volume allocabile**. Cicli più lunghi e gruppi esclusi dallo screening non sono coperti da questa ricerca.

Queste allocazioni mostrano **compatibilità quantitativa e temporale**, non tracciamento delle stesse unità fungibili. Posizioni iniziali e transazioni su altre sedi sono sconosciute. Il matching bilaterale e quello triangolare sono misure separate: i loro volumi non vengono sommati come se fossero indipendenti.

### Riferimento condizionale per le relazioni

Il riferimento principale riassegna concettualmente le etichette maker fra fill della stessa finestra di cinque minuti, stesso lato taker e stessa decade della quantità base. Conserva quindi i conteggi marginali maker e taker per account in ciascuno strato. Per un gruppo G, il conteggio atteso interno è:

`somma_s [maker_G,s × taker_G,s / totale_fill_s]`.

La distribuzione del conteggio interno è campionata con distribuzioni ipergeometriche indipendenti fra strati, con 999 repliche e seed fisso. Il riferimento permette ipotetici self-match e **non ricostruisce prezzi/limiti degli ordini, code, priorità, disponibilità simultanea o frammentazione dei parent order**. Il rapporto osservato/atteso è un contrasto descrittivo rispetto a questo modello, non rispetto a una popolazione certificata di trading legittimo.

I gruppi e i parametri sono stati esaminati dopo l'esplorazione del dataset: quantili e conteggi estremi **non sono p-value di frode calibrati**, non correggono l'intera ricerca dei gruppi e non stimano il false-positive rate reale.

![Conteggi osservati e riferimento](outputs/investigation/figures/01-group-reference.svg)

### Controlli aggiuntivi

- **Direzione:** per ciascuna pista bilaterale, 999 rimescolamenti del verso entro celle giorno × quantità esatta × identità maker. Tempi, quantità e saldi direzionali giornalieri restano fissati; l'organizzazione della sequenza può cambiare. Molte celle non hanno libertà di rimescolamento: un risultato identico non conferma normalità.
- **Peer:** confronto con altre coppie senza account in comune, con numero di fill e quantità media fra metà e doppio e quote maker dei due endpoint entro 20 punti percentuali. È un riferimento approssimato e talvolta troppo piccolo.
- **Operazioni esterne:** saldi e massime variazioni relative di posizione usano tutte le controparti dell'account. La sincronizzazione taker del gruppo esclude i suoi scambi interni, evitando di misurare la contemporaneità tautologica dei due lati dello stesso fill.
- **Robustezza:** scenario di deduplicazione, ordine temporale stretto oppure pareggi permessi, finestre del riferimento di 1/5/60 minuti e 27 combinazioni di soglie del grafo. I pareggi permessi indicano solo compatibilità, non ordine causale accertato.

Le idee di ricerca vengono da [Victor–Weintraud](https://arxiv.org/abs/2102.07001), [motivi temporali](https://arxiv.org/abs/1612.09259) e letteratura su coordinamento e camouflage, discussa in [RESEARCH_REFERENCES.md](docs/RESEARCH_REFERENCES.md). Non è stato incorporato codice di quei repository. Gli algoritmi Sybil di propagazione della fiducia non sono applicati al grafo delle esecuzioni.

## WT01 — Rete G02: circolazione interna persistente

**Account:** `248, 1515, 1818, 2935, 4476, 6435, 6524, 7375, 9812, 10189`.

Il gruppo esegue 1.623 scambi interni, per **268.427,3 unità base** e **2.539.978,38946 unità quote**, durante tutti e sette i giorni. Il 67,86% del turnover base aggregato dei membri è interno; per i singoli account la quota varia circa dal 64,3% al 74,1%.

I saldi individuali degli scambi interni sono piccoli: in valore assoluto vanno da 1,5 a 249,9 unità base, ciascuno sotto lo 0,5% del rispettivo turnover lordo interno. La somma dei valori assoluti dei residui è lo **0,1869% del turnover interno dei due lati**. Questa misura usa residui individuali: non è il saldo totale del gruppo, che sarebbe zero per costruzione su soli scambi interni.

Il riferimento a cinque minuti attende circa **192,03** fill interni contro **1.623** osservati, rapporto **8,45×**; il 99° percentile delle 999 repliche è 218. Con strati di un minuto il rapporto scende a **3,95×**: l'eccesso resta ma la sua dimensione dipende dal riferimento. Rimuovere le occorrenze identiche nell'intero mercato non modifica il numero di scambi interni e cambia poco i rapporti.

I triangoli strettamente ordinati allocano l'**11,71%** della quantità interna entro cinque minuti e il **44,78%** entro un'ora. La prima quota rimane invariata nello scenario deduplicato e in quello che permette timestamp uguali. Sono percentuali di quantità compatibile con il matching specifico, non di wash trading accertato.

Esempio verificabile, il 27 settembre:

| Riga originale | Timestamp | Seller → buyer | Quantità originale | Prezzo |
| --- | --- | --- | ---: | ---: |
| 603811 | 07:13:39.816 | 6524 → 10189 | 586,9 | 10,026 |
| 603831 | 07:13:49.086 | 10189 → 9812 | 596,9 | 10,014 |
| 603840 | 07:13:50.067 | 9812 → 6524 | 571,4 | 10,014 |

Il matching alloca **571,4** unità per gamba, entro **10,251 secondi**. Le quantità dei fill non sono identiche: si tratta di porzioni compatibili. I prezzi cambiano e non si può dedurre assenza di rischio o identità delle unità usate.

![Rete quantitativa e saldi G02](outputs/investigation/figures/03-group-network-and-balances.svg)

**Robustezza:** tutti i dieci membri rimangono nello stesso gruppo in tutte le 27 combinazioni testate: quota reciproca 2/3/5%, squilibrio massimo 10/20/30%, minimo 10/20/30 fill. Applicando il filtro ai primi tre giorni si ritrova lo stesso gruppo: 1.046 fill interni in quel periodo e altri 577 nei quattro giorni successivi. È ricorrenza cronologica utile, **non un holdout incontaminato**, perché metodi e target erano già stati esaminati sull'intera settimana.

**Evidenza contraria e alternative:** includendo tutte le controparti, i membri non hanno saldi nulli; i rapporti assoluti netto/lordo sono circa 3–8%. Le massime variazioni relative di posizione arrivano a migliaia di unità base. Strategie simili, desk collegati ma legittimi o particolarità del matching possono spiegare parte della struttura. Non emerge una forte prova indipendente di controllo comune dalle sole coincidenze degli ordini taker esterni; pochi eventi condivisi producono talvolta rapporti elevati ma piccole sovrapposizioni assolute.

**Conclusione sul caso:** priorità alta per verificare un programma di scambi interni ricorrenti. La convergenza di concentrazione, residui individuali, ricorrenza e quantità circolari è più informativa del solo volume. Mancano informazioni necessarie per classificare le operazioni come manipolazione.

## WT02 — 58–8240: relazione bilaterale periodica

Le 474 esecuzioni reciproche vanno dal **24 settembre 00:00:04.792** al **25 settembre 23:20:03.166**. Nessuna di queste ha un timestamp identico a un'altra. Il controvalore è **78.900,29747 unità quote**, la quantità 8.461,2 unità base. Ciascun account compra 4.230,6 unità dall'altro; la relazione rappresenta circa il 48,3–48,5% del turnover base individuale.

**Periodicità:** 468 eventi su 474, il 98,73%, cadono entro dieci secondi da un confine multiplo di cinque minuti. Il gap mediano è 300,865 secondi; il coefficiente circolare di concentrazione della fase è 0,9967. Il periodo è stato selezionato dopo l'esplorazione: si tratta di un risultato descrittivo forte, non di un test indipendente di periodicità.

**Ricircolo:** il matching strettamente temporale non collega quantità entro 60 secondi, collega il **56,63%** entro cinque minuti e il **100%** entro un'ora. L'estensione della finestra è quindi sostanziale. Deduplicazione e trattamento dei pareggi non cambiano questi risultati.

**Confronti:** il riferimento per gli scambi interni del gruppo di due account attende 16,99 fill contro 474, rapporto 27,90×. La definizione del riferimento ammette anche ipotetici self-match; il riferimento specifico per la sola coppia distinta attende invece 15,52 fill, rapporto 30,54×. Entrambi sono contrasti modellistici, non probabilità di illecito. A finestre di un minuto il rapporto del gruppo scende a 6,04×.

Il rimescolamento del verso ha 97 celle mobili, per 415 fill: il matching a cinque minuti ha mediana simulata 42,38% e massimo 49,46%, rispetto al 56,63% osservato. Nessuna delle 999 repliche raggiunge l'osservato. Questo dimostra differenza rispetto a quel surrogato, **non una confidenza del 99,9% sulla frode**. Il confronto fra peer offre **un solo peer compatibile**: è insufficiente per una conclusione robusta sulla rarità tra strategie comparabili.

![Periodicità e posizione relativa della coppia](outputs/investigation/figures/02-periodic-pair.svg)

**Evidenza contraria e alternative:** entrambi gli account interagiscono con numerose altre controparti. Considerando tutte le esecuzioni, la variazione relativa massima assoluta della posizione è 1.648,3 unità base per 58 e 1.015,2 per 8240. Le posizioni non restano piatte durante la settimana. Due strategie che reagiscono alle stesse candele a cinque minuti, bot con configurazioni simili o programmi leciti di ricomposizione dell'inventario possono produrre periodicità e compensazione. Costi, rebate e intenzione non sono osservati. La relazione non era attiva nei primi tre giorni e non si replica dopo il 25 settembre nel campione.

**Conclusione sul caso:** evidenza comportamentale consistente con un programma bilaterale organizzato e possibile volume artificiale; priorità alta per indagare istruzioni degli ordini, collegamenti degli operatori e incentivi economici. Non è stabilito se gli account siano Sybil o se le esecuzioni siano manipolative.

## DQ01 — Account 1997: prima risolvere l'ambiguità della fonte

L'intera attività osservata dell'account è composta da **202 fill al timestamp 25 settembre 22:20:10.524**, con quattro controparti: 6233, 6994, 6159 e 10416. Compra e vende 1.432 unità base; controvalore complessivo 27.294,07829 unità quote. I riferimenti sono inclusi fra le righe 550466 e 550711, intervallati da altre operazioni.

Le 202 righe dell'account contengono soltanto **11 configurazioni distinte dei sei campi originali**. Se si conserva una sola occorrenza di ciascuna configurazione, gli acquisti diventano 56 e le vendite 71,6: persino la proprietà di saldo nullo cambia. Non si può sapere se siano duplicati di esportazione o molti fill identici legittimi senza execution ID.

Il dataset contiene complessivamente 1.605 bundle account/timestamp con acquisti e vendite, su 64 account, di cui 187 esattamente compensati. Pertanto non attribuiamo automaticamente un ciclo causale o esposizione nulla agli eventi simultanei. Il massimo di posizione relativo pari a zero calcolato sul bundle di 1997 è un risultato dell'aggregazione, **non una misura del rischio durante il timestamp**.

**Azione:** richiedere execution ID, ordine di sequenza e modalità di timestamping. Priorità di validazione dei dati prima di una classificazione comportamentale.

## Confronti che limitano il sospetto e possibili falsi positivi

- **G01:** 5.062 fill interni contro 5.040,94 attesi dal riferimento, circa 1,00×. Solo lo 0,085% della quantità è allocato in triangoli entro cinque minuti. Non si conclude che i membri siano certamente legittimi; questi test non sostengono un'escalation basata sul loro grande volume.
- **G03 e G06:** rapporti condizionali circa 1,71× e 1,96×, senza allocazioni triangolari entro cinque minuti. La composizione è sensibile alle soglie. Restano in osservazione senza inferenza di controllo comune. Un gruppo di due account non può comunque formare un triangolo: questo esito non esclude reciprocità bilaterale.
- **Otto piste di reciprocità rapida:** includono relazioni di 2224, 367, 92 e 2802 con operatori attivi. Alcune hanno appena 11–14 timestamp distinti pur contando decine o centinaia di fill; diversi controlli del verso sono immobili o quasi. Sono compatibili con pochi ordini frammentati e trading a breve termine. Le piste restano documentate, senza promuovere automaticamente a sospetti gli operatori maker coinvolti.
- **Assenza di self-match diretto:** vale per l'uguaglianza degli ID forniti, non per il titolare effettivo. Non esclude wash trading fra account distinti.

![Sensibilità del riferimento temporale](outputs/investigation/figures/04-reference-sensitivity.svg)

## Limiti e richieste investigative

Mancano titolarità e collegamenti fra account, order ID, book e cancellazioni, ordine degli eventi simultanei, struttura delle commissioni, rebate o programmi a volume, funding e prelievi, posizioni iniziali, altri asset e altre sedi. Questi dati servono a distinguere strategie indipendenti, strategie correlate lecite, malfunzionamenti ed esecuzioni intenzionalmente artificiali.

La settimana è breve e le ipotesi sono esplorative. Non disponiamo di ground truth per stimare precisione, recall o false-positive rate. I gruppi provengono da filtri incompleti; la ricerca di soli triangoli non copre tutti i possibili schemi, e i cicli possono esistere anche fra operatori indipendenti. I surrogati non sono simulatori del book. Senza ordini non è possibile indagare adeguatamente spoofing o layering; prezzi e volume di una sola pair non bastano per attribuire altre manipolazioni.

L'escalation proposta è mirata: **prima G02 e 58–8240 per log e collegamenti degli operatori; 1997 per integrità e sequenza dei dati**. Conservare evidenze contrarie e non applicare blocchi o etichette di frode automaticamente.

## Riproduzione e verifiche

Istruzioni complete nel [README](README.md), dipendenze in [requirements-analysis.txt](requirements-analysis.txt). Comando principale:

```powershell
python -m pip install -r requirements-analysis.txt
python scripts/run_investigation.py
```

L'originale deve essere presente in `data/raw/xms-challenge-data.csv`. La cache intermedia viene riconosciuta tramite SHA-256 del contenuto; i file di risultato sono rigenerabili. Le istruzioni iniziali di normalizzazione restano disponibili separatamente.

La pipeline completa è stata eseguita con successo; ha impiegato circa 51 secondi nell'ambiente corrente con cache disponibile. Le prestazioni su un altro computer possono differire. Il [manifest](outputs/investigation/manifest.json) registra versioni delle dipendenze e limiti del modello; la [verifica](outputs/investigation/verification.json) riporta:

- riconciliazione esatta di quantità, controvalori e aggregati;
- controllo delle 2.299 righe dei casi prioritari contro l'originale;
- verifica di 747 allocazioni bilaterali e 1.056 allocazioni triangolari, **contate attraverso scenari e finestre distinti**;
- direzioni, cronologia, controvalori e limiti di capacità per ogni run;
- casi sintetici per quantità parziali, scadenza delle finestre e timestamp uguali.

Questi controlli verificano il calcolo e la tracciabilità, **non convalidano le ipotesi di frode o il riferimento statistico**. Il codice della mappa ha inoltre controlli browser separati.
