# Handskriftssamlingens kortkatalog – så fungerar sökappen

35 206 katalogkort över KB:s handskriftssamling, nu sökbara på fritext, person och signum.

Kortkatalogen över KB:s handskriftssamling finns digitaliserad som bilder via IIIF, men har hittills inte gått att
söka i. Vi har transkriberat alla kort med en liten OCR-modell (LightOnOCR-3, 0,8 miljarder parametrar), tolkat
texten till fält, kört KB-BERT för personnamn och lagt allt i en statisk webbapp utan server.

Hela katalogen OCR-läses på 2–5 timmar på ett RTX 3060. På 40 handgranskade kort blir 0,6 % av tecknen fel och
efternamnet rätt på 98 %.

| lådor | kort | teckenfel (CER) | personer i filtret |
|---:|---:|---:|---:|
| 52 | 35 206 | 0,60 % | 21 739 |

Appen är tänkt som ett komplement till KB:s officiella söktjänst för HS nominalkatalog,
<https://kortkataloger.kb.se/hsnominal/>, inte som en ersättning för den.

- Appen: <https://patrikgranholm.github.io/HS-nominalkatalog/>
- Koden: <https://github.com/PatrikGranholm/HS-nominalkatalog>

Ett typiskt kort:

```
A b e l l , Johannes [Johan Abel von Minden],          ← rubrik
            "tilförordnadh Ryttemestarr ..."
Kvitto över pengar mottagna vid 1605 års uppbörd ...    ← beskrivning
    i: Autografsaml.                                    ← signum
```

Modellen ger ett block per stycke med koordinater. Blocken styr både fälttolkningen och markeringarna i bildvisaren.

## Sju Python-steg bygger datan, en statisk app visar den

| steg | fil | vad det gör |
|---|---|---|
| Skörda | `pipeline/harvest.py` | Lådlista och IIIF-manifest; en post per kort. |
| Hämta bilder | `pipeline/fetch.py` | Via IIIF eller lokal kopia, skalade till 2048 px. |
| OCR | `pipeline/ocr.py` | LightOnOCR-3 via vLLM; text och blockkoordinater. |
| Tolka fält | `pipeline/parse.py` | Namn, levnadsår, titel, beskrivning, signum, Se:, årtal. |
| Personer | `pipeline/ner.py`, `pipeline/names.py` | KB-BERT NER; namnen normaliseras mot katalogens rubriker. |
| Auktoriteter | `pipeline/authority.py` | Rubrikpersoner med levnadsår länkas till Libris och Wikidata. |
| Andra kataloger | `pipeline/manuscripta.py`, `pipeline/arken.py` | Signum länkas till manuscripta.se, Arken och Riksarkivet. |
| Bygga | `pipeline/build.py` | Sökdata, kortfiler och IIIF-manifest med annoteringar. |
| Webbapp | `web/` | MiniSearch och OpenSeadragon på KB:s bildserver. |

Varje steg skriver filer som nästa läser, och alla kan avbrytas och återupptas. OCR- och NER-resultaten och
auktoritetslänkarna ligger incheckade i repot, så att tolkningsreglerna kan ändras och webbdatan byggas om utan GPU.

## Källdata: KB:s öppna API:er, med några egenheter

Katalogen ligger som ett dataset på data.kb.se med en post per låda. Varje låda har ett IIIF Presentation 3-manifest
på digitalt.kb.se med en canvas per kort, och bilderna serveras via IIIF Image API 3. Materialet är märkt Public
Domain Mark 1.0.

- **Lådlistan:** `data.kb.se/search?q=*&inDataset=…&limit=100`. Parametern `_limit` stannar på 20 träffar och
  paginering fungerar inte, så `limit` måste användas.
- **Manifest:** `digitalt.kb.se/{dark-id}/manifest.jsonld`
- **Bilder:** `data.kb.se/iiif/3/{dark-id}%2F{fil}.jp2`

Det som ställde till det:

- **Storleksparametern:** bildservern avvisar `!w,h` men accepterar `^!w,h`.
- **HTTP 429:** KB stryper vid ungefär 8 parallella anrop. Alla anrop går därför genom en gemensam klient
  (`pipeline/kbapi.py`) som håller ett minsta intervall och backar vid 429 och 5xx. En full bildhämtning tar
  ungefär 5 timmar i 2 anrop per sekund.
- **Lokal kopia går fortare:** `fetch.py --from-dir` läser produktionsfilerna direkt. Varje fil kontrolleras mot
  pixelstorleken i manifestet och skalas till 2048 px. I de publicerade bilderna är lådorna 47–52 roterade 180°
  jämfört med originalskanningarna.

## OCR: LightOnOCR-3 i grounding-läge, 1536 px, temperatur 0

Modellen är `lightonai/LightOnOCR-3-0.8B`, en vision–språkmodell för OCR. I **grounding-läge** returnerar den ett
block per stycke med koordinater på skalan 0–1000:

```
![text](55,109,673,227) L A a k j a e r, Jeppe (1866–1930) da. förf.
```

Koordinaterna används till tre saker: för att tolka fälten (rubriken är det översta blocket, signum sitter ofta i
övre högra hörnet), för markeringarna i bildvisaren och som `xywh`-mål i IIIF-annoteringarna. I vanligt läge läser
modellen texten nästan lika bra, men varje kort blir en enda rad, och då gick fälten inte att tolka.

Inställningar och fallgropar:

- **Temperatur 0** (greedy) ger samma text varje körning och bäst resultat mot facit. Greedy kan i sällsynta fall
  fastna i en loop till tokengränsen; då görs ett nytt försök med 0,2 och det loggas.
- **KV-cachen:** modellens `generation_config.json` har `use_cache: false`, vilket gjorde generering ungefär tio
  gånger långsammare. `ocr.py` tvingar `use_cache=True`.
- **Nummerstämpeln:** korten i lådorna 43–52 har en upp-och-nedvänd stämpel längst ner. Modellen läser den som ett
  eget block, som tolkningen sedan kastar.
- **1024 px** gick fortare på CPU men tappade detaljer (”J16:2” i stället för ”J. 16 : 2”).
- Resultatet sparas per kort i `data/ocr/{tag}/{låda}/{id}.json` med motor, modell, enhet, temperatur och tid.

Hastighet för hela katalogen:

| uppsättning | s/kort | hela katalogen |
|---|---:|---:|
| CPU, 8 kärnor, transformers | ~19 | ~8 dygn |
| RTX 3060, transformers, ett kort i taget | ~2,7 | ~26 h |
| RTX 3060, vLLM, 16 kort parallellt | ~0,2–0,5 | 2–5 h |

Med vLLM skickas 16 kort åt gången till en lokal `vllm serve` (OpenAI-kompatibelt API). Modellen tar ungefär 2 GB;
resten av grafikminnet blir KV-cache för batchning. `VLLM_USE_FLASHINFER_SAMPLER=0` behövs om CUDA-kompilatorn inte
är installerad. Tesseract (`swe`) finns kvar som baslinje.

## Utvärdering: 0,6 % teckenfel på 40 handgranskade kort

Facit i `eval/gt/` är 40 kort ur lådorna 1–2, först utkast från bilderna och sedan rättade för hand.
Transkriptionsreglerna står i `pipeline/evaluate.py`: spärrade namn skrivs ihop, ord som avstavats vid radslut fogas
samman och handskrift tas med bara när den tillför något. `evaluate report` jämför alla resultat under `data/ocr/`
som täcker facit och skriver `eval/report.md`.

| körning | CER | WER | efternamn rätt | signum rätt |
|---|---:|---:|---:|---:|
| **Grounding, 1536 px, temperatur 0 (används)** | **0,60 %** | **5,72 %** | **98 %** | **100 %** |
| Grounding, 1536 px, temperatur 0,2 | 0,67 % | 6,25 % | 92 % | 100 % |
| Vanligt läge, 1536 px | 0,71 % | 6,91 % | 57 % | 60 % |

Skillnaden i ren läsning är liten. Det som avgör är fälten: utan blocken från grounding-läget hamnar efternamn och
signum fel i nästan hälften av fallen. LightOnOCR-3-1B gav tom utdata med transformers 5.19 i piloten och har inte
gått att jämföra än.

## Fälttolkning: från block till namn, levnadsår, titel och signum

`pipeline/parse.py` gör om OCR-blocken till en post per kort. Rubriken är det första blocket: efternamnet är ofta
spärrat (”A b e l l”) och följs av förnamn, levnadsår och titel. Följande block beskriver handskriften; `i: …` anger
volym eller samling och `Se: …` är en hänvisning. Ett inledande ”+” eller en hörnmarkering (läst som ”L”) före
rubriken tas bort.

Har OCR:en lämnat ett mellanslag kvar i ett spärrat efternamn (”B a r b i e r” läst som ”Barbi er”) fogas en bit
på en till tre små bokstäver före kommat ihop med ordet före: *Barbier*, *Westerberg*, *Gripenhielm*. Namnpartiklar
(*von*, *af*), sockenförkortningar (*sn*, *skn*) och ord som *län* lämnas (`join_split_name`, omkring 120 rubriker).

Rubriker med flera personer, förenade med ”&” eller ”och” (*Barbier, Jules (1825-1901) och Barbier, Pierre
författare*, *Acke, Johan Axel Gustaf (1859-1924) & Acke, Eva*), delas upp (`split_persons`). Den första personen
får förnamn, levnadsår och titel; de andra hamnar i `others`, utan år och titlar, och räknas i Person-filtret.
”och” delar bara när det följs av ett namn, ett kommatecken och ett förnamn, så *Svea och Göta hovrätt* lämnas.
Ett namn med bara förnamn (*& Jacobine, f. Jacobsen*) får den första personens efternamn när alla orden är förnamn
som katalogen använder. Omkring 240 personkort har fler personer i rubriken.

Signum hittas på sju ställen: efter `i:`, efter `I:` i början av en rad (”I: A. 148”, utom när raderna numreras
”I:”, ”II:”), efter `i` utan kolon på en egen rad (”i L 107:23:4”), uppe i hörnet över rubriken, som eget block under
beskrivningen (också med delar, ”Y 108:1-4”), sist i ett block efter verket, och isländska handskrifter var som
helst i texten (”Cod. Isl. Papp. 4:o., Nr 53”, men inte i 07-0002:s lista över gamla C-signum). Efter `i:` tas
signumet sist i en hänvisning (”i: Utläggning och övers. av Den heliga skrift, s. 390-406. = A. 1” ger A. 1), och
en samling med sitt signum delas i två (”Arvid Berghmans heraldiska samling. Y 105”). Rålambs signum hittas i alla
sina former (”Rålamb. Fol. N:o 94”, ”= Rålamb. 4:0., nr.50”). Listor som `D. 1034, 1035` och
”Rålamb. 4:o N:o 59,65” delas upp. Vanliga OCR-fel rättas, till exempel l:et i F.l.,
H.l., I.l. och J.l. som läses som 1 eller L (ungefär 600 ställen).

**Rubriktyp** (person, plats, organisation, verk, övrigt) avgörs i `pipeline/names.py`. Katalogens egen form
`Efternamn, Förnamn (år) titel` är det starkaste tecknet på en person; NER fångar personer utan den formen (”Adolf
Fredrik”, ”Adam av Bremen”) och platser som råkar ha kommatecken (”Almunge socken, Sthlms län.”). Regeln och NER
testades på 200 kort och var oeniga om 14.

**Årtal** (`pipeline/years.py`) tas i första hand från beskrivningen och hänvisningarna. Enskilda år, intervall
(”1661-63”), spelår (”1979/80”), sekel (”700-talet”, ”1500- och 1600-talen”) och decennier (”1690-talet”,
”1780- och 90-talen”) känns igen. Accessionsnummer,
sidnummer och antal (”1635 brev från 347 brevskrivare”) hoppas över, liksom levnadsår för andra personer som nämns i
texten. Har texten inga årtal används rubrikens levnadsår i stället (`life_years`), eftersom personens livstid då är
den bästa uppskattningen av när materialet är från. Står bara födelse- eller dödsår antas en livstid på 100 år.
Kortvyn visar när årtalen kommer från levnadsåren. Totalt har 21 925 av 35 114 kort årtal, varav 4 783 från
levnadsår.

## Personer: KB-BERT hittar namnen, katalogens rubriker avgör vem det är

`pipeline/ner.py` kör `KB/bert-base-swedish-cased-ner` på rubrik och brödtext och sparar råa entiteter i
`data/ner/`. Varje kort har en hash av sin tolkade text, så bara kort vars OCR eller tolkning ändrats körs om.
Reglerna för hur entiteterna används ligger separat i `names.py` och kan ändras utan att modellen körs igen.

**Nämnda personer** är PER-entiteter med poäng minst 0,8, utom kortets egen rubrikperson. Katalogord, ensamma förnamn
och initialer filtreras bort, liksom namn följda av signum eller lag (annars blev ”Rålamb” den näst vanligaste
”personen”).

**En form per person:** katalogens personrubriker är auktoriteten. Ett namn skrivs om till `Efternamn, Förnamn` och
matchas mot dem:

| skrivet | blir |
|---|---|
| Ellen Hagen | Hagen, Ellen Helga Lovisa |
| Ahnlund, N | Ahnlund, Nils |
| Erik Lindegrens | Lindegren, Johan Erik |
| Axel von Fersen | Fersen, Axel von |
| Carl XII, Karl XII:s | Karl XII |
| Strindberg | Strindberg, August |

Resultat: 53 830 personvärden på 29 817 kort, 21 739 unika personer. 57 % av de nämnda namnen knyts till en
rubrikperson. Resten är personer utan eget kort, efternamn som delas av flera (Dahlgren, Josephson) och lite
NER-brus i den långa svansen. Detaljer i [persons.md](persons.md).

**Auktoritetslänkar:** `pipeline/authority.py` söker varje rubrikperson med fullständiga födelse- och dödsår i
Libris auktoriteter och, om Libris saknar personen, i Wikidata. En länk sätts bara när efternamn, förnamn och båda
åren stämmer med exakt en post; ungefärliga år (”omkr.”, ”c:a”) ger ingen länk. Via Wikidata kompletteras länkarna
med SBL, VIAF och ISNI. Av 4 709 daterade personer länkas 2 471 (1 853 via Libris, 618 via Wikidata); i en
handgranskning av 30 slumpade länkar var alla rätt. Odaterade rubriker och nämnda namn får samma länk när alla
daterade former av personen pekar på samma post, så ”Strindberg, August” utan år länkas men ”Kristina” (flera
drottningar) gör det inte. Sammanlagt har 9 307 kort en länkad rubrikperson och 4 190 kort minst ett länkat nämnt
namn. Felaktiga länkar kan spärras eller läggas till för hand i `data/authority/overrides.json`.

**Länkar till manuscripta.se, Arken och Riksarkivet:** kortets signum jämförs med KB:s handskrifter i
manuscripta.se och KB:s arkiv i Arken (`pipeline/links.py`). Punkter, mellanslag och ett inledande ”i:” räknas inte,
så ”Vp. 11 e” är samma som ”HS Vp11e”, och isländska handskrifter skrivs som manuscripta.se skriver dem (”Isl.
papp. fol. 118”). Ett signum som pekar in i ett band eller arkiv, ”L 87:8”, leder till hela arkivet ”HS L87” när
inget har just det signumet, och en bokstavsdel av ett L- eller R-arkiv, ”L 20 d”, till arkivet, om inte Libris har
bokstavsarkiv med det numret (”L 129 a-j” är HS L129a-k). Ett signum som nämner flera band (”F.a. 9,15”, ”F d
6a-d”) länkar till vart och ett, och ett band som manuscripta.se bara beskriver i delar (”F.l. 9”) till alla
delarna. Samlingar som katalogen anger med sitt gamla namn länkar till sitt arkiv i Arken: ”Ellen Keys saml.” till
HS L41 och ”Samf:s Pro fide et christianismo arkiv” till HS Acc2013/73. LA, Frisinnade Landsföreningens arkiv,
lämnades till Riksarkivet 1990, och alla LA-kort länkar dit.

manuscripta.se läses ur en dump av dess databas (`pipeline/manuscripta.py`, 1 090 handskrifter på KB, också
Kongsbókin, Isl. perg. 4:o 33, som nu finns i Tórshavn); Arken nås via arkivens poster i Libris, bibliografin HARK
(`pipeline/arken.py`, 4 942 arkiv). Arkiv matchas inte på person: Libris anger en författare som arkivbildare för
varje enskilt manuskript, för Strindberg 340 stycken. Resultat: 1 537 kort länkas till manuscripta.se, 6 277 kort
till 407 arkiv i Arken och 139 kort till Riksarkivet. Kortet visar varje länk efter signumet den hittats från, under
”Finns i”, och filtret Länkar väljer kort efter vart de länkar.

## Signum: normaliserade och filtrerade mot KB:s egna former

Det tolkade signumet visas alltid som det står på kortet. För filtret normaliseras det i `web/src/facets.ts`
(`shelfValues`) till klass, serie och volym, och tas med bara om formen finns på en vitlista som utgår från KB:s
mönster för handskriftssignum.

| skrivet eller läst som | normaliserat |
|---|---|
| `*A. 572`, `A.572`, `A 572` | `A 572` |
| `I. t. 23`, `I.t.23`, `It 23` | `It 23` |
| `L 69:190` | `L 69` |
| `Ep. S. 12`, `Ep.S 12` | `Ep S 12` |
| `E.S. Osign. 20:3` | `Engestr. Osign. 20` |
| `Rålamb. saml. 4:0, nr 152` | `Rål. 4:o 152` |
| `Cod.Isl. papp. - Fol. nr.118`, `Isl. perg. nr 33 4:o` | `Isl. Papp. Fol. 118`, `Isl. Perg. 4:o 33` |
| `0. 31`, `s. 116`, `I a l a` (0 för O, liten bokstav för versal, l för 1) | `O 31`, `S 116`, `Ia 1a` |
| `i:B: 190 b`, `X,75`, `~ D. 358`, `[U 408] Tj.-rum` | `B 190b`, `X 75`, `D 358`, `U 408` |
| `1982/124` (accession utan ”Acc.”) | `Acc. 1982/124` |
| `Polhem, Chr., Blandade skrifter ... x. 265:3` (ett verk, sedan signumet) | `X 265` |

31 575 av 32 272 tolkade signum får ett filtervärde, på 30 850 av 35 114 sökbara kort. Det blir 41 klasser, 139
serier och 9 428 volymer. Största klasserna: Autografsamlingen (4 936 kort), V (4 798), L (4 046), Engestr. (2 434),
I (2 201) och D (1 489). Detaljerna, inklusive hur vitlistan ändras, finns i [shelfmarks.md](shelfmarks.md), och de
697 signum som inte får något värde, efter slag och med kortnummer, i
[shelfmarks-remaining.md](shelfmarks-remaining.md).

**Rättelser för hand:** `data/corrections/shelfmarks.json` rättar ett signum på ett visst kort, från formen som
tolkats ur OCR-texten till den rätta, eller till `null` när det inte är något signum (”Verser till W. 1722”). Varje
rättelse anger var felet finns (`cause`: `ocr` när kortet är rätt men lästes fel, `card` när felet står på kortet)
och har en kommentar. Rättelsen används i filtret, i sökningen och för länkarna. Kortet visar det rättade signumet
med det som lästes inom parentes, ”(tolkat som II 16a)”, eller det som står på kortet, ”(på kortet: F. 89)”.
Transkriptionen är oförändrad. En rättelse som inte längre passar, till exempel efter en ny OCR-körning, rapporteras
av `pipeline.build`. Förslag till rättelser kommer in via ett Google-formulär och förs in med
`pipeline.corrections import`; arbetsgången beskrivs i [rattelser.md](rattelser.md).

## Webbappen: allt körs i webbläsaren, utan server

Appen är Vite och TypeScript utan ramverk, med **MiniSearch** för sökindexet och **OpenSeadragon** för bildvisaren.
Utseendet följer Libris och görs med Tailwind CSS, typsnittet Inter följer med appen. Vid start hämtas `search.json` (en kompakt post per kort) och indexet byggs i webbläsaren. De
fullständiga korten hämtas låda för låda (`data/cards/NN.json`) när de behövs.

### Sökningen

- **Fält och vikter:** efternamn ×4, rubrik ×3, signum ×2, levnadsår ×1,5, nämnda personer ×1,2, fulltext ×1. Alla
  ord måste finnas (AND).
- **Folding:** skiftläge och diakritiska tecken tas bort, æ→ae, ø→o, så ”Akerhielm” hittar ”Åkerhielm” och
  ”Aakjær”.
- **Prefix** från 3 tecken, **stavningsvarianter** (fuzzy 0,2) från 5. Sökningen görs i omgångar, först exakt och
  sedan med varianter, så att ”Moberg” listar Moberg före Boberg.
- **Sökläge** (`fält=` i adressen): Person, Plats, Organisation, Verk, Ämne/övrigt begränsar till rubriktypen.
  Person tar först kort *om* personen och sedan kort där namnet nämns. Signum kräver att söksträngen finns i
  signumet utan hänsyn till mellanslag och skiljetecken: ”L 147:1” hittar L 147:12 men inte L 1:147. Det finns
  ingen egen kontroll för läget. Kortvyns länkar till nämnda personer och ”Se:” sätter det, panelens signumrad
  (nedan) sätter Signum, och läget visas som en etikett, *Sökt i Person ×*.
- **Fras:** ord inom citattecken (`"…"`, även `”…”`, `„…“` och `«…»`) måste stå intill varandra i den
  ordningen, i samma fält. Sökningen hittar först korten med alla orden, och sedan behålls bara de där frasen finns.
  Frasens ord måste stämma helt, utan prefix och utan liknande stavningar, men skiljetecken mellan dem räknas inte.
  Så länge citattecknet inte är stängt får frasens sista ord vara början av ett ord, så att träffarna finns kvar
  medan man skriver. I läget Signum används inte fraser. I träfflistan och kortvyn markeras en fras som en helhet,
  och bara där hela frasen står. Ord utanför citattecknen markeras var för sig.
- **Liknande stavningar** är en omkopplare längst ner i sökpanelen. Avslagen söker den bara exakt (`exakt=1`).
- **Avstavade ord** fogas ihop i indexet (”Alm- gren” ger även ”Almgren”), och ord som skrivmaskinen delat med ett
  mellanslag slås ihop med hjälp av katalogens ordförråd.

### Sökfältet: valda filter som etiketter, och en panel med förslag

Som i Libris visas varje valt filter som en etikett i sökfältet, t.ex. *Person Strindberg, August ×* eller
*Låda 45 (Str-Sva) ×*. Krysset tar bort filtret, och backsteg i ett tomt fält tar bort den sista etiketten.
Etiketterna och filterpanelen visar samma sak, eftersom båda läser adressen.

Klickar man i fältet öppnas en panel under det, också den efter Libris:

- **”Sök efter ’…’”** överst när det finns text. Raden är markerad från början, så Enter söker på texten som förut.
- **Förslag** på filter vars värden matchar texten: en låda (”45”), ett århundrade (”1750”), en rubriktyp (”plats”),
  personer (alla ord måste börja ett ord i namnet, så ”aug strind” hittar Strindberg, August), titlar och yrken
  (från tre bokstäver: ”överst” ger överste och överstelöjtnant) och signum (”l 147”,
  utan hänsyn till mellanslag och punkter). Text som är ett signum som det skrivs, t.ex. ”Ep S”, ger signumen före
  personerna. Siffrorna är antal kort i hela katalogen.
- **”Sök ’…’ som signum”** när texten ser ut som ett signum (känns igen av `shelfValues`, med stor första bokstav):
  söker texten bara i signum.
- **Lägg till filter:** Person, Titel/yrke, Signum, Låda, Årtal, Århundrade och Rubriktyp. Väljer man en sorts filter står den
  som en streckad etikett i fältet, och panelen föreslår bara den sortens värden, utan text de vanligaste. Låda tar
  ett nummer eller ett namn: ”strindberg” ger Låda 45 (Str-Sva), den låda namnet står i. Årtal tar ett år eller ett
  intervall (”1700-1750”). Man kan också skriva sorten följd av kolon: ”person:”, ”titel:” eller ”yrke:”, ”låda:”, ”år:”.

- **Liknande stavningar** och **Sökhjälp** längst ner. Sökhjälp fäller ut en kort hjälptext om ord, stavning,
  signum, filter och tangenter. Texten står i `web/index.html`.

Pil upp och ner väljer rad och Enter tar den. Backsteg i tomt fält eller Esc avbryter en påbörjad sorts filter, Esc
igen stänger panelen. Ett förslag är alltid ett exakt filter, utom signumraden som söker texten i signum. Koden
finns i `web/src/qualifiers.ts`.

### Filter

Sex facetter, lådan och ett årsintervall, alla i filterpanelen till vänster. Se [Facettfiltrering](#facettfiltrering-sex-filter-som-räknas-om-för-varje-sökning)
nedan.

### Sortering

En meny bredvid antalet träffar sorterar listan, byggd som Libris `sort-select` och som i HS-realkatalog:
*Relevans* (bara när man har sökt, och då förvald), *Katalogordning* (lådornas och kortens ordning, förvald annars),
*A–Ö* och *Ö–A* efter rubriken, *Signum*, och *Nyast* eller *Äldst* efter kortets årtal, samma årtal som filtret
Tid (det senaste respektive det tidigaste). Rubriker som börjar med en siffra kommer efter de andra, och kort utan
rubrik eller årtal sist, i katalogordning. Tecken före första bokstaven räknas inte, så *[Achlek, Carl]* sorteras
under A.

*Signum* följer filtret Signum: Autografsamlingen och de andra klasserna före bokstäverna, bokstäverna A–Ö med
serier och volymer i nummerordning (`D 944` före `D 1000`, `L 97:3:11` före `L 97:5`), sedan de namngivna klasserna
och sist Gamla samlingsbeteckningar. Ett kort med flera signum sorteras efter det som kommer först. Inom en klass
utan volymer, som Autografsamlingen, står korten i katalogordning, eftersom signumets stavning där är OCR:ens.
Kort utan signum som filtret känner igen kommer sist, i katalogordning.

En låda man bläddrar i sorteras på samma sätt. Ordningen ligger i adressen som `sort=` (`az`, `za`, `signum`,
`nyast`, `aldst`, `katalog`, `relevans`), men inte när den är den förvalda, och ett nytt val börjar om på första
sidan.
Föregående och nästa i kortvyn bläddrar fortfarande i lådan, som i den fysiska katalogen.

### Kortvyn

Kortet visas med djupzoom direkt från KB:s bildserver. OCR-blocken ritas som ramar över bilden, block med sökträffar
markeras och ramen lyser upp när man håller över motsvarande stycke i transkriptionen. Under bilden finns de tolkade
fälten, länkar till rubrikpersonens auktoritetsposter (Libris, Wikidata, SBL, VIAF), nämnda personer som
länkar och ”Se:”-hänvisningar som länkar till den första sökning som hittar ett annat
kort. Man bläddrar föregående och nästa inom lådan som i den fysiska katalogen.

Varje kort länkar till sin egen sida i KB:s officiella söktjänst, `kortkataloger.kb.se/hsnominal/{nr}/`. Söktjänsten
numrerar korten 1–35 205 i samma ordning som IIIF-manifesten, men visar en tidigare skanning av låda 14 (2017-02-20)
där ett kort saknas: 14-0521 (Fugard, *Master Harold*), som bara finns i skanningen från 2017-02-27. Det kortet
länkar till söktjänstens startsida, och från 14-0522 är söktjänstens nummer ett lägre än vårt löpnummer. Numren sätts
i `pipeline/build.py` (`number_kb`, `NOT_IN_KB`).

### Länkbart läge

Hela läget ligger i URL:ens hash (`#q=…&fält=person&signum=v:D+944&sort=aldst&kort=01-0193`), så varje sökning och varje kort
går att länka till. Knappen *Länk till posten* i kortvyn kopierar kortets egen adress (`#kort=45-0278`), utan
sökningen. Inställningar som sorteringsordning sparas i `localStorage`.

## Facettfiltrering: sex filter som räknas om för varje sökning

Filterpanelen bredvid träfflistan går att använda både för att snäva in en sökning och för att bläddra i katalogen
utan att skriva något. Utan sökord gäller filtren hela katalogen, eller den låda som är vald.

| filter | värden | varifrån |
|---|---|---|
| **Rubriktyp** | Person, Plats, Organisation, Verk, Ämne/övrigt | rubrikens form och NER (`names.py`) |
| **Person** | 21 739 personer, en form per person | rubrikpersonen och nämnda personer (`names.py`) |
| **Titel/yrke** | 1 715 titlar och yrken, en form per titel | rubrikpersonens titlar (`titles.py`), se nedan |
| **Tid** | årsintervall och ett värde per århundrade, t.ex. 1600-talet | årtalen i beskrivning och hänvisningar (`years.py`); ett kort med 1690–1720 hamnar i både 1600- och 1700-talet |
| **Signum** | klass → serie → volym | normaliserade signum (`shelfValues` i `facets.ts`) |
| **Länkar** | manuscripta.se, arken.kb.se, riksarkivet.se, Inga länkar | kortets länkar (`links.py`) |
| **Låda** | de 52 lådorna, en i taget | kortets plats i katalogen |

Under Tid står årsintervallet (”från – till”) ovanför århundradena. Det filtrerar på samma årtal men på enskilda år,
tillämpas före facetterna och tas när man trycker Enter eller lämnar fältet. Låda räknas som facetterna över de
träffar som klarar de andra filtren. Utan sökord bläddrar en vald låda i katalogens ordning.

**Logiken.** Värden inom ett filter kombineras med ELLER, olika filter med OCH: Signum D *eller* L, *och* 1600-talet.
Siffran på varje rad är antalet kort man får om man klickar på den. Varje filters siffror räknas över de träffar som
klarar de *andra* filtren, så att man ser vad alternativen inom samma filter skulle ge, inte bara de redan valda.

**Ordning.** Som i Libris har varje filter utom Signum en sorteringsknapp med Flest träffar, Minst träffar, A–Ö
och Ö–A. Rubriktyp, Person och Titel/yrke börjar med flest träffar, Tid och Låda med A–Ö (i tidsordning och lådordning).
Valet sparas i `localStorage`. Signum och Länkar behåller sin egen ordning.

**Signumträdet.** Autografsamlingarna står först (Autografsamlingen, Kempes, Beskow-Dahlgrens och Frits Läfflers),
sedan bokstavsklasserna A–Y och Ep, därefter de namngivna klasserna (Cod. Orient., Isl., Engestr., Huseby, Rål.,
SgA, SgKB Smirnoff, SgKB, Sg osign., NS, Acc., Dep., Sköldebrevssamlingen, MfH) och sist Gamla
samlingsbeteckningar, med samlingar som katalogen anger med sitt gamla namn som serier (Samf:s Pro fide et
christianismo arkiv, LA, Ellen Keys saml., Biographica …). Under en bokstav ligger serierna (`F` → `Fl`, `Fm` …) och
under dem volymerna. Volymerna i den serie som bara är bokstaven (`D 944`) ligger direkt på bokstaven. Bokstäverna har
sitt ämne efter namnet, från avdelningens förteckning över signum: *A Teologi*, *B Juridik*, *L Enskilda arkiv*,
*V Vitterhet* och så vidare, liksom några andra rader: *MfH Mikrofilm*, *LA Frisinnade Landsföreningens
arkiv*. Förslagen under *signum:* hittar också en klass på ämnet, så att *signum: teol* ger A Teologi. Väljer man både en
klass och en av dess volymer får man hela klassen, eftersom valen kombineras med ELLER.

**Långa listor.** Med 9 428 volymer och 21 739 personer går det inte att visa allt:

- Volymlistor byggs först när de öppnas och visar 20 rader. Har listan fler finns en sökruta som matchar början av
  varje del av namnet: `118` hittar `Isl. Papp. Fol. 118` och `B.III.2` hittar Engestr. B.III.2.1–19.
- Volymerna kan sorteras efter *Antal* (flest kort först) eller *Nummer* (`D 3`, `D 3a`, `D 4`, och romerska siffror
  efter värde, så att B.IV kommer före B.IX). Valet gäller alla listor och sparas i `localStorage`.
- Person och Titel/yrke är stängda från början och visar de 15 värdena med flest träffar, plus en sökruta (prefix
  på varje ord).
- Ett valt värde visas alltid, även om det hamnar utanför de rader som visas.

**I webbläsaren.** Allt räknas på klienten. Vid start tas varje korts facettvärden fram en gång ur `search.json`:
rubriktyp ur `k`, sekel ur årtalen i `y`, signumvärden genom att köra `shelfValues` på `m`, personer ur `p`,
titlar ur `r` och länkarnas webbplatser ur `l`. Vid varje ändring går `applyFacets` igenom träfflistan en gång, filtrerar och räknar alla sex filter
samtidigt.
För hela katalogen är det 35 114 kort, och det går utan märkbar fördröjning.

**Titel/yrke.** Katalogen skriver rubrikpersonens titlar efter namnet, efter levnadsåren när kortet har sådana:
*Abell, Johan (1650-1710), överste*, *Adlerfelt, Per, riksråd*, *[Achlek, Carl, dräng]*. `pipeline/titles.py` tar
fram dem, och 9 937 av 26 492 personkort får minst en titel. Varje titel skrivs i en form, så att filtret får ett
värde för den:

- flera titlar delas: *generalmajor, landshövding*, *skald o. professor*
- det som följer en preposition tas bort: *professor i medicin i Åbo* blir *professor*
- nationalitet tas bort: *ty. förf*, *svensk konung*
- förkortningar skrivs ut: *förf* blir *författare*, *prof* blir *professor*, *statssekr* blir *statssekreterare*
- gamla stavningar och bindestreck moderniseras: *öfverste*, *Landshöfding*, *general-major*
- sällsynta felläsningar en bokstav från en mycket vanligare titel slås ihop med den: *kyrkoberde* blir *kyrkoherde*

Kvinnliga former är egna värden: *förf:a* blir *författarinna*, inte *författare*. Bara rubrikens titlar räknas,
inte titlar som nämns i beskrivningen. Kortvyn visar titeln som den står på kortet och de normaliserade formerna som
länkar till filtret.

**Länkbart.** Valen ligger i URL:ens hash tillsammans med sökningen, till exempel `#signum=v:D+944,k:L&sekel=1600`.
Personer skiljs med `;` eftersom namnen innehåller kommatecken: `person=Ahnlund, Nils;Strindberg, August`. Ett
signumvärde kan också ha kommatecken (`s:Eichhorn, Konsthist. saml.`), så där skiljer ett kommatecken bara när nästa
värdes nivå följer (`k:`, `s:`, `v:`). Panelen
visar hur många filter som är valda och har en länk för att rensa dem. På smala skärmar är den hopfälld från början.
På stora skärmar döljer knappen ”←|” hela kolumnen, som i Libris, och en fyrkantig knapp i en egen rad ovanför
träfflistan tar tillbaka den. Valet sparas i `localStorage`.

## IIIF-utdata: KB:s manifest med transkriptionen som annoteringar

`pipeline/build.py` skriver, förutom appens data, ett berikat manifest per låda och en IIIF-collection över alla.
Varje OCR-block blir en annotering med `motivation: supplementing`, en `TextualBody` på svenska och ett mål
`#xywh=…` på kortets canvas. Manifesten pekar tillbaka på KB:s original via `seeAlso`. De går att öppna i vilken
IIIF-visare som helst, till exempel Mirador, och länkas från varje kort i appen.

## Drift: GitHub Pages, byggt av en Action vid varje push

Workflowet `.github/workflows/pages.yml` installerar pipelinen, hämtar KB:s råa manifest (cachade mellan körningar),
kör `pipeline.build` på de incheckade OCR- och NER-resultaten, bygger appen med `BASE_PATH` satt till repots namn och
publicerar `web/dist`. Ingen GPU och ingen KB-skördning behövs i CI. `pipeline.harvest` körs medvetet inte där,
eftersom den skulle skriva om de incheckade kortlistorna från KB:s live-API.

Tester finns för tolkning, namn, årtal och bygget: `.venv/bin/python -m pytest`.

## Kända luckor

- **Signum mitt i ett block** följt av mer text (`F.l.9:3. bl.75.`) hittas inte.
- **Inte på vitlistan:** LA (139 signum) och NS (24). Ep utan initial (25 st.) får inget värde. Enstaka serier som
  Ho, Ja och Jt kan vara OCR-fel.
- **Platta volymlistor:** Engestr. har 849 volymer i en lista och kunde grupperas efter B/C och romersk siffra.
- **Personer:** 43 % av nämnda namn knyts inte till en rubrikperson, ofta för att efternamnet delas av flera.
- **OCR:** facit täcker bara lådorna 1–2. Korten i senare lådor (handskrivna tillägg, stämplar, roterade bilder) är
  inte utvärderade på samma sätt.
- Appen visar ”Automatisk tolkning … Kontrollera mot bilden” på varje kort; texten är inte manuellt granskad.

## Köra själv

Skrivet för Ubuntu med NVIDIA-GPU. För att bara bygga om webbdatan från de incheckade resultaten räcker de två sista
stegen.

```bash
python3 -m venv .venv
.venv/bin/pip install -e '.[ocr,vllm,dev,eval]'

.venv/bin/python -m pipeline.harvest            # lådor och kort
.venv/bin/python -m pipeline.fetch --box all    # bilder till cache/img/
# i en egen miljö: vllm serve lightonai/LightOnOCR-3-0.8B ... (se README)
.venv/bin/python -m pipeline.ocr --engine vllm --workers 16 --box all \
  --grounding --max-side 1536 --max-new-tokens 1024 --temperature 0 \
  --tag LightOnOCR-3-0.8B-grounding-1536px
.venv/bin/python -m pipeline.ner
.venv/bin/python -m pipeline.authority --workers 4   # Libris och Wikidata, ca 1 h första gången
.venv/bin/python -m pipeline.manuscripta        # ur ../manuscripta/data/msDescs
.venv/bin/python -m pipeline.arken              # Libris (HARK), ca 15 min första gången
.venv/bin/python -m pipeline.build              # web/public/data, web/public/iiif

cd web && npm install && npm run dev
```

Fullständiga instruktioner, inklusive vLLM-flaggor och import från en lokal kopia av skanningarna, finns i
[README](../README.md).

Siffrorna gäller den fullständiga katalogen enligt projektets dokumentation (oktober–november 2026).
