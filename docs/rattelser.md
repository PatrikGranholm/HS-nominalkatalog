# Rättelser: från förslag till publicerad rättelse

Vem som helst kan föreslå en rättelse via ett Google-formulär, utan konto. Förslagen hamnar i ett Google-kalkylark
där de granskas. Godkända förslag förs in i `data/corrections/shelfmarks.json` med ett kommando och publiceras med
nästa version. Bara signum kan rättas än så länge; förslag om andra fält samlas i arket och listas vid importen.

```
kortet ──"Föreslå rättelse"──▶ Google-formulär ──▶ kalkylark ──granskning──▶ CSV ──import──▶ PR ──▶ ny version
```

## 1. Formuläret (görs en gång)

Skapa ett Google-formulär med frågorna i den här ordningen. Rubrikerna måste vara exakt dessa, eftersom importen
läser kolumnerna i arket efter namn.

| # | Fråga | Typ | Obligatorisk |
|---|---|---|---|
| 1 | Kort | Kort svar | ja (fylls i från kortet) |
| 2 | Vad är fel? | Flervalsfråga: Signum, Namn, Levnadsår, Rubriktyp, Annat | ja |
| 3 | Så här visas det nu | Kort svar | nej (fylls i när kortet har ett signum) |
| 4 | Så här ska det vara | Kort svar | ja |
| 5 | Var finns felet? | Flervalsfråga: ”Kortet är rätt men har tolkats fel”, ”Felet står på kortet”, ”Vet inte” | ja |
| 6 | Källa eller kommentar | Stycke | nej |
| 7 | E-post, om du vill ha svar | Kort svar | nej |

- **Inställningar:** stäng av ”Begränsa till användare i …” och ”Samla in e-postadresser”, så att alla kan svara
  utan att logga in. E-post är personuppgifter som lagras hos Google: frågan är frivillig och används bara för svar.
- **Svar:** koppla formuläret till ett nytt kalkylark. Lägg till tre kolumner till höger om svaren: **Status**,
  **Orsak** och **Åtgärdad**.
- **Länken på korten:** välj ”Hämta förifylld länk” i formulärets ⋮-meny, skriv `KORT` i fråga 1 och `VÄRDE` i
  fråga 3 och kopiera länken. Den ser ut som
  `https://docs.google.com/forms/d/e/…/viewform?usp=pp_url&entry.123=KORT&entry.456=VÄRDE`. För in adressen fram
  till `viewform` och de två `entry.…` i `web/src/correction-form.ts`. Då visar varje kort knappen
  ”Föreslå rättelse” under Länkar, med kortets id och, om kortet har ett enda signum, signumet ifyllt.

## 2. Granskning

Kontrollera varje nytt svar mot kortets bild och fyll i **Status**:

- `godkänd`: förs in vid nästa import.
- `avvisad`: hoppas över.
- tom: väntar.

Har förslagsställaren svarat ”Vet inte” på var felet finns, skriv `ocr` (kortet är rätt men lästes fel) eller
`card` (felet står på kortet) i **Orsak**. Kolumnen Orsak går också före formulärets svar om du vill ändra det.

**Åtgärdad** fylls i med datumet när rättelsen är gjord, som `2026-12-18`. Importen säger
vilka rader det gäller (se nedan). En rad om ett annat fält som du har rättat för hand markerar du också, så att den
inte listas igen. Kolumnen är frivillig: utan den fungerar importen som förut.

Rätt värde ”inget signum” (eller `-`) betyder att det inte är något signum alls, som ”Verser till W. 1722”.

## 3. Import

Ladda ned arket som CSV (Arkiv → Ladda ned → Kommaavgränsade värden) och kör

```
.venv/bin/python -m pipeline.corrections import ~/Hämtade/svar.csv --dry-run   # visa bara
.venv/bin/python -m pipeline.corrections import ~/Hämtade/svar.csv
```

Importen läser bara godkända rader om signum och kontrollerar varje rad mot kortet:

- **Nya** rättelser läggs till, med förslagets kommentar och tidstämpel som anteckning.
- **Ändrade:** gäller förslaget ett signum som redan är rättat, ersätts den rättelsen.
- **Redan med:** rader som redan är införda, eller kort som redan läses rätt, hoppas över. Hela arket kan alltså
  importeras igen varje gång.
- **Skrivsätt:** ”Så här visas det nu” behöver inte vara skrivet exakt som på kortet. Mellanslag efter en punkt och
  punkt sist räknas inte, så ”F.l. 21” hittar kortets ”F. l. 21” och ”P. 20.” hittar ”P.20”. Andra mellanslag och
  stor eller liten bokstav räknas: ”L 1 1” är inte ”L 11”.
- **Flera signum:** står flera signum i ”Så här visas det nu”, skilda med ` ; ` som i kortvyn, får de de rätta
  värdena i tur och ordning, och de som blir över är inga signum. ”x. 658 ; L. 1852” → ”X. 658” rättar det första och
  tar bort det andra.
- **Andra fält** (namn, levnadsår …) listas men förs inte in, utom de som redan har Åtgärdad ifyllt. Gäller en sådan
  rad egentligen signum, för in den för hand i `data/corrections/shelfmarks.json`.
- **Åtgärdad:** sist listas de signumrader som nu finns i rättelsefilen men saknar Åtgärdad, ”Fyll i Åtgärdad i
  arket: rad 2, rad 5 …”. Fyll i dem i arket. En signumrad med Åtgärdad ifylld kontrolleras ändå, så en rad som
  markerats för tidigt förs in om den är godkänd.
- **Problem** listas och förs inte in: okänt kort, ett signum som inte finns på kortet, saknad orsak.

## 4. Publicering

Kör `pipeline.build` och kontrollera korten i appen, gör en PR med `data/corrections/shelfmarks.json` och släpp en
ny patchversion med en rad i `web/andringar.html`, till exempel ”Rättade signum på 5 kort, efter förslag från
användare”. Kortet visar det rättade signumet med det som lästes, ”(tolkat som II 16a)”, eller det som står på
kortet, ”(på kortet: F. 89)”.

Formatet på rättelsefilen beskrivs i `pipeline/corrections.py` och [shelfmarks.md](shelfmarks.md).
