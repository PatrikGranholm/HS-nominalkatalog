# OCR-utvärdering

40 handgranskade kort (`eval/gt/`). CER/WER efter normalisering (spärrade namn hopdragna, enhetliga streck/citattecken, blanksteg). Fälten tolkas med OCR:ens blockpositioner även för facit, så att t.ex. en anteckning i övre högra hörnet inte tas för rubriken.

Tid = modellens sekunder per kort i respektive körning. Jämför bara tider från samma körning (motor och enhet): vid parallella anrop till vLLM är det svarstiden per anrop, inte genomströmningen, och CPU-tider påverkas av annan last på datorn.

| Resultat | Kort | CER | WER | Efternamn rätt | Signum rätt | s/kort | Körning |
|---|---:|---:|---:|---:|---:|---:|---|
| LightOnOCR-3-0.8B-grounding-1536px | 40 | 0.63% | 5.72% | 98% | 100% | 40.4 | lightonocr, cpu |

## Sämsta kort per resultat

- **LightOnOCR-3-0.8B-grounding-1536px**: 02-0363 (3%), 01-0059 (3%), 02-0578 (2%), 02-0795 (2%), 02-0152 (2%)
