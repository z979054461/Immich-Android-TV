# Immich TV 构建与发布

日常交付只需要 GitHub 和仓库里的源代码。在 GitHub Actions 上执行检查、构建、签名、验签、归档和发布，无需从个人电脑上传 APK。工作流使用 Ubuntu 托管 runner，运行根项目中的 `:app` 和 `:mediaslider:mediaslider`，不构建上游独立演示工程。

## 触发和下载

| 入口 | 行为 | 下载位置和保留期 |
|---|---|---|
| Pull request 或任意分支 push | 运行 Android checks，不读取签名 Secrets | Actions → 本次运行 → Artifacts，Debug APK 14 天，报告 7 天 |
| 推送 `vX.Y.Z-private` 标签 | Android release 复用同一套检查，再打包发布 | 候选包 1 天，最终包 30 天，报告 7 天，同时挂到对应 Release |
| Actions → Android release → Run workflow，默认不勾选发布选项 | 审核后签名并验签，缺少签名配置时回退到 Debug | 只上传 Actions 产物，最终包保留 30 天。不会创建标签、草稿或公开 Release |
| 手动运行时勾选 Publish to GitHub Releases after packaging | 签名后发布，缺少配置时只生成草稿 | 与标签发布相同。分支触发以本次运行的提交和 Gradle 版本确定标签 |

手动运行请选择 `main`、`feature/private-selfhosted` 或匹配的版本标签。只出安装包时请保持发布选项关闭，在 `release` 环境的审核页核对提交后批准打包。公开仓库的 Actions 产物可能被有读取权限的人下载。当前发布任务限定原仓库，复制到其他仓库前还要审阅应用内更新地址、应用 ID 和证书策略。普通分支构建不会发布。发布使用 GitHub 自带的 `GITHUB_TOKEN`，只有最终 publish 作业拥有 `contents: write`。仓库或组织策略须允许该权限，以及在手动发布时创建对应版本标签。无需个人 Token，也不会上传到应用商店。

### 版本约定

以 `app/build.gradle` 的 `versionName` 和 `versionCode` 为准。例子如下。

- `1.4.2-private` 对应 `10402`，标签为 `v1.4.2-private`。版本码按主版本 × 10000 + 次版本 × 100 + 修订号计算。后两段各为 0–99，数字不带前导零。新发布应递增版本码。
- Debug 包为 `ImmichTV-1.4.2-private-10402-debug.apk`，签名包为 `ImmichTV-1.4.2-private-10402-release.apk`。中间文件 `*-release-unsigned.apk` 不能安装。
- 在 GitHub 上更新两行版本、合入改动后，勾选发布选项可从对应分支手动发布。也可推送精确匹配的版本标签。已存在的标签必须指向本次提交。不要用同一个标签发布不同提交。
- 可选本地辅助命令为 `./get-version.sh` 和 `./create-release.sh 1.4.3-private --no-commit`。后者仅修改版本。省略 `--no-commit` 时只提交版本文件并在本地打标签，不推送。`--no-increment-code` 只允许与原版本码一致的版本。

## 配置发布签名

建议在仓库 **Settings → Environments → release** 配置受保护环境和签名 Secrets，对发布分支和标签设置限制，按需要开启人工批准。同时用仓库规则限制发布标签的创建、修改和删除。也支持 **Settings → Secrets and variables → Actions → New repository secret**。环境同名值优先。只让可信提交进入签名环境，谨慎审查工作流与打包脚本的修改。

| Secret | 填写内容 |
|---|---|
| `KEYSTORE_BASE64` | 专用签名库（JKS 或 PKCS12）原始二进制的 Base64，推荐单行，不加引号 |
| `KEYSTORE_PASSWORD` | 签名库密码 |
| `KEY_ALIAS` | 库内私钥条目的别名 |
| `KEY_PASSWORD` | 私钥密码，即使与库密码相同也要设置 |

从安全保管的原有签名库设置 `KEYSTORE_BASE64`。例如在有 GitHub CLI 的受信终端中，将环境变量 `KEYSTORE_FILE` 指向库文件，在仓库内通过管道写入环境 Secret，避免将值输出到日志。以下命令会替换同名 Secret。

```sh
openssl base64 -A -in "$KEYSTORE_FILE" | gh secret set KEYSTORE_BASE64 --env release
```

```powershell
[Convert]::ToBase64String([IO.File]::ReadAllBytes($env:KEYSTORE_FILE)) | gh secret set KEYSTORE_BASE64 --env release
```

其余三项在 GitHub 页面填写或使用 `gh secret set KEY_ALIAS --env release` 等交互式命令输入。Base64 可逆，按私钥保密。不要将签名库、编码文本、密码、真实配置或构建缓存提交到仓库。保留安全离线备份。

### 兼容与失败处理

1. 只要新四项中有一项已填写，就只使用这一组。四项全空时，兼容旧的 `RELEASE_KEYSTORE_BASE64`、`RELEASE_KEYSTORE_PASSWORD`、`RELEASE_KEY_PASSWORD` 和 `RELEASE_CERT_SHA256`。旧 PKCS12 流程由 `ResolveSigningAlias.java` 按公开指纹查找唯一的 RSA 私钥并验证签名。迁移时请一次填齐新四项。
2. 配置为空或不全时，仍验签并交付 Debug 包，仅在启用发布时建立或更新 **草稿 Release**。草稿仅维护者可见。旧版应用会识别预发布版，故不能把 Debug 包发布为公开预发布。Debug 与正式版使用同一应用 ID，签名不同，不能覆盖正式版，且不同 runner 的调试密钥可能不同。请在独立测试设备或空白环境安装，勿为测试卸载有数据的正式版。
3. 四项齐全却无法解码、密码或别名错误、签名验证失败、证书与 `UpdateApkVerifier.SIGNER_SHA256` 不符时，中止正式发布。必须使用原应用专用签名密钥。新四项无需额外提供指纹，若仍设置旧指纹，必须与应用一致。不能通过更换 Secret 绕过旧客户端的证书校验。
4. 密钥仅在打包步骤解码到 runner 的私有临时目录，密码通过环境变量交给 `apksigner`。签名过程不启动 Gradle，结束后清理临时文件。签名后检查证书、APK 清单、DEX 和更新器兼容性。最终发布作业不检出源码，不接收签名 Secrets。
5. 补全配置后重新运行同一提交的发布流程，可将本流程的 Debug 草稿换成签名版本。发布前核对 GitHub 返回的附件 SHA-256，并要求恰好一个 APK。正式发布后禁止覆盖不同内容。已下载包可在附件目录运行 `sha256sum -c SHA256SUMS.txt` 校验。附带对应提交的源码 ZIP，签名版另附公开证书摘要。

## 检查与缓存

- Python 3.11+，仅使用标准库。先跑脚本单测、译文校验、运行时隐私检查和 actionlint。校验器检查各个 `values*/` XML 的语法，合并默认目录及各语言拆分的字符串、复数和可译数组，报告缺失、多余、重复键及格式参数的编号、类型和次数差异。简体中文按 `values-zh-rCN` 回退到 `values-zh`，两处覆盖文本分别检查。不能用英文默认值补足缺项。可用 `python3 scripts/check_translations.py 模块的res目录` 单独检查。
- JDK 21，Android SDK Platform 37.0，Build Tools 36.0.0。优先复用 runner 预装组件，缺少平台时恢复专用缓存。只由 setup-gradle 管理 Gradle 缓存，PR 与发布只读。Gradle Wrapper 使用固定 SHA-256 的 9.6.1 二进制发行包。Robolectric 与签名测试样本另行缓存，样本每次使用前验摘要。
- 运行两个模块的 lint、单元测试和 Debug 构建，并生成经过 R8 优化的未签名 Release。不重复构建，用同一个经清单、权限、DEX 结构检查的 Release APK 签名。失败时检查 Actions 的 android-reports。
- 发布说明使用完整 Git 历史，从最近可达的旧版本标签到当前提交，忽略合并提交，按功能、修复、重构、翻译、构建等分类。没有旧标签时读取全部非合并提交。只使用标题和短提交号。提交标题会进入发布说明，请勿包含私人信息。

## 可选本地复验

准备上述工具与 Git，把 SDK 工具加入 PATH。设置 `ANDROID_HOME`。签名回归测试使用固定的[公开 1.1.1 APK 样本](https://github.com/z979054461/Immich-Android-TV/releases/download/v1.1.1-private/ImmichTV-Private-1.1.1.apk)，下载到仓库外，核对 SHA-256 为 `21153d9c46bf7865f3337af7e74a067f0b5bd7ff462ec53e1e693894d88630a3` 后将绝对路径设为 `IMMICH_UPDATE_TEST_APK`。缺少样本或摘要错误会导致测试失败。无需生产私钥、Immich 服务、Firebase 或账号数据。

```sh
python3 -W error -m unittest discover -s scripts
python3 scripts/check_translations.py
python3 scripts/check_private_runtime.py
python3 scripts/release_notes.py --tag "v$(./get-version.sh)"
actionlint
./gradlew --build-cache --max-workers=2 lint test assembleDebug :app:assembleRelease
```

Windows 可用 `gradlew.bat` 和本机 Python 3.11+。APK 位于 `app/build/outputs/apk/`。本地仅在显式设置 `RELEASE_KEYSTORE_PATH`、`RELEASE_KEYSTORE_PASSWORD`、`RELEASE_KEY_ALIAS`、`RELEASE_KEY_PASSWORD` 后才由 Gradle 签名。正式交付使用云端流程。

隐私测试覆盖本机回环 HTTP、重定向和跨域拒绝、凭据隔离、真实公开 APK 验签与篡改拒绝。静态检查和 JVM 测试不能替代电视实机安装、网络抓包及真实服务器联调。
