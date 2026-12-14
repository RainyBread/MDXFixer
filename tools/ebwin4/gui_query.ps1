param(
    [string]$Exe = 'D:\MySoftware\EBWin4\EBWin4.exe',
    [string]$Query = '',
    [string]$Out = 'E:\MyStorage\JapaneseDicts\moopoint_monokakido\_fixtools\out\gui.png',
    [int]$Wait = 7,
    [int]$After = 4,
    [string]$Click = '',
    [int]$ProcessId = 0,
    [string]$KeysAfter = '',
    [string]$ArgLine = '',
    [string]$KeysBefore = ''
)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class W {
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
  [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr hWnd, IntPtr after, int x, int y, int cx, int cy, uint flags);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hWnd, out RECT rect);
  [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr hWnd, IntPtr hdc, uint flags);
  [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
  [DllImport("user32.dll")] public static extern void mouse_event(uint flags, uint dx, uint dy, uint data, UIntPtr extra);
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int Left, Top, Right, Bottom; }
}
"@
if ($ProcessId) {
  $p = Get-Process -Id $ProcessId
} else {
  $p = Start-Process -FilePath $Exe -ArgumentList $ArgLine -PassThru
  Start-Sleep -Seconds $Wait
}
$p.Refresh()
if ($p.HasExited) { Write-Output "exited=$($p.ExitCode)"; exit 1 }
$hwnd = $p.MainWindowHandle
[W]::ShowWindow($hwnd, 9) | Out-Null
[W]::SetWindowPos($hwnd, [IntPtr](-1), 0, 0, 0, 0, 0x0001 -bor 0x0002 -bor 0x0040) | Out-Null
[W]::SetForegroundWindow($hwnd) | Out-Null
Start-Sleep -Milliseconds 1000
$r = New-Object W+RECT
[W]::GetWindowRect($hwnd, [ref]$r) | Out-Null
if ($KeysBefore) {
  [System.Windows.Forms.SendKeys]::SendWait($KeysBefore)
  Start-Sleep -Milliseconds 800
}
if ($Click) {
  $parts = $Click.Split(',')
  [W]::SetCursorPos($r.Left + [int]$parts[0], $r.Top + [int]$parts[1]) | Out-Null
  [W]::mouse_event(0x0002, 0, 0, 0, [UIntPtr]::Zero)
  [W]::mouse_event(0x0004, 0, 0, 0, [UIntPtr]::Zero)
  Start-Sleep -Milliseconds 800
}
if ($Query) {
  Set-Clipboard -Value $Query
  Start-Sleep -Milliseconds 300
  [System.Windows.Forms.SendKeys]::SendWait('^v')
  Start-Sleep -Milliseconds 500
  [System.Windows.Forms.SendKeys]::SendWait('{ENTER}')
  Start-Sleep -Seconds $After
}
if ($KeysAfter) {
  [System.Windows.Forms.SendKeys]::SendWait($KeysAfter)
  Start-Sleep -Seconds 2
}
$w = $r.Right - $r.Left; $h = $r.Bottom - $r.Top
$bmp = New-Object System.Drawing.Bitmap $w, $h
$g2 = [System.Drawing.Graphics]::FromImage($bmp)
$g2.CopyFromScreen($r.Left, $r.Top, 0, 0, (New-Object System.Drawing.Size $w, $h))
$g2.Dispose()
$ok = $true
$dir = Split-Path -Parent $Out
if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir | Out-Null }
$bmp.Save($Out, [System.Drawing.Imaging.ImageFormat]::Png)
$bmp.Dispose()
[W]::SetWindowPos($hwnd, [IntPtr](-2), 0, 0, 0, 0, 0x0001 -bor 0x0002) | Out-Null
Write-Output "pid=$($p.Id) title=$($p.MainWindowTitle) rect=$($r.Left),$($r.Top),${w}x${h} printwindow=$ok saved=$Out"
