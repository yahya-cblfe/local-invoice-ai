# CPU targets only, except `train`, which refuses to start.
# Uses the local data venv when it exists.

PYTHON := $(shell test -x .venv/bin/python && echo .venv/bin/python || echo python3)

.PHONY: check sample generate split train-dry train-dry-ablation eval-self export train

check:
	$(PYTHON) -m py_compile scripts/*.py
	$(PYTHON) -m scripts.self_test

sample:
	$(PYTHON) -m scripts.generate_invoices --n 8 --seed 7 --out data/sample.jsonl --issuers-per-language 6

generate:
	$(PYTHON) -m scripts.generate_invoices --n 12000 --seed 7 --out data/raw.jsonl --issuers-per-language 80 --pdf-dir data/pdf --pdf-every 50

split:
	$(PYTHON) -m scripts.split_dedupe --in data/raw.jsonl --out-dir data --seed 7

train-dry:
	$(PYTHON) -m scripts.train_qlora --config configs/qlora_qwen3_4b.yaml --dry-run

train-dry-ablation:
	$(PYTHON) -m scripts.train_qlora --config configs/lora_qwen35_4b_bf16.yaml --dry-run

eval-self:
	$(PYTHON) -m scripts.eval_extraction --gold data/test.jsonl --self-check --out reports/gold_self_check.json

export:
	$(PYTHON) -m scripts.export_gguf --config configs/qlora_qwen3_4b.yaml --out-dir export

# Does not load a model. The real command is printed and the target fails closed.
train:
	@echo "make train does not start training and does not touch the GPU."
	@echo "When the card is free, from the training venv:"
	@echo "  .venv-train/bin/python -m scripts.train_qlora --config configs/qlora_qwen3_4b.yaml"
	@exit 2
