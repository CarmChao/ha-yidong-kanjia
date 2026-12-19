# 发布 0.1.0

只发布本仓库。上一级目录可能包含桌面程序、APK 和私有缓存。

1. 确认 GitHub 仓库名称、维护者和 MIT 许可证。执行 `python scripts/metadata.py OWNER/ha-yidong-kanjia` 更新 manifest 的文档、问题跟踪和维护者。组织仓库请将 codeowners 改为实际维护者的 GitHub 用户名。
2. 检查 `git diff` 和 `git ls-files`。确认无凭证、日志、截图或厂商代码。运行 README 的测试并提交元数据变更。
3. 将 main 分支发布到目标仓库。GitHub Actions 会运行模拟测试。可使用 `git archive --format=zip -o ydkanjia.zip HEAD custom_components/ydkanjia LICENSE` 创建手动安装包。
4. 在 HACS 中将仓库作为“集成”类型的自定义仓库添加，下载安装后重启 HA。请在实际 HACS 环境验证后再宣称支持。进入默认商店需要另行申请。

参考 [HACS 集成要求](https://www.hacs.xyz/docs/publish/integration/) 和 [Home Assistant 摄像头开发文档](https://developers.home-assistant.io/docs/core/entity/camera/)。
