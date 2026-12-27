param(
    [switch]$SelfTest,
    [switch]$AdminChecks,
    [switch]$NoOpen,
    [string]$OutputDir = ""
)

$ErrorActionPreference = "Continue"
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}

$ToolDir = Split-Path -Parent $MyInvocation.MyCommand.Path
if ([string]::IsNullOrWhiteSpace($OutputDir)) { $OutputDir = Join-Path $ToolDir "reports" }
New-Item -ItemType Directory -Force -Path $OutputDir | Out-Null
$Stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$LogPath = Join-Path $OutputDir ("pc-health-" + $Stamp + ".log")
$script:Findings = New-Object System.Collections.ArrayList
$script:Sections = New-Object System.Collections.ArrayList

function Log-Line([string]$Text) {
    $line = "[{0}] {1}" -f (Get-Date -Format "HH:mm:ss"), $Text
    Write-Host $line
    Add-Content -LiteralPath $LogPath -Value $line -Encoding UTF8
}
function Add-Finding([string]$Severity, [string]$Title, [string]$Evidence, [string]$Action) {
    [void]$script:Findings.Add([pscustomobject]@{
        Severity = $Severity; Title = $Title; Evidence = $Evidence; Action = $Action
    })
}
function Add-Section([string]$Title, [string]$Body) {
    [void]$script:Sections.Add([pscustomobject]@{ Title = $Title; Body = $Body })
}
function Html-Encode([object]$Value) {
    if ($null -eq $Value) { return "" }
    return [System.Net.WebUtility]::HtmlEncode([string]$Value)
}
function Format-GB([object]$Bytes) {
    if ($null -eq $Bytes -or [double]$Bytes -le 0) { return "نامشخص" }
    return ("{0:N1} GB" -f ([double]$Bytes / 1GB))
}
function Safe-Text([object]$Value) {
    if ($null -eq $Value -or [string]::IsNullOrWhiteSpace([string]$Value)) { return "نامشخص" }
    return ([string]$Value).Trim()
}
function Join-Lines([object[]]$Items) {
    if (-not $Items -or $Items.Count -eq 0) { return "موردی پیدا نشد." }
    return ($Items -join "`r`n")
}
function Test-IsAdmin {
    try {
        $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
        $principal = New-Object Security.Principal.WindowsPrincipal($identity)
        return $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    } catch { return $false }
}
function Get-CimSafe([string]$Class, [string]$Namespace = "root/cimv2") {
    try { return @(Get-CimInstance -ClassName $Class -Namespace $Namespace -ErrorAction Stop) }
    catch { Log-Line ("دسترسی به {0} ممکن نشد: {1}" -f $Class, $_.Exception.Message); return @() }
}

function Add-RuleFindings($Data) {
    foreach ($disk in @($Data.LogicalDisks)) {
        if ($disk.SizeGB -gt 0) {
            $freePct = 100.0 * $disk.FreeGB / $disk.SizeGB
            if ($freePct -lt 5 -or $disk.FreeGB -lt 10) {
                Add-Finding "بحرانی" ("فضای خالی درایو {0} خیلی کم است" -f $disk.Name) ("{0:N1} GB آزاد از {1:N1} GB ({2:N1}٪)" -f $disk.FreeGB, $disk.SizeGB, $freePct) "فایل‌های بزرگ و دانلودهای قدیمی را بررسی کن؛ ویندوز برای آپدیت و حافظه مجازی به فضای خالی نیاز دارد."
            } elseif ($freePct -lt 10 -or $disk.FreeGB -lt 25) {
                Add-Finding "هشدار" ("فضای خالی درایو {0} کم است" -f $disk.Name) ("{0:N1} GB آزاد از {1:N1} GB ({2:N1}٪)" -f $disk.FreeGB, $disk.SizeGB, $freePct) "حداقل حدود ۱۰ تا ۱۵ درصد درایو سیستم را خالی نگه دار."
            }
        }
    }
    if ($Data.RamUsedPct -ge 92) {
        Add-Finding "بحرانی" "مصرف RAM بسیار بالاست" ("{0:N0}٪ RAM در لحظه بررسی استفاده می‌شد." -f $Data.RamUsedPct) "برنامه‌های سنگین بالای گزارش را ببند؛ اگر همیشه بالاست، برنامه‌های شروع خودکار و نشت حافظه را بررسی کن."
    } elseif ($Data.RamUsedPct -ge 82) {
        Add-Finding "هشدار" "مصرف RAM بالاست" ("{0:N0}٪ RAM در لحظه بررسی استفاده می‌شد." -f $Data.RamUsedPct) "برنامه‌های پرمصرف را بررسی کن و بعد از بستن آن‌ها دوباره تست بگیر."
    }
    if ($Data.CpuPct -ge 90) {
        Add-Finding "هشدار" "مصرف CPU در لحظه بررسی بسیار بالاست" ("میانگین نمونه‌برداری: {0:N0}٪" -f $Data.CpuPct) "پروسه‌های بالای گزارش را بررسی کن؛ اگر بدون کار سنگین ادامه دارد، اسکن امنیتی و بررسی درایور لازم است."
    } elseif ($Data.CpuPct -ge 75) {
        Add-Finding "هشدار" "مصرف CPU بالاست" ("میانگین نمونه‌برداری: {0:N0}٪" -f $Data.CpuPct) "اگر در حالت بی‌کاری هم بالاست، پروسه پرمصرف را پیدا و برنامه مربوط را آپدیت یا حذف کن."
    }
    if ($Data.StartupCount -gt 30) {
        Add-Finding "هشدار" "برنامه‌های شروع خودکار زیادند" ("{0} مورد شروع خودکار پیدا شد." -f $Data.StartupCount) "در Task Manager > Startup برنامه‌های غیرضروری را غیرفعال کن؛ آنتی‌ویروس و درایورهای اصلی را نگه دار."
    } elseif ($Data.StartupCount -gt 18) {
        Add-Finding "اطلاع" "برنامه‌های شروع خودکار نسبتاً زیادند" ("{0} مورد شروع خودکار پیدا شد." -f $Data.StartupCount) "موارد غیرضروری را در Task Manager > Startup غیرفعال کن تا بوت سریع‌تر شود."
    }
    if ($Data.DriverErrorCount -gt 0) {
        Add-Finding "هشدار" "دستگاه یا درایور خطادار وجود دارد" ("{0} دستگاه با کد خطای Device Manager پیدا شد." -f $Data.DriverErrorCount) "در Device Manager دستگاه‌های علامت‌دار را از سایت سازنده آپدیت کن؛ درایور ناشناخته را از سایت‌های متفرقه نصب نکن."
    }
    if ($Data.DiskHealthBadCount -gt 0) {
        Add-Finding "بحرانی" "سلامت یک دیسک عادی گزارش نشده است" ("{0} دیسک وضعیت غیر Healthy دارد." -f $Data.DiskHealthBadCount) "همین حالا از فایل‌های مهم پشتیبان بگیر و دیسک را با ابزار سازنده بررسی کن؛ برای تعویض آماده باش."
    }
    if ($Data.BlueScreenCount -gt 0) {
        Add-Finding "بحرانی" "نشانه کرش یا خاموشی ناگهانی دیده شد" ("{0} رویداد مرتبط در ۱۴ روز گذشته ثبت شده است." -f $Data.BlueScreenCount) "تاریخ رویدادها را با نصب درایور/آپدیت اخیر مقایسه کن؛ RAM و دیسک و دما را بررسی کن. فایل‌های مهم را پشتیبان بگیر."
    }
    if ($Data.AppCrashCount -ge 10) {
        Add-Finding "هشدار" "کرش یا هنگ برنامه‌ها زیاد است" ("{0} رویداد کرش/هنگ برنامه در ۱۴ روز گذشته." -f $Data.AppCrashCount) "برنامه تکرارشونده در گزارش را آپدیت، تعمیر یا دوباره نصب کن."
    } elseif ($Data.AppCrashCount -gt 0) {
        Add-Finding "اطلاع" "کرش یا هنگ برنامه ثبت شده است" ("{0} رویداد در ۱۴ روز گذشته." -f $Data.AppCrashCount) "اگر یک برنامه تکرار می‌شود، همان برنامه را آپدیت یا تعمیر کن."
    }
    if ($Data.DiskEventCount -gt 0) {
        Add-Finding "هشدار" "خطای دیسک یا کنترلر ذخیره‌سازی ثبت شده است" ("{0} رویداد دیسک در ۱۴ روز گذشته." -f $Data.DiskEventCount) "پشتیبان بگیر، سلامت SSD/HDD و کابل/اتصال را بررسی کن و بررسی اختیاری chkdsk فقط‌خواندنی را اجرا کن."
    }
    if ($Data.WheaCount -gt 0) {
        Add-Finding "هشدار" "خطای سخت‌افزاری WHEA ثبت شده است" ("{0} رویداد WHEA در ۱۴ روز گذشته." -f $Data.WheaCount) "دما، RAM، منبع تغذیه و اورکلاک را بررسی کن؛ BIOS و درایور چیپست را فقط از سازنده بگیر."
    }
    if ($Data.PendingReboot) {
        Add-Finding "هشدار" "ویندوز منتظر راه‌اندازی مجدد است" "نشانه Pending Reboot در رجیستری دیده شد." "کارها را ذخیره کن و سیستم را یک بار Restart کن؛ بعد دوباره بررسی بگیر."
    }
    if ($Data.PendingUpdates -gt 0) {
        Add-Finding "اطلاع" "آپدیت ویندوز در انتظار است" ("{0} آپدیت نصب‌نشده پیدا شد." -f $Data.PendingUpdates) "از Settings > Windows Update نصب کن و بعد Restart کن."
    }
    if ($Data.UptimeDays -ge 14) {
        Add-Finding "اطلاع" "سیستم مدت زیادی Restart نشده است" ("{0:N1} روز از آخرین بوت گذشته است." -f $Data.UptimeDays) "یک Restart کامل انجام بده؛ Shutdown سریع جای Restart را نمی‌گیرد."
    }
    if ($Data.MaxTempC -ge 90) {
        Add-Finding "بحرانی" "دمای گزارش‌شده بسیار بالاست" ("بیشینه سنسور در دسترس: {0:N0} درجه سانتی‌گراد" -f $Data.MaxTempC) "بار سنگین را متوقف کن، فن و گردوغبار و جریان هوا را بررسی کن."
    } elseif ($Data.MaxTempC -ge 80) {
        Add-Finding "هشدار" "دمای گزارش‌شده بالاست" ("بیشینه سنسور در دسترس: {0:N0} درجه سانتی‌گراد" -f $Data.MaxTempC) "فن‌ها، گردوغبار، خمیر حرارتی و جریان هوای کیس را بررسی کن."
    }
    if ($script:Findings.Count -eq 0) {
        Add-Finding "خوب" "مشکل واضحی در بررسی خودکار پیدا نشد" "قوانین اصلی سلامت، فضا، RAM، CPU، درایور و رویدادهای اخیر هشدار جدی ندادند." "اگر کندی یا کرش ادامه دارد، گزارش را نگه دار و زمان دقیق مشکل بعدی را یادداشت کن تا با Event Log مقایسه شود."
    }
}

function Build-Reports($Data, [string]$Mode) {
    $severityOrder = @{ "بحرانی" = 0; "هشدار" = 1; "اطلاع" = 2; "خوب" = 3 }
    $sorted = @($script:Findings | Sort-Object { $severityOrder[$_.Severity] }, Title)
    $txt = New-Object System.Collections.ArrayList
    [void]$txt.Add("گزارش بررسی سلامت کامپیوتر و ویندوز")
    [void]$txt.Add("تاریخ: " + (Get-Date -Format "yyyy-MM-dd HH:mm:ss"))
    [void]$txt.Add("حالت: " + $Mode)
    [void]$txt.Add("")
    [void]$txt.Add("=== نتیجه و اقدام‌ها ===")
    foreach ($f in $sorted) {
        [void]$txt.Add(("[{0}] {1}" -f $f.Severity, $f.Title))
        [void]$txt.Add("شواهد: " + $f.Evidence)
        [void]$txt.Add("اقدام پیشنهادی: " + $f.Action)
        [void]$txt.Add("")
    }
    foreach ($s in $script:Sections) {
        [void]$txt.Add("=== " + $s.Title + " ===")
        [void]$txt.Add($s.Body)
        [void]$txt.Add("")
    }
    [void]$txt.Add("توجه: این ابزار به‌صورت پیش‌فرض فقط می‌خواند؛ چیزی حذف یا تعمیر نمی‌کند. بررسی‌های مدیریتی اختیاری فقط اسکن هستند و تعمیر خودکار انجام نمی‌دهند.")
    $txtPath = Join-Path $OutputDir ("pc-health-" + $Stamp + ".txt")
    Set-Content -LiteralPath $txtPath -Value ($txt -join "`r`n") -Encoding UTF8

    $rows = ""
    foreach ($f in $sorted) {
        $class = "info"
        if ($f.Severity -eq "بحرانی") { $class = "critical" }
        elseif ($f.Severity -eq "هشدار") { $class = "warning" }
        elseif ($f.Severity -eq "خوب") { $class = "ok" }
        $rows += "<tr class='$class'><td>$(Html-Encode $f.Severity)</td><td><b>$(Html-Encode $f.Title)</b><br>$(Html-Encode $f.Evidence)</td><td>$(Html-Encode $f.Action)</td></tr>`n"
    }
    $sectionHtml = ""
    foreach ($s in $script:Sections) {
        $sectionHtml += "<section><h2>$(Html-Encode $s.Title)</h2><pre>$(Html-Encode $s.Body)</pre></section>`n"
    }
    $html = @"
<!doctype html>
<html lang="fa" dir="rtl"><head><meta charset="utf-8">
<title>گزارش سلامت کامپیوتر</title>
<style>
body{font-family:Tahoma,Arial,sans-serif;background:#f5f6f8;color:#17202a;margin:24px;line-height:1.8}
main{max-width:1100px;margin:auto;background:white;padding:24px;border-radius:14px;box-shadow:0 2px 14px #0002}
table{width:100%;border-collapse:collapse}th,td{border:1px solid #d8dde5;padding:10px;vertical-align:top;text-align:right}
th{background:#eef2f7}.critical{background:#ffe3e3}.warning{background:#fff3cd}.ok{background:#e4f6e8}.info{background:#eef6ff}
pre{white-space:pre-wrap;word-break:break-word;background:#f7f8fa;border:1px solid #e1e5eb;border-radius:10px;padding:14px;direction:rtl;text-align:right}
.small{color:#5b6774}
</style></head><body><main>
<h1>گزارش بررسی سلامت کامپیوتر و ویندوز</h1>
<p class="small">تاریخ: $(Get-Date -Format "yyyy-MM-dd HH:mm:ss") | حالت: $(Html-Encode $Mode)</p>
<h2>نتیجه و اقدام‌ها</h2>
<table><tr><th>شدت</th><th>مشکل و شواهد</th><th>اقدام پیشنهادی</th></tr>
$rows</table>
$sectionHtml
<p class="small">این ابزار به‌صورت پیش‌فرض فقط می‌خواند؛ چیزی حذف یا تعمیر نمی‌کند.</p>
</main></body></html>
"@
    $htmlPath = Join-Path $OutputDir ("pc-health-" + $Stamp + ".html")
    Set-Content -LiteralPath $htmlPath -Value $html -Encoding UTF8
    return [pscustomobject]@{ Txt = $txtPath; Html = $htmlPath; Findings = $sorted }
}

function Invoke-SelfTest {
    Log-Line "شروع خودآزمایی با داده مصنوعی..."
    $data = [pscustomobject]@{
        LogicalDisks = @([pscustomobject]@{ Name="C:"; SizeGB=500; FreeGB=20 })
        RamUsedPct = 95; CpuPct = 40; StartupCount = 35; DriverErrorCount = 1
        DiskHealthBadCount = 0; BlueScreenCount = 1; AppCrashCount = 12
        DiskEventCount = 2; WheaCount = 1; PendingReboot = $true
        PendingUpdates = 3; UptimeDays = 20; MaxTempC = 0
    }
    Add-RuleFindings $data
    Add-Section "داده مصنوعی" "این بخش فقط برای تست ساخت گزارش است."
    $report = Build-Reports $data "SelfTest"
    $text = Get-Content -LiteralPath $report.Txt -Raw -Encoding UTF8
    $checks = @("فضای خالی", "مصرف RAM", "برنامه‌های شروع خودکار", "کرش", "اقدام پیشنهادی")
    foreach ($check in $checks) {
        if ($text -notlike ("*" + $check + "*")) { throw ("SelfTest failed: missing " + $check) }
    }
    if (-not (Test-Path -LiteralPath $report.Html)) { throw "SelfTest failed: HTML missing" }
    Log-Line ("SelfTest PASS: {0}" -f $report.Txt)
    Write-Host "SELFTEST PASS"
    return 0
}

function Get-RecentEvents {
    $since = (Get-Date).AddDays(-14)
    $queries = @(
        @{ Name="System"; Ids=@(41,6008,1001,7,51,153,4101,17,18,19) },
        @{ Name="Application"; Ids=@(1000,1001,1002) }
    )
    $events = New-Object System.Collections.ArrayList
    foreach ($q in $queries) {
        try {
            $found = Get-WinEvent -FilterHashtable @{ LogName=$q.Name; Id=$q.Ids; StartTime=$since } -ErrorAction Stop
            foreach ($e in @($found)) { [void]$events.Add($e) }
        } catch {
            if ($_.Exception.Message -notmatch "No events were found") {
                Log-Line ("خواندن Event Log {0} ممکن نشد: {1}" -f $q.Name, $_.Exception.Message)
            }
        }
    }
    return @($events | Sort-Object TimeCreated -Descending)
}

function Get-PendingUpdateCount {
    $job = Start-Job -ScriptBlock {
        try {
            $session = New-Object -ComObject Microsoft.Update.Session
            $searcher = $session.CreateUpdateSearcher()
            $result = $searcher.Search("IsInstalled=0 and IsHidden=0")
            return $result.Updates.Count
        } catch { return -1 }
    }
    if (Wait-Job $job -Timeout 45) {
        $value = Receive-Job $job
        Remove-Job $job -Force
        return [int]$value
    }
    Stop-Job $job -ErrorAction SilentlyContinue
    Remove-Job $job -Force -ErrorAction SilentlyContinue
    return -1
}

function Invoke-AdminScans {
    $lines = New-Object System.Collections.ArrayList
    if (-not $AdminChecks) {
        [void]$lines.Add("اجرا نشد. برای اسکن اختیاری SFC/DISM/chkdsk، در START.bat گزینه Y را انتخاب کن و ابزار را با Run as administrator اجرا کن.")
        return ($lines -join "`r`n")
    }
    if (-not (Test-IsAdmin)) {
        [void]$lines.Add("درخواست اسکن مدیریتی داده شد، اما PowerShell با دسترسی Administrator اجرا نشده است؛ هیچ اسکنی انجام نشد.")
        Add-Finding "اطلاع" "اسکن مدیریتی انجام نشد" "دسترسی Administrator وجود نداشت." "اگر لازم است، START.bat را با Run as administrator اجرا کن و گزینه Y را بزن."
        return ($lines -join "`r`n")
    }
    $commands = @(
        @{ Name="SFC verifyonly"; File="sfc.exe"; Args="/verifyonly" },
        @{ Name="DISM ScanHealth"; File="DISM.exe"; Args="/Online /Cleanup-Image /ScanHealth" },
        @{ Name="CHKDSK read-only C:"; File="chkdsk.exe"; Args="C:" }
    )
    foreach ($cmd in $commands) {
        Log-Line ("اسکن اختیاری: {0} (بدون تعمیر خودکار)" -f $cmd.Name)
        [void]$lines.Add("--- " + $cmd.Name + " ---")
        try {
            $output = & $cmd.File $cmd.Args.Split(" ") 2>&1 | Out-String
            [void]$lines.Add($output.Trim())
            [void]$lines.Add("Exit code: " + $LASTEXITCODE)
        } catch {
            [void]$lines.Add("خطا: " + $_.Exception.Message)
        }
    }
    return ($lines -join "`r`n")
}

function Invoke-RealCheck {
    Log-Line "[1/8] خواندن مشخصات سخت‌افزار..."
    $osList = Get-CimSafe "Win32_OperatingSystem"
    $os = $null; if ($osList.Count -gt 0) { $os = $osList[0] }
    $computerList = Get-CimSafe "Win32_ComputerSystem"
    $computer = $null; if ($computerList.Count -gt 0) { $computer = $computerList[0] }
    $cpus = Get-CimSafe "Win32_Processor"
    $ramModules = Get-CimSafe "Win32_PhysicalMemory"
    $gpus = Get-CimSafe "Win32_VideoController"
    $boards = Get-CimSafe "Win32_BaseBoard"
    $biosList = Get-CimSafe "Win32_BIOS"
    $diskDrives = Get-CimSafe "Win32_DiskDrive"
    $logical = @(Get-CimSafe "Win32_LogicalDisk" | Where-Object { $_.DriveType -eq 3 })

    $hardware = New-Object System.Collections.ArrayList
    if ($computer) { [void]$hardware.Add(("سیستم: {0} {1}" -f (Safe-Text $computer.Manufacturer), (Safe-Text $computer.Model))) }
    foreach ($cpu in $cpus) {
        [void]$hardware.Add(("CPU: {0} | هسته فیزیکی: {1} | رشته: {2} | سرعت نامی: {3} MHz" -f (Safe-Text $cpu.Name), $cpu.NumberOfCores, $cpu.NumberOfLogicalProcessors, $cpu.MaxClockSpeed))
    }
    $ramTotal = 0
    foreach ($ram in $ramModules) {
        $ramTotal += [double]$ram.Capacity
        [void]$hardware.Add(("RAM: {0} | {1} | سرعت: {2} MHz | سازنده: {3}" -f (Safe-Text $ram.DeviceLocator), (Format-GB $ram.Capacity), (Safe-Text $ram.Speed), (Safe-Text $ram.Manufacturer)))
    }
    foreach ($gpu in $gpus) {
        [void]$hardware.Add(("GPU: {0} | حافظه گزارش‌شده: {1} | درایور: {2} | تاریخ درایور: {3}" -f (Safe-Text $gpu.Name), (Format-GB $gpu.AdapterRAM), (Safe-Text $gpu.DriverVersion), (Safe-Text $gpu.DriverDate)))
    }
    foreach ($board in $boards) { [void]$hardware.Add(("مادربرد: {0} {1} | نسخه: {2}" -f (Safe-Text $board.Manufacturer), (Safe-Text $board.Product), (Safe-Text $board.Version))) }
    foreach ($bios in $biosList) { [void]$hardware.Add(("BIOS/UEFI: {0} | نسخه: {1} | تاریخ: {2}" -f (Safe-Text $bios.Manufacturer), (Safe-Text $bios.SMBIOSBIOSVersion), (Safe-Text $bios.ReleaseDate))) }
    Add-Section "مشخصات سخت‌افزار" (Join-Lines @($hardware))

    Log-Line "[2/8] بررسی دیسک و فضای خالی..."
    $diskLines = New-Object System.Collections.ArrayList
    $logicalData = @()
    foreach ($d in $logical) {
        $sizeGB = [double]$d.Size / 1GB; $freeGB = [double]$d.FreeSpace / 1GB
        $logicalData += [pscustomobject]@{ Name=$d.DeviceID; SizeGB=$sizeGB; FreeGB=$freeGB }
        [void]$diskLines.Add(("{0} {1} | حجم: {2:N1} GB | آزاد: {3:N1} GB ({4:N1}٪)" -f $d.DeviceID, (Safe-Text $d.VolumeName), $sizeGB, $freeGB, (100*$freeGB/[Math]::Max($sizeGB,0.01))))
    }
    foreach ($d in $diskDrives) {
        [void]$diskLines.Add(("دیسک فیزیکی: {0} | {1} | رابط: {2} | وضعیت CIM: {3}" -f (Safe-Text $d.Model), (Format-GB $d.Size), (Safe-Text $d.InterfaceType), (Safe-Text $d.Status)))
    }
    $diskHealthBad = 0
    try {
        $physicalDisks = @(Get-PhysicalDisk -ErrorAction Stop)
        foreach ($pd in $physicalDisks) {
            [void]$diskLines.Add(("سلامت دیسک: {0} | نوع: {1} | HealthStatus: {2} | OperationalStatus: {3}" -f (Safe-Text $pd.FriendlyName), (Safe-Text $pd.MediaType), (Safe-Text $pd.HealthStatus), (($pd.OperationalStatus) -join ",")))
            if ([string]$pd.HealthStatus -ne "Healthy") { $diskHealthBad++ }
            try {
                $rel = $pd | Get-StorageReliabilityCounter -ErrorAction Stop
                [void]$diskLines.Add(("  Reliability: دما={0} | Wear={1} | خطای خواندن={2} | خطای نوشتن={3} | ساعات کار={4}" -f (Safe-Text $rel.Temperature), (Safe-Text $rel.Wear), (Safe-Text $rel.ReadErrorsTotal), (Safe-Text $rel.WriteErrorsTotal), (Safe-Text $rel.PowerOnHours)))
            } catch {}
        }
    } catch {
        [void]$diskLines.Add("Get-PhysicalDisk در دسترس نبود؛ وضعیت CIM و Event Log بررسی شد.")
    }
    Add-Section "دیسک و ذخیره‌سازی" (Join-Lines @($diskLines))

    Log-Line "[3/8] نمونه‌برداری CPU و RAM و پروسه‌های پرمصرف..."
    $cpuPct = 0
    try {
        $samples = @()
        for ($i=0; $i -lt 3; $i++) {
            $counter = Get-Counter "\Processor(_Total)\% Processor Time" -ErrorAction Stop
            $samples += [double]$counter.CounterSamples[0].CookedValue
            Start-Sleep -Milliseconds 700
        }
        $cpuPct = ($samples | Measure-Object -Average).Average
    } catch {
        $loads = @($cpus | ForEach-Object { [double]$_.LoadPercentage })
        if ($loads.Count -gt 0) { $cpuPct = ($loads | Measure-Object -Average).Average }
    }
    $ramUsedPct = 0; $ramFreeGB = 0; $ramTotalGB = $ramTotal / 1GB
    if ($os) {
        $ramTotalGB = [double]$os.TotalVisibleMemorySize / 1MB
        $ramFreeGB = [double]$os.FreePhysicalMemory / 1MB
        if ($ramTotalGB -gt 0) { $ramUsedPct = 100 * (1 - ($ramFreeGB / $ramTotalGB)) }
    }
    $processes = @(Get-Process -ErrorAction SilentlyContinue)
    $topRam = @($processes | Sort-Object WorkingSet64 -Descending | Select-Object -First 10)
    $topCpu = @($processes | Sort-Object CPU -Descending | Select-Object -First 10)
    $perfLines = New-Object System.Collections.ArrayList
    [void]$perfLines.Add(("CPU نمونه‌برداری‌شده: {0:N0}٪" -f $cpuPct))
    [void]$perfLines.Add(("RAM: {0:N1} GB از {1:N1} GB استفاده‌شده ({2:N0}٪) | آزاد: {3:N1} GB" -f ($ramTotalGB-$ramFreeGB), $ramTotalGB, $ramUsedPct, $ramFreeGB))
    [void]$perfLines.Add("")
    [void]$perfLines.Add("پرمصرف‌ترین‌ها از نظر RAM:")
    foreach ($p in $topRam) { [void]$perfLines.Add(("- {0} (PID {1}): {2:N0} MB" -f $p.ProcessName, $p.Id, ($p.WorkingSet64/1MB))) }
    [void]$perfLines.Add("")
    [void]$perfLines.Add("بیشترین زمان CPU انباشته از شروع پروسه (سرعت لحظه‌ای نیست):")
    foreach ($p in $topCpu) { [void]$perfLines.Add(("- {0} (PID {1}): {2:N0} ثانیه CPU" -f $p.ProcessName, $p.Id, [double]$p.CPU)) }
    try {
        $diskCounter = Get-Counter "\PhysicalDisk(_Total)\% Disk Time" -ErrorAction Stop
        [void]$perfLines.Add("")
        [void]$perfLines.Add(("Disk Time نمونه لحظه‌ای: {0:N0}٪" -f [double]$diskCounter.CounterSamples[0].CookedValue))
    } catch {}
    Add-Section "عملکرد و علت‌های احتمالی کندی" (Join-Lines @($perfLines))

    Log-Line "[4/8] بررسی برنامه‌های شروع خودکار، سرویس‌ها و درایورها..."
    $startup = Get-CimSafe "Win32_StartupCommand"
    $startupLines = New-Object System.Collections.ArrayList
    [void]$startupLines.Add(("تعداد شروع خودکار: {0}" -f $startup.Count))
    foreach ($s in @($startup | Sort-Object Name | Select-Object -First 60)) {
        [void]$startupLines.Add(("- {0} | {1}" -f (Safe-Text $s.Name), (Safe-Text $s.Command)))
    }
    Add-Section "برنامه‌های شروع خودکار" (Join-Lines @($startupLines))

    $services = @(Get-CimSafe "Win32_Service" | Where-Object { $_.StartMode -eq "Auto" -and $_.State -ne "Running" })
    $serviceLines = New-Object System.Collections.ArrayList
    [void]$serviceLines.Add(("سرویس‌های Auto که در حال اجرا نیستند: {0} (بعضی‌ها طبیعی‌اند و با تأخیر یا trigger شروع می‌شوند)" -f $services.Count))
    foreach ($s in @($services | Sort-Object DisplayName | Select-Object -First 40)) {
        [void]$serviceLines.Add(("- {0} [{1}] | وضعیت: {2} | ExitCode: {3}" -f (Safe-Text $s.DisplayName), (Safe-Text $s.Name), (Safe-Text $s.State), (Safe-Text $s.ExitCode)))
    }
    Add-Section "سرویس‌های ویندوز" (Join-Lines @($serviceLines))

    $driverErrors = @(Get-CimSafe "Win32_PnPEntity" | Where-Object { $_.ConfigManagerErrorCode -ne 0 })
    $driverLines = New-Object System.Collections.ArrayList
    [void]$driverLines.Add(("دستگاه‌های دارای خطای Device Manager: {0}" -f $driverErrors.Count))
    foreach ($d in $driverErrors) {
        [void]$driverLines.Add(("- {0} | کد خطا: {1} | وضعیت: {2}" -f (Safe-Text $d.Name), $d.ConfigManagerErrorCode, (Safe-Text $d.Status)))
    }
    Add-Section "درایورها و دستگاه‌ها" (Join-Lines @($driverLines))

    Log-Line "[5/8] بررسی نسخه ویندوز، آپدیت و Restart..."
    $uptimeDays = 0; $lastBoot = "نامشخص"
    if ($os -and $os.LastBootUpTime) {
        $bootTime = [datetime]$os.LastBootUpTime
        $lastBoot = $bootTime.ToString("yyyy-MM-dd HH:mm:ss")
        $uptimeDays = ((Get-Date) - $bootTime).TotalDays
    }
    $pendingReboot = $false
    $rebootKeys = @(
        "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending",
        "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired",
        "HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager"
    )
    foreach ($key in $rebootKeys) {
        if (Test-Path $key) {
            if ($key -like "*Session Manager") {
                try {
                    $pending = Get-ItemProperty -Path $key -Name PendingFileRenameOperations -ErrorAction Stop
                    if ($pending.PendingFileRenameOperations) { $pendingReboot = $true }
                } catch {}
            } else { $pendingReboot = $true }
        }
    }
    Log-Line "بررسی آپدیت‌های نصب‌نشده ویندوز (حداکثر ۴۵ ثانیه)..."
    $pendingUpdates = Get-PendingUpdateCount
    $hotfixLines = @()
    try {
        $hotfixes = @(Get-HotFix -ErrorAction Stop | Sort-Object InstalledOn -Descending | Select-Object -First 5)
        foreach ($h in $hotfixes) { $hotfixLines += ("- {0} | {1} | {2}" -f $h.HotFixID, (Safe-Text $h.Description), (Safe-Text $h.InstalledOn)) }
    } catch {}
    $windowsLines = New-Object System.Collections.ArrayList
    if ($os) {
        [void]$windowsLines.Add(("ویندوز: {0} | نسخه: {1} | Build: {2} | معماری: {3}" -f (Safe-Text $os.Caption), (Safe-Text $os.Version), (Safe-Text $os.BuildNumber), (Safe-Text $os.OSArchitecture)))
    }
    [void]$windowsLines.Add("آخرین بوت: " + $lastBoot)
    [void]$windowsLines.Add(("مدت روشن بودن: {0:N1} روز" -f $uptimeDays))
    [void]$windowsLines.Add("Pending Reboot: " + $(if ($pendingReboot) { "بله" } else { "خیر" }))
    if ($pendingUpdates -ge 0) { [void]$windowsLines.Add("آپدیت نصب‌نشده پیدا‌شده: " + $pendingUpdates) }
    else { [void]$windowsLines.Add("بررسی آپدیت نصب‌نشده در زمان مقرر پاسخ نداد یا در دسترس نبود.") }
    if ($hotfixLines.Count -gt 0) {
        [void]$windowsLines.Add("آخرین Hotfixها:")
        foreach ($line in $hotfixLines) { [void]$windowsLines.Add($line) }
    }
    Add-Section "ویندوز و آپدیت" (Join-Lines @($windowsLines))

    Log-Line "[6/8] خواندن کرش‌ها و Event Log چهارده روز گذشته..."
    $events = Get-RecentEvents
    $blueIds = @(41,6008,1001)
    $blueCount = @($events | Where-Object { $_.LogName -eq "System" -and $blueIds -contains $_.Id }).Count
    $appCrashCount = @($events | Where-Object { $_.LogName -eq "Application" -and @(1000,1001,1002) -contains $_.Id }).Count
    $diskEventCount = @($events | Where-Object { $_.LogName -eq "System" -and @(7,51,153) -contains $_.Id }).Count
    $wheaCount = @($events | Where-Object { $_.ProviderName -match "WHEA" -or @(17,18,19) -contains $_.Id }).Count
    $eventLines = New-Object System.Collections.ArrayList
    [void]$eventLines.Add(("رویدادهای مرتبط پیدا‌شده: {0}" -f $events.Count))
    foreach ($e in @($events | Select-Object -First 60)) {
        $message = ([string]$e.Message -replace "\s+", " ").Trim()
        if ($message.Length -gt 260) { $message = $message.Substring(0,260) + "..." }
        [void]$eventLines.Add(("- {0} | {1} | ID {2} | {3} | {4}" -f $e.TimeCreated.ToString("yyyy-MM-dd HH:mm"), $e.LogName, $e.Id, (Safe-Text $e.ProviderName), $message))
    }
    Add-Section "کرش، هنگ و رویدادهای مهم ۱۴ روز گذشته" (Join-Lines @($eventLines))

    $reliability = Get-CimSafe "Win32_ReliabilityRecords"
    $relLines = New-Object System.Collections.ArrayList
    if ($reliability.Count -eq 0) {
        [void]$relLines.Add("رکورد Reliability در دسترس نبود یا خالی بود.")
    } else {
        foreach ($r in @($reliability | Sort-Object TimeGenerated -Descending | Select-Object -First 30)) {
            [void]$relLines.Add(("- {0} | {1} | {2}" -f (Safe-Text $r.TimeGenerated), (Safe-Text $r.SourceName), (Safe-Text $r.ProductName)))
        }
    }
    Add-Section "Reliability Records" (Join-Lines @($relLines))

    Log-Line "[7/8] بررسی سنسور دما و فن در صورت دسترسی..."
    $maxTempC = 0
    $sensorLines = New-Object System.Collections.ArrayList
    $thermal = Get-CimSafe "MSAcpi_ThermalZoneTemperature" "root/wmi"
    foreach ($t in $thermal) {
        $tempC = ([double]$t.CurrentTemperature / 10) - 273.15
        if ($tempC -gt $maxTempC) { $maxTempC = $tempC }
        [void]$sensorLines.Add(("سنسور حرارتی ACPI: {0:N0} درجه سانتی‌گراد" -f $tempC))
    }
    $fans = Get-CimSafe "Win32_Fan"
    foreach ($fan in $fans) {
        [void]$sensorLines.Add(("فن: {0} | وضعیت: {1} | سرعت دلخواه: {2}" -f (Safe-Text $fan.Name), (Safe-Text $fan.Status), (Safe-Text $fan.DesiredSpeed)))
    }
    if ($sensorLines.Count -eq 0) {
        [void]$sensorLines.Add("سنسور دما/فن از طریق ابزار داخلی ویندوز در دسترس نبود. برای دمای دقیق CPU/GPU از HWiNFO یا نرم‌افزار سازنده استفاده کن؛ این ابزار درایور ناامن نصب نمی‌کند.")
    }
    Add-Section "دما و فن" (Join-Lines @($sensorLines))

    Log-Line "[8/8] ساخت نتیجه‌گیری و گزارش..."
    $data = [pscustomobject]@{
        LogicalDisks = $logicalData; RamUsedPct = $ramUsedPct; CpuPct = $cpuPct
        StartupCount = $startup.Count; DriverErrorCount = $driverErrors.Count
        DiskHealthBadCount = $diskHealthBad; BlueScreenCount = $blueCount
        AppCrashCount = $appCrashCount; DiskEventCount = $diskEventCount
        WheaCount = $wheaCount; PendingReboot = $pendingReboot
        PendingUpdates = $pendingUpdates; UptimeDays = $uptimeDays; MaxTempC = $maxTempC
    }
    Add-RuleFindings $data
    $adminBody = Invoke-AdminScans
    Add-Section "بررسی‌های مدیریتی اختیاری (فقط اسکن، بدون تعمیر)" $adminBody
    $report = Build-Reports $data "بررسی واقعی، فقط‌خواندنی"
    Log-Line ("گزارش HTML: {0}" -f $report.Html)
    Log-Line ("گزارش TXT: {0}" -f $report.Txt)
    Write-Host ""
    Write-Host "تمام شد. گزارش در پوشه reports ساخته شد:"
    Write-Host $report.Html
    if (-not $NoOpen) {
        try { Start-Process $report.Html } catch {}
    }
    return 0
}

try {
    Log-Line "شروع بررسی سلامت کامپیوتر؛ حالت پیش‌فرض فقط‌خواندنی است."
    if ($SelfTest) { exit (Invoke-SelfTest) }
    exit (Invoke-RealCheck)
} catch {
    Log-Line ("خطای اصلی: " + $_.Exception.Message)
    Write-Host "بررسی کامل نشد. فایل log در پوشه reports را بررسی کن:"
    Write-Host $LogPath
    exit 1
}
