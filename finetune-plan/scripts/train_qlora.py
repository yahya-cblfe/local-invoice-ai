"""QLoRA SFT for invoice JSON. `--dry-run` does not import torch or download weights."""

from __future__ import annotations

import argparse
import inspect
import json
from pathlib import Path

from scripts.eval_extraction import consistency_ok
from scripts.schema_tools import validate_invoice


def load_config(path: Path) -> dict:
    import yaml

    with path.open(encoding="utf-8") as handle:
        config = yaml.safe_load(handle)
    if not isinstance(config, dict):
        raise SystemExit(f"{path} is not a YAML mapping")
    return config


def load_jsonl(path: Path) -> list[dict]:
    rows = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def check_rows(rows: list[dict]) -> list[str]:
    problems = []
    for index, row in enumerate(rows):
        messages = row.get("messages")
        if not isinstance(messages, list) or len(messages) != 3:
            problems.append(f"row {index}: expected 3 messages")
            continue
        roles = [message.get("role") for message in messages]
        if roles != ["system", "user", "assistant"]:
            problems.append(f"row {index}: roles {roles}")
            continue
        try:
            payload = json.loads(messages[-1]["content"])
        except json.JSONDecodeError:
            problems.append(f"row {index}: assistant content is not JSON")
            continue
        errors = validate_invoice(payload)
        if errors:
            problems.append(f"row {index}: {errors[0]}")
            continue
        if not consistency_ok(payload):
            problems.append(
                f"row {index}: schema-valid JSON, but the line formula or the invoice identity does not close"
            )
    return problems


def _loss_note() -> str:
    return (
        "loss mask at train time: prompt/completion split of the rendered chat. "
        "The Spanish prompt is not in the loss."
    )


def dry_run(config: dict, train_path: Path, val_path: Path | None) -> None:
    if not train_path.exists():
        raise SystemExit(
            f"missing {train_path}. Run make generate && make split, "
            "or pass --train data/selftest/split/train.jsonl after make check."
        )
    rows = load_jsonl(train_path)
    val_rows = load_jsonl(val_path) if val_path and val_path.exists() else []
    problems = check_rows(rows + val_rows)
    characters = sum(len(message["content"]) for row in rows for message in row["messages"])
    train_cfg = config["train"]
    batch = int(train_cfg["per_device_train_batch_size"]) * int(train_cfg["gradient_accumulation_steps"])
    steps = (len(rows) + batch - 1) // batch * int(train_cfg["num_train_epochs"]) if rows else 0
    lora = config["lora"]
    limit = int(config["max_seq_length"])
    # chars/3 over-estimates Spanish tokens, so this warns before the real tokenizer drops rows.
    long_rows = sum(
        1 for row in rows if sum(len(message["content"]) for message in row["messages"]) / 3 > limit
    )
    print(f"model: {config['model_name']}")
    print(f"backend: {config.get('backend', 'unsloth')}  load_in_4bit: {config.get('load_in_4bit')}")
    print(f"max_seq_length: {config['max_seq_length']}  packing: {config.get('packing', False)}")
    print(
        f"lora r={lora['r']} alpha={lora['alpha']} dropout={lora['dropout']} "
        f"targets={','.join(lora['target_modules'])}"
    )
    print(f"train rows: {len(rows)}  val rows: {len(val_rows)}  bad rows: {len(problems)}")
    print(f"rough train tokens (chars/4): {characters / 4:.0f}  optimizer steps: {steps}")
    if long_rows:
        print(
            f"warning: {long_rows} train rows look longer than max_seq_length at chars/3. "
            "The real run drops those after tokenization."
        )
    print(f"output: {train_cfg['output_dir']}")
    print(_loss_note())
    if problems:
        print("first problems:")
        for problem in problems[:8]:
            print(" ", problem)
        raise SystemExit(1)
    print("dry-run ok. No weights were loaded.")


def _accepted(callable_, values: dict) -> dict:
    parameters = inspect.signature(callable_).parameters
    if any(parameter.kind == inspect.Parameter.VAR_KEYWORD for parameter in parameters.values()):
        return values
    return {key: value for key, value in values.items() if key in parameters}


class _RenderError(RuntimeError):
    pass


_NON_TEXT = ("visual", "vision", "audio", "mtp")


def _render(tokenizer, messages: list[dict], enable_thinking: bool, add_generation_prompt: bool) -> str:
    """Render with thinking off when the config says so.

    Qwen3.5 reads enable_thinking from chat_template_kwargs and does not honour
    a /nothink tag. Older Qwen3 templates take enable_thinking as a direct
    argument. A render that still contains <think> is an error so the caller
    drops the row instead of training on an empty reasoning block.
    """
    base = {"tokenize": False, "add_generation_prompt": add_generation_prompt}
    attempts: list[dict] = []
    if enable_thinking is False:
        attempts.append({**base, "chat_template_kwargs": {"enable_thinking": False}})
        attempts.append({**base, "enable_thinking": False})
    attempts.append(base)
    last_error: Exception | None = None
    saw_think = False
    for kwargs in attempts:
        try:
            rendered = tokenizer.apply_chat_template(messages, **kwargs)
        except TypeError as exc:
            last_error = exc
            continue
        if not isinstance(rendered, str):
            raise _RenderError("apply_chat_template did not return a string")
        if enable_thinking is False and "<think>" in rendered:
            saw_think = True
            continue
        return rendered
    if saw_think:
        raise _RenderError("chat template still emitted <think>")
    if last_error is not None:
        raise last_error
    raise _RenderError("could not render the chat")


def _prompt_completion(tokenizer, messages: list[dict], enable_thinking: bool):
    """Return (prompt, completion, full) or None when the row should be dropped.

    TRL trains on the completion only when the dataset has these two columns.
    assistant_only_loss needs {% generation %} markers that Qwen's template may
    not have, and DataCollatorForCompletionOnlyLM was removed in TRL 0.20.
    """
    try:
        prompt = _render(tokenizer, messages[:-1], enable_thinking, True)
        full = _render(tokenizer, messages, enable_thinking, False)
    except _RenderError:
        return None
    if not full.startswith(prompt) or len(full) <= len(prompt):
        return None
    return prompt, full[len(prompt):], full


def _existing_targets(model, requested: list[str]) -> list[str]:
    """Keep configured Linear leaves that exist outside the vision, audio, and MTP towers."""
    import torch.nn as nn

    leaves: set[str] = set()
    for module_name, module in model.named_modules():
        if not isinstance(module, nn.Linear):
            continue
        lowered = module_name.lower()
        if any(part in lowered for part in _NON_TEXT):
            continue
        leaves.add(module_name.rsplit(".", 1)[-1])
    found = [name for name in requested if name in leaves]
    missing = [name for name in requested if name not in leaves]
    extra = sorted(leaves - set(requested))
    print(f"LoRA targets present: {', '.join(found) if found else '(none)'}")
    if missing:
        print(f"LoRA targets not on this architecture, skipped: {', '.join(missing)}")
    if extra:
        print(f"other text Linear leaves left frozen: {', '.join(extra)}")
    if not found:
        raise SystemExit(
            "None of the configured LoRA targets exist on the text stack. "
            "Read the frozen-leaf list above and edit the YAML."
        )
    return found


def _disable_cache(model) -> None:
    """KV cache during training holds activations the checkpoint already recomputes."""
    config = getattr(model, "config", None)
    if config is None:
        return
    if hasattr(config, "use_cache"):
        config.use_cache = False
    text = getattr(config, "text_config", None)
    if text is not None and hasattr(text, "use_cache"):
        text.use_cache = False


def _freeze_non_text(model) -> int:
    """Drop LoRA that PEFT attached inside a tower we do not want to train."""
    frozen = 0
    for name, param in model.named_parameters():
        if not param.requires_grad:
            continue
        lowered = name.lower()
        if any(part in lowered for part in _NON_TEXT):
            param.requires_grad = False
            frozen += 1
    trainable = [name for name, param in model.named_parameters() if param.requires_grad]
    print(f"trainable tensors: {len(trainable)}")
    if frozen:
        print(f"froze {frozen} non-text tensors (vision, audio, or mtp)")
    if not trainable:
        raise SystemExit("LoRA attached no trainable text parameters.")
    leaked = [name for name in trainable if any(part in name.lower() for part in _NON_TEXT)]
    if leaked:
        raise SystemExit("non-text parameters are still trainable: " + ", ".join(leaked[:8]))
    return frozen


def _import_unsloth(model_name: str):
    """Qwen3.5 is a vision-language checkpoint. Unsloth loads it through FastModel.

    FastLanguageModel remains the loader for the Qwen3 primary. A failed import
    is the only reason to fall through to TRL+PEFT. A failed from_pretrained
    is not an import problem and must not load the weights twice.
    """
    names = ["FastLanguageModel"]
    if "Qwen3.5" in model_name or "Qwen3_5" in model_name:
        names = ["FastModel", "FastLanguageModel"]
    errors = []
    for name in names:
        try:
            module = __import__("unsloth", fromlist=[name])
            loader = getattr(module, name)
        except Exception as exc:
            errors.append(f"{name}: {exc}")
            continue
        print(f"unsloth loader: {name}")
        return loader
    print("Unsloth import failed (" + "; ".join(errors) + "). Falling back to TRL+PEFT.")
    return None


def train(config: dict) -> None:
    """Load the model and train. Importing this function does not import torch."""
    train_cfg = config["train"]
    max_seq = int(config["max_seq_length"])
    load_in_4bit = bool(config.get("load_in_4bit", True))
    enable_thinking = bool(config.get("chat", {}).get("enable_thinking", False))
    response_template = config.get("response_template", "<|im_start|>assistant\n")
    if load_in_4bit and "Qwen3.5" in config["model_name"]:
        raise SystemExit(
            "Refusing 4-bit QLoRA for "
            f"{config['model_name']}. Unsloth reports a higher-than-normal quantization "
            "error on Qwen3.5. Use configs/lora_qwen35_4b_bf16.yaml (bf16 LoRA)."
        )
    use_unsloth = config.get("backend", "unsloth") == "unsloth"
    model = tokenizer = None
    FastLanguageModel = _import_unsloth(config["model_name"]) if use_unsloth else None
    if FastLanguageModel is not None:
        # A failed from_pretrained is not an import problem. Do not load the weights twice.
        # Unsloth defaults to 4-bit unless load_in_16bit is set. Passing only
        # load_in_4bit=False is not enough for the Qwen3.5 ablation.
        load_kwargs = {
            "model_name": config["model_name"],
            "max_seq_length": max_seq,
            "dtype": None,
            "load_in_4bit": load_in_4bit,
            "full_finetuning": False,
        }
        if not load_in_4bit:
            load_kwargs["load_in_8bit"] = False
            load_kwargs["load_in_16bit"] = True
        load_kwargs = _accepted(FastLanguageModel.from_pretrained, load_kwargs)
        if not load_in_4bit and "load_in_16bit" not in load_kwargs:
            raise SystemExit(
                "This Unsloth build has no load_in_16bit argument. Refusing to load "
                f"{config['model_name']}: Unsloth turns 4-bit back on unless that flag is set, "
                "and 4-bit Qwen3.5 is not the ablation."
            )
        print(
            "loading "
            f"{config['model_name']} load_in_4bit={load_kwargs.get('load_in_4bit')} "
            f"load_in_16bit={load_kwargs.get('load_in_16bit', False)}"
        )
        model, tokenizer = FastLanguageModel.from_pretrained(**load_kwargs)
        targets = _existing_targets(model, list(config["lora"]["target_modules"]))
        peft_kwargs = {
            "r": int(config["lora"]["r"]),
            "target_modules": targets,
            "lora_alpha": int(config["lora"]["alpha"]),
            "lora_dropout": float(config["lora"]["dropout"]),
            "bias": "none",
            "use_gradient_checkpointing": config["lora"].get("use_gradient_checkpointing", "unsloth"),
            "random_state": int(train_cfg["seed"]),
            "use_rslora": bool(config["lora"].get("use_rslora", False)),
        }
        # Only pass these when they are real parameters. A **kwargs sink would
        # forward them into LoraConfig and crash on an unknown name.
        unsloth_params = inspect.signature(FastLanguageModel.get_peft_model).parameters
        for key, value in {
            "finetune_vision_layers": False,
            "finetune_language_layers": True,
            "finetune_attention_modules": True,
            "finetune_mlp_modules": True,
        }.items():
            parameter = unsloth_params.get(key)
            if parameter is not None and parameter.kind != inspect.Parameter.VAR_KEYWORD:
                peft_kwargs[key] = value
        model = FastLanguageModel.get_peft_model(model, **_accepted(FastLanguageModel.get_peft_model, peft_kwargs))
    if model is None:
        import torch
        from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
        from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

        tokenizer = AutoTokenizer.from_pretrained(config["model_name"])
        quant = None
        if load_in_4bit:
            compute = getattr(torch, config["bnb"]["bnb_4bit_compute_dtype"])
            quant = BitsAndBytesConfig(
                load_in_4bit=True,
                bnb_4bit_quant_type=config["bnb"]["bnb_4bit_quant_type"],
                bnb_4bit_use_double_quant=bool(config["bnb"]["bnb_4bit_use_double_quant"]),
                bnb_4bit_compute_dtype=compute,
            )
        load_kwargs = {"quantization_config": quant, "device_map": "auto"}
        try:
            model = AutoModelForCausalLM.from_pretrained(
                config["model_name"],
                dtype=torch.bfloat16,
                **load_kwargs,
            )
        except TypeError:
            model = AutoModelForCausalLM.from_pretrained(
                config["model_name"],
                torch_dtype=torch.bfloat16,
                **load_kwargs,
            )
        if load_in_4bit:
            model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=True)
        targets = _existing_targets(model, list(config["lora"]["target_modules"]))
        lora_kwargs = {
            "r": int(config["lora"]["r"]),
            "lora_alpha": int(config["lora"]["alpha"]),
            "lora_dropout": float(config["lora"]["dropout"]),
            "bias": "none",
            "task_type": "CAUSAL_LM",
            "target_modules": targets,
            "use_rslora": bool(config["lora"].get("use_rslora", False)),
        }
        lora_params = inspect.signature(LoraConfig).parameters
        exclude = lora_params.get("exclude_modules")
        if exclude is not None and exclude.kind != inspect.Parameter.VAR_KEYWORD:
            lora_kwargs["exclude_modules"] = r".*(visual|vision|audio|mtp).*"
        model = get_peft_model(model, LoraConfig(**_accepted(LoraConfig, lora_kwargs)))
        model.gradient_checkpointing_enable()
        if hasattr(model, "enable_input_require_grads"):
            model.enable_input_require_grads()
    _freeze_non_text(model)
    _disable_cache(model)

    def _keep(row: dict) -> dict | None:
        pair = _prompt_completion(tokenizer, row["messages"], enable_thinking)
        if pair is None:
            return None
        prompt, completion, full = pair
        if response_template not in full:
            return None
        length = len(tokenizer(full, add_special_tokens=False)["input_ids"])
        if length > max_seq or not completion.strip():
            return None
        return {"prompt": prompt, "completion": completion, "text": full}

    rows = load_jsonl(Path(train_cfg["dataset_train"]))
    val_path = Path(train_cfg["dataset_val"]) if train_cfg.get("dataset_val") else None
    val_rows = load_jsonl(val_path) if val_path and val_path.exists() else []
    kept = []
    dropped = 0
    for row in rows:
        item = _keep(row)
        if item is None:
            dropped += 1
            continue
        kept.append(item)
    if not kept:
        sample = ""
        if rows:
            try:
                sample = _render(tokenizer, rows[0]["messages"], enable_thinking, False)[-500:]
            except _RenderError as exc:
                sample = str(exc)
        raise SystemExit(
            "No trainable rows. The response template was missing, thinking stayed on, "
            f"or every example exceeded max_seq_length. Tail of the first render:\n{sample}"
        )
    print(f"trainable rows: {len(kept)}  dropped: {dropped}")

    from datasets import Dataset
    from trl import SFTConfig, SFTTrainer

    sft_signature = inspect.signature(SFTConfig).parameters
    # Prompt/completion is how current TRL masks the prompt. A flat "text" column
    # is language-model loss, and assistant_only_loss does not apply to it.
    # DataCollatorForCompletionOnlyLM was removed in TRL 0.20, so it is only the
    # fallback when this install has no completion_only_loss flag.
    use_prompt_completion = "completion_only_loss" in sft_signature
    if use_prompt_completion:
        train_records = [{"prompt": row["prompt"], "completion": row["completion"]} for row in kept]
    else:
        train_records = [{"text": row["text"]} for row in kept]
    val_records = []
    if val_rows:
        val_kept = [item for row in val_rows if (item := _keep(row)) is not None]
        if use_prompt_completion:
            val_records = [{"prompt": row["prompt"], "completion": row["completion"]} for row in val_kept]
        else:
            val_records = [{"text": row["text"]} for row in val_kept]
    eval_strategy = train_cfg.get("eval_strategy", "no") if val_records else "no"
    if train_cfg.get("eval_strategy", "no") != "no" and not val_records:
        print("no validation rows left after rendering; eval is off for this run")
    sft_values = {
        "output_dir": train_cfg["output_dir"],
        "num_train_epochs": train_cfg["num_train_epochs"],
        "per_device_train_batch_size": train_cfg["per_device_train_batch_size"],
        "per_device_eval_batch_size": train_cfg.get("per_device_eval_batch_size", 1),
        "gradient_accumulation_steps": train_cfg["gradient_accumulation_steps"],
        "learning_rate": train_cfg["learning_rate"],
        "lr_scheduler_type": train_cfg["lr_scheduler_type"],
        "warmup_ratio": train_cfg["warmup_ratio"],
        "weight_decay": train_cfg["weight_decay"],
        "max_grad_norm": train_cfg["max_grad_norm"],
        "optim": train_cfg["optim"],
        "logging_steps": train_cfg["logging_steps"],
        "eval_strategy": eval_strategy,
        "evaluation_strategy": eval_strategy,
        "eval_steps": train_cfg.get("eval_steps"),
        "save_strategy": train_cfg.get("save_strategy", "steps"),
        "save_steps": train_cfg.get("save_steps", 100),
        "save_total_limit": train_cfg.get("save_total_limit", 2),
        "seed": train_cfg["seed"],
        "bf16": bool(config.get("bf16", True)),
        "fp16": False,
        "report_to": train_cfg.get("report_to", "none"),
        "packing": False,
        "max_length": max_seq,
        "max_seq_length": max_seq,
        "completion_only_loss": True,
        "assistant_only_loss": False,
    }
    if not use_prompt_completion:
        sft_values["dataset_text_field"] = "text"
        sft_values.pop("completion_only_loss")
        sft_values.pop("assistant_only_loss")
    args = SFTConfig(**_accepted(SFTConfig, sft_values))
    trainer_values = {
        "model": model,
        "args": args,
        "train_dataset": Dataset.from_list(train_records),
    }
    if val_records:
        trainer_values["eval_dataset"] = Dataset.from_list(val_records)
    signature = inspect.signature(SFTTrainer).parameters
    if "processing_class" in signature:
        trainer_values["processing_class"] = tokenizer
    elif "tokenizer" in signature:
        trainer_values["tokenizer"] = tokenizer
    if not use_prompt_completion:
        try:
            from trl import DataCollatorForCompletionOnlyLM

            trainer_values["data_collator"] = DataCollatorForCompletionOnlyLM(
                response_template=response_template,
                tokenizer=tokenizer,
            )
            print("using DataCollatorForCompletionOnlyLM; this TRL has no completion_only_loss flag")
        except Exception as exc:
            print(f"completion-only collator unavailable ({exc}). Loss may include the prompt.")
    else:
        print("using prompt/completion columns; loss is on the assistant span only")
    trainer = SFTTrainer(**_accepted(SFTTrainer, trainer_values))
    trainer.train()
    output = Path(train_cfg["output_dir"])
    output.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(output)
    tokenizer.save_pretrained(output)
    print(f"saved adapter to {output}")


def main() -> None:
    parser = argparse.ArgumentParser(description="QLoRA SFT. Refuses to load a model during --dry-run.")
    parser.add_argument("--config", type=Path, default=Path("configs/qlora_qwen3_4b.yaml"))
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--train", type=Path, default=None)
    parser.add_argument("--val", type=Path, default=None)
    args = parser.parse_args()
    config = load_config(args.config)
    if args.dry_run:
        train_path = args.train or Path(config["train"]["dataset_train"])
        val_path = args.val or (Path(config["train"]["dataset_val"]) if config["train"].get("dataset_val") else None)
        dry_run(config, train_path, val_path)
        return
    if args.train:
        config["train"]["dataset_train"] = str(args.train)
    if args.val:
        config["train"]["dataset_val"] = str(args.val)
    train(config)


if __name__ == "__main__":
    main()
