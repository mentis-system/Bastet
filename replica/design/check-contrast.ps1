# WCAG 2 contrast check for tokens.json - PowerShell port of the replica-design
# skill's contrast.py algorithm (thresholds: normal text 4.5:1, large 3:1, ui 3:1).
# Usage: powershell -ExecutionPolicy Bypass -File check-contrast.ps1
# Exit code 1 when any pair fails AA (same gate as the skill script).
param(
  [string]$TokensPath = (Join-Path $PSScriptRoot 'tokens.json')
)
$ErrorActionPreference = 'Stop'

function To-Rgb([string]$hex) {
  $h = $hex.TrimStart('#')
  if ($h.Length -eq 3) { $h = ($h[0].ToString() * 2) + ($h[1].ToString() * 2) + ($h[2].ToString() * 2) }
  return @([Convert]::ToInt32($h.Substring(0,2),16), [Convert]::ToInt32($h.Substring(2,2),16), [Convert]::ToInt32($h.Substring(4,2),16))
}
function Luminance([double[]]$rgb) {
  $lin = $rgb | ForEach-Object {
    $c = $_ / 255.0
    if ($c -le 0.04045) { $c } else { [Math]::Pow(($c + 0.055) / 1.055, 2.4) }
  }
  return 0.2126 * $lin[0] + 0.7152 * $lin[1] + 0.0722 * $lin[2]
}
function Ratio([string]$fg, [string]$bg) {
  $la = Luminance (To-Rgb $fg); $lb = Luminance (To-Rgb $bg)
  $hi = [Math]::Max($la, $lb); $lo = [Math]::Min($la, $lb)
  return ($hi + 0.05) / ($lo + 0.05)
}

$tokens = Get-Content -LiteralPath $TokensPath -Raw -Encoding UTF8 | ConvertFrom-Json
$themes = @( @{ name = 'dark'; cols = $tokens.color }, @{ name = 'light'; cols = $tokens.'color-light' } )

$fails = 0; $total = 0
foreach ($t in $themes) {
  Write-Host ('== theme: ' + $t.name + ' ==')
  foreach ($p in $tokens.pairs) {
    $fgName = $p[0]; $bgName = $p[1]
    $kind = 'normal'; if ($p.Count -gt 2) { $kind = $p[2] }
    $need = 4.5; if ($kind -eq 'large' -or $kind -eq 'ui') { $need = 3.0 }
    $fg = $t.cols.$fgName; $bg = $t.cols.$bgName
    if (-not $fg -or -not $bg) {
      Write-Host ('  ??  ' + $fgName + ' on ' + $bgName + ' - unknown token')
      $fails++; $total++; continue
    }
    $r = Ratio $fg $bg; $total++
    $ok = $r -ge $need
    if (-not $ok) { $fails++ }
    $verdict = 'PASS'; if (-not $ok) { $verdict = 'FAIL' }
    $line = '{0} {1,6:N2}:1  {2,-16} on {3,-12} fg {4} bg {5} [{6} >= {7}]' -f $verdict, $r, $fgName, $bgName, $fg, $bg, $kind, $need
    Write-Host $line
  }
}
Write-Host ''
Write-Host ('{0} pairs checked, {1} failing AA' -f $total, $fails)
if ($fails -gt 0) { exit 1 }
