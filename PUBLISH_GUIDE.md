# ShelterReach 发布操作手册（v1.0.0）

本文件记录 2026-12-02 的发布准备结果、实测证据与后续需要人工/凭证配合的步骤。

---

## 一、已完成（本地，可复核）

| 项目 | 状态 | 证据 |
|---|---|---|
| 插件目录结构 | 通过 | ZIP 顶层仅 `shelter_accessibility/`，共 21 个文件 |
| 元数据完整性 | 通过 | `metadata.txt` 必备字段齐全，`category=Vector`，`icon.png` 为合法 PNG |
| 许可证 | 通过 | `LICENSE` 为完整 GPL-2.0 全文（17,984 字节） |
| 英文说明 | 通过 | `description` / `about` 均为英文，含用途与边界声明 |
| 维护者信息 | 通过 | `author=ZSQ`，`email=siqi8773@gmail.com`，仓库/Issues/主页指向 `asdfgg247/shelter-reach` |
| 核心算法测试 | 通过 | `tests/test_core.py` 6/6 |
| QGIS 3.40.4 实测 | 通过 | `tests/qgis_compat_test.py` 20/20（见第三节） |
| 安装包可运行性 | 通过 | 将 ZIP 解压到临时目录后重跑 20 项检查，全部通过 |
| 本地 Git 仓库 | 已建立 | `main` 分支含完整提交历史与 `v1.0.0` 标签，32 个受控文件 |
| 发布脚本 | 就绪 | `tests/publish_github.py`，支持 `--dry-run`，Token 仅从环境变量读取 |

产物位置：

- 上架用 ZIP：`dist/shelter_accessibility_v1.0.0.zip`（40,816 字节）
- 完整源码包：`dist/ShelterReach_毕业设计完整项目.zip`
- 校验值：`dist/SHA256.txt`

---

## 二、QGIS 3.40.4 实测结论

环境：`D:\Program Files\QGIS 3.40.4`（LTR），`python-qgis-ltr.bat`，Python 3.12.9，`QT_QPA_PLATFORM=offscreen`。

复现命令（在 `tests` 目录执行）：

```bat
"D:\Program Files\QGIS 3.40.4\bin\python-qgis-ltr.bat" qgis_compat_test.py
```

覆盖的 20 项检查：

1. 插件包可导入
2. `classFactory` 已导出
3. `classFactory` 返回实例
4. `initGui` 创建 QAction
5. `initGui` 注册矢量菜单与工具栏
6. `run()` 打开对话框
7. 示例数据载入工程（3 个图层）
8. 道路图层被正确选中且有效
9. 道路图层为米制坐标系（EPSG:3857）
10. 分析生成摘要
11. 已服务需求点数为 11
12. 报告“超出时限”“未接入路网”状态
13. 结果图层加入工程（共 7 层）
14. 服务盲区图层存在
15. 盲区要素数为 3
16. GeoPackage 已导出（184,320 字节）
17. 统计 CSV 已导出
18. 参数 JSON 已导出
19. GeoPackage 可被重新读取（3 个要素）
20. `unload` 移除菜单并清空引用

> 说明：QGIS 在 Windows 上退出阶段销毁 Qt 对象时可能触发段错误，测试脚本在输出结论后直接结束进程，以保证退出码反映检查结果而非清理阶段崩溃。

---

## 三、当前阻塞项

| 阻塞项 | 现象 | 影响 |
|---|---|---|
| GitHub 网页/仓库不可达 | 代理返回 `502 CONNECT tunnel failed`；直连 15 s 超时；`git ls-remote` 报 `SSL_ERROR_SYSCALL` | 无法通过网页或 git 推送创建远程仓库、创建 Release |
| 缺少 GitHub 认证 | 未安装 `gh`，`GH_TOKEN`/`GITHUB_TOKEN` 未设置，未配置全局 Git 身份 | 无法通过 API 创建仓库与 Release（`api.github.com` 本身返回 200，该路径可行） |
| 缺少 OSGeo ID 会话 | `plugins.qgis.org` 可访问，但提交需要登录会话 | 无法完成官方插件仓库提交 |

网络与账号核查结果：

- `https://api.github.com/users/asdfgg247` → **200**，账号存在；
- `https://api.github.com/repos/asdfgg247/shelter-reach` → **404**，仓库尚未创建；
- `https://github.com` → 代理 502，直连超时。

解除方式（任选其一）：

- **方式 A（全程网页，需你的网络能打开 github.com）**：按第四、五节手动操作。
- **方式 B（半自动，已备好脚本）**：在本机设置 `GH_TOKEN` 后执行一条命令，由 `tests/publish_github.py` 通过 `api.github.com` 创建仓库、逐个上传文件、创建 Release 并尝试附加 ZIP 附件。

方式 B 操作（PowerShell）：

```powershell
$env:GH_TOKEN = "你的 Personal Access Token"   # 仅存在于当前会话
cd "D:\WorkBuddy_GIS\2026-12-02-16-00-06\ShelterReach_QGIS_Plugin"
C:\Windows\System32\gee-wb\Scripts\python.exe tests\publish_github.py --dry-run   # 先预览将要执行的动作
C:\Windows\System32\gee-wb\Scripts\python.exe tests\publish_github.py             # 实际执行
```

脚本行为说明：

- Token 只从环境变量读取，不打印、不写入任何文件；
- 仓库已存在则跳过创建，文件已存在则更新内容，Release 已存在则跳过，重复执行安全；
- 若 `uploads.github.com` 不可达，脚本会保留已创建的 Release，并提示你手动附加 `dist/shelter_accessibility_v1.0.0.zip`。

Token 需要的最小权限：**Public repositories 的 Contents 读写权限**（classic token 勾选 `repo`；fine-grained token 选择该仓库并授予 Contents: Read and write）。

---

## 四、GitHub 仓库与 Release（方式 A）

### 1. 创建仓库

1. 打开 <https://github.com/new>。
2. Repository name 填 `shelter-reach`。
3. 可见性选 **Public**（QGIS 官方要求源码仓库公开可访问）。
4. 不要勾选 “Add a README file”，保持空仓库。
5. 创建后复制仓库地址。

### 2. 推送本地代码

在本机打开 Git Bash，执行（已在本项目初始化好提交与标签）：

```bash
cd "D:/WorkBuddy_GIS/2026-12-02-16-00-06/ShelterReach_QGIS_Plugin"
git remote add origin https://github.com/asdfgg247/shelter-reach.git
git push -u origin main
git push origin v1.0.0
```

首次推送会弹出浏览器登录或要求输入用户名与 Personal Access Token（GitHub 已不支持密码）。

### 3. 创建 Release

1. 打开 `https://github.com/asdfgg247/shelter-reach/releases/new`。
2. Choose a tag 选 `v1.0.0`，Release title 填 `ShelterReach 1.0.0`。
3. 描述直接粘贴 `RELEASE_NOTES.md` 内容（英文段落可保留）。
4. 附件上传 `dist/shelter_accessibility_v1.0.0.zip`。
5. 勾选 “Set as the latest release”，发布。

发布后用以下命令校验收件人拿到的文件未被改动：

```powershell
Get-FileHash "dist\shelter_accessibility_v1.0.0.zip" -Algorithm SHA256
```

与 `dist/SHA256.txt` 比对。

---

## 五、QGIS 官方插件仓库提交

### 1. 账号

1. 申请 OSGeo ID：<https://www.osgeo.org/community/getting-started-osgeo/osgeo_userid/>（需邮箱验证，通常数分钟到一天）。
2. 打开 <https://plugins.qgis.org/>，用 OSGeo ID 登录。

### 2. 上传

1. 点击 **Upload a plugin**。
2. 上传文件选择 `dist/shelter_accessibility_v1.0.0.zip`（不要上传完整源码包）。
3. 网站会自动读取 `metadata.txt`，逐项核对：插件名、版本 1.0.0、作者 ZSQ、仓库地址、分类 Vector、英文描述。
4. 提交后进入人工审核，结果通过站内或注册邮箱通知；首次提交不会立即公开。

### 3. 官方会重点检查的内容（本包已满足）

- ZIP 顶层只有一个 ASCII 插件目录，且含 `metadata.txt` 与 `__init__.py`。
- 无 `__pycache__`、`.pyc`、隐藏目录或大体积二进制；体积远低于 25 MB。
- `repository` / `tracker` / `homepage` 可访问，且 `LICENSE` 为完整 GPL 文本。
- 具备英文简述与 `about`，与已有插件功能差异有说明。
- 声明版本区间 `3.22–3.99`，未虚标 QGIS 4 兼容。

### 4. 被退回的高频原因与对策

| 退回原因 | 对策 |
|---|---|
| 仓库地址 404 或非公开 | 先完成第四节，再提交 |
| 描述过短或无英文 | 已具备，勿删 |
| 缺少 `about` 中的功能差异说明 | 已在 `about` 注明用途与限制 |
| 版本号重复 | 发布修复版时改为 1.0.1 并同步 `changelog` |
| 含二进制或超大文件 | 当前包仅含 `icon.png`（必需图标） |

---

## 六、后续版本发布流程

1. 修改 `metadata.txt` 的 `version` 与 `changelog`。
2. 更新 `shelter_accessibility/help/index.html` 中的版本说明。
3. 运行测试：

```bash
"D:/Program Files/QGIS 3.40.4/bin/python-qgis-ltr.bat" tests/qgis_compat_test.py
python tests/package_plugin.py
```

4. 提交代码，打标签 `v1.0.1`，推送并创建 Release。
5. 在 plugins.qgis.org 上传新 ZIP（同一插件会自动继承历史版本）。

---

## 七、需要你确认或提供的事项

1. **选择哪种发布方式**：方式 A（网页）或方式 B（`GH_TOKEN` + `tests/publish_github.py`）。选 B 时只需在本机设置环境变量并告知我，无需在对话中发送 Token。
2. **OSGeo ID 是否已注册**；如未注册，官方提交通常要等到邮箱验证完成，且这一步只能由你本人登录完成。
3. 若你希望我改动仓库名（例如 `ShelterReach_QGIS_Plugin`），请在推送前告知，需同步修改 `metadata.txt` 中三处 URL 与 `tests/publish_github.py` 的 `REPO` 常量。
