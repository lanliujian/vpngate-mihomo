# VPNGate → Mihomo 自动订阅（GitHub Actions）

本项目每小时从 VPNGate directory mirror 获取公开节点目录，提取 `.ovpn` 配置中的 OpenVPN 参数，生成 `dist/vpngate.yaml`。它**不会**把 OpenVPN 变成 VLESS；输出是 Mihomo 的 `type: openvpn` 节点。

## 部署（一次性）

1. 登录 GitHub，创建一个新的 **Public** 仓库，例如 `vpngate-mihomo`.
2. 将本项目 ZIP 解压，把里面的文件和 `.github` 隐藏文件夹一起上传到仓库根目录。
   - 确认仓库根目录能看到 `build_subscription.py` 和 `.github/workflows/update.yml`。
3. 打开仓库 `Settings → Actions → General`，确认允许 Actions 运行，并允许 workflow 写入仓库（通常默认即可）。
4. 打开 `Actions` 标签页，选择 `Update VPNGate Mihomo subscription`，点击 `Run workflow`。
5. 等待运行完成，确认仓库出现 `dist/vpngate.yaml`。
6. 在 GitHub 仓库 `Settings → Pages` 可选择 `Deploy from a branch`，Branch 选 `main`、目录选 `/ (root)`（如果你希望用 Pages URL）。更简单的订阅地址是：
   `https://raw.githubusercontent.com/你的用户名/vpngate-mihomo/main/dist/vpngate.yaml`

## 导入 Clash Mi

1. 复制上面的 Raw 地址，把“你的用户名/仓库名”替换成自己的。
2. Clash Mi → 配置/Profiles → 添加 → URL，粘贴地址并保存。
3. 更新订阅后，配置里会有 `VPNGate Auto` 自动测速组，以及 `VPNGate Select` 手动选择组。

## 可调整参数

编辑 `.github/workflows/update.yml`：
- `COUNTRY: "ALL"`：全部国家；例如 `"JP"` 日本、`"US"` 美国、`"SG"` 新加坡。
- `MAX_NODES: "30"`：最多导出节点数。
- `MIN_SPEED_BPS: "0"`：最低上游标称速度（bit/s）。例如 `1000000` = 1 Mbps。

改完后手动运行一次 workflow 即可。

## 重要兼容性与限制

- Mihomo 官方配置文档提供 OpenVPN 出站类型和 `server/port/proto/username/password/ca` 等字段；但 iOS 第三方客户端是否把该功能编译进内核，取决于 Clash Mi 实际打包的 Mihomo 版本。若导入时提示 `unsupported proxy type: openvpn`，说明当前 Clash Mi 内核不支持，更新 App/内核或换支持 OpenVPN 出站的 Mihomo 客户端；不要把它改写成 VLESS。
- 本脚本面向 VPNGate 常见的用户名密码 + CA 配置。无法识别或需要特殊指令的节点会被跳过，避免生成明显不完整的节点。
- VPNGate 节点由志愿者运营，随时可能离线、限速或记录流量。不要用公共节点处理网银、重要账号或敏感资料。
- GitHub 仓库建议设为 Private 可避免把订阅地址公开；但 Private 仓库的 Raw 地址通常不能作为无需认证的 Clash 订阅。若需要私密订阅，需要额外做带 token 的代理服务，不要把 GitHub Token 写进 YAML 或公开仓库。
- GitHub Actions 的定时任务可能延迟；“每小时更新”不是准点保证。
