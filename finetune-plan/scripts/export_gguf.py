"""Write the Ollama Modelfile and the llama.cpp commands. Does not run them."""

from __future__ import annotations

import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SYSTEM = (ROOT / "prompts" / "system_es.txt").read_text(encoding="utf-8").strip()


def modelfile(gguf_name: str) -> str:
    return (
        f"FROM ./{gguf_name}\n"
        "PARAMETER temperature 0\n"
        "PARAMETER seed 3407\n"
        "PARAMETER top_p 0.8\n"
        "PARAMETER top_k 20\n"
        "PARAMETER num_ctx 8192\n"
        "PARAMETER num_predict 2048\n"
        "PARAMETER stop <|im_end|>\n"
        'SYSTEM """\n'
        f"{SYSTEM}\n"
        '"""\n'
    )


def commands(config: dict, gguf_name: str) -> str:
    output = config["train"]["output_dir"]
    base = config["model_name"]
    bf16_name = gguf_name.replace("-q4_k_m.gguf", "-bf16.gguf")
    return f"""#!/usr/bin/env bash
# Review before running. This file is not invoked by `make check` or `make export`.
# `make export` only writes this file. Do not run it while another job needs the GPU.
# The CPU merge wants about 20 GB of system RAM for a 4B bf16 model. It does not need the GPU.
set -euo pipefail

# 1. Merge the adapter into a 16-bit folder.
# Unsloth alternative, after a GPU training run, is model.save_pretrained_gguf(..., quantization_method="q4_k_m").
# This script uses llama.cpp so the quantizer and the inference build are the same binary.
python - <<'PY'
from peft import AutoPeftModelForCausalLM
from transformers import AutoTokenizer
model = AutoPeftModelForCausalLM.from_pretrained("{output}", device_map="cpu")
model = model.merge_and_unload()
model.save_pretrained("{output}/merged-bf16")
AutoTokenizer.from_pretrained("{output}").save_pretrained("{output}/merged-bf16")
PY

# 2. Convert the HF folder to bf16 GGUF, then quantize that file.
# llama-quantize reads GGUF. It does not read a Hugging Face directory.
# convert_hf_to_gguf.py lives in the llama.cpp source tree. Use the same tag you built.
# Prefer a CUDA 12.8 llama.cpp build for inference on Blackwell (sm_120). A CUDA 13
# bundle has been reported slower on RTX 50-series; time both if tokens/s look wrong.
# https://github.com/unslothai/unsloth/issues/11349
python convert_hf_to_gguf.py \\
  "{output}/merged-bf16" \\
  --outfile "export/{bf16_name}" \\
  --outtype bf16

llama-quantize \\
  "export/{bf16_name}" \\
  "export/{gguf_name}" \\
  Q4_K_M

# 3. Optional grammar-constrained check. The grammar matches the sorted-key target.
# llama-cli -m "export/{gguf_name}" --grammar-file export/factura.gbnf -p "..."

# 4. Score the Q4_K_M file on data/test.jsonl before trusting the adapter eval.
# An adapter measured on the NF4 base is a different system from this GGUF.
# Qwen3.5 is worse: a 4-bit-trained adapter served on the bf16 base has been
# reported to lose a large exact-match gap (TRL discussion 7231). This script
# is for the Qwen3 primary, whose 4-bit error is the ordinary QLoRA kind.
# llama.cpp must know Qwen3ForCausalLM. A Qwen3.5 merge needs a build that
# knows the qwen3_5 architecture, and this Modelfile is not that merge.

# 5. Ollama, only when you intend to start the server.
# ollama create factura-qwen3 --file export/Modelfile

# Base weights used for the merge: {base}
"""


def write_export(config: dict, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    slug = config["model_name"].rstrip("/").split("/")[-1].lower()
    gguf_name = f"{slug}-factura-q4_k_m.gguf"
    modelfile_path = out_dir / "Modelfile"
    commands_path = out_dir / "commands.sh"
    modelfile_path.write_text(modelfile(gguf_name), encoding="utf-8")
    commands_path.write_text(commands(config, gguf_name), encoding="utf-8")
    grammar = ROOT / "export" / "factura.gbnf"
    if grammar.exists() and out_dir.resolve() != grammar.parent.resolve():
        (out_dir / "factura.gbnf").write_text(grammar.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"wrote {modelfile_path} and {commands_path}")
    return modelfile_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Write Modelfile and GGUF commands")
    parser.add_argument("--config", type=Path, default=Path("configs/qlora_qwen3_4b.yaml"))
    parser.add_argument("--out-dir", type=Path, default=Path("export"))
    args = parser.parse_args()
    from scripts.train_qlora import load_config

    write_export(load_config(args.config), args.out_dir)


if __name__ == "__main__":
    main()
