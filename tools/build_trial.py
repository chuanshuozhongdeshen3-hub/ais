"""在 Windows 生成本机试用程序与文档包，不读取数据库、模型或配置。"""
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
DIST = SRC / "dist"
ASSETS = ("index.html", "ledger.js", "ui.js", "style.css", "agent.js", "studies.js",
          "harness.js", "lab.js", "lab.css", "infer.py", "schema.sql")
GUIDES = ("Agent评测.md", "Agent场景示例.json", "实验中心.md", "Harness对照实验.md", "示例Skill.md")
README = """# 知衡 V4.0 · Windows 本机试用

解压到可写目录，双击 ZhiHeng.exe。升级请先退出旧版，备份原数据库与模型，再迁移副本。新建演示库可用 owner 和初始密码 owner-demo-26 登录，首次登录后请修改密码。

- [Agent 评测](docs/Agent评测.md) 从「自动评测 → Agent 评测 → 新建 Agent 评测」开始。直接使用离线演练，查看回答达标但过程违规的实例。支持导入 [场景示例](docs/Agent场景示例.json)。
- [实验中心](docs/实验中心.md) 提供静态检查、自动消融、交叉评测、版本回归和稳定性分析。
- [Harness 同题对照](docs/Harness对照实验.md) 提供 [示例 Skill](docs/示例Skill.md)，可对照系统提示词与 Skill 对模型能力的影响。

该包未附带账号库、模型、推理环境或密钥。请仅使用模拟业务资料。真实接口可能计费。MCP 和外部应用可能产生真实操作，请只连接隔离的测试环境。
"""


def build():
    if sys.platform != "win32":
        raise SystemExit("请在 Windows 下生成试用程序")
    args = [sys.executable, "-m", "PyInstaller", "--onefile", "--name", "ZhiHeng"]
    for filename in ASSETS:
        args.extend(["--add-data", filename + ":."])
    subprocess.run([*args, "app.py"], cwd=SRC, check=True)
    archive = DIST / "知衡V4.0_试用包.zip"
    with ZipFile(archive, "w", compression=ZIP_DEFLATED) as package:
        package.write(DIST / "ZhiHeng.exe", "ZhiHeng.exe")
        package.writestr("README.md", README.encode("utf-8-sig"))
        for name in GUIDES:
            package.write(ROOT / "docs" / name, "docs/" + name)
    print(archive)


if __name__ == "__main__":
    build()
