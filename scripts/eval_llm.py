#!/usr/bin/env python3
"""GPU batch inference of the base or fine-tuned model over eval docs → predictions JSONL.

Run under the GPU lock (short window):
  flock /home/yss/Documents/ai-jobs/claude-team/gpu.lock nice -n 10 .venv-train/bin/python \
      scripts/eval_llm.py --adapter runs/lora-qwen3-1.7b/adapter --name lora --n-test 300 --n-holdout 150

Score on CPU afterwards with scripts/score_llm.py (same eval harness as the rules engine).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from facturalocal.llm import SYSTEM_PROMPT, user_prompt  # noqa: E402
from facturalocal.synth.generate import read_jsonl  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Qwen/Qwen3-1.7B")
    ap.add_argument("--adapter", default=None)
    ap.add_argument("--name", required=True)
    ap.add_argument("--n-test", type=int, default=300)
    ap.add_argument("--n-holdout", type=int, default=150)
    ap.add_argument("--extra", nargs="*", default=[], help="extra JSONL files with {id,text,truth}")
    ap.add_argument("--n-extra", type=int, default=0, help="cap per extra file (0 = all)")
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--max-new", type=int, default=420)
    ap.add_argument("--vram-fraction", type=float, default=0.6)
    ap.add_argument("--device", default="cuda", help="cuda | cpu (cpu only for smoke tests)")
    a = ap.parse_args()

    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    if a.device == "cuda":
        torch.cuda.set_per_process_memory_fraction(a.vram_fraction)
    tok = AutoTokenizer.from_pretrained(a.model)
    tok.padding_side = "left"
    tok.pad_token = tok.pad_token or "<|endoftext|>"
    model = AutoModelForCausalLM.from_pretrained(a.model, dtype=torch.bfloat16, device_map={"": 0 if a.device == "cuda" else "cpu"})
    if a.adapter:
        from peft import PeftModel
        model = PeftModel.from_pretrained(model, a.adapter)
        model = model.merge_and_unload()
    model.eval()

    rows = []
    rows += [dict(r, split="test") for r in read_jsonl(ROOT / "data" / "test.jsonl")[: a.n_test]]
    rows += [dict(r, split="holdout") for r in read_jsonl(ROOT / "data" / "holdout.jsonl")[: a.n_holdout]]
    for x in a.extra:
        ex_rows = read_jsonl(Path(x))
        rows += [dict(r, split=Path(x).stem) for r in (ex_rows[: a.n_extra] if a.n_extra else ex_rows)]
    out_p = ROOT / "eval" / f"preds-{a.name}.jsonl"
    out_p.parent.mkdir(exist_ok=True)
    t0 = time.time()
    n_ok = 0
    end_id = tok.convert_tokens_to_ids("<|im_end|>")
    with out_p.open("w", encoding="utf-8") as f:
        order = sorted(range(len(rows)), key=lambda i: len(rows[i]["text"]))
        for bi in range(0, len(order), a.batch):
            chunk = [rows[i] for i in order[bi:bi + a.batch]]
            prompts = [tok.apply_chat_template([{"role": "system", "content": SYSTEM_PROMPT},
                                                {"role": "user", "content": user_prompt(r["text"])}],
                                               tokenize=False, add_generation_prompt=True, enable_thinking=False)
                       for r in chunk]
            enc = tok(prompts, return_tensors="pt", padding=True, add_special_tokens=False).to(a.device)
            with torch.no_grad():
                gen = model.generate(**enc, max_new_tokens=a.max_new, do_sample=False, eos_token_id=end_id,
                                     pad_token_id=tok.pad_token_id)
            for r, g in zip(chunk, gen[:, enc["input_ids"].shape[1]:]):
                raw = tok.decode(g, skip_special_tokens=True).strip()
                if raw.startswith("<think>"):
                    raw = raw.split("</think>", 1)[-1].strip()
                try:
                    parsed = json.loads(raw[raw.find("{"): raw.rfind("}") + 1])
                    n_ok += 1
                except ValueError:
                    parsed = None
                f.write(json.dumps({"id": r["id"], "split": r["split"], "raw": raw, "pred": parsed}, ensure_ascii=False) + "\n")
            print(f"{min(bi + a.batch, len(rows))}/{len(rows)}  {time.time() - t0:.0f}s", flush=True)
    meta = {"name": a.name, "adapter": a.adapter, "n": len(rows), "json_ok": n_ok,
            "seconds": round(time.time() - t0, 1), "s_per_doc_gpu_batched": round((time.time() - t0) / max(1, len(rows)), 3),
            "peak_vram_gb": round(torch.cuda.max_memory_allocated() / 2**30, 2) if a.device == "cuda" else None}
    (ROOT / "eval" / f"preds-{a.name}.meta.json").write_text(json.dumps(meta, indent=1))
    print(json.dumps(meta))


if __name__ == "__main__":
    main()
