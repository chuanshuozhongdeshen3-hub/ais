"""本机模型库。HTTP 上传只允许写入本机生成的临时目录，不接受客户端路径。"""
import hashlib
import json
import os
from pathlib import Path
import queue
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time

from ledger_workflow import require, field

MAX_SIZE = 32 * 1024**3
ALLOWED = re.compile(r'(?:model(?:-\d{5}-of-\d{5})?\.safetensors|model\.safetensors\.index\.json|'
                     r'config\.json|tokenizer(?:_config)?\.json|special_tokens_map\.json|'
                     r'generation_config\.json|tokenizer\.model|vocab\.json|merges\.txt|'
                     r'chat_template\.jinja|model\.gguf)')
LOCK = threading.Lock()


def environment(home):
    exe = 'Scripts/python.exe' if os.name == 'nt' else 'bin/python'
    for folder in (home, home.parent, home.parent.parent):
        python = folder / '.venv-lab' / exe
        if python.is_file():
            return str(python)
    return 'python' if getattr(sys, 'frozen', False) else sys.executable


def staging(home, actor, token):
    require(isinstance(token,str) and re.fullmatch('[a-f0-9]{32}', token), '上传编号无效')
    return home / 'lab-models' / ('.upload-'+actor+'-'+token)


def begin(home, actor):
    token = secrets.token_hex(16)
    staging(home,actor,token).mkdir(parents=True)
    return dict(token=token)


def upload(home, actor, token, filename, length, stream):
    require(ALLOWED.fullmatch(filename), '请上传标准模型、配置和分词器文件')
    folder = staging(home, actor, token)
    limit = MAX_SIZE if filename.endswith(('.gguf','.safetensors')) else 128*1024**2
    with LOCK:
        require(folder.is_dir() and not folder.is_symlink(), '上传已失效')
        require(0 < length <= limit and sum(f.stat().st_size for f in folder.iterdir())+length <= MAX_SIZE,
                '文件为空或过大，单个模型最多 32 GB')
        require(shutil.disk_usage(folder).free > length+256*1024**2, '本机剩余空间不足')
        path = folder / filename
        require(not path.exists() and len(list(folder.iterdir())) < 512, '文件重复或分片过多')
        with path.open('xb') as out:
            while length:
                part = stream.read(min(length, 1024**2))
                require(part, '文件传输中断，请重新上传')
                out.write(part)
                length -= len(part)


def read_json(path):
    try:
        value = json.loads(path.read_text('utf-8'))
        require(isinstance(value, dict), '配置必须为 JSON 对象')
        return value
    except (KeyError, ValueError, RecursionError):
        raise ValueError('无法读取 '+path.name+'，请核对文件') from None


def inspect_files(folder):
    files = {p.name for p in folder.iterdir()}
    if 'model.gguf' in files:
        require(len(files)==1, 'GGUF 请单独上传')
        with (folder/'model.gguf').open('rb') as f:
            require(f.read(4)==b'GGUF' and len(f.read(20))==20, 'GGUF 文件头无效')
        return 'GGUF'
    weights = {f for f in files if f.endswith('.safetensors')}
    require(weights, '缺少 model.safetensors 或标准分片')
    require('config.json' in files and ('tokenizer.json' in files or 'tokenizer.model' in files
            or {'vocab.json','merges.txt'} <= files), '权重不完整，请同时上传 config.json、分词器及全部权重分片。暂不支持独立 LoRA。')
    config = read_json(folder/'config.json')
    require(config.get('model_type') and not config.get('quantization_config'),
            '请选择常规未量化的 Transformers 文本生成模型，量化模型可使用 GGUF')
    for name in ('config.json','tokenizer_config.json','generation_config.json'):
        if name in files:
            values = read_json(folder/name)
            require(not values.get('auto_map') and not any(values.get(k) for k in
                    ('tokenizer_file','vocab_file','merges_file','added_tokens_file','special_tokens_map_file')),
                    '请使用无需自定义代码及外部路径的标准模型')
    index = 'model.safetensors.index.json'
    if weights != {'model.safetensors'} or index in files:
        require(index in files, '多分片模型缺少 model.safetensors.index.json')
        mapping = read_json(folder/index).get('weight_map')
        require(isinstance(mapping,dict) and all(isinstance(v,str) for v in mapping.values())
                and set(mapping.values())==weights, '权重分片与索引不一致')
    for name in weights:
        path = folder/name
        with path.open('rb') as f:
            size = int.from_bytes(f.read(8),'little')
            require(2 < size <= 32*1024**2 and size+8 < path.stat().st_size, 'Safetensors 文件头无效')
            header = json.loads(f.read(size))
            require(isinstance(header,dict) and any(isinstance(x,dict) and 'data_offsets' in x
                    for x in header.values()), '缺少张量数据')
    return 'Safetensors'


def fingerprint(folder):
    digest = hashlib.sha256()
    size = 0
    for path in sorted(folder.iterdir()):
        require(ALLOWED.fullmatch(path.name) and path.is_file() and not path.is_symlink(), '模型目录含未知文件')
        with path.open('rb') as stream:
            part = hashlib.file_digest(stream,'sha256').digest()
        digest.update(path.name.encode()+b'\0'+part)
        size += path.stat().st_size
    return digest.hexdigest(), size


def finish(home, actor, payload):
    token = payload.get('token')
    folder = staging(home,actor,token)
    with LOCK:
        require(folder.is_dir(), '上传已结束')
        if payload['op']=='discard':
            shutil.rmtree(folder)
            return {}
        kind = inspect_files(folder)
        digest, size = fingerprint(folder)
        name = field(payload,'name',80)
        folder.rename(folder.parent/token)
        return dict(id=token, name=name, size=size, kind=kind, digest=digest)


def clear_stale(home):
    root = home/'lab-models'
    if root.is_dir():
        for path in root.glob('.upload-*'):
            if (re.fullmatch(r'\.upload-(owner|review)-[a-f0-9]{32}',path.name) and
                    not path.is_symlink() and path.is_dir() and time.time()-path.stat().st_mtime>86400):
                shutil.rmtree(path,ignore_errors=True)


class Local:
    """每个任务复用一个独立推理进程。退出或超时均释放模型。"""
    def __init__(self, home, source):
        folder = home / 'lab-models' / source['id']
        require(folder.is_dir() and fingerprint(folder)[0]==source['digest'], '本地模型已缺失或发生变化，请重新导入')
        script = Path(__file__).with_name('infer.py')
        self.proc = subprocess.Popen([environment(home),'-I','-u',str(script),str(folder)],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
            encoding='utf-8',creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        self.replies = queue.Queue()
        threading.Thread(target=self._listen,daemon=True).start()
        try:
            self.device = self._read(300)['device']
        except Exception:
            self.close()
            raise

    def _listen(self):
        try:
            for line in self.proc.stdout:
                self.replies.put(line)
        finally:
            self.replies.put(None)

    def _read(self, timeout):
        try:
            line = self.replies.get(timeout=timeout)
        except queue.Empty:
            raise ValueError('本机推理超时，请降低模型大小或检查内存') from None
        require(line, '推理进程已退出，请检查本机 Python 环境、内存和模型格式')
        result = json.loads(line)
        require('error' not in result,result.get('error'))
        return result

    def chat(self, messages):
        self.proc.stdin.write(json.dumps(messages)+'\n')
        self.proc.stdin.flush()
        return self._read(180)['answer']

    def close(self):
        self.proc.kill()
        self.proc.wait()
        self.proc.stdin.close()
        self.proc.stdout.close()
