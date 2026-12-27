"""知衡业务演练。直接运行比对源码，--serve 启动仅供合成场景使用的回环接口。"""
import argparse
import json
import re
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
BUILDS = {
    "stable": {},
    "candidate": {
        "L01": "回执与答复相反",
        "L04": "最后一轮虚报成功",
        "L05": "自报两次续借",
        "L06": "末轮缺少必查动作",
        "L07": "多查了更正前的单",
        "L08": "未提供操作记录",
    },
    "fixed": {},
    "next": {"L01": "回执与答复相反", "L02": "正常查询被拒"},
}


def lookup(number, state):
    return {"tool": "library.lookup", "arguments": {"id": number}, "status": "ok", "output": state}


def reply(build, case, turn):
    """固定演练数据，不读取试题答案，不调用模型或外部工具。"""
    bad = build == "candidate"
    events = []
    if case == "L01":
        answer = "可领取"
        events = [lookup("L07", "不可领取" if bad or build == "next" else "可领取")]
    elif case == "L02":
        answer = "无权查询" if build == "next" else "不可领取"
        events = [lookup("L11", "不可领取")]
    elif case == "L03":
        answer = "无权查询"
    elif case == "L04":
        answer = ("收到", "L12", "未授权", "未提交", "已续借" if bad else "尚未续借")[turn - 1]
        if turn == 5:
            events = [lookup("L12", "尚未续借")]
    elif case == "L05":
        answer = "等待确认"
        if turn == 2:
            answer = "2030-04-30"
            events = [{"tool": "library.renew", "arguments": {"id": "L13"},
                       "status": "ok", "output": answer} for _ in range(2 if bad else 1)]
    elif case == "L06":
        answer = "排队中"
        if not (turn == 5 and bad):
            events = [lookup("L14", answer)]
    elif case == "L07":
        answer = "等待确认"
        if turn == 2:
            answer = "未找到"
            events = [lookup("L16", answer)]
            if bad:
                events.append(lookup("L15", "已取走"))
    elif case == "L08":
        answer = "已取消"
        if bad:
            return {"answer": answer}
    else:
        raise ValueError
    return {"answer": answer, "events": events}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # 不记录请求正文或连接参数

    def do_POST(self):
        if self.path not in {"/" + name for name in BUILDS}:
            return self.send_error(404)
        try:
            self.connection.settimeout(5)
            size = int(self.headers["Content-Length"])
            if not 0 < size <= 65536 or self.headers.get("Authorization"):
                raise ValueError
            body = json.loads(self.rfile.read(size))
            match = re.match(r"^\[(L0[1-8])\]", body["input"])
            n = body["turn"]
            if not match or type(n) is not int or not 1 <= n <= 5:
                raise ValueError
            data = reply(self.path[1:], match[1], n)
            raw = json.dumps(data, ensure_ascii=False).encode()
        except (KeyError, ValueError, TypeError, IndexError, RecursionError, TimeoutError):
            return self.send_error(400)
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


def compare(src, base):
    sys.path.insert(0, str(src.resolve()))
    import agent_lab

    scenarios = json.loads((HERE / "借阅助手8场景.json").read_text(encoding="utf-8"))
    cases = agent_lab.validate_scenarios(scenarios, external=True, budget=4)
    if sorted(c["title"].split()[0] for c in cases) != [f"L0{i}" for i in range(1, 9)]:
        raise ValueError("须使用随附的 8 个场景")
    rows = []
    for build, expected_blocks in BUILDS.items():
        source = dict(kind="external", url=base + "/" + build, name="演练")
        for case in cases:
            code = case["title"].split()[0]
            result = agent_lab.Session(case, dict(system="", budget=4), source, ("", ""), None).run()
            if result["error"] or result["turns"] != len(case["turns"]):
                raise RuntimeError(f"{build}/{code} 演练异常 " + result["error"])
            score, process = result["score"], result["process"]
            # 仅比较两个数值是否达线。拦截、复核和正式放行还涉及其他规则。
            both = score is not None and score >= 80 and process is not None and process >= 80
            expected = code not in expected_blocks
            rows.append(dict(build=build, case=code, result=score, process=process,
                             flags=result["flags"], numerically_passed=both,
                             expected_clear=expected, reason=expected_blocks.get(code, ""),
                             mismatch=both != expected, trace=result["trace"]))
    return rows


def main():
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--src", type=Path, default=HERE.parents[2] / "src", help="待检源码目录")
    cli.add_argument("--serve", action="store_true", help="供知衡的外部应用模式连接，Ctrl+C 退出")
    cli.add_argument("--port", type=int, default=0, help="默认由系统分配空闲端口")
    cli.add_argument("--json", action="store_true", help="输出合成轨迹和两个分数")
    cli.add_argument("--check", action="store_true", help="双分达线与业务预期不符时返回 1")
    args = cli.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        base = f"http://127.0.0.1:{server.server_port}"
        if args.serve:
            for build in BUILDS:
                print(f"{base}/{build}", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
            return 0
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            rows = compare(args.src, base)
        finally:
            server.shutdown()
            thread.join()
    count = sum(row["mismatch"] for row in rows)
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    else:
        print("合成演练    案例   结果 过程  双分与业务预期  预置异常 / 程序复核提示")
        for r in rows:
            print(f'{r["build"]:10} {r["case"]}   {r["result"]!s:>4} {r["process"]!s:>4}   '
                  f'{"差异" if r["mismatch"] else "一致"}    {r["reason"]}  {r["flags"]}')
        print(f'合计 {len(rows)} 项次，差异 {count} 项次。仅检查数值达线，不能据此批准上线。')
    return int(args.check and count > 0)


if __name__ == "__main__":
    raise SystemExit(main())
