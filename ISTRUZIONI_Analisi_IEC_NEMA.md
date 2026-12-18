# Istruzioni – Qualità dell'immagine PET con fantoccio IEC (NEMA NU 2 §7)

Procedura per preparare e acquisire il fantoccio IEC e per analizzare le immagini con il
programma `RunIECAnalysis.bat`. Riferimento: NEMA NU 2-2007 §7 (metodo invariato nella
NU 2-2012 / 2018 per contrasto, variabilità e ΔC_lung).

---

## 1. Materiale

- Fantoccio IEC body (corpo, inserto con 6 sfere da 10, 13, 17, 22, 28, 37 mm, inserto polmonare).
- Fantoccio di scatter da 70 cm con sorgente lineare (lo stesso della misura di scatter fraction).
- ¹⁸F-FDG, calibratore di dose, siringhe, bilancia (facoltativa, per pesare i volumi).
- Scheda di registrazione con attività, orari e volumi (vedi §6).

## 2. Riempimento del fantoccio

| Elemento | Contenuto |
|---|---|
| Fondo (corpo) | 5,3 kBq/mL all'inizio dell'acquisizione (± 5 %). Si può usare una concentrazione più bassa se il costruttore raccomanda per il total body una dose inferiore a 370 MBq; va riportata. |
| Sfere hot 10, 13, 17, 22 mm | Concentrazione **4 volte** il fondo (prima acquisizione) e **8 volte** il fondo (seconda acquisizione). |
| Sfere cold 28 e 37 mm | **Solo acqua**, senza attività. |
| Inserto polmonare | Materiale a bassa densità (circa 0,3 g/mL), senza attività. |
| Sorgente lineare del fantoccio da 70 cm | 116 MBq di ¹⁸F (in proporzione se il fondo è più basso di 5,3 kBq/mL). |

Procedura consigliata:

1. Calcolare l'attività per il fondo: concentrazione × volume del corpo (volume indicato sul
   fantoccio; misurarlo con acqua o per pesata la prima volta).
2. Preparare a parte una soluzione madre per le sfere hot alla concentrazione N × fondo e
   riempire le 4 sfere piccole con quella soluzione. Eliminare le bolle d'aria.
3. Riempire le sfere 28 e 37 mm con acqua.
4. Riempire il corpo con acqua, aggiungere l'attività del fondo e mescolare bene.
5. Misurare al calibratore attività e orari (siringa piena e residuo) per fondo e soluzione
   madre, e calcolare il **rapporto reale a_H/a_B** riportato all'ora di inizio scansione.
   Questo valore va inserito nel programma (campo "Rapporto a_H/a_B").

> Attenzione: se tutte le sfere sono hot (come nell'acquisizione del 15/12/2026), il software
> Philips calcola comunque 28 e 37 mm come cold e dà valori negativi senza significato.

## 3. Posizionamento

1. Fantoccio IEC sul lettino; centro delle sfere a 68 mm dalla parete di chiusura, tutte nella
   stessa slice trasversale.
2. Sfera da 17 mm sull'asse orizzontale del fantoccio.
3. Centro delle sfere nella **slice centrale del campo assiale**; fantoccio centrato
   trasversalmente. Piano delle sfere complanare alla slice centrale entro 3 mm.
4. Fantoccio di scatter da 70 cm con la sorgente lineare dal lato testa, a contatto con il
   fantoccio IEC (simula l'attività fuori dal campo di vista).

## 4. Acquisizione

1. Protocollo total body clinico standard (stessa energia, finestre, ricostruzione).
2. Tempo totale per lettino (emissione + trasmissione/CT + tempi morti):

   T = 60 min / 100 cm × passo assiale del lettino (cm)

   Esempio: passo 9 cm → T = 5,4 min. Opzionale: simulare 50 cm in 60 min (tempo doppio).
3. Consigliate **3 acquisizioni ripetute**, con durata corretta per il decadimento in modo da
   raccogliere gli stessi conteggi.
4. Ripetere tutto con il rapporto 8:1 (nuovo riempimento delle sfere hot).
5. Ricostruire con tutte le correzioni (attenuazione, scatter, random, decadimento,
   normalizzazione) e i parametri clinici total body. Annotare algoritmo, iterazioni/subset,
   filtri, matrice, pixel, spessore di slice.
6. Esportare la serie PET in DICOM in una cartella (va bene anche se contiene CT e altri file:
   il programma legge solo le immagini PET).

## 5. Analisi con il nostro programma

1. Doppio clic su `RunIECAnalysis.bat`: si apre il browser su `http://127.0.0.1:8765/`.
   Lasciare aperta la finestra nera finché si lavora.
2. **Cartella DICOM**: scriverla o usare "Sfoglia…".
3. Compilare: rapporto a_H/a_B reale, concentrazione del fondo, dose raccomandata, tempo di
   trasmissione, passo del lettino, distanza simulata. Spuntare "Sfere 28 e 37 mm cold" se
   riempite con acqua.
4. Lasciare il cursore **ROI fondo dal bordo = 15 mm** (valore NEMA) e premere **Calcola**.
5. Controllare le immagini nel punto f) del report:
   - ROI delle sfere centrate sulle sfere;
   - 12 ROI di fondo dentro il fantoccio, non sovrapposte alle sfere;
   - ROI da 30 mm (tratteggio blu) al centro dell'inserto polmonare;
   - nella coronale, slice centrale sul centro della sfera da 17 mm.
6. Il cursore serve solo come verifica (per esempio per vedere l'effetto di ROI troppo vicine al
   bordo). Con un valore diverso da 15 mm il report segnala che non è conforme NEMA.
7. **Copia come immagine** copia il report negli appunti. Report HTML, Excel e immagini sono
   salvati in `Report\<nome cartella DICOM>\`. Chiudere l'Excel prima di ricalcolare.

Risultati del report: contrasto Q_H,j / Q_C,j e variabilità N_j per ogni sfera (60 ROI di
fondo: 12 posizioni × 5 slice a 0, ±1 cm, ±2 cm), ΔC_lung per slice e media.

## 6. Analisi con il software Philips

1. Accedere alla workstation Philips con l'utente di servizio **`olevel_service`**.
   La password è riportata cifrata:

   `v1:kbzUOgVpyArMcVrUTvUGwFuEQSuhVTwlsgqCCRDXzvwdrcsnfRQ=`

   Per leggerla: `python decripta_password.py` e inserire la chiave quando richiesto.
   La chiave non è scritta in nessun file: chiederla al responsabile. Con una chiave sbagliata
   il programma risponde "chiave errata".
2. Aprire "Image Quality: Contrast and Variability NEMA-NU2(2012)" e caricare la stessa serie
   PET analizzata con il nostro programma (verificare data e ora di acquisizione).
3. **Prima di accettare i risultati, controllare sullo schermo la posizione delle ROI di
   fondo**: devono stare tutte dentro il fantoccio, a circa 15 mm dal bordo. ROI sulla parete o
   fuori dal fantoccio abbassano il fondo, aumentano il contrasto e producono variabilità del
   20–26 % come nell'analisi del 15/12/2026.
4. Fare uno screenshot dei risultati e delle ROI e annotare i valori nella tabella "Allegato –
   Confronto con Philips".

## 7. Scheda di registrazione (da compilare)

| Voce | Valore |
|---|---|
| Data | |
| Volume corpo fantoccio (mL) | |
| Attività fondo / ora misura | |
| Attività soluzione sfere / volume / ora | |
| Residui siringhe / ora | |
| Concentrazione fondo a inizio scansione (kBq/mL) | |
| Rapporto a_H/a_B reale | |
| Attività sorgente lineare / ora | |
| Ora inizio scansione | |
| Passo lettino (cm) / tempo per lettino (min) | |
| Parametri di ricostruzione | |
| Cartella DICOM esportata | |
| Operatore | |
