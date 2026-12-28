$ErrorActionPreference = "SilentlyContinue"
$ip = Get-NetIPAddress -AddressFamily IPv4 |
  Where-Object { $_.IPAddress -notlike "127.*" -and $_.IPAddress -notlike "169.254.*" -and $_.InterfaceAlias -notmatch "VMware|Virtual|Loopback" -and $_.PrefixOrigin -ne "WellKnown" } |
  Sort-Object InterfaceIndex |
  Select-Object -First 1
if ($ip) { $ipAddr = $ip.IPAddress } else { $ipAddr = "127.0.0.1" }
$model = ""
try {
  $key = (Get-Content "C:\AI\api.key" -Raw).Trim()
  $res = Invoke-RestMethod -Uri "http://127.0.0.1:18301/v1/models" -Headers @{ Authorization = "Bearer " + $key } -TimeoutSec 2
  if ($res.data -and $res.data.Count -gt 0) { $model = $res.data[0].id }
} catch {}
Write-Output ("LAN_IP=" + $ipAddr)
Write-Output ("MODEL_NAME=" + $model)
