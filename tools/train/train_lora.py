"""Train a LoRA adapter for the hero advisor with Unsloth (runs in WSL on the GPU), then check it.

    /root/dos2-train/bin/python tools/train/train_lora.py DATA_DIR OUT_DIR [--model unsloth/gemma-3-12b-it]
        [--max-steps N] [--epochs 1] [--seq 4096] [--eval 40] [--page PAGE.html]

DATA_DIR holds train.jsonl / test.jsonl / test_refs.jsonl from make_dataset.py (chat examples: system, user,
assistant). Only the assistant turns are learned (train_on_responses_only). The 4-bit base model, LoRA on
attention and MLP, gradient checkpointing offloaded to RAM, so a 12B model may fit an 8 GB card.

PAGE (default OUT_DIR/train.html) shows progress: steps, time left, the loss curve, then the check of the
trained model on the first --eval test questions, scored like eval_local.py. The adapter is saved to
OUT_DIR/adapter (safetensors), the answers to OUT_DIR/eval.jsonl.
"""
from __future__ import annotations

import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import dashboard  # noqa: E402


def arg(key: str, default):
    if key in sys.argv:
        return type(default)(sys.argv[sys.argv.index(key) + 1])
    return default


def main() -> None:
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    data, out = sys.argv[1], sys.argv[2]
    model_name = arg("--model", "unsloth/gemma-3-12b-it")
    max_steps, epochs, seq, n_eval = arg("--max-steps", -1), arg("--epochs", 1), arg("--seq", 4096), arg("--eval", 40)
    page = arg("--page", os.path.join(out, "train.html"))
    os.makedirs(out, exist_ok=True)
    state = {"title": f"Обучение советника: {model_name.split('/')[-1]}", "done": 0, "total": 1,
             "started": time.time(), "loss": [], "rows": [],
             "subtitle": "Загружаю модель…", "notes": []}
    dashboard.write(page, state)

    from unsloth import FastModel  # first: Unsloth patches transformers on import
    from unsloth.chat_templates import get_chat_template, train_on_responses_only
    import torch
    from datasets import load_dataset
    from transformers import TrainerCallback
    from trl import SFTConfig, SFTTrainer

    # --offload: decoder layers the GPU can't hold stay in RAM and stream in during training (slower)
    extra = {"offload_layers": "auto"} if "--offload" in sys.argv else {}
    model, tokenizer = FastModel.from_pretrained(model_name=model_name, max_seq_length=seq, load_in_4bit=True,
                                                 full_finetuning=False, **extra)
    model = FastModel.get_peft_model(model, finetune_vision_layers=False, finetune_language_layers=True,
                                     finetune_attention_modules=True, finetune_mlp_modules=True,
                                     r=16, lora_alpha=16, lora_dropout=0, bias="none", random_state=3407,
                                     use_gradient_checkpointing="unsloth")
    tokenizer = get_chat_template(tokenizer, chat_template="gemma-3")

    ds = load_dataset("json", data_files=os.path.join(data, "train.jsonl"), split="train")

    def fmt(batch):
        return {"text": [tokenizer.apply_chat_template(m, tokenize=False).removeprefix("<bos>")
                         for m in batch["messages"]]}
    ds = ds.map(fmt, batched=True, remove_columns=ds.column_names)
    before = len(ds)
    ds = ds.filter(lambda x: len(tokenizer(x["text"])["input_ids"]) <= seq)   # never cut an answer off
    state["notes"].append(f"Примеров: {len(ds)} (длиннее {seq} токенов отброшено: {before - len(ds)}). "
                          f"Видеопамять после загрузки: {torch.cuda.memory_reserved() / 2**30:.1f} ГБ.")

    batch, accum = 1, 8
    steps = max_steps if max_steps > 0 else (len(ds) * epochs + batch * accum - 1) // (batch * accum)
    state.update(total=steps, subtitle=f"{len(ds)} примеров, {steps} шагов по {batch * accum} примеров, "
                                       f"LoRA r=16, длина до {seq} токенов")
    dashboard.write(page, state)

    class Progress(TrainerCallback):
        def on_log(self, args, st, control, logs=None, **kw):
            if logs and "loss" in logs:
                state["loss"].append((st.global_step, float(logs["loss"])))
            state["done"] = st.global_step
            state["notes"][1:] = [f"Видеопамять занята до {torch.cuda.max_memory_reserved() / 2**30:.1f} ГБ."]
            dashboard.write(page, state)

    trainer = SFTTrainer(
        model=model, processing_class=tokenizer, train_dataset=ds,
        args=SFTConfig(dataset_text_field="text", per_device_train_batch_size=batch,
                       gradient_accumulation_steps=accum, warmup_steps=min(10, max(1, steps // 10)),
                       num_train_epochs=epochs, max_steps=steps, learning_rate=2e-4, logging_steps=1,
                       optim="adamw_8bit", weight_decay=0.01, lr_scheduler_type="linear", seed=3407,
                       report_to="none", output_dir=os.path.join(out, "checkpoints"), save_steps=50,
                       save_total_limit=2, max_length=seq),
        callbacks=[Progress()],
    )
    trainer = train_on_responses_only(trainer, instruction_part="<start_of_turn>user\n",
                                      response_part="<start_of_turn>model\n")
    trainer.train()
    model.save_pretrained(os.path.join(out, "adapter"))
    tokenizer.save_pretrained(os.path.join(out, "adapter"))
    state["notes"].append(f"Насадка сохранена: {os.path.join(out, 'adapter')}.")

    if n_eval > 0:
        evaluate(model, tokenizer, data, out, n_eval, state, page)
    state["finished"] = True
    dashboard.write(page, state)


def evaluate(model, tokenizer, data, out, n, state, page) -> None:
    """The trained model on the held-out questions, scored against the reference facts."""
    from unsloth import FastModel
    from reference_answers import Reference, score
    FastModel.for_inference(model)
    with open(os.path.join(data, "test.jsonl"), encoding="utf-8") as f:
        rows = [json.loads(x) for x in f][:n]
    with open(os.path.join(data, "test_refs.jsonl"), encoding="utf-8") as f:
        refs = [json.loads(x) for x in f][:n]
    state.update(title=state["title"] + " · проверка", done=0, total=len(rows), started=time.time(),
                 subtitle=f"Обучение закончено. Проверка на {len(rows)} вопросах героям, которых модель не видела.")
    with open(os.path.join(out, "eval.jsonl"), "w", encoding="utf-8") as sink:
        for i, (row, ref) in enumerate(zip(rows, refs)):
            t = time.time()
            ids = tokenizer.apply_chat_template(row["messages"][:2], add_generation_prompt=True,
                                                return_tensors="pt", return_dict=True).to("cuda")
            gen = model.generate(**ids, max_new_tokens=400, temperature=0.3, do_sample=True)
            text = tokenizer.decode(gen[0][ids["input_ids"].shape[1]:], skip_special_tokens=True).strip()
            sc = score(Reference(ref["reference"], ref["facts"], ref["avoid"]), text)
            dt = time.time() - t
            sink.write(json.dumps({**ref, "answer": text, "score": sc, "seconds": round(dt, 1)},
                                  ensure_ascii=False) + "\n")
            state["done"] = i + 1
            state["rows"].append({"hero": ref["hero"], "question": ref["question"], "score": sc, "seconds": dt,
                                  "answer": text, "reference": ref["reference"]})
            dashboard.write(page, state)


if __name__ == "__main__":
    main()
