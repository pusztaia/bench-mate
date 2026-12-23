# Coffee Taster's Flavor Wheel & WCR Sensory Lexicon 2.0
## Interaktív Kávékóstoló Íztérkép és Érzékszervi Adatbázis

Ez a projekt a Specialty Coffee Association (SCA) és a World Coffee Research (WCR) hivatalos, 54 oldalas szakmai dokumentumának (**`20250917-WCR-Sensory-Lexicon-2-0.pdf`**) részletes feldolgozása, strukturált digitális adatbázisa és modern, interaktív íztérkép-megjelenítője.

---

## 📂 A projekt tartalma és fájljai

1. **`20250917-WCR-Sensory-Lexicon-2-0.pdf`**:
   - A World Coffee Research hivatalos *Sensory Lexicon* (Version 2.0, 2017) kiadványa (Dr. Edgar Chambers IV - Kansas State University, Dr. Rhonda Miller - Texas A&M University).
2. **`index.html`**:
   - Modern, reszponzív, kétnyelvű (Magyar 🇭🇺 / English 🇬🇧) D3.js SVG Sunburst íztérkép és érzékszervi felületi vizualizáció.
   - **Funkciók**:
     - Teljes 3 szintes ízkerék (9 főkategória, alkategóriák, 85 levél-deskriptor) a hivatalos SCA színkódokkal.
     - Valós idejű kétnyelvű váltás (Magyar / Angol) a kerék feliratain, az információs kártyán és a leírásokon.
     - Azonnali keresőmező magyar és angol kulcsszavakra (kiemelés a keréken és automatikus adatlap-megnyitás).
     - Részletes adatlap panel: tudományos érzékszervi definíció, pontos PDF oldalszám, HEX színkód, valamint a 15 pontos numerikus skálán kalibrált laboratóriumi etalonok (Aroma és Íz intenzitások, előkészítési útmutató, FlavorActiV hivatkozások).
     - Külön gombok az alapvető kiegészítő skálákhoz: **Alapízek** (Édes, Savanyú, Keserű, Sós), **Szájérzet** (Szájszárazság, Vastagság, Fémes, Olajos) és **Amplitúdó** (Összhatás, Harmónia, Lecsengés, Testesség).
3. **`coffee_flavor_wheel.json`**:
   - Gazdagított, kétnyelvű hierarchikus adathalmaz hivatalos SCA HEX színkódokkal, magyar és angol nevekkel, definíciókkal és kalibrációs referenciákkal.
4. **`wcr_lexicon_database.json`**:
   - A PDF-ből kinyert teljes érzékszervi adatbázis: mind a **110 deskriptor**, a 24 nemzetközi FlavorActiV szabvány, az alapízek, az amplitúdó és a szájérzet részletes adatai.
5. **`build_lexicon.py`**:
   - Automatikus, reprodukálható Python adatkinyerő szkript, amely a PDF szövegrétegét közvetlenül elemezve állítja elő a strukturált JSON adatbázisokat.

---

## 🧪 A PDF elemzésének tudományos háttere

- **Érzékszervi skála**: 0.0 – 15.0 terjedő intenzitási skála (ahol pl. a 0.0 az észrevehetetlen, a 15.0 a legerősebb referencia).
- **Mérési modalitások**:
  - **Aroma**: ortonazális szaglás (snifter pohárban fedve tálalt referencia).
  - **Flavor**: retronazális aroma és alapíz a szájban (kóstolás és garat-érzékelés).
- **Globális referenciasztenderdek**: A 2.0-s kiadás kulcsfontosságú újdonsága a FlavorActiV élelmiszerbiztonsági és laboratóriumi szintű molekuláris etalonjainak beépítése (pl. geoszmin a dohos/földes jegyhez, TCA a penészeshez, etil-hexanoát az almához).

---

## 🚀 Használat

Nyisd meg az `index.html` fájlt bármely modern böngészőben, vagy indíts helyi statikus szervert:

```bash
# Python egyszerű webszerver indítása:
python -m http.server 8000
```
Majd nyisd meg a böngészőben: `http://localhost:8000`
