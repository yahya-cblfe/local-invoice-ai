#!/usr/bin/env python3
"""LoRA fine-tune of Qwen3-1.7B on the synthetic SFT set (bf16, no 4-bit).

Designed for a SHORT window on a shared 16 GB GPU:
  * --max-minutes hard budget (adapter is saved when the budget ends),
  * per-process VRAM cap (--vram-fraction, default 0.6 → ~9.6 GB on 16 GB),
  * checkpoints every --save-every steps,
  * run it under the shared lock and nice:
      flock /home/yss/Documents/ai-jobs/claude-team/gpu.lock nice -n 10 \
          .venv-train/bin/python scripts/train_lora.py --max-minutes 25

Loss only on assistant tokens. Prompt = Qwen3 chat template with thinking disabled,
identical to export/Modelfile's TEMPLATE.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def log(msg: str, fh=None) -> None:
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    if fh:
        fh.write(line + "\n")
        fh.flush()


def build_prompt(tok, messages) -> str:
    return tok.apply_chat_template(messages[:2], tokenize=False, add_generation_prompt=True, enable_thinking=False)


def encode(tok, row, max_len: int):
    prompt = build_prompt(tok, row["messages"])
    target = row["messages"][2]["content"] + "<|im_end|>\n"
    p_ids = tok(prompt, add_special_tokens=False)["input_ids"]
    t_ids = tok(target, add_special_tokens=False)["input_ids"]
    if len(p_ids) + len(t_ids) > max_len:
        keep = max_len - len(t_ids)
        if keep < 64:
            return None
        p_ids = p_ids[: keep - 8] + p_ids[-8:]  # keep the assistant header
    return {"input_ids": p_ids + t_ids, "labels": [-100] * len(p_ids) + t_ids}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Qwen/Qwen3-1.7B")
    ap.add_argument("--data", default=str(ROOT / "data" / "sft"))
    ap.add_argument("--out", default=str(ROOT / "runs" / "lora-qwen3-1.7b"))
    ap.add_argument("--max-len", type=int, default=1536)
    ap.add_argument("--batch", type=int, default=4)
    ap.add_argument("--accum", type=int, default=4)
    ap.add_argument("--lr", type=float, default=2e-4)
    ap.add_argument("--epochs", type=float, default=1.0)
    ap.add_argument("--rank", type=int, default=16)
    ap.add_argument("--alpha", type=int, default=32)
    ap.add_argument("--max-minutes", type=float, default=25.0)
    ap.add_argument("--max-steps", type=int, default=0)
    ap.add_argument("--save-every", type=int, default=50)
    ap.add_argument("--vram-fraction", type=float, default=0.6)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()

    import torch
    from peft import LoraConfig, get_peft_model
    from transformers import AutoModelForCausalLM, AutoTokenizer

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    fh = (out / "train.log").open("a", encoding="utf-8")
    t_start = time.time()
    random.seed(a.seed)
    torch.manual_seed(a.seed)
    assert torch.cuda.is_available(), "CUDA no disponible"
    torch.cuda.set_per_process_memory_fraction(a.vram_fraction)
    log(f"GPU {torch.cuda.get_device_name(0)} cap={torch.cuda.get_device_capability(0)} vram_fraction={a.vram_fraction}", fh)

    tok = AutoTokenizer.from_pretrained(a.model)
    tok.pad_token = tok.pad_token or "<|endoftext|>"
    rows = [json.loads(x) for x in (Path(a.data) / "train.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    val_rows = [json.loads(x) for x in (Path(a.data) / "val.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    enc = [e for e in (encode(tok, r, a.max_len) for r in rows) if e]
    val = [e for e in (encode(tok, r, a.max_len) for r in val_rows[:64]) if e]
    lens = sorted(len(e["input_ids"]) for e in enc)
    log(f"train={len(enc)} val={len(val)} tokens p50={lens[len(lens) // 2]} p95={lens[int(len(lens) * .95)]} max={lens[-1]}", fh)

    model = AutoModelForCausalLM.from_pretrained(a.model, dtype=torch.bfloat16, device_map={"": 0},
                                                 attn_implementation="sdpa")
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    model.enable_input_require_grads()
    model.config.use_cache = False
    cfg = LoraConfig(r=a.rank, lora_alpha=a.alpha, lora_dropout=0.05, bias="none", task_type="CAUSAL_LM",
                     target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"])
    model = get_peft_model(model, cfg)
    trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
    log(f"LoRA r={a.rank} alpha={a.alpha} trainable={trainable / 1e6:.1f}M", fh)

    # length-bucketed batches (less padding), shuffled order of buckets
    idx = sorted(range(len(enc)), key=lambda i: len(enc[i]["input_ids"]))
    batches = [idx[i:i + a.batch] for i in range(0, len(idx), a.batch)]
    random.shuffle(batches)
    total_steps = math.ceil(len(batches) * a.epochs / a.accum)
    if a.max_steps:
        total_steps = min(total_steps, a.max_steps)
    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=a.lr, weight_decay=0.0)
    warm = max(1, int(0.03 * total_steps))
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda s: min(1.0, (s + 1) / warm) * 0.5 * (1 + math.cos(math.pi * min(1.0, s / max(1, total_steps)))))
    log(f"steps={total_steps} batch={a.batch}x{a.accum} lr={a.lr} budget={a.max_minutes}min", fh)

    def collate(ids):
        m = max(len(enc[i]["input_ids"]) for i in ids)
        inp = torch.full((len(ids), m), tok.pad_token_id, dtype=torch.long)
        lab = torch.full((len(ids), m), -100, dtype=torch.long)
        att = torch.zeros((len(ids), m), dtype=torch.long)
        for j, i in enumerate(ids):
            e = enc[i]
            n = len(e["input_ids"])
            inp[j, :n] = torch.tensor(e["input_ids"])
            lab[j, :n] = torch.tensor(e["labels"])
            att[j, :n] = 1
        return inp.cuda(), lab.cuda(), att.cuda()

    @torch.no_grad()
    def val_loss():
        model.eval()
        tot, n = 0.0, 0
        for i in range(0, len(val), a.batch):
            chunk = val[i:i + a.batch]
            m = max(len(e["input_ids"]) for e in chunk)
            inp = torch.full((len(chunk), m), tok.pad_token_id, dtype=torch.long)
            lab = torch.full((len(chunk), m), -100, dtype=torch.long)
            att = torch.zeros((len(chunk), m), dtype=torch.long)
            for j, e in enumerate(chunk):
                k = len(e["input_ids"])
                inp[j, :k], lab[j, :k], att[j, :k] = torch.tensor(e["input_ids"]), torch.tensor(e["labels"]), 1
            tot += target_loss(inp.cuda(), lab.cuda(), att.cuda()).item()
            n += 1
        model.train()
        return tot / max(1, n)

    def save(tag: str):
        d = out / tag
        model.save_pretrained(d)
        tok.save_pretrained(d)
        (d / "train_args.json").write_text(json.dumps(vars(a), indent=1))
        log(f"saved adapter → {d}", fh)

    base = model.base_model.model  # Qwen3ForCausalLM under PEFT

    def target_loss(inp, lab, att):
        """Cross-entropy computed only where labels exist (assistant JSON) → logits for ~20 % of tokens."""
        hidden = base.model(input_ids=inp, attention_mask=att).last_hidden_state
        tgt = lab[:, 1:]
        mask = tgt != -100
        h = hidden[:, :-1][mask]
        logits = base.lm_head(h).float()
        return torch.nn.functional.cross_entropy(logits, tgt[mask])

    model.train()
    step, micro, t0 = 0, 0, time.time()
    running = []
    bi = 0
    stop_reason = "completed"
    while step < total_steps:
        ids = batches[bi % len(batches)]
        bi += 1
        inp, lab, att = collate(ids)
        loss = target_loss(inp, lab, att) / a.accum
        loss.backward()
        running.append(loss.item() * a.accum)
        micro += 1
        if micro % a.accum:
            continue
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        opt.step()
        sched.step()
        opt.zero_grad(set_to_none=True)
        step += 1
        if step == 1 or step % 10 == 0:
            el = time.time() - t0
            peak = torch.cuda.max_memory_allocated() / 2**30
            log(f"step {step}/{total_steps} loss={sum(running[-40:]) / len(running[-40:]):.4f} "
                f"lr={sched.get_last_lr()[0]:.2e} {el / step:.2f}s/step peak={peak:.2f}GB", fh)
        if step % a.save_every == 0:
            save("checkpoint-last")
            log(f"val_loss={val_loss():.4f}", fh)
        if (time.time() - t_start) / 60 > a.max_minutes:
            stop_reason = f"time budget {a.max_minutes} min reached"
            break
    save("adapter")
    vl = val_loss()
    summary = {"steps": step, "total_steps": total_steps, "stop": stop_reason, "val_loss": round(vl, 4),
               "train_loss_last": round(sum(running[-40:]) / max(1, len(running[-40:])), 4),
               "minutes": round((time.time() - t_start) / 60, 1),
               "peak_vram_gb": round(torch.cuda.max_memory_allocated() / 2**30, 2), "trainable_params": trainable}
    (out / "summary.json").write_text(json.dumps(summary, indent=1))
    log(f"DONE {json.dumps(summary)}", fh)


if __name__ == "__main__":
    sys.exit(main())
