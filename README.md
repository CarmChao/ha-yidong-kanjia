# 移动看家 · Home Assistant

![移动看家](https://raw.githubusercontent.com/CarmChao/ha-yidong-kanjia/main/custom_components/ydkanjia/brand/icon.png)

通过移动爱家扫码授权，把账号下的摄像头接入 Home Assistant。适用于希望在仪表盘上查看实时画面、听声音或调整云台的用户。无需浏览器常驻、安卓模拟器、摄像头固定 IP 或开放 RTSP。

这是社区维护的非官方云端集成，依赖移动看家的服务和客户端接口。已在 **Home Assistant Core 2026.11.0（ARM64）和 2026.12.2** 上测试中国移动 **CMCC-V31S**。未验证其他型号。

## 安装

### HACS 自定义仓库

在 HACS 的自定义仓库中添加 `https://github.com/CarmChao/ha-yidong-kanjia`，类别选择“集成”。下载“移动看家”后重启 Home Assistant，按下方第 3 步开始配置。此方式尚未完成 HACS 端实测。

### 手动安装

1. 从 [Releases](https://github.com/CarmChao/ha-yidong-kanjia/releases) 下载 `ydkanjia-0.1.1.zip` 并解压，把 `custom_components/ydkanjia` 整个目录放入 Home Assistant 配置目录下。确认存在 `/config/custom_components/ydkanjia/manifest.json`。避免多套一层目录。
2. 重启 Home Assistant。打开 **设置 → 设备与服务 → 添加集成**，搜索 **移动看家**。
3. 使用手机移动爱家扫描配置窗口里的二维码，确认登录，然后回到 Home Assistant 点击提交。未确认时可以再次提交，过期时勾选刷新二维码并提交。
4. 打开新增设备，选择低延迟预览或影音直播。重新授权时使用同一账号。

建议使用 Home Assistant Core 2026.11 或更新版本。首次加载需要联网安装 QuickJS-NG，系统架构必须有相应 Python 包。无需安装桌面应用或复制 APK。

## 实体

每台兼容的摄像头生成 6 个实体。具体实体 ID 由 Home Assistant 根据设备名称和语言分配。

| 实体 | 用途 |
| --- | --- |
| 低延迟预览 | MJPEG，无声，最大宽度 960 像素，最高约 10 帧/秒。适合调整云台。多位观看者共享解码器。 |
| 影音直播 | Home Assistant 原生直播，支持音轨和录制。V31S 实测为 HEVC 视频和 AAC 音频。客户端需支持对应编码。 |
| 云台向上、向下、向左、向右 | 点击移动一小步，也可用 `button.press` 自动化。仅适用于支持云台的设备。 |

若影音直播更流畅，可直接将下方示例的 camera 实体换成影音直播。低延迟预览由 HA 主机解码，持续打开仪表盘会占用处理器和带宽。影音直播有缓冲，无法保证固定延迟。**未提供麦克风对讲**，实机验证时平台 SRT 握手超时。

### 仪表盘示例

把下方示例实体 ID 替换成设备页中的实际值。点击画面可打开更多信息。

```yaml
type: vertical-stack
cards:
  - type: picture-entity
    entity: camera.living_room_preview
    camera_view: live
    show_state: false
  - type: horizontal-stack
    cards:
      - type: button
        entity: button.living_room_left
        tap_action: {action: perform-action, perform_action: button.press, target: {entity_id: button.living_room_left}}
      - type: button
        entity: button.living_room_up
        tap_action: {action: perform-action, perform_action: button.press, target: {entity_id: button.living_room_up}}
      - type: button
        entity: button.living_room_down
        tap_action: {action: perform-action, perform_action: button.press, target: {entity_id: button.living_room_down}}
      - type: button
        entity: button.living_room_right
        tap_action: {action: perform-action, perform_action: button.press, target: {entity_id: button.living_room_right}}
```

## 登录与隐私

- 只连接自己有权访问的设备。扫码在移动爱家内确认，无需向集成输入密码。
- HA 配置条目保存手机号、客户端标识和登录令牌。请保护 `.storage` 和备份。移除集成可删除本机配置条目，平台端会话可能仍然有效。
- 登录及设备发现会从 [移动看家](https://video.komect.com/ydkj/login) 下载指定版本的公开客户端组件，先检查 SHA-256，再在没有网络和文件接口的 QuickJS 环境中运行请求适配代码。组件仅缓存在内存。上游下架或修改组件时，集成会拒绝加载，需要更新版本。
- 项目不分发 APK、厂商 JavaScript 包或个人凭证。不要把二维码、完整日志、设备编号、视频截图或临时直播地址提交到 Issue。

## 常见问题

- **扫码成功但没有设备**。确认账号能在移动看家服务中访问该设备。本集成只处理返回兼容直播接口的摄像头，新增设备后请重新加载集成。
- **有预览但影音直播黑屏**。尝试支持 HEVC 的终端，或改用低延迟预览。集成不会自动转码为 H.264。
- **认证过期**。按 HA 的重新认证提示扫码。若平台返回未识别错误，请重新加载集成并检查网络。
- **无法加载**。确认 HA 能通过 HTTPS 访问移动云服务，且能安装 `quickjs-ng`。不要关闭证书校验或跳过组件摘要验证。

## 开发

使用 Python 3.14，在隔离环境中安装 `tests/requirements.txt`，再运行以下命令。默认测试只使用虚拟设备和临时 HA 配置目录，不需要移动账号。

```sh
python -m unittest discover -s tests
python tests/smoke.py
```

发布前请阅读 [发布说明](PUBLISH.md)。本项目原创代码采用 [MIT 许可证](LICENSE)。产品名和厂商客户端组件归各自权利人所有。
