"""OCR/HTR of card images.

Engines:
  lightonocr  LightOnOCR-3 via transformers (local CPU/GPU)
  vllm        LightOnOCR-3 served by `vllm serve` (OpenAI-compatible API)
  tesseract   Tesseract `swe`, baseline only

Results: data/ocr/{engine-tag}/{NN}/{id}.json, where engine-tag is e.g.
"LightOnOCR-3-0.8B". Existing results are skipped, so runs can be resumed.
"""

from __future__ import annotations

import argparse
import base64
import io
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

from pipeline.fetch import SIZE, image_path
from pipeline.kbapi import DATA, KBClient, box_selection, load_cards, read_json, write_json

DEFAULT_MODEL = "lightonai/LightOnOCR-3-0.8B"
# Image sizes to retry at when a result is empty or ends in a repetition loop.
# At 1536 px in grounding mode the model returns nothing for some cards
# (e.g. 04-0395) that read fine at 1280 or 2048 px.
FALLBACK_SIDES = (1280, 2048)
LOOP_RE = re.compile(r"(\S.{0,30}?)(?:\s*\1){9,}\s*$", re.S)


def spaced_math(text: str) -> bool:
    """The card typeset as LaTeX maths, one character at a time:
    "$\\mathbf{A r i t m e t i c a d e c i m a l i s}$" (30-0470). Inside maths
    spaces mean nothing, so the gaps between words are lost."""
    for m in re.finditer(r"\$([^$]{20,})\$", text):
        toks = re.sub(r"\\[a-z]+\{|[{}]", " ", m[1]).split()
        if len(toks) >= 12 and sum(len(t) == 1 for t in toks) / len(toks) > 0.8 and len(set(toks)) > 3:
            return True
    return False


def failed(text: str) -> bool:
    """Empty, ends with the same short piece repeated ten times or more, or
    typeset character by character as maths."""
    return not text.strip() or bool(LOOP_RE.search(text.strip())) or spaced_math(text)


class LightOnOCR:
    engine = "lightonocr"

    def __init__(self, model_id: str = DEFAULT_MODEL, grounding: bool = False, max_new_tokens: int = 512,
                 temperature: float = 0.2):
        import torch
        # 0.8B/4B are Qwen3.5-based, 1B is Mistral3-based; the auto class handles both.
        from transformers import AutoModelForImageTextToText, AutoProcessor

        self.torch = torch
        self.model_id = model_id
        self.prompt = "grounding" if grounding else ""
        self.max_new_tokens = max_new_tokens
        self.temperature = temperature
        cuda = torch.cuda.is_available()
        self.device = torch.cuda.get_device_name(0) if cuda else "cpu"
        if not cuda:
            torch.set_num_threads(int(os.environ.get("OCR_THREADS", os.cpu_count() or 4)))
        self.model = AutoModelForImageTextToText.from_pretrained(
            model_id,
            dtype=torch.bfloat16 if cuda else torch.float32,
            device_map="auto" if cuda else None,
        ).eval()
        self.processor = AutoProcessor.from_pretrained(model_id)

    def transcribe(self, image: Image.Image) -> str:
        content = [{"type": "image", "image": image}]
        if self.prompt:
            content.append({"type": "text", "text": self.prompt})
        inputs = self.processor.apply_chat_template(
            [{"role": "user", "content": content}],
            add_generation_prompt=True,
            tokenize=True,
            return_dict=True,
            return_tensors="pt",
            enable_thinking=False,
        ).to(self.model.device)
        with self.torch.inference_mode():
            out = self.model.generate(
                **inputs, max_new_tokens=self.max_new_tokens,
                # temperature 0 = greedy (deterministic) decoding
                **({"do_sample": True, "temperature": self.temperature} if self.temperature > 0 else {"do_sample": False}),
                # The model's generation_config ships with use_cache=False, which
                # recomputes the whole prompt for every token (minutes per card on CPU).
                use_cache=True,
            )
        return self.processor.decode(out[0, inputs["input_ids"].shape[1]:], skip_special_tokens=True)


class VLLM:
    engine = "vllm"
    device = "vllm"  # whatever GPU the server runs on

    def __init__(self, model_id: str = DEFAULT_MODEL, grounding: bool = False, max_new_tokens: int = 512,
                 temperature: float = 0.2, base_url: str | None = None):
        from openai import OpenAI

        self.model_id = model_id
        self.prompt = "grounding" if grounding else ""
        self.max_new_tokens = max_new_tokens
        self.temperature = temperature
        self.client = OpenAI(base_url=base_url or os.environ.get("VLLM_URL", "http://localhost:8000/v1"),
                             api_key=os.environ.get("VLLM_API_KEY", "EMPTY"))

    def transcribe(self, image: Image.Image) -> str:
        buf = io.BytesIO()
        image.save(buf, format="PNG")
        url = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
        content = [{"type": "image_url", "image_url": {"url": url}}]
        if self.prompt:
            content.append({"type": "text", "text": self.prompt})
        def ask(temperature: float):
            return self.client.chat.completions.create(
                model=self.model_id,
                messages=[{"role": "user", "content": content}],
                max_tokens=self.max_new_tokens, temperature=temperature,
                top_p=0.9 if temperature > 0 else 1.0,
            ).choices[0]

        choice = ask(self.temperature)
        if self.temperature == 0 and (choice.finish_reason == "length" or not (choice.message.content or "").strip()):
            # Greedy decoding can get stuck repeating itself until the token
            # limit, or return nothing for a card that has text; a little
            # sampling usually gets past both.
            print(f"{choice.finish_reason or 'empty'} at temperature 0, retrying at 0.2", flush=True)
            choice = ask(0.2)
        return choice.message.content or ""


class Tesseract:
    engine = "tesseract"
    device = "cpu"

    def __init__(self, model_id: str = "swe", **_):
        import pytesseract

        self.pytesseract = pytesseract
        self.model_id = model_id

    def transcribe(self, image: Image.Image) -> str:
        return self.pytesseract.image_to_string(image, lang=self.model_id, config="--psm 4")


ENGINES = {"lightonocr": LightOnOCR, "vllm": VLLM, "tesseract": Tesseract}


def engine_tag(engine: str, model_id: str, grounding: bool = False) -> str:
    name = model_id.rsplit("/", 1)[-1] if engine != "tesseract" else f"tesseract-{model_id}"
    return name + ("-grounding" if grounding else "")


def ocr_path(tag: str, card: dict) -> Path:
    return DATA / "ocr" / tag / f"{card['box']:02d}" / f"{card['id']}.json"


def load_ocr(tag: str, card: dict) -> dict | None:
    p = ocr_path(tag, card)
    return read_json(p) if p.exists() else None


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--engine", choices=ENGINES, default="lightonocr")
    ap.add_argument("--model", help=f"model id (default {DEFAULT_MODEL}; 'swe' for tesseract)")
    ap.add_argument("--box", default="1")
    ap.add_argument("--ids", help="comma-separated card ids, e.g. 01-0002,01-0010")
    ap.add_argument("--ids-file", type=Path, help="file with one card id per line")
    ap.add_argument("--limit", type=int, help="max cards per box")
    ap.add_argument("--grounding", action="store_true", help="also output bounding boxes")
    ap.add_argument("--max-new-tokens", type=int, default=512)
    ap.add_argument("--temperature", type=float, default=0.2,
                    help="sampling temperature (LightOn's recommendation); 0 = greedy, same output every run")
    ap.add_argument("--max-side", type=int, default=2048,
                    help="downscale so the longest side is at most this (fewer vision tokens, faster on CPU)")
    ap.add_argument("--tag", help="override output folder name (default derived from engine/model/max-side)")
    ap.add_argument("--force", action="store_true", help="redo existing results")
    ap.add_argument("--workers", type=int, default=1,
                    help="concurrent requests (vllm engine only; vLLM batches them on the GPU)")
    ap.add_argument("--fetch", action="store_true", help="download missing images on the fly")
    args = ap.parse_args()
    if args.engine != "vllm":
        args.workers = 1  # local models are not thread-safe

    model_id = args.model or ("swe" if args.engine == "tesseract" else DEFAULT_MODEL)
    tag = args.tag or engine_tag(args.engine, model_id, args.grounding)
    if not args.tag and args.max_side != 2048:
        tag += f"-{args.max_side}px"

    wanted: set[str] | None = None
    if args.ids:
        wanted = set(args.ids.split(","))
    elif args.ids_file:
        wanted = {line.strip() for line in args.ids_file.read_text().splitlines() if line.strip()}
    boxes = sorted({int(i.split("-")[0]) for i in wanted}) if wanted else box_selection(args.box)

    todo = []
    for box_no in boxes:
        cards = load_cards(box_no)
        if wanted:
            cards = [c for c in cards if c["id"] in wanted]
        for card in cards[: args.limit]:
            if args.force or not ocr_path(tag, card).exists():
                todo.append(card)
    if not todo:
        print("Inget att göra.")
        return

    kwargs = {} if args.engine == "tesseract" else {"temperature": args.temperature}
    ocr = ENGINES[args.engine](model_id=model_id, grounding=args.grounding, max_new_tokens=args.max_new_tokens, **kwargs)
    kb = KBClient(min_interval=0.5) if args.fetch else None
    lock = threading.Lock()
    stats = {"n": 0, "secs": 0.0, "t0": time.perf_counter()}

    def run(card: dict) -> None:
        img_file = image_path(card)
        if not img_file.exists():
            if not kb:
                print(f"{card['id']}: bild saknas, kör pipeline.fetch först (eller --fetch)", flush=True)
                return
            r = kb.get(f"{card['iiif']}/full/{SIZE}/0/default.jpg")
            img_file.parent.mkdir(parents=True, exist_ok=True)
            tmp = img_file.with_suffix(f".{threading.get_ident()}.tmp")
            tmp.write_bytes(r.content)
            tmp.replace(img_file)
        original = Image.open(img_file).convert("RGB")
        image = original.copy()
        image.thumbnail((args.max_side, args.max_side))
        t0 = time.perf_counter()
        text = ocr.transcribe(image)
        fallback = None
        for side in FALLBACK_SIDES if failed(text) and ocr.engine != "tesseract" else ():
            if side == args.max_side:
                continue
            image = original.copy()
            image.thumbnail((side, side))
            text, fallback = ocr.transcribe(image), side
            if not failed(text):
                break
        if fallback:
            print(f"{card['id']}: tom eller loop, {'ok' if not failed(text) else 'fortfarande fel'} vid {fallback} px", flush=True)
        secs = time.perf_counter() - t0
        write_json(ocr_path(tag, card), {
            "id": card["id"], "canvas": card["canvas"], "engine": ocr.engine, "model": model_id,
            "device": ocr.device, "workers": args.workers, "grounding": args.grounding,
            "temperature": None if args.engine == "tesseract" else args.temperature, "seconds": round(secs, 2),
            "image_size": list(image.size), **({"fallback_side": fallback} if fallback else {}), "text": text,
        })
        with lock:
            stats["n"] += 1
            stats["secs"] += secs
            n = stats["n"]
            rate = (time.perf_counter() - stats["t0"]) / n  # wall-clock seconds per card
        first = text.strip().splitlines()[0][:70] if text.strip() else "<tom>"
        print(f"[{n}/{len(todo)}] {card['id']} {secs:5.1f}s (vägg {rate:.2f}s/kort) {first}", flush=True)

    if args.workers == 1:
        for card in todo:
            run(card)
    else:
        with ThreadPoolExecutor(args.workers) as ex:
            for f in [ex.submit(run, c) for c in todo]:
                f.result()


if __name__ == "__main__":
    main()
