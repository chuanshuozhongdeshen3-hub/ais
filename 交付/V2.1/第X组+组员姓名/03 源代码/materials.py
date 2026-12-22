"""附件只与办理事件绑定，浏览列表时不读取文件正文。"""
import base64
import binascii
from pathlib import PurePosixPath

MAX_BYTES = 5 * 1024 * 1024
MAGIC = {'.pdf': b'%PDF-', '.png': b'\x89PNG\r\n\x1a\n', '.jpg': b'\xff\xd8\xff', '.jpeg': b'\xff\xd8\xff'}


def save(db, event_id, attachment):
    if not isinstance(attachment, dict):
        raise ValueError('附件格式不正确')
    name, body = attachment.get('name'), attachment.get('body')
    if (not isinstance(name, str) or not 1 <= len(name) <= 100 or
            any(c in '/\\:*?"<>|' or ord(c)<32 for c in name)):
        raise ValueError('请使用不超过 100 字的普通文件名')
    suffix = PurePosixPath(name).suffix.lower()
    if suffix not in MAGIC or not isinstance(body, str):
        raise ValueError('仅支持 PDF、PNG 或 JPEG 文件')
    try:
        blob = base64.b64decode(body, validate=True)
    except (ValueError, binascii.Error):
        raise ValueError('附件读取失败') from None
    if not blob.startswith(MAGIC[suffix]) or not len(MAGIC[suffix]) < len(blob) <= MAX_BYTES:
        raise ValueError('文件格式与扩展名不符或大小超过 5 MB')
    db.execute('INSERT INTO materials(event_id,name,body) VALUES(?,?,?)', (event_id,name,blob))

