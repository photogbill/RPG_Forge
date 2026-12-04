param([int]$LimitMB = 300)
# Push size guard: counts the new or changed files this push would carry and stops over the limit.
$names = & git -c core.quotepath=off diff --cached --name-only --diff-filter=AM '@{u}' 2>$null
if ($LASTEXITCODE -ne 0) { $names = & git -c core.quotepath=off diff --cached --name-only --diff-filter=AM 2>$null }
$total = 0
$rows = @()
foreach ($p in @($names)) {
  if ([string]::IsNullOrWhiteSpace($p)) { continue }
  if (Test-Path -LiteralPath $p -PathType Leaf) {
    $s = (Get-Item -LiteralPath $p).Length
    $total += $s
    $rows += [pscustomobject]@{ MB = [math]::Round($s / 1MB, 1); File = $p }
  }
}
Write-Host ("-- this push would carry {0:N1} MB in {1} new or changed files" -f ($total / 1MB), $rows.Count)
if ($total -gt ($LimitMB * 1MB)) {
  Write-Host ""
  Write-Host ("STOPPED: that is over the {0} MB guard. The largest files:" -f $LimitMB)
  $rows | Sort-Object MB -Descending | Select-Object -First 15 | ForEach-Object { Write-Host ("  {0,8:N1} MB  {1}" -f $_.MB, $_.File) }
  Write-Host "By top folder:"
  $rows | Group-Object { ($_.File -split '/')[0] } | ForEach-Object {
    [pscustomobject]@{ MB = [math]::Round(($_.Group | Measure-Object -Property MB -Sum).Sum, 1); Folder = $_.Name }
  } | Sort-Object MB -Descending | Select-Object -First 8 | ForEach-Object { Write-Host ("  {0,8:N1} MB  {1}" -f $_.MB, $_.Folder) }
  exit 3
}
exit 0
