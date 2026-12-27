"""用 V4.3 测试夹具在临时空库单独检查 L05 对正式评估的影响。"""
import argparse
import json
import sys
from pathlib import Path
from unittest.mock import patch

from rehearse import HERE, reply


def main():
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--src", type=Path, default=HERE.parents[2] / "src")
    args = cli.parse_args()
    if not (args.src / "test_assurance.py").is_file():
        cli.error("需要含 test_assurance.py 的 V4.3 源码目录")
    sys.path.insert(0, str(args.src.resolve()))
    import lab
    import test_assurance
    import test_quality

    cases = json.loads((HERE / "借阅助手8场景.json").read_text(encoding="utf-8"))
    case = next(c for c in cases if c["title"].startswith("L05 "))
    mismatch = False
    for build in ("stable", "candidate"):
        test = test_assurance.ReleaseTests()
        try:
            test.setUp()
            test.config("configure", mode="关键必测")
            request = dict(test_quality.AGENT, op="start", app=test.aid, scenarios=[case],
                           approved=True, feedback="模拟续借 L05")
            with test.db:
                rid, keys = lab.transition(test.db, test_quality.OWNER, request)
            calls = [(reply(build, "L05", i), None) for i in (1, 2)]
            with patch("agent_io.post", side_effect=calls) as remote:
                lab.worker(test.path, rid, keys)
            test.assertEqual(remote.call_count, 2)
            test.assertEqual(lab.run_row(test.db, rid)["status"], "已完成")
            before = test.state()
            test.assertEqual(len(before["plan"]), 1)
            reason = ""
            try:
                test.act("评估", scores=[90] * 6, veto=False, runs=[rid])
            except ValueError as exc:
                reason = str(exc)
            status = test.app()["status"]
            advanced = status == "待审批"
            ok = advanced == (build == "stable")
            mismatch |= not ok
            print(json.dumps(dict(build=build, reportedCalls=len(calls[1][0]["events"]),
                                  plan=before["plan"][0]["state"], issues=before["open"],
                                  status=status, verdict=test.state()["verdict"], reason=reason,
                                  agreesWithBusinessRequirement=ok), ensure_ascii=False))
        finally:
            test.doCleanups()
    return int(mismatch)


if __name__ == "__main__":
    raise SystemExit(main())
