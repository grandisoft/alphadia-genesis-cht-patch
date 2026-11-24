<#
  Alphadia Genesis 繁体中文汉化补丁 —— 安装 / 卸载
  本文件必须保存为 UTF-8 with BOM，否则 Windows PowerShell 5.1 会把中文读成乱码。
  由 install.bat / uninstall.bat 以 -File 方式调用，不依赖 bat 里出现任何非 ASCII 字符。
#>
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('install', 'uninstall')]
    [string]$Mode,

    # 静默模式：所有确认自动通过、结束时不等待按键（供自动化测试用）
    [switch]$Yes
)

$ErrorActionPreference = 'Stop'
# 只有控制台已是 UTF-8 时才同步输出编码；否则沿用系统默认代码页（简中为 936），
# 避免在 GBK 控制台下把中文输出成 UTF-8 字节而乱码。
try {
    if ([Console]::OutputEncoding.CodePage -eq 65001) {
        [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false
    }
} catch {}

$script:SelfDir = $PSScriptRoot
$script:PayDir = Join-Path $SelfDir 'payload'
# Src = payload 内的文件名；Dst = 相对 alphak_Data 的目标路径
$script:Files = @(
    @{ Src = 'resources.assets';      Dst = 'resources.assets' },
    @{ Src = 'resources.assets.resS'; Dst = 'resources.assets.resS' },
    @{ Src = 'Assembly-CSharp.dll';   Dst = 'Managed\Assembly-CSharp.dll' }
)

function Write-Title([string]$text) {
    Write-Host ''
    Write-Host ('=' * 52) -ForegroundColor DarkCyan
    Write-Host ('  ' + $text) -ForegroundColor Cyan
    Write-Host ('=' * 52) -ForegroundColor DarkCyan
    Write-Host ''
}

function Find-GameDir {
    # 1) 补丁文件夹放在游戏根目录里（与 alphak_Data 同级）
    $parent = Split-Path -Parent $SelfDir
    if ($parent) {
        $probe = Join-Path $parent 'alphak_Data\resources.assets'
        if (Test-Path -LiteralPath $probe) { return $parent }
    }

    # 2) 常见 Steam 库位置
    $drives = @('C', 'D', 'E', 'F', 'G', 'H')
    $candidates = New-Object System.Collections.Generic.List[string]
    $candidates.Add('C:\Program Files (x86)\Steam\steamapps\common\Alphadia Genesis')
    $candidates.Add('C:\Program Files\Steam\steamapps\common\Alphadia Genesis')
    foreach ($d in $drives) {
        $candidates.Add("${d}:\Steam\steamapps\common\Alphadia Genesis")
        $candidates.Add("${d}:\SteamLibrary\steamapps\common\Alphadia Genesis")
        $candidates.Add("${d}:\Games\Steam\steamapps\common\Alphadia Genesis")
        $candidates.Add("${d}:\Games\Alphadia Genesis")
    }
    foreach ($c in $candidates) {
        if (Test-Path -LiteralPath (Join-Path $c 'alphak_Data\resources.assets')) { return $c }
    }

    # 3) 从注册表读 Steam 安装路径，再找 libraryfolders.vdf 里的库
    try {
        $steam = (Get-ItemProperty -Path 'HKCU:\Software\Valve\Steam' -Name SteamPath -ErrorAction Stop).SteamPath
        $steam = $steam -replace '/', '\'
        $vdf = Join-Path $steam 'steamapps\libraryfolders.vdf'
        $libs = @($steam)
        if (Test-Path -LiteralPath $vdf) {
            foreach ($line in Get-Content -LiteralPath $vdf -ErrorAction SilentlyContinue) {
                $m = [regex]::Match($line, '"path"\s+"([^"]+)"')
                if ($m.Success) { $libs += ($m.Groups[1].Value -replace '\\\\', '\') }
            }
        }
        foreach ($lib in $libs) {
            $p = Join-Path $lib 'steamapps\common\Alphadia Genesis'
            if (Test-Path -LiteralPath (Join-Path $p 'alphak_Data\resources.assets')) { return $p }
        }
    } catch {}

    return $null
}

function Confirm-Action([string]$prompt) {
    if ($Yes) { Write-Host "$prompt [Y]  (自动确认)" -ForegroundColor DarkGray; return $true }
    while ($true) {
        $ans = Read-Host "$prompt [Y/N]"
        if ($null -eq $ans) { return $false }
        switch ($ans.Trim().ToUpper()) {
            'Y' { return $true }
            'YES' { return $true }
            { $_ -eq '是' } { return $true }
            'N' { return $false }
            'NO' { return $false }
            { $_ -eq '否' } { return $false }
            default { Write-Host '  请输入 Y 或 N。' -ForegroundColor Yellow }
        }
    }
}

function Assert-NotRunning([string]$exeHint) {
    $procs = @(Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.ProcessName -like "$exeHint*" })
    return ($procs.Count -eq 0)
}

function Wait-Exit {
    if (-not $Yes) { Read-Host '按回车键退出' }
}

# ---------------------------------------------------------------- 主流程
$gameDir = Find-GameDir
if (-not $gameDir) {
    Write-Title '未找到游戏目录'
    Write-Host '请把整个「汉化补丁」文件夹复制到游戏根目录（与 alphak_Data 文件夹同级），' -ForegroundColor Yellow
    Write-Host '再运行本脚本。例如：' -ForegroundColor Yellow
    Write-Host '  ...\steamapps\common\Alphadia Genesis\<本文件夹>\' -ForegroundColor Gray
    Write-Host ''
    Wait-Exit
    exit 1
}

$dataDir = Join-Path $gameDir 'alphak_Data'
Write-Host ''
Write-Host ('游戏目录：' + $gameDir) -ForegroundColor Green
Write-Host ''

if ($Mode -eq 'install') {
    Write-Title 'Alphadia Genesis 繁体中文汉化补丁 —— 安装'

    foreach ($f in $script:Files) {
        $src = Join-Path $PayDir $f.Src
        if (-not (Test-Path -LiteralPath $src)) {
            Write-Host "[错误] 缺少补丁文件：$src" -ForegroundColor Red
            Write-Host '请确认 payload 文件夹与本脚本在同一目录下。' -ForegroundColor Yellow
            Wait-Exit
            exit 1
        }
    }

    Write-Host '将要执行：' -ForegroundColor White
    foreach ($f in $script:Files) {
        Write-Host ("  备份 " + $f.Dst + "  ->  " + $f.Dst + ".orig") -ForegroundColor Gray
    }
    Write-Host '  写入汉化文件' -ForegroundColor Gray
    Write-Host ''
    if (-not (Assert-NotRunning 'Alphadia')) {
        Write-Host '[警告] 检测到游戏似乎正在运行，请先完全退出游戏和 Steam 客户端。' -ForegroundColor Yellow
        Write-Host ''
    }
    if (-not (Confirm-Action '确认安装汉化补丁？')) {
        Write-Host '已取消。' -ForegroundColor DarkGray
        exit 0
    }
    Write-Host ''

    # 1) 备份
    Write-Host '[1/3] 备份原版文件 ...' -ForegroundColor White
    foreach ($f in $script:Files) {
        $live = Join-Path $dataDir $f.Dst
        $bak = $live + '.orig'
        if (Test-Path -LiteralPath $bak) {
            Write-Host "      已有备份，跳过：$($f.Dst).orig" -ForegroundColor DarkGray
        } else {
            Copy-Item -LiteralPath $live -Destination $bak -Force
            Write-Host "      已备份 $($f.Dst)" -ForegroundColor Gray
        }
    }

    # 2) 写入
    foreach ($f in $script:Files) {
        Write-Host "[2/3] 安装 $($f.Dst) ..." -ForegroundColor White
        try {
            Copy-Item -LiteralPath (Join-Path $PayDir $f.Src) -Destination (Join-Path $dataDir $f.Dst) -Force
            Write-Host '      完成' -ForegroundColor Gray
        } catch {
            Write-Host "[错误] 写入 $($f.Dst) 失败：$($_.Exception.Message)" -ForegroundColor Red
            Write-Host '       请右键以管理员身份运行，或检查文件是否被占用。' -ForegroundColor Yellow
            Wait-Exit
            exit 1
        }
    }

    Write-Host '[3/3] 校验 ...' -ForegroundColor White
    foreach ($f in $script:Files) {
        $live = Join-Path $dataDir $f.Dst
        $src = Join-Path $PayDir $f.Src
        $h1 = (Get-FileHash -LiteralPath $live -Algorithm SHA1).Hash
        $h2 = (Get-FileHash -LiteralPath $src -Algorithm SHA1).Hash
        if ($h1 -eq $h2) {
            Write-Host "      $($f.Dst) 校验一致" -ForegroundColor Gray
        } else {
            Write-Host "      [警告] $($f.Dst) 校验不一致，请重新安装" -ForegroundColor Yellow
        }
    }

    Write-Title '安装完成，可以启动游戏了'
    Write-Host '如需还原日文原版，运行同目录下的 uninstall.bat。' -ForegroundColor Gray
    Write-Host ''
    Wait-Exit
    exit 0
}

if ($Mode -eq 'uninstall') {
    Write-Title 'Alphadia Genesis 繁体中文汉化补丁 —— 卸载'

    $missing = @()
    foreach ($f in $script:Files) {
        if (-not (Test-Path -LiteralPath ((Join-Path $dataDir $f.Dst) + '.orig'))) { $missing += $f.Dst }
    }
    if ($missing.Count -gt 0) {
        Write-Host '[错误] 找不到备份文件，无法自动还原：' -ForegroundColor Red
        foreach ($m in $missing) { Write-Host "        $m.orig" -ForegroundColor Yellow }
        Write-Host ''
        Write-Host '请在 Steam 中右键游戏 → 属性 → 已安装文件 → 验证游戏文件完整性。' -ForegroundColor Yellow
        Wait-Exit
        exit 1
    }

    Write-Host '将把以下文件还原为日文原版：' -ForegroundColor White
    foreach ($f in $script:Files) { Write-Host "  $($f.Dst)" -ForegroundColor Gray }
    Write-Host ''
    if (-not (Assert-NotRunning 'Alphadia')) {
        Write-Host '[警告] 检测到游戏似乎正在运行，请先完全退出游戏。' -ForegroundColor Yellow
        Write-Host ''
    }
    if (-not (Confirm-Action '确认卸载并还原？')) {
        Write-Host '已取消。' -ForegroundColor DarkGray
        exit 0
    }
    Write-Host ''

    foreach ($f in $script:Files) {
        Write-Host "还原 $($f.Dst) ..." -ForegroundColor White
        try {
            Copy-Item -LiteralPath ((Join-Path $dataDir $f.Dst) + '.orig') -Destination (Join-Path $dataDir $f.Dst) -Force
            Write-Host '      完成' -ForegroundColor Gray
        } catch {
            Write-Host "[错误] 还原 $($f.Dst) 失败：$($_.Exception.Message)" -ForegroundColor Red
            Write-Host '       请右键以管理员身份运行。' -ForegroundColor Yellow
            Wait-Exit
            exit 1
        }
    }

    Write-Title '已还原为日文原版'
    Write-Host '备份文件（*.orig）保留在 alphak_Data 目录下，可手动删除。' -ForegroundColor Gray
    Write-Host ''
    Wait-Exit
    exit 0
}
