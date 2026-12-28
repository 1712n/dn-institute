# Riferimenti per investigare wash trading e account coordinati

Ricerca effettuata il **27 dicembre 2026**. Sono stati consultati paper, pagine degli autori, documentazione FINRA e repository di ricerca. I repository sono stati letti, non eseguiti né validati sui nostri dati. Questa nota propone un metodo di lavoro: non aggiunge nuove evidenze statistiche sui candidati della challenge.

## La distinzione da mantenere

Tre domande diverse richiedono tre livelli di evidenza:

1. **Comportamento:** questi account producono sequenze di scambi anomale o compatibili con volume artificiale?
2. **Entità:** questi account sono coordinati o sotto controllo comune?
3. **Finalità:** le operazioni intendono creare una falsa apparenza di attività?

Il nostro CSV permette soprattutto di indagare la prima domanda e formulare ipotesi sulla seconda. Non contiene titolarità, apertura degli account, IP, dispositivi, collegamenti di funding, fee/rebate, ordini o book. Il terzo livello non può essere dimostrato da un semplice pattern di esecuzioni. Più account legittimi possono appartenere a uno stesso operatore; un circuito coordinato può anche coinvolgere operatori distinti. Sybil e wash trading non sono sinonimi.

## Fonti selezionate

### R1 — Victor e Weintraud, WWW 2021: il riferimento principale

[Detecting and Quantifying Wash Trading on Decentralized Cryptocurrency Exchanges](https://arxiv.org/html/2102.07001v1) · [repository degli autori](https://github.com/friedhelmvictor/lob-dex-wash-trading-paper).

Studia IDEX ed EtherDelta, con dati di trading a livello di account. Combina ricerca di strutture fortemente connesse ricorrenti e matching dei volumi con saldi individuali prossimi a zero in finestre temporali. È il riferimento più vicino al nostro schema.

**Dettaglio da non confondere:** il paper normalizza il saldo residuo di ciascun account rispetto alla **dimensione media degli scambi del set analizzato**, con margine dell'1%; considera finestre di un'ora, un giorno e una settimana. Il nostro filtro preliminare `directional_imbalance < 1%` usa invece il volume totale della coppia: **non replica quel criterio**. Il codice controlla prefissi della sequenza rimuovendo operazioni dalla fine, non tutti i sottoinsiemi possibili. Non è un rilevatore esaustivo.

Da adottare: candidati strutturali più verifica temporale e quantitativa. Da adattare: mercato specifico, finestre e soglie; nessuna trasposizione automatica delle etichette di wash trading.

### R2 — Paranjape, Benson e Leskovec, WSDM 2017: ordine degli eventi

[Motifs in Temporal Networks](https://arxiv.org/abs/1612.09259) · [documentazione e codice SNAP](https://snap.stanford.edu/temporal-motifs/code.html) · [esempio GitHub](https://github.com/snap-stanford/snap/tree/master/examples/temporalmotifs).

Formalizza piccole sequenze di archi diretti ordinate nel tempo, entro una durata massima. Utile per distinguere una rete settimanale con reciprocità da effettivi cicli temporali. Il conteggio di motivi non è, da solo, una misura di frode.

Proposta nostra: confrontare A→B→A e A→B→C→A a più durate, aggiungendo matching delle quantità. Gli archi rappresenteranno sempre il trasferimento di **asset base dal seller al buyer**. Non invertire questa convenzione in funzione del ruolo maker/taker.

### R3 — CopyCatch, WWW 2013: coordinamento comportamentale

[CopyCatch: Stopping Group Attacks by Spotting Lockstep Behavior in Social Networks](https://archives.iw3c2.org/www2013/proceedings/p119.pdf).

Individua gruppi che eseguono azioni simili sugli stessi bersagli in intervalli temporali ravvicinati, nel contesto dei Like di Facebook. Il principio utile è studiare insieme struttura e sincronizzazione, non soltanto somiglianza aggregata.

Proposta nostra: misurare sovrapposizione delle finestre attive, sequenze di lati e quantità e controparti condivise. Con una sola pair non possiamo usare la somiglianza del portafoglio di asset. Reazioni comuni allo stesso movimento di mercato e bot commerciali simili sono alternative da controllare.

### R4 — Hooi et al., KDD 2016: connessioni esterne e camouflage

[FRAUDAR: Bounding Graph Fraud in the Face of Camouflage](https://bhooi.github.io/papers/fraudar_kdd16.pdf) · [pagina degli autori](https://bhooi.github.io/projects/fraudar/index.html).

Analizza blocchi densi in grafi, con un modello che considera connessioni aggiunte per mascherare il comportamento fraudolento. I risultati e le garanzie sono riferiti al modello studiato, non al nostro mercato.

Conseguenza per noi: molte controparti esterne indeboliscono l'ipotesi di un circuito totalmente chiuso, ma **non assolvono** un account. Un sottogruppo anomalo può convivere con attività ordinaria. Densità e comunità restano strumenti di selezione dei candidati.

Il sito offre un archivio del codice; il download non è stato verificato in questa ricerca. Il vecchio percorso GitHub `bhooi/camo`, incontrato nelle citazioni, ha restituito 404: non lo propongo come repository disponibile.

### R5 — SybilRank e SybilSCAR: studiarli senza trasferirne ciecamente le ipotesi

[SybilRank, Cao et al., NSDI 2012](https://css.csail.mit.edu/6.858/2014/readings/sybilrank.pdf) · [SybilSCAR, Wang et al., versione estesa TNSE 2019](https://arxiv.org/abs/1803.04321) · [implementazioni GitHub](https://github.com/binghuiwang/sybildetection).

SybilRank propaga fiducia da account considerati legittimi sotto ipotesi sulla struttura sociale e sulle connessioni tra regioni Sybil e non-Sybil. SybilSCAR usa propagazione con prior/etichette e studia anche robustezza al rumore nelle etichette.

Nel nostro grafo un trade **non rappresenta fiducia**: un account può eseguire contro un soggetto sconosciuto attraverso il matching degli ordini. Non abbiamo etichette affidabili. Eviterei quindi di usare i trader principali come semi "legittimi", trasferire sospetto ai vicini o produrre probabilità di Sybil da questi algoritmi. I punteggi richiederebbero comunque validazione e calibrazione nel nuovo dominio.

Il README dell'implementazione SybilRank consultata vieta l'uso commerciale: riferimento di ricerca, non componente da incorporare senza valutare i termini. Non è stato riutilizzato codice.

### R6 — Cong et al.: segnali statistici a livello di exchange

[Crypto Wash Trading, NBER WP 30783, 2022; pubblicazione Management Science 2023](https://www.nber.org/papers/w30783) · [versione arXiv](https://arxiv.org/abs/2108.10984).

Studia cifre significative, clustering delle dimensioni e distribuzioni delle code come segnali di trading artificiale a livello di exchange. È utile per una diagnostica aggregata complementare, meno adatto a identificare direttamente i nostri singoli account.

Proposta nostra: trattare eventuali anomalie nelle quantità come supporto descrittivo, controllando granularità, minimo negoziabile e composizione degli operatori. Non presentare una deviazione da Benford come prova di coordinamento, né importare stime percentuali da altri exchange nel nostro dataset.

### R7 — Aloosh e Li: verificare gli indicatori indiretti contro evidenze dirette

[Direct Evidence of Bitcoin Wash Trading](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=3362153).

Utilizza record interni di un exchange per valutare anche metodi indiretti. Nell'abstract gli autori riportano che alcuni indicatori risultano utili, mentre i risultati sulle code power-law possono dare conclusioni opposte. La lezione è non equiparare un benchmark statistico a ground truth.

Abbiamo consultato la ricerca pubblica, senza acquisire i dati interni sottostanti. Nel nostro caso, senza etichette, i controlli sintetici misureranno capacità di recuperare pattern noti, non accuratezza reale sulla frode.

### R8 — FINRA: materiale operativo per ragionare sui falsi positivi

[Regulatory Notice 14-28, Self-Trades, 2014](https://www.finra.org/rules-guidance/notices/14-28).

La nota distingue interazioni tra strategie indipendenti e pattern di scambi generati da algoritmi o desk correlati; considera ricorrenza e materialità. È un riferimento storico di sorveglianza sui mercati mobiliari USA, **non una determinazione delle norme applicabili** alla nostra pair o all'exchange ignoto.

Proposta nostra: valutare pattern ripetuti e quota di attività coinvolta, chiedendo informazioni sulle strategie. Un evento isolato e un programma persistente di operazioni ricorrenti hanno diverso peso investigativo.

### R9 — Implementazione recente su NFT: utile per studiare la pipeline

[Sliti et al., NFT-Suspicious-Activity](https://github.com/slitiWassim/NFT-Suspicious-Activity), repository associato dagli autori a un articolo TNSE 2026.

Il README descrive estrazione di cicli temporali, analisi dei motivi e sensibilità ai parametri. È stato letto come riferimento implementativo, senza eseguire il codice né riprodurne i risultati. Le assunzioni legate all'identità del singolo NFT non si trasferiscono a un asset fungibile: nel nostro caso occorre gestire quantità frazionate e riuso degli stessi fill.

## Protocollo proposto per il nostro dataset

Le scelte seguenti sono una proposta analitica per questa indagine, non soglie universalmente validate dai paper.

### 1. Conservare le evidenze prima di costruire il grafo

- Mantenere riferimenti alle righe, importi decimali e timestamp originali.
- Analizzare scenario completo e scenario con una sola occorrenza per riga identica. Il secondo è un'ipotesi di sensibilità, non il dataset corretto per definizione.
- Gestire separatamente eventi a timestamp uguale. Senza sequence ID non inferire un ordine causale tra fill simultanei. Confrontare sequenze con ordine strettamente crescente e sequenze compatibili con i pareggi.
- Non chiamare inventario effettivo il saldo cumulato che parte da zero: è variazione relativa osservata nella settimana.

### 2. Separare rete di trading e somiglianza dei comportamenti

Costruire due viste distinte:

- **Grafo delle esecuzioni:** arco seller→buyer, con quantità base, controvalore e timestamp. Mostra chi ha scambiato con chi.
- **Grafo di somiglianza:** collegamento tra account con pattern temporali, quantità o comportamenti simili. Può collegare account che non si sono mai scambiati direttamente. È una famiglia di indizi di coordinamento, non una prova di proprietà comune.

Evitare la sola vista top-volume: i gruppi piccoli possono sparire e i grandi liquidity provider dominare il layout. La mappa corrente resta valida come esploratore descrittivo.

### 3. Selezionare candidati con segnali complementari

Esaminare separatamente coppie reciproche, gruppi piccoli ricorrenti e sottogruppi con volume interno elevato rispetto alla loro attività. Le componenti fortemente connesse servono a delimitare la ricerca; in un mercato attivo una grande componente può includere account del tutto ordinari.

Misurare concentrazione in entrambe le direzioni: un cliente può avere il 90% del volume con un market maker per il quale rappresenta solo lo 0,01%. Questa asimmetria cambia la lettura del rapporto.

Studiare più durate, per esempio 1 s, 10 s, 60 s, 5 min, 1 h e 1 giorno, riportando costi computazionali e sensibilità. Sono punti di partenza da adattare alla frequenza osservata, non limiti di rischio.

### 4. Verificare quantità, esposizione relativa e interazioni esterne

Per ciascun candidato chiedersi:

- Si ripetono sequenze temporalmente compatibili con ricircolo di quantità simili?
- Ogni account torna vicino al proprio saldo iniziale della finestra, e con quale massima esposizione intermedia?
- Le operazioni degli stessi account con soggetti esterni cambiano la conclusione?
- La relazione rimane anomala anche nei diversi giorni, regimi di volume e ruoli maker/taker?
- Il ricircolo è compatibile con prezzi e durata, senza assumere che il wash trading richieda prezzi perfettamente identici?

**Trappola algebrica:** sommando le variazioni di tutti gli account su soli scambi interni al gruppo si ottiene sempre zero. È conservazione della quantità, non evidenza di wash trading. Servono saldi individuali, sequenze e confronto con l'attività esterna. Anche un ciclo temporalmente valido non dimostra che l'account abbia usato proprio la quantità ricevuta, perché l'asset è fungibile e le posizioni iniziali sono sconosciute.

Impedire il doppio conteggio: un'esecuzione o una sua porzione non deve generare volume sospetto illimitato apparendo in molti cicli. Separare conteggi dei motivi da quantità effettivamente attribuite a episodi non sovrapposti; conservare una tabella evento→episodio.

### 5. Confrontare con un riferimento credibile

Definire gruppi di confronto per ruolo maker/taker, volume, frequenza, dimensione dei fill e finestre attive. Non dichiarare "normale" un account solo perché grande o con molte controparti.

Eventuali permutazioni devono preservare, per quanto possibile, attività marginale degli account, lato, tempo e condizioni di prezzo/quantità. Mescolare tutte le controparti nella settimana distrugge la microstruttura e può creare anomalie apparenti. Anche una permutazione vincolata è un surrogato: senza book e code non simula necessariamente un matching realizzabile. Documentare esplicitamente ciò che preserva e ciò che rompe.

Considerare selezione a posteriori e confronti multipli: scegliere le coppie con saldi più vicini a zero fra oltre 100.000 relazioni può produrre casi notevoli per caso. Con una sola settimana, una separazione cronologica esplorazione/verifica può essere utile ma debole; riportare anche instabilità e mancata ricorrenza.

### 6. Produrre dossier verificabili, senza probabilità inventate

Per ogni episodio: account, righe originali, intervallo, quantità attribuita senza duplicazione, segnali, confronto con baseline, sensibilità, evidenze contrarie e dati mancanti. Classificare il peso dell'evidenza separatamente per comportamento anomalo e ipotesi di controllo comune.

Non addestrare un classificatore supervisionato senza etichette affidabili. Attacchi sintetici possono verificare se il metodo ritrova pattern inseriti e quali varianti perde; non stimano da soli precisione o falsi positivi sulla popolazione reale.

## Conseguenze per quanto abbiamo già osservato

- **58–8240:** saldo bilaterale e saldi individuali settimanali esatti restano una pista; servono episodi temporali, attività esterna e confronto con coppie simili. Non basta il saldo della settimana.
- **6233:** le molte controparti contrastano un'ipotesi di isolamento totale, ma non escludono un sottogruppo coordinato dentro l'attività ordinaria.
- **10416:** la prevalenza maker suggerisce una spiegazione alternativa plausibile. Non è un'etichetta di legittimità da propagare nel grafo.
- **Righe identiche e timestamp simultanei:** qualunque risultato sui cicli va accompagnato da sensibilità a queste ambiguità.

## Come evolvere la mappa

La prossima versione investigativa dovrebbe mantenere distinti:

1. importanza economica degli account;
2. relazioni più forti del previsto rispetto alla baseline;
3. episodi temporali ricorrenti con quantità e saldi documentati;
4. somiglianza comportamentale tra account;
5. evidenze di controllo comune, solo se disponibili da fonti aggiuntive.

Per ogni collegamento investigativo, mostrare il motivo della selezione e una timeline delle esecuzioni originali. Niente colori "Sybil/non-Sybil" basati semplicemente sulla community del layout.

## Stato delle fonti e codice

Le quattro revisioni GitHub osservate sono registrate in [research_sources.csv](research_sources.csv), insieme alla pertinenza e allo stato di consultazione. Non è stato incorporato codice di terzi né verificata l'eseguibilità delle pipeline esterne. Prima di riusare codice, leggere la licenza della specifica revisione; la disponibilità pubblica non implica automaticamente permesso di riuso.
