# 知衡 V4.4 Windows 单文件程序

[下载 ZhiHeng.exe](https://github.com/chuanshuozhongdeshen3-hub/ais/raw/refs/heads/main/docs/课程交付/V4.4/运行程序/ZhiHeng.exe) · [安装与使用手册](../安装与帮助/安装与使用手册.pdf) · [返回课程交付目录](../)

本版适用于 Windows x64，文件版本 4.4.0.0，大小 10,959,919 字节。程序未做数字签名。下载后可在文件所在目录打开 PowerShell，执行以下命令并与 [SHA256SUMS.txt](SHA256SUMS.txt) 对比。

```powershell
Get-FileHash -LiteralPath .\ZhiHeng.exe -Algorithm SHA256
```

## 首次启动

1. 将程序放到单独的可写目录，双击运行。首次启动在同一目录创建演示库 `ledger.sqlite`。浏览器未自动打开时，请复制程序窗口显示的本机地址访问。
2. 使用应用负责人 `owner` 和新库初始密码 `owner-demo-26` 登录。点击右上角账号修改密码并重新登录。其他岗位见[业务流程](../../../业务流程.md)。
3. 在「自动评测 → Agent 评测」运行离线演练。演示无需 API 密钥或模型权重。真实接口可能产生费用，请仅使用隔离测试环境和模拟资料。
4. 等任务完成或暂停后，在程序窗口按 Ctrl+C 退出。只关闭网页时，本机服务仍会运行。

升级前请停止旧程序并备份，复制 `ledger.sqlite` 和所需的 `lab-models` 到新目录后再启动新版。旧库沿用原密码。不要将运行生成的数据、凭据或模型提交到 Git。

## 构建与验证

以 [fcdc391 的源码](https://github.com/chuanshuozhongdeshen3-hub/ais/tree/fcdc39105f24296c7e24d549063a0e5f4afb86e0/src) 构建，使用 Python 3.12.14 和 PyInstaller 6.22.3。已在独立目录用模拟接口验证登录、规则试判、中断补测、四岗办理和归档回查。详见[源码与构建说明](../../../../src/说明.md)。

[Python 许可](Python-LICENSE.txt) · [PyInstaller 许可](PyInstaller-COPYING.txt)
