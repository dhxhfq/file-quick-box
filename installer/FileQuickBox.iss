; ============================================================================
; FileQuickBox Inno Setup 安装脚本
;
; 前置条件：先用 flet pack -D 打出 onedir 目录产物（dist\FileQuickBox\），
; 再用 ISCC 编译本脚本生成 setup.exe。
;
; 本地编译示例（项目根目录下）：
;   "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" installer\FileQuickBox.iss
;
; 产物：dist\installer\FileQuickBoxSetup-1.0.0.exe
; ============================================================================

#define MyAppName "FileQuickBox"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "dhxhfq"
#define MyAppExeName "FileQuickBox.exe"
; onedir 打包产物目录（相对本脚本所在的 installer\ 目录）
#define SourceDir "..\dist\FileQuickBox"
; 安装器输出目录
#define OutputDir "..\dist\installer"

[Setup]
; 固定 GUID：发布后不可再改，用于版本升级识别与卸载登记。
AppId={{81AC1515-B436-4338-BEF3-645EAEB64C5A}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
VersionInfoVersion={#MyAppVersion}
VersionInfoCompany={#MyAppPublisher}
VersionInfoCopyright=Copyright (C) 2026 dhxhfq

; 默认仅为当前用户安装（免管理员 UAC），安装时仍可在向导里切换所有用户。
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
DefaultDirName={userpf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes

ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

OutputDir={#OutputDir}
OutputBaseFilename=FileQuickBoxSetup-{#MyAppVersion}
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}

LicenseFile=..\LICENSE
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "chinesesimp"; MessagesFile: "languages\ChineseSimplified.isl"

[Tasks]
; 桌面快捷方式默认勾选。
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
; 递归拷贝 onedir 整个目录（exe + _internal\）到安装目录。
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
; 开始菜单：程序 + 卸载项。
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
; 桌面快捷方式（跟随 desktopicon 任务勾选）。
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
; 安装完成向导页可选直接启动。
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; 卸载时清除整个安装目录。
Type: filesandordirs; Name: "{app}"
