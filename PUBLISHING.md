# 发布到 GitHub 指南（新手向）

本指南带你把本地项目第一次推送到 GitHub，并打包 Release。全程在项目根目录 `file-quick-box/` 下操作。

## 1. 安装并配置 Git

本机已安装 Git（`git --version` 可正常输出版本号）。若换机器或提示找不到 git，再按下面方式安装。

**安装方式（二选一）：**

- 官网下载安装包：<https://git-scm.com/download/win>，安装时保持默认选项即可。
- 或用 PowerShell 包管理器：

```powershell
winget install Git.Git
```

安装完成后**重启终端**，验证：

```powershell
git --version
```

**配置提交身份**（换成你自己的用户名和邮箱）：

```powershell
git config --global user.name "你的 GitHub 用户名"
git config --global user.email "你的邮箱@example.com"
```

## 2. 在 GitHub 新建空仓库

1. 登录 GitHub，点击 New repository。
2. 填写仓库名（例如 `file-quick-box`），选择 Public。
3. **不要**勾选 "Add a README"、"Add .gitignore"、"Choose a license" —— 这些文件本地已经有了，勾选会导致首次推送冲突。
4. 创建后复制仓库地址，形如：`https://github.com/你的用户名/file-quick-box.git`。

## 3. 本地初始化并首次提交

```powershell
# 初始化仓库
git init

# 暂存全部文件（.gitignore 已排除 build/、dist/、__pycache__ 等）
git add .

# 查看将要提交的内容，确认没有误把 exe / 临时文件加进去
git status

# 首次提交
git commit -m "feat: v1.0 实现 ZIP 压缩/解压与 Flet 界面"
```

## 4. 关联远程仓库并推送

```powershell
# 把下面地址替换成你第 2 步复制的仓库地址
git remote add origin https://github.com/你的用户名/file-quick-box.git

# 把默认分支改名为 main（与 GitHub 惯例一致）
git branch -M main

# 推送
git push -u origin main
```

> 首次推送会弹出浏览器或要求登录，按提示完成 GitHub 凭据授权即可。

## 5. 打包并发布 Release（可选但推荐）

```powershell
# 安装打包工具（仅首次）
python -m pip install -r requirements-build.txt

# 1. 打 onedir 文件夹产物（-i 嵌入 assets/icon.ico 图标）
flet pack main.py -D --name FileQuickBox --product-name FileQuickBox -i assets/icon.ico -y

# 2. 安装 Inno Setup 6（仅首次）
winget install --id JRSoftware.InnoSetup -e --scope machine --silent

# 3. 编译安装器，产物在 dist\installer\FileQuickBoxSetup-1.0.1.exe
& "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" installer\FileQuickBox.iss
```

对外分发的是 `dist\installer\FileQuickBoxSetup-1.0.1.exe` 安装器。回到 GitHub 仓库：

1. 右侧 Releases → Draft a new release。
2. 打标签 `v1.0.1`，填写标题与更新说明。
3. 把安装器 `FileQuickBoxSetup-1.0.1.exe` 拖入附件，发布。

> AGPL-3.0 要求：分发打包成品（exe）时，必须让获取者能拿到对应源码。Release 描述里附上本仓库地址即可；
> 仓库保持公开，即满足"对应源码可获取"的要求。

## 6. 日常迭代流程

```powershell
# 改完代码后
git add .
git commit -m "feat: 描述本次改动"
git push
```

## 常见问题

- **推送提示凭据错误**：在 GitHub 后台 Settings → Developer settings → Personal access tokens 生成 token，密码处使用 token 而非登录密码。
- **推送被拒（remote 已有文件）**：说明远程仓库初始化时勾选了 README 等文件，可先 `git pull --rebase origin main` 合并后再推送。
- **不想把打包产物上传**：`.gitignore` 已排除 `build/`、`dist/`、`*.exe`，产物只通过 Release 附件分发。
