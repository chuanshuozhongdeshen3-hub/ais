"""本机演示账号。服务端维护登录状态，业务请求不接受客户端指定的岗位。"""
from hashlib import pbkdf2_hmac, sha256
from hmac import compare_digest
from secrets import token_bytes, token_urlsafe
from time import time

NAMES = ('owner', 'review', 'approve', 'filing')
MAX_AGE = 8 * 3600


def digest(password, salt):
    return pbkdf2_hmac('sha256', password.encode('utf-8'), salt, 600000)


def valid(value):
    return isinstance(value, str) and 10 <= len(value) <= 128 and bool(value.strip())


def init_users(db, roles):
    if db.execute('SELECT 1 FROM accounts LIMIT 1').fetchone():
        return
    for name, role in zip(NAMES, roles):
        salt = token_bytes(16)
        db.execute('INSERT INTO accounts VALUES(?,?,?,?)',
                   (name, role, salt, digest(name + '-demo-26', salt)))


def token_key(token):
    return sha256(token.encode()).digest()


def verify(db, name, password):
    if not isinstance(name, str) or not valid(password):
        return False
    user = db.execute('SELECT * FROM accounts WHERE name=?', (name,)).fetchone()
    return user and compare_digest(user['verifier'], digest(password, user['salt']))


def login(db, name, password, old_token=''):
    if not verify(db, name, password):
        raise ValueError('账号或密码不正确')
    token = token_urlsafe(32)
    db.execute('DELETE FROM sessions WHERE expires<=? OR token=?', (time(), token_key(old_token)))
    db.execute('INSERT INTO sessions VALUES(?,?,?)', (token_key(token), name, int(time())+MAX_AGE))
    return token


def current(db, token):
    row = db.execute('''SELECT a.name,a.role FROM sessions s JOIN accounts a ON s.account=a.name
                        WHERE s.token=? AND s.expires>?''', (token_key(token), time())).fetchone()
    return dict(row) if row else None


def logout(db, token):
    db.execute('DELETE FROM sessions WHERE token=?', (token_key(token),))


def change_password(db, name, current_password, new_password):
    if not verify(db, name, current_password):
        raise ValueError('原密码不正确')
    if not valid(new_password) or new_password == current_password:
        raise ValueError('新密码需为 10 至 128 位，且不能与原密码相同')
    salt = token_bytes(16)
    db.execute('UPDATE accounts SET salt=?,verifier=? WHERE name=?',
               (salt, digest(new_password, salt), name))
    db.execute('DELETE FROM sessions WHERE account=?', (name,))

