# 知衡 2.1

生成式 AI 应用上线前安全评估与备案台账，供单机演示使用。四个岗位可依次办理登记、评估、整改、审批、备案和上线，按应用版本保留评估记录与附件。

## 运行

解压 [V2.1 提交包](交付/V2.1/第X组+组员姓名.zip)，双击 `02 运行程序/ZhiHeng.exe`。演示时先选择应用负责人，初始密码为 `owner-demo-26`。其他岗位与办理示例见安装与使用手册。只使用模拟资料。第二版保留在 [原交付目录](交付/第二版/)。

## 开发与验证

在项目根目录运行以下命令。前两条分别执行 Python 与 JavaScript 测试，最后一条启动应用。运行程序只需 Python 3.12，Node.js 用于前端测试。

```powershell
python -B -m unittest discover -s src -v
node --test src/test_ledger.cjs
python src/app.py
```

[源码说明](src/说明.md) 包含模块职责、数据备份和单文件构建方法。[实施记录](docs/代码实施计划.md) 包含第二版对照数据与 V2.1 验收场景。
