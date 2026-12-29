# Oray X1 Pro 固件

每月 1 日 UTC 02:17 检查 chasey-dev 的 `25.12` 分支。没有新提交时跳过。新提交先编 MINI，验证机型、BTF 和闭源 Wi-Fi 6后再编其余版本，全部通过才放到本仓库 Releases。

- 版本：MINI、NOPROXY、HONK、PW、OPENCLASH、DAED。
- Actions 使用只读部署密钥读取私有预编译依赖仓库，解包前校验 SHA-256。
- 手动运行时可选 `first_only`，仅试编首版并保留 Actions 产物。
- 镜像校验覆盖 X1 Pro 三卷布局、分区几何、内置 iStore 和侧键。
