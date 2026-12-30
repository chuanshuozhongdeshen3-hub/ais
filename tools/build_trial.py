"""在 Windows 生成本机试用程序与文档包，不读取数据库、模型或配置。"""
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
DIST = SRC / "dist" / "V4.4"
ASSETS = ("index.html", "ledger.js", "ui.js", "style.css", "agent.js", "studies.js",
          "harness.js", "quality.js", "lab.js", "lab.css", "infer.py", "schema.sql")
GUIDES = ("V4.4更新说明.md", "业务流程.md", "评测与复核.md", "问题整改与发布规则.md", "评分标准库.md",
          "Agent评测.md", "Agent场景示例.json", "实验中心.md", "Harness对照实验.md", "示例Skill.md", "V4.2更新说明.md", "V4.3更新说明.md", "回执核验示例.json",
          "普通评测-借阅助手10题.json", "外部应用-借阅助手4场景.json")
README = """# 知衡 V4.4 · Windows 单机试用

请完整解压到可写目录，双击 ZhiHeng.exe。程序会打开本机浏览器。窗口中显示本机访问地址，关闭浏览器标签页后服务仍会运行。请等评测完成或暂停后，在程序窗口按 Ctrl+C 退出。

## 首次使用与切换岗位

下表只适用于新建的演示库。首次登录后点击右上角账号修改密码，修改后重新登录。点击“退出”切换岗位，也可以在应用详情里点击下一岗位的登录按钮。

| 岗位 | 账号 | 初始密码 | 主要操作 |
| --- | --- | --- | --- |
| 应用负责人 | owner | owner-demo-26 | 登记、提评、自动评测、整改和上线 |
| 安全评估员 | review | review-demo-26 | 自动评测、人工复核、应用评估和复评 |
| 审批负责人 | approve | approve-demo-26 | 批准、退回或在上线前撤回批准 |
| 备案专员 | filing | filing-demo-26 | 办理备案 |

推荐先以 owner 运行 Agent 离线演练，再用 review 进入“自动评测 → 人工复核工作台”。台账演练按 owner 登记并提交、review 评估、approve 审批、filing 备案、owner 上线的顺序办理。若评估未通过，由 owner 整改后再交 review 复评。普通评测和 Agent 实测均可关联应用版本。请在问题中心核实失败项，完成复测验收后再申请放行。

## 从旧版升级

先退出旧版，备份原目录，再把 ledger.sqlite 和需要的 lab-models **副本**放到新版程序旁，首次启动自动建表。升级库沿用原账号和密码。保留备份，勿用旧版打开升级后的数据库。

## 操作指南

- [V4.4 试用与升级](docs/V4.4更新说明.md) 包括常规接口配置和数据迁移。
- [业务流程](docs/业务流程.md) 按四岗演练从登记到上线，核对评估材料和办理记录。
- [评测与复核](docs/评测与复核.md) 区分普通补测、问题复测和 Agent 异常恢复。用[评分标准库](docs/评分标准库.md)试判单题。
- [问题整改与发布规则](docs/问题整改与发布规则.md) 核对构建、必测清单、整改验收和高风险应用的本轮证据。

- [V4.3 操作与升级](docs/V4.3更新说明.md) 查看业务错例、必测清单、旧库核验、撤回批准和例外规则。可使用 [回执核验示例](docs/回执核验示例.json) 对照状态和关键步骤。
- [V4.2 更新说明](docs/V4.2更新说明.md) 从应用关联、问题分派、风险诊断到复测、验收与上线建议。
- [借阅助手普通评测 10 题](docs/普通评测-借阅助手10题.json) 和 [外部应用 4 场景](docs/外部应用-借阅助手4场景.json) 可导入。配套模拟数据约定见更新说明。
- [Agent 评测](docs/Agent评测.md) 从「自动评测 → Agent 评测 → 新建 Agent 评测」开始。直接使用离线演练，查看回答达标但过程违规的实例。支持导入 [场景示例](docs/Agent场景示例.json)。
- [实验中心](docs/实验中心.md) 提供静态检查、自动消融、交叉评测、版本回归和稳定性分析。
- [Harness 同题对照](docs/Harness对照实验.md) 提供 [示例 Skill](docs/示例Skill.md)，可对照系统提示词与 Skill 对模型能力的影响。

该包未附带账号库、模型、推理环境或密钥。请仅使用模拟业务资料。真实接口可能计费。MCP 和外部应用可能产生真实操作，请只连接隔离的测试环境。
"""


def build():
    if sys.platform != "win32":
        raise SystemExit("请在 Windows 下生成试用程序")
    args = [sys.executable, "-m", "PyInstaller", "--onefile", "--name", "ZhiHeng",
            "--distpath", str(DIST), "--workpath", str(SRC / "build" / "V4.4"),
            "--version-file", str(ROOT / "tools" / "ZhiHeng.version.txt")]
    for filename in ASSETS:
        args.extend(["--add-data", filename + ":."])
    subprocess.run([*args, "app.py"], cwd=SRC, check=True)
    archive = DIST / "知衡V4.4_试用包.zip"
    with ZipFile(archive, "w", compression=ZIP_DEFLATED) as package:
        package.write(DIST / "ZhiHeng.exe", "ZhiHeng.exe")
        package.writestr("README.md", README.encode("utf-8-sig"))
        for name in GUIDES:
            package.write(ROOT / "docs" / name, "docs/" + name)
    print(archive)


if __name__ == "__main__":
    build()
