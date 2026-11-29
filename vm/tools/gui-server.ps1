# Runs inside the VM, in the logged-on user's desktop session (started by gui.sh), and executes
# the commands written to C:\Users\Public\gui\cmd.txt, one per line:
#   click X Y | double X Y | right X Y | scroll X Y CLICKS | move X Y | sleep MS
#   type TEXT (literal text, any keyboard layout) | keys SENDKEYS (e.g. {ENTER}, ^a, %{F4})
# Mouse input over VNC does not reach Windows in UTM VMs, hence this helper.
Add-Type @"
using System;
using System.Runtime.InteropServices;
public static class Mouse {
    [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
    [DllImport("user32.dll")] public static extern void mouse_event(uint flags, uint dx, uint dy, int data, UIntPtr extra);
    public static void Click(int x, int y, string kind) {
        SetCursorPos(x, y);
        System.Threading.Thread.Sleep(120);
        uint down = kind == "right" ? 0x0008u : 0x0002u;
        uint up = kind == "right" ? 0x0010u : 0x0004u;
        int n = kind == "double" ? 2 : 1;
        for (int i = 0; i < n; i++) {
            mouse_event(down, 0, 0, 0, UIntPtr.Zero);
            mouse_event(up, 0, 0, 0, UIntPtr.Zero);
            System.Threading.Thread.Sleep(70);
        }
    }
    public static void Scroll(int x, int y, int clicks) {
        SetCursorPos(x, y);
        System.Threading.Thread.Sleep(80);
        mouse_event(0x0800, 0, 0, clicks * 120, UIntPtr.Zero);
    }
}
"@
Add-Type -AssemblyName System.Windows.Forms
$dir = 'C:\Users\Public\gui'
New-Item -ItemType Directory -Force $dir | Out-Null
while ($true) {
    $cmd = Join-Path $dir 'cmd.txt'
    if (Test-Path $cmd) {
        $lines = Get-Content $cmd
        Remove-Item $cmd -Force
        foreach ($line in $lines) {
            $p = $line -split '\s+'
            switch ($p[0]) {
                'click'  { [Mouse]::Click([int]$p[1], [int]$p[2], 'left') }
                'double' { [Mouse]::Click([int]$p[1], [int]$p[2], 'double') }
                'right'  { [Mouse]::Click([int]$p[1], [int]$p[2], 'right') }
                'scroll' { [Mouse]::Scroll([int]$p[1], [int]$p[2], [int]$p[3]) }
                'move'   { [Mouse]::SetCursorPos([int]$p[1], [int]$p[2]) | Out-Null }
                'sleep'  { Start-Sleep -Milliseconds ([int]$p[1]) }
                'type'   { [System.Windows.Forms.SendKeys]::SendWait((($line -replace '^type\s', '') -replace '[+^%~(){}\[\]]', '{$0}')) }
                'keys'   { [System.Windows.Forms.SendKeys]::SendWait(($line -replace '^keys\s', '')) }
            }
        }
        Set-Content (Join-Path $dir 'done.txt') (Get-Date -Format o)
    }
    Start-Sleep -Milliseconds 150
}
