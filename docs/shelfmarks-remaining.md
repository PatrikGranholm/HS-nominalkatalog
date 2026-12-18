# Shelfmarks without a Signum value

What is left after the shelfmark work on the branch `shelfmark-facet-fixes`, December 2026: the shelfmarks the
parser finds on the cards that still get no value in the Signum filter, grouped by what would be needed to place
them. The rules themselves are described in [shelfmarks.md](shelfmarks.md).

## Summary

- **697 of 32,272 shelfmarks** (2.2%) get no Signum value, in 502 different forms.
  The first count on this branch was 1,351 (972 forms).
- **280 cards** have shelfmarks but none with a value, so the Signum filter can't find them. The other 30,850 cards
  with shelfmarks have at least one value.
- The card itself always shows the shelfmark as parsed, and search finds it. Only the filter misses it.

| group | shelfmarks | forms | what it takes |
|---|---:|---:|---|
| [Misreads of known forms](#misreads-of-known-forms) | 55 | 54 | Rules in `web/src/facets.ts`; no decision needed |
| [Collections not yet in Signum](#collections-not-yet-in-signum) | 62 | 56 | A decision on whether and where to list them |
| [Shelfmarks to identify](#shelfmarks-to-identify) | 96 | 90 | Someone who knows the collections |
| [Held elsewhere](#held-elsewhere) | 21 | 18 | A decision on whether to link them, as LA is linked to Riksarkivet |
| [Noise](#noise) | 265 | 110 | Nothing: not shelfmarks |
| [Titles in the shelfmark field](#titles-in-the-shelfmark-field) | 198 | 174 | Nothing, unless a title is a known collection |

Card numbers below are box and card (`36-0252`); a card can be opened in the web app with `#kort=36-0252`.

## Misreads of known forms

These are KB shelfmarks the rules already know, with something in the way: a stray character, a note before the
shelfmark, or a title before it. Each can be fixed in `shelfValues` the way earlier misreads were. The note gives the
suggested reading.

| entry | cards | forms on the cards | note | card numbers |
|---|---:|---|---|---|
| A shelfmark in brackets or after a note | 11 | `Hs.avd.förest[U 1 a:1-3]`; `Bil. till Ep.S.42`; `[Rål. Fol. 117]` … (11 forms) | `[Rål. Fol. 117]` Rål. Fol. 117; `Efter A. 247` / `efter: A. 244` A 247 / A 244; `Bil. till Ep.S.42` Ep S 42; `J: Ep. C 1 k:5` Ep C 1; `[G u s t a f III] D 989` D 989; `Ex. A: U.95 b 2` U 95b; `Ref(HA) U.99 b:1-3` U 99b; `Hs.avd.förest[U 1 a:1-3]` U 1a; `Finns i : F l 9:5` Fl 9 | 01-0722, 03-0072, 13-0669, 16-0560, 17-0268, 32-0054 +5 |
| A title, then the shelfmark | 11 | `Mandelgren, N.M.: Samlingar om Svenska konstnärer. Byggmästare och ar…`; `Ziervogel, J.M., Berättelse om hvad märk- wärdigt wid öpnandet af ...…`; `Gahm Persson, S.L.: Saml.om Småland ... 3. Nr.39.- = M. 102.:3` … (11 forms) | `- I 52` I 52; `D 746`; `V,o,29` Vo 29; `×D. 417` D 417; `Ep.M:3b` Ep M 3b; `xB. 306` B 306; `*B. 239` B 239; `Rålamb. 4:0 N:o 96` Rål. 4:o 96; `L: 52:13` L 52; `M.23:3` M 23; `= M. 102.:3` M 102. The rule for a shelfmark after a title only takes some series, so as not to read old or foreign shelfmarks | 06-0679, 19-0714, 23-0371, 28-0647, 29-0176, 31-0047 +5 |
| SgKB, misread | 8 | `SGRB:2002/62 pt`; `S SgKB 86/107`; `STRINDBERG SgrB:2000/82pf` … (8 forms) | SgKB with an accession number (`SgKB:2000/80`) | 15-0152, 45-0071, 45-0175, 45-0188, 45-0282, 45-0444 +2 |
| Raised x read as a letter | 5 | `χ . 380`; `KD.908 : 1-2`; `XD. 930` … (5 forms) | `χ . 380` X 380; `XD. 930` D 930; `XB. 759` B 759; `KD.908` D 908; `KD. 825` D 825 | 11-0739, 36-0418, 43-0435, 48-0469, 50-0708 |
| Autografsamlingen, misread | 4 | `äAutografaml`; `Aut ografsaml`; `Autoögrafsamlingen` … (4 forms) |  | 02-0409, 13-0641, 23-0253, 35-0220 |
| Named class, misread | 4 | `Ligg.fol. [Biogr.Sv.]`; `SKÖLDEBREV`; `Ligg. fol. [Biogr. Sv.]` … (4 forms) | `SKÖLDEBREV` Sköldebrevssamlingen; `Ligg.fol. [Biogr.Sv.]` Biographica; `ν u f. 131` Vf 131? | 07-0764, 08-0081, 11-0460, 23-0445 |
| A known shelfmark after a stray character | 3 | `l ; Vt. 128`; `ι : Vt. 128:3`; `i: 'M. 37` | `l ; Vt. 128`, `ι : Vt. 128:3` Vt 128; `i: 'M. 37` M 37 | 05-0252, 06-0270, 48-0176 |
| Sub-series written oddly | 3 | `I. s., 10`; `I-s-11:1-14`; `H. s.. 7` | `I. s., 10` Is 10; `I-s-11:1-14` Is 11; `H. s.. 7` Hs 7 | 40-0504, 41-0104, 42-0317 |
| Acc. with a note before it | 2 | `(L) Acc. 1959/6`; `[L,S] Acc.-nr.2002/17` | Acc. 1959/6, Acc. 2002/17 | 03-0536, 20-0369 |
| Vp read as Wp or Ep | 2 | `Ep 11d:1968/69:98`; `Wp 11d:1972/73:11` | Vp 11d | 04-0016, 45-0380 |
| Til. in lower case | 2 | `Til. lat. 9 [B 822-909]` | Til. Lat. 9 | 15-0080, 38-0108 |

## Collections not yet in Signum

Collections named on the cards that have no place in the filter. The ones already listed are in
[shelfmarks.md](shelfmarks.md); those named by their old designation go under *Gamla samlingsbeteckningar*.

| entry | cards | forms on the cards | note | card numbers |
|---|---:|---|---|---|
| Mandelgrenska samlingen / Mandelgren | 14 | `Mandelgren, N.M.: Samlingar om Svenska konstnärer. Målare`; `Mandelgren, N.M.: Samlingar om Svenska konstnärer. Skulptörer`; `Mandelgren, N.M.: Samlingar om Svenska konstnärer` … (10 forms) | Samlingar om svenska konstnärer, by kind of artist (Målare, Skulptörer, Byggmästare och arkitekter) | 01-0436, 01-0438, 01-0621, 02-0058, 02-0108, 02-0113 +8 |
| Oriental and East Asian manuscripts | 7 | `Kinesiska ms. 15:1-3`; `Kin. [japansk] 16`; `Kin. ms 10a` … (7 forms) | Their own numbering: `Kin.`, `Sinica`, `Kinesiskt ms.`, `Or.` | 19-0416, 21-0348, 23-0377, 31-0023, 31-0671, 42-0426 +1 |
| Biografiska saml. | 4 | `Biografiska saml: Hartman, C.L`; `Biogr. saml. rör. sv. konstnärer`; `Biografiska saml. rör. sv. konstnärer` | Kept out of Biographica on purpose | 18-0446, 36-0062, 49-0009, 50-0230 |
| Cod. Stephanius (Kalmar), in the deposits | 4 | `Cod. Stephanius Kalmar nr.2`; `Cod. Stephanius Kalmar N:o 2`; `Stephanius, Cod. [Kalmar] 2. I depositionssamlingen` … (4 forms) |  | 21-0486, 29-0232, 35-0424, 52-0299 |
| Rydbergska saml. | 4 | `V. Rydbergssamlingen. 29`; `Rydbergska saml. 154`; `Rydbergska saml. 155:1-3` … (4 forms) | Also `V. Rydbergssamlingen. 29` | 26-0349, 39-0195, 39-0196, 39-0197 |
| Lillienbergiana | 3 | `[Lilljenberg], Lillienbergiana. 3`; `Lillienbergiana I. l .12`; `[Lilljenberg] Lillienbergiana. 4. 1.8.12` | One card adds `I. l .12` (Il 12?) | 01-0613, 28-0219, 28-0223 |
| Lagergren, other works | 3 | `Lagergren, J.E., Saml. till Wexiö stifts herdam.⁷`; `Lagergreniana 8`; `Lagergren, J.E.: Saml.t.Wexjö stifts Herdaminne 2` | Saml. till Wexiö stifts herdaminne, and Lagergreniana | 01-0635, 31-0385, 51-0597 |
| Samf:s arkiv | 3 | `Samf:s arkiv, 3:1:34`; `Samf:s arkiv 20:1:4`; `Samf:s arkiv, 3:1:17` | Probably Samf:s Pro fide et christianismo arkiv (same volume numbers) | 11-0648, 22-0325, 51-0293 |
| Utl. autogr. / Utl. trycksaml. | 3 | `Utl. trycksaml. Jur. Ty. Kriminalr`; `Utl. autogr. Ty. Furstl`; `Utl. autogr. Ty` | Foreign autographs and prints, possibly part of Autografsamlingen | 17-0210, 22-0030, 22-0213 |
| Strindbergssaml. | 3 | `Strindbergssaml`; `Strindberg, A., Sista ordet i Qvinno-frågan. Strindbergssaml` |  | 18-0448, 45-0372, 45-0431 |
| Split off a shelfmark | 3 | `Mittag-Leffler, G., Papper. Dagböcker`; `Elof Ericssons samling`; `Eklunds saml` | `Elof Ericssons samling` (with LA 4:5), `Eklunds saml` (with L 166:18), `Mittag-Leffler, G., Papper. Dagböcker` (L 62 in Arken): the shelfmark itself is read | 39-0206, 40-0147, 45-0186 |
| Bjurbäck, Biographier | 2 | `Bjurbäck.: Biographier etc.1, sid.42`; `Bjurbäck, Biographier etc 1, sid. 66. I; 6` |  | 09-0365, 44-0323 |
| Gahm Persson, Saml. om Småland / Gahmiska saml. | 2 | `Utdrag ur Gahmiska saml., vol. 1`; `Gahm Persson, S.L., Saml. om Småland och Öland 1. N:o 2` |  | 24-0290, 47-0105 |
| Klerckers genealog. saml. | 1 | `Klerckers genealog. saml.: Preusmarck` |  | 01-0174 |
| Tessin, Biografiskt-genealogiska saml. | 1 | `Tessin, C.G.: Biografiskt-genealogiska samlingar och anteckningar` |  | 03-0110 |
| Grafströmska samlingen | 1 | `Franzén, F.M.: (Grafströmska samlingen) 14` |  | 14-0025 |
| Key. 55:24 | 1 | `Key. 55:24` | Probably Ellen Keys saml. 55 | 22-0113 |
| Warburgs autografsaml. | 1 | `Warburgs autografsaml. (R. 34: 143)` | Also has R 34:143 | 27-0414 |
| Aschaneus saml. | 1 | `Aschaneus saml` |  | 30-0066 |
| K.H. Karlssons saml. | 1 | `K.H.Karlssons saml.IV.3` |  | 45-0707 |

## Shelfmarks to identify

Forms that look like shelfmarks but can't be placed without knowing the collections. Each needs an answer
before a rule can be written.

| entry | cards | forms on the cards | note | card numbers |
|---|---:|---|---|---|
| Peringskiöld, Monumenta Sveo-Gothica | 16 | `Peringskiöld, J.: Monumenta Sveo-Goth.l. = F.h. l`; `Peringskiöld, J.: Monum. Sveo-Goth. l. F. h. l`; `Peringskiöld, J.: Monum.Sveo-Goth. 3,210` … (14 forms) | Cited by volume and page (`3,210`); some cards add `= F.h. l`. Is volume N KB's Fh N, as pipeline/links.py already assumes for `F.h. 6,8`? | 01-0632, 06-0370, 14-0047, 17-0328, 17-0332, 17-0337 +10 |
| Aschaneus, Collectanea / Collectio et connectio | 10 | `Aschaneus, M. : Collectio et connectio, 1629. Fol. F.b.2. bl.86`; `Aschaneus, M., Collectanea de antiquitatisbus. F.b.5, bl. 87-91`; `Aschaneus, M., Collectanea de antiquitabus. 4:o. F.b. 5, bl. 131-138` … (10 forms) | Cites `F.b.2`, `F.b.5`, `F.b.6`. KB's Fb 2, 5 and 6, or the Antikvitetsarkivet's own volumes? | 01-0788, 02-0619, 02-0634, 05-0854, 10-0353, 14-0249 +3 |
| Ransakningar om antikviteterna 1667–84 | 10 | `Ransakningar om antikviteterna.1667-84`; `Ransakningar om antikviteterna. 1667–1684`; `Ransakningar om antikviteterna, 1667-84. 2` … (8 forms) | Volume 2 (Östergötland) cited by page and number | 02-0609, 02-0673, 05-0137, 15-0085, 20-0419, 38-0359 +3 |
| Tilas, Svenska topogr. saml. | 9 | `Tilas, D.: Svenska topogr.saml. - 4:o. M. 23: 2:`; `Tilas, D.: Topgr.saml. öfver Sverige`; `Tilas,D.: Svenska topograf.saml.5.- 4:o` … (9 forms) | Volumes 1–6 by number; one card says `M. 23: 2`. Are they all M 23? | 05-0532, 05-0803, 08-0163, 10-0284, 11-0708, 18-0073 +2 |
| Engeström without `Engestr.` | 2 | `B.x.1.50`; `B. VI : 1 : 18. (Brev till Andr. Julin.)` | `B. VI : 1 : 18`, `B.x.1.50`: Engestr. B.VI.1.18 and B.X.1.50? | 02-0158, 48-0109 |
| `= 1. 19`, `= 1. 9`, `= 1.15`, `= 0. 20` after a title | 2 | `Ekström, K.P.: Minnesord... 4:0. = 1. 19`; `Celse nr.12: Lärde och berömmelige swenske mäns minnen, sid.14. = 1. 9` | Probably I 19, I 9, I 15 and O 20, but Örnhielmiana card 02-0551 links to P 20 | 12-0148, 19-0247 |
| Former shelfmarks (olim) | 2 | `(Olim V.s.104 b.)`; `olim d⅔33` | `(Olim V.s.104 b.)`, `olim d⅔33`: the card's old shelfmark, not the current one | 36-0215, 43-0074 |
| `red stamp "f 38a` | 1 | `red stamp "f 38a` | F 38a or Vf 38a? (03-0435) | 03-0435 |
| `[L]: (1982/66:1-5) L 255` | 1 | `[L]: (1982/66:1-5) L 255` | Both an accession and L 255 | 24-0297 |

And these single forms, each on one or two cards:

| form | cards | card numbers |
|---|---:|---|
| `.v. 26a` | 1 | 50-0649 |
| `AE 010502` | 1 | 32-0242 |
| `BV.2` | 1 | 02-0318 |
| `BV.39` | 1 | 02-0318 |
| `Bvö. 10` | 1 | 08-0018 |
| `Ch. 1 s` | 1 | 07-0743 |
| `D ep.75` | 1 | 36-0563 |
| `D-11` | 1 | 05-0726 |
| `D. 12814` | 1 | 08-0319 |
| `D. 14126` | 1 | 32-0303 |
| `DER 295` | 1 | 13-0262 |
| `E. 0` | 1 | 34-0394 |
| `E1 7a` | 1 | 26-0145 |
| `Ep. 9 6:1` | 1 | 23-0559 |
| `Ep. K. I` | 1 | 22-0297 |
| `Före A 401` | 1 | 08-0111 |
| `G S. 29 b` | 1 | 35-0367 |
| `H.h.-2` | 1 | 18-0256 |
| `Ha Ref` | 1 | 09-0702 |
| `I.v` | 1 | 15-0705 |
| `KE. 960425` | 1 | 43-0372 |
| `L. k. 2 c` | 1 | 23-0211 |
| `L: M.37:2` | 1 | 04-0019 |
| `Lincep` | 1 | 20-0060 |
| `Nylin: 373 a` | 1 | 45-0312 |
| `R.p.89` | 1 | 33-0535 |
| `Rålamb or. 40 184` | 1 | 39-0313 |
| `S d 1:1-2` | 1 | 07-0111 |
| `S. III` | 1 | 41-0495 |
| `S.n.92` | 1 | 33-0100 |
| `SBD` | 2 | 03-0552, 08-0341 |
| `Sparre, Fr., Samlingar till Sparreättens genealogi. Hs 8` | 1 | 43-0344 |
| `ss 53` | 1 | 45-0299 |
| `SS 54 s 223` | 1 | 45-0437 |
| `SS 54s.325ff` | 1 | 45-0102 |
| `Th 46` | 1 | 03-0149 |
| `U. III a` | 1 | 25-0073 |
| `U.o. 1665` | 2 | 12-0389, 24-0427 |
| `V.t. III a` | 1 | 22-0607 |
| `v: L 766:18` | 1 | 13-0700 |
| `Vf Hoa` | 1 | 04-0180 |

## Held elsewhere

The card says the item is no longer in the department, or is kept elsewhere. LA, handed over to Riksarkivet in 1990,
links there (`RIKSARKIVET` in `pipeline/links.py`); the same could be done for these if the target is known.

| entry | cards | forms on the cards | note | card numbers |
|---|---:|---|---|---|
| Elsewhere in KB or outside it | 12 | `Sg-rum`; `Skara Stiftsbibliotek`; `Tjänsteex. Handskr.-avd` … (10 forms) | Planschavdelningen, Sg-rum, the department's own copies, Skara stiftsbibliotek, not in KB | 07-0031, 08-0328, 09-0042, 11-0677, 14-0811, 22-0044 +6 |
| Handed over to Riksarkivet | 5 | `Avl. till Riksarkivet`; `Finns i RA`; `RA` … (5 forms) | `G 5 (Riksarkivet)`, `Avl. till Riksarkivet`, `Avlämn. t. Riksark. 1929`, `Finns i RA`, `RA` | 02-0318, 04-0284, 14-0440, 29-0105, 48-0603 |
| Handed over to Krigsarkivet | 4 | `Överl. till Krigsark`; `Micellanea i militaeren. Engestr. C. XIX.5.1. (avl. till Krigsarkivet…`; `Micellanea i militären. Engestr. C.XIX. 5.1. (avl. till Krigsarkivet)` | Engestr. C.XIX.5.1 | 10-0445, 10-0447, 45-0011, 49-0079 |

## Noise

Not shelfmarks: what the parser took from the shelfmark position on cards that have none there. Nothing to do,
unless the parser should stop taking them.

| entry | cards | forms on the cards | note | card numbers |
|---|---:|---|---|---|
| Bare numbers | 172 | `1`; `2`; `3` … (33 forms) | Continuation numbers and card numbers | 01-0239, 01-0273, 01-0498, 02-0800, 02-0801, 03-0252 +165 |
| Formats, page and volume counts | 42 | `Tv. 4:0`; `Tv. 8:0`; `Tv. 12:0` … (30 forms) | `Tv. 8:0`, `St. 4:0`, `Ö. 4:0`, `Fol. 36 bl`, `2 häften` | 01-0372, 01-0539, 02-0815, 02-0833, 03-0395, 05-0575 +36 |
| Years and dates | 32 | `1700-t`; `1700-1800-t`; `Ups. 2.3.1792` … (28 forms) |  | 05-0471, 13-0186, 15-0597, 16-0588, 19-0109, 19-0594 +26 |
| Subject headings | 9 | `+ Dalupproret 1743`; `+ [ Katekesen 1686 ]`; `+[ Katekesen 1686 ]` … (9 forms) | `+ Dalupproret 1743` | 09-0377, 23-0131, 23-0132, 32-0026, 32-0404, 38-0142 +3 |
| OCR notes of stamps and annotations | 6 | `annotation "[A]" in blue ink`; `[Berlin närbild 1934)]`; `annotation "ae` … (6 forms) |  | 02-0841, 04-0374, 08-0114, 16-0378, 26-0336, 44-0048 |
| Notes | 4 | `2 . fr. föreg`; `samma bd som ofvanstående`; `Fol. 1 pf` … (4 forms) | `2 . fr. föreg`, `samma bd som ofvanstående` | 05-0030, 14-0339, 30-0252, 48-0553 |

## Titles in the shelfmark field

A work written where the shelfmark goes, usually after `i:` ("in"), with no shelfmark of its own. These cards were
filed under a title rather than a shelfmark; some may belong to a collection, which would make them a group above.

| work | cards | card numbers |
|---|---:|---|
| `Sander, N.F., Efterlämnade papper. 6` (6 forms) | 7 | 05-0813, 40-0300, 40-0303, 40-0304 +3 |
| `Collectio motettorum` (2 forms) | 5 | 02-0172, 02-0223, 27-0064, 49-0108 +1 |
| `Klosterläsning, 3, bl. 21-37` (2 forms) | 5 | 04-0409, 05-0621, 31-0003, 32-0483 +1 |
| `Levertin, O., Rococonoveller, Sthlm 1899 Magistrarne i Österås, Sthlm…` (5 forms) | 5 | 27-0485, 27-0500, 27-0501, 27-0502 +1 |
| `Bodman, C.A., Efterlämnade papper` | 4 | 28-0556, 33-0614, 40-0066, 50-0323 |
| `Ekström, K.P.: Minnesord.... 4:0` (3 forms) | 4 | 01-0429, 21-0323, 21-0613, 23-0104 |
| `Verser över enskilda: Petræus` (3 forms) | 4 | 35-0426, 39-0220, 39-0223, 44-0098 |
| `Klercker,C.N. af : Anteckningar om Svenska Flottan` (2 forms) | 3 | 01-0821, 01-0829, 01-0835 |
| `Liber medicinalis` | 3 | 02-0524, 52-0341, 52-0342 |
| `Läroverkskataloger insända af rektorerna` | 3 | 02-0604, 05-0781, 05-0801 |
| `Samlingar av föreläsningsanteckn.: 5` (3 forms) | 3 | 37-0053, 40-0461, 40-0465 |
| `Stiernström, K.M:son, Brev` (2 forms) | 3 | 21-0620, 38-0305, 48-0424 |
| `Strödda handlingar, förteckningar m.m. rör. offentliga bibliotek` (3 forms) | 3 | 23-0483, 23-0484, 29-0247 |
| `Vitterhetsstycken. M.S` (2 forms) | 3 | 28-0087, 49-0031, 50-0578 |
| `Abrahamsen: Elements romans et allemands dans le chant gregorien et l…` (2 forms) | 2 | 16-0011, 31-0355 |
| `Arvid Trolles Lagbok.13.4` (2 forms) | 2 | 04-0501, 33-0511 |
| `Bremer,Fr.: Utkast,excerpter, anteckningar` (2 forms) | 2 | 02-0222, 02-0324 |
| `Brev från N.Kristersen till C.M.Carlander.1899` | 2 | 20-0018, 24-0365 |
| `Celse nr.12, Lärde och berömmelige swenske mäns minnen, sid.19` (2 forms) | 2 | 05-0480, 06-0390 |
| `Frans Hedberg, Dagen gryr! Sthlm 1863` | 2 | 19-0038, 45-0963 |
| `Gyllenhoff, G, M. Bref till 3` (2 forms) | 2 | 01-0191, 01-0252 |
| `Handlingar...till A- C-:s biografi` (2 forms) | 2 | 08-0478, 08-0482 |
| `Kerstin Hesselgrens efterlämnade papper... Kurser, Brunnsvik (Föreläs…` (2 forms) | 2 | 06-0708, 13-0740 |
| `Lindström, R. & Rydell-Lindström, M. Efterlämnade papper` (2 forms) | 2 | 47-0405, 47-0406 |
| `Medical tracts` | 2 | 30-0006, 32-0482 |
| `Nyström, J.F., Anteckningar efter föreläsningar vid Uppsala Univ` (2 forms) | 2 | 01-0587, 02-0219 |
| `Samling av teaterpjäser i översättning` | 2 | 13-0018, 36-0126 |
| `Samlingar ifrån den Gustavianska skaldeperi- oden. (s.100.)` (2 forms) | 2 | 01-0171, 01-0233 |
| `Strindberg, A., Sista ordet i Qvinno-frågan` (2 forms) | 2 | 45-0319, 45-0322 |
| `Ströskrifter, Samlade` | 2 | 01-0253, 05-0869 |
| `Tonstycken, Samling` (2 forms) | 2 | 01-0549, 52-0209 |
| `Widekindi, J., Gustaff Adolps den andres och stores historia och lefw…` (2 forms) | 2 | 27-0289, 52-0505 |
| `6: Silhouetter fr.Gysinge bruk våren 1860 af Gustaf Lorentz Bodman, 1…` | 1 | 05-0462 |
| `Akademiska studier (tillfällighets- verser m.m. från Juvenalorden)` | 1 | 04-0337 |
| `Anhanget, Wargiaden eller handlingar hörande till Anhangets qvartaler` | 1 | 04-0160 |
| `Anteckningar och uppsatser från Upsala Universitet hösten 1665` | 1 | 06-1079 |
| `Antiquarisk brefsaml... s.317-333` | 1 | 12-0356 |
| `Arnim, Bettina, Gespräche mit Daemonen` | 1 | 02-0513 |
| `Artilleria ... 1695` | 1 | 24-0535 |
| `Baner, Sigrid, Stambok` | 1 | 38-0583 |
| `Banér, S.: Stambøk` | 1 | 03-0107 |
| `[Banér]: Baneriana` | 1 | 03-0110 |
| `[Barr, K.A.], Handlingar rörande` | 1 | 52-0466 |
| `Bellman, C.M.: Helenas fest d.31 Juli 1792.- 4:0` | 1 | 17-0479 |
| `Benzelius, E. d.y.: Excerptae ex E. Benzelii praelectionibus 1712-13` | 1 | 03-0747 |
| `Bergsmanskonst` | 1 | 35-0257 |
| `Bernhard av Clairvaux: Om gudeligt leverne, bl.138-181` | 1 | 05-0620 |
| `Bibl. Handl. -1700` | 1 | 21-0248 |
| `Bjurström, A.H., Efterlämnade egenhändiga manuskript` | 1 | 06-0188 |
| `Brev från C.G.Strömschöld till Erik Lybecker, 1747-49` | 1 | 05-0292 |
| `Brev o. handl:r rör. det Lambertska arvet (ryttm.H.H. saml.)` | 1 | 02-0239 |
| `Brev till Lovisa Ulrica` | 1 | 02-0344 |
| `Broocman, N.R.: Berättelse om en resa...1767` | 1 | 04-0421 |
| `Bäckström, E.,Anteckningsböcker` | 1 | 21-0653 |
| `Bönbok` | 1 | 19-0596 |
| `Cicero, De legibus` | 1 | 37-0441 |
| `Cronholm, A.: Handlingar. 4` | 1 | 37-0491 |
| `Dag Hammarskjöld. En minnesbok.1961` | 1 | 50-0645 |
| `Dahlberg, E., Bref och handlingar rörande Suecia antiqua et hodierna.…` | 1 | 29-0048 |
| `Donum Boëthianum, 1950, s. 27.)` | 1 | 30-0259 |
| `Ekströms ,K.P.: Minnesord..... 4:0` | 1 | 01-0428 |
| `En bön bok från Vadstena kloster. Tvenne uppsatser om en år 1950 nyup…` | 1 | 06-1108 |
| `Engeström, L.v., Anteckningar rörande ätten von Fersen och grefve Axe…` | 1 | 41-0407 |
| `Extra Posten ?], afsedd för k.sekret. B.G.Westberg. 1 bl. fol. (Orig.)` | 1 | 27-0395 |
| `Fallén, C.F., Bref till. 3` | 1 | 50-0178 |
| `Falu gruva.: Kort Relation om smältverket vid St.Kopparberget. -` | 1 | 13-0028 |
| `[Fersen, H.A.], Samling af bref m.m` | 1 | 31-0537 |
| `Formulare Instrumentorum. Coloniæ 1504` | 1 | 21-0253 |
| `Frans B. Österberg, Journal öfver resan från Stockholm till Holland o…` | 1 | 01-0846 |
| `Fredenheim, C.F.: Beskrivning över statuer m.m. i Kongl.Museum` | 1 | 03-0578 |
| `Friesendorff, C.G.v.: Anteckningar och anekdoter om ceremonieler` | 1 | 02-0455 |
| `Fryxell: Biblioteca Vermelandica` | 1 | 15-0487 |
| `"Från svenska hem", af Klara Kuhlman.)- Fol` | 1 | 18-0499 |
| `Föreläsningar, Diverse, i Philipstads Bergsskola 1849` | 1 | 04-0422 |
| `Föreläsningar på franska.D.l. - 4:0` | 1 | 19-0618 |
| `Föreläsningsanteckningar, Akademiska, under senare hälften av 1600-ta…` | 1 | 02-0541 |
| `Föreningen 1883 års män` | 1 | 14-0746 |
| `Förf:s Studier och excerpter.- Fol` | 1 | 20-0493 |
| `G.v.Döeln.: Anteckningar, anföranden` | 1 | 10-0447 |
| `Gynther, S.W.: Saml.rör.Blekinge län.7` | 1 | 01-0483 |
| `Handlingar till K.Bibliotekarien Per Malmströms biografi` | 1 | 02-0869 |
| `Handlingar till Kongl.Bibliotekarien A. J. Arwidssons biögrafi.2` | 1 | 05-0710 |
| `Hebbe, Chr.: Oförgripeliga tankar rör.den sv.levantinska handelns uph…` | 1 | 07-0624 |
| `Henckel: Collegium Chymicum ` | 1 | 19-0382 |
| `Hjärne, Betänkande om Paykulls guldmakeri` | 1 | 04-0579 |
| `Hugo Hultenberg, Erövringen av Montezumas rike, Sthlm 1917 (Barnbibl.…` | 1 | 05-0889 |
| `Hyltén-Cavallius, G.O., Samlingar` | 1 | 05-0785 |
| `K. Vitterhets,-historie,-och antikvitiets-Akademien: V.Rekarne h:ds f…` | 1 | 19-0458 |
| `Kalmar stadga 1474` | 1 | 22-0243 |
| `Kriget 1813-1814` | 1 | 24-0340 |
| `Lag, Sveriges rikes` | 1 | 37-0139 |
| `Laghandskr` | 1 | 45-0729 |
| `Landslag: Sweriges Landz- och Stadzlag. Handskr. fr.sl. af 1500-t` | 1 | 22-0241 |
| `Leijonhufvud, S., Papper. 37` | 1 | 21-0322 |
| `[Lunds Universitet] Handlingar till L. v. Engeströms Cancellariat` | 1 | 27-0397 |
| `Lunell, C.B., Anteckningar i juridik` | 1 | 08-0240 |
| `Mecellanea i militaeren.-` | 1 | 16-0496 |
| `Miscellanea af poesie o. andra roliga skrifter. - Fol` | 1 | 03-0231 |
| `Missale ` | 1 | 50-0136 |
| `Montgomery,K.R.G., Topogr.samlingar 2` | 1 | 03-0038 |
| `Musikstycken, Smärre` | 1 | 05-0278 |
| `Nescher, D.: Samling af åtskillige gamle minnesmärken... Fol` | 1 | 06-0531 |
| `Odhelius,E.: Anteckningsbok 1632-42` | 1 | 05-0225 |
| `Olsson, Anders, Anteckningsbok under vis- telsen vid utländska univer…` | 1 | 44-0261 |
| `Passionale bl.62-103` | 1 | 05-0622 |
| `Peringshiöld, J. : Monumenta Sveo-Goth. 7, 7` | 1 | 01-0789 |
| `Poemes diverses. (Hs.från början av 1600-talet` | 1 | 04-0391 |
| `Polhem,Chr.: Blandade skrifter` | 1 | 06-0357 |
| `Recueil de pièces manuscrites ` | 1 | 51-0238 |
| `Regeringsformen 1809` | 1 | 37-0368 |
| `Rid- och Häst-bok` | 1 | 48-0204 |
| `Rosenhane: Drottning Kristinas stamträd.-` | 1 | 20-0162 |
| `Rålamb. s. 101, Fol` | 1 | 04-0647 |
| `Samling af hufvudsakl. andl. och vittert innehåll fr. omkr. år 1600,…` | 1 | 05-0731 |
| `Samling af huvudsakligen andligt o. vittert inneh. fr. c. 1600-t. - 8…` | 1 | 02-0305 |
| `Samling af teaterstycken. - 1 Vol. Fol. Blått pappbd med brun skinnry…` | 1 | 06-0101 |
| `Samling af vitterhetsstycken fr. sen. hälften af 1700-t. - 8:0` | 1 | 09-0381 |
| `Samling av teaterpjäser i öfversättning` | 1 | 04-0560 |
| `Samlingar A° 1702` | 1 | 48-0238 |
| `[Samlingsband från 1700-talet innehållande huvudsakligen vitterhet]` | 1 | 47-0170 |
| `Smålands Märkvärddigheter nr 22` | 1 | 02-0607 |
| `Småskrifter, Vittra fr.1772-1824. - 4:0` | 1 | 07-0574 |
| `Stockholmsposten 1778-82` | 1 | 44-0559 |
| `Strödda litteraturhistoriska handlingar och uppsatser` | 1 | 04-0577 |
| `Svea hofrätts arkiv, Ur. Handlingar rör. teatern under åren 1743-63.…` | 1 | 39-0408 |
| `Sångstycken ur operor` | 1 | 05-0799 |
| `Testamentum vetus moralizatum cum hymnis. Prologus` | 1 | 20-0520 |
| `Tholander, P.V., Kronologisk förteckning öfver svenska periodiska skr…` | 1 | 23-0488 |
| `Tidningar utg. i Lund 1773, nr 13-15.]` | 1 | 04-0098 |
| `Valrörelsen 1902` | 1 | 49-0427 |
| `Vegesack,E.v., Bref till` | 1 | 01-0181 |
| `Verser över ensk. saknas` | 1 | 05-0292 |
| `vinne goralan 4°` | 1 | 01-0561 |
| `Wennaesius,E,: Åtskilliga gambla ef- ventyr, legender och rim afskrin…` | 1 | 02-0640 |
| `Westberg, B.G., Pingstresan (1817)` | 1 | 52-0256 |
| `Wisby Tidning, nr 40/1822` | 1 | 51-0116 |
| `"Wittehets-samlingar eller diversitas rerum. Tom.1-2.0.Östberg"` | 1 | 04-0154 |
| `Ymer 1884` | 1 | 02-0510 |
| `Örebro kyrkomöte 1529` | 1 | 52-0476 |

## How this list was made

Every shelfmark on the cards in `web/public/data/cards/` was run through `shelfValues` in `web/src/facets.ts`; those
with no value were sorted into the groups above by hand-written patterns. The counts are shelfmarks, so a card with two
such shelfmarks counts twice. To redo it, rebuild the data (`.venv/bin/python -m pipeline.build`) and list the
shelfmarks for which `shelfValues` returns `[]`.
