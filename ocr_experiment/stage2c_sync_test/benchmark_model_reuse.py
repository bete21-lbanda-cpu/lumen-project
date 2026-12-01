"""Offline A/B benchmark over preserved Stage 2C.1 JPEG evidence."""
from __future__ import annotations
import json, statistics, time
from pathlib import Path
from coordinator import CROP, RecognitionEngine
from optional_unit_parser import parse_optional_mw
from PIL import Image


def images(root):
    return sorted(root.rglob("*.jpg"))


def run(paths, persistent):
    init_times=[]; inference=[]; processing=[]; exact=0; outputs=[]
    engine = RecognitionEngine() if persistent else None
    if engine: init_times.append(engine.initialization_ms)
    started=time.monotonic()
    for path in paths:
        t=time.monotonic()
        meta=json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
        expected=float(meta["expected_mw"])
        if not persistent:
            engine=RecognitionEngine(); init_times.append(engine.initialization_ms)
        with Image.open(path) as image:
            crop=image.crop(CROP)
            raw,text,confidence,inf_ms=engine.recognize(crop)
        parsed=parse_optional_mw(text)
        if parsed == expected: exact += 1
        inference.append(inf_ms); processing.append((time.monotonic()-t)*1000)
        outputs.append({"image":str(path),"raw_text":text,"confidence":confidence,"parsed_mw":parsed,"expected_mw":expected,"exact":parsed==expected,"raw_output":raw})
    return {"persistent":persistent,"images":len(paths),"model_initializations":len(init_times),"total_model_initialization_ms":sum(init_times),"mean_ocr_inference_ms":statistics.mean(inference),"median_ocr_inference_ms":statistics.median(inference),"mean_processing_ms":statistics.mean(processing),"median_processing_ms":statistics.median(processing),"total_processing_ms":(time.monotonic()-started)*1000,"exact_matches":exact,"exact_accuracy_pct":100*exact/len(paths) if paths else 0,"outputs":outputs}


def main():
    import argparse
    parser=argparse.ArgumentParser(); parser.add_argument("evidence",type=Path); parser.add_argument("--output",type=Path,default=Path("model_reuse_benchmark")); args=parser.parse_args()
    paths=images(args.evidence)
    if len(paths)!=96: raise SystemExit(f"expected 96 JPEGs, found {len(paths)}")
    args.output.mkdir(parents=True,exist_ok=True)
    for persistent in (False,True):
        result=run(paths,persistent)
        (args.output/("fresh_per_image.json" if not persistent else "persistent_batch.json")).write_text(json.dumps(result,indent=2),encoding="utf-8")
        result.pop("outputs")
        print(json.dumps(result,indent=2))

if __name__ == "__main__": main()
