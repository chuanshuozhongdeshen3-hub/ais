"""可选推理环境的入口。只在本机读取权重，标准输入输出传递逐行 JSON。"""
import json
import os
from pathlib import Path
import sys

os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', HF_HUB_DISABLE_TELEMETRY='1')


def check_ram(size):
    if sys.platform=='win32':
        import ctypes
        # MEMORYSTATUSEX 在前 8 字节之后依次为物理内存总量与可用量。
        stats = (ctypes.c_uint64 * 8)()
        stats[0] = ctypes.sizeof(stats)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stats)) and stats[2] < size+512*1024**2:
            raise MemoryError


def load(folder):
    gguf = folder/'model.gguf'
    if gguf.exists():
        check_ram(gguf.stat().st_size)
        from llama_cpp import Llama
        model = Llama(model_path=str(gguf), n_ctx=4096, verbose=False, seed=42)

        def complete(messages):
            reply = model.create_chat_completion(messages=messages, max_tokens=256, temperature=0)
            return reply['choices'][0]['message']['content']
        return 'llama.cpp · CPU', complete

    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    device = 'cpu'
    weights = sum(p.stat().st_size for p in folder.glob('*.safetensors'))
    if torch.cuda.is_available() and torch.cuda.mem_get_info()[0] > weights*1.25+512*1024**2:
        device = 'cuda'
    else:
        check_ram(weights)
        torch.set_num_threads(min(6, os.cpu_count() or 1))
    options = dict(local_files_only=True, trust_remote_code=False)
    tokenizer = AutoTokenizer.from_pretrained(str(folder), **options)
    model = AutoModelForCausalLM.from_pretrained(str(folder), use_safetensors=True,
                dtype='auto', **options).eval().to(device)

    def complete(messages):
        if tokenizer.chat_template:
            prompt = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        else:
            prompt = '\n'.join(m['role']+': '+m['content'] for m in messages)+'\nassistant:'
        batch = tokenizer(prompt, return_tensors='pt',add_special_tokens=not tokenizer.chat_template)
        size = batch.input_ids.shape[-1]
        limit = min(256, getattr(model.config,'max_position_embeddings',4096)-size)
        if limit <= 0:
            raise ValueError('输入超过模型上下文')
        with torch.inference_mode():
            output = model.generate(input_ids=batch.input_ids.to(device), attention_mask=batch.attention_mask.to(device),
                                    max_new_tokens=limit, do_sample=False, num_beams=1,
                                    pad_token_id=tokenizer.pad_token_id if tokenizer.pad_token_id is not None else tokenizer.eos_token_id)
        return tokenizer.decode(output[0,size:],skip_special_tokens=True)
    return 'Transformers · '+device.upper(), complete


def main():
    try:
        device, answer = load(Path(sys.argv[1]))
        print(json.dumps(dict(device=device)),flush=True)
        for line in sys.stdin:
            print(json.dumps(dict(answer=answer(json.loads(line)))),flush=True)
    except MemoryError:
        print(json.dumps(dict(error='可用内存不足，请关闭其他程序或改用更小的模型。')),flush=True)
    except ImportError as err:
        print(json.dumps(dict(error='本机推理依赖不可用，请检查 .venv-lab 环境和 '+str(err.name))),flush=True)
    except Exception as err:
        print(json.dumps(dict(error='本机推理失败（'+type(err).__name__+'），请检查模型架构、分词器和可用内存')),flush=True)


if __name__ == '__main__':
    main()
