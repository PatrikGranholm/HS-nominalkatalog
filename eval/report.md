# OCR-utvärdering

40 handgranskade kort (`eval/gt/`). CER/WER efter normalisering (spärrade namn hopdragna, enhetliga streck/citattecken, blanksteg). Tid = sekunder per kort på den maskin som körde respektive uppsättning.

| Resultat | Kort | CER | WER | Efternamn rätt | Signum rätt | s/kort |
|---|---:|---:|---:|---:|---:|---:|
| LightOnOCR-3-0.8B-grounding-1536px | 40 | 0.76% | 6.50% | 95% | 95% | 41.3 |

## Sämsta kort per resultat

- **LightOnOCR-3-0.8B-grounding-1536px**: 02-0363 (3%), 01-0651 (3%), 01-0059 (3%), 02-0578 (2%), 02-0795 (2%)
