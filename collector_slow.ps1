$ErrorActionPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

# 只采集"慢"数据：物理磁盘型号、健康、温度、磨损。由服务端低频调用（默认 5 分钟一次）。
$disk = $null
$pd = Get-PhysicalDisk | Sort-Object DeviceId | Select-Object -First 1
if ($pd) {
    $temp = $null; $wear = $null; $hours = $null; $errors = $null
    try {
        $rel = Get-PhysicalDisk | Get-StorageReliabilityCounter -ErrorAction Stop | Select-Object -First 1
        if ($rel) { $temp = $rel.Temperature; $wear = $rel.Wear; $hours = $rel.PowerOnHours; $errors = $rel.ReadErrorsTotal }
    } catch { }
    $disk = [pscustomobject]@{
        model        = $pd.FriendlyName
        mediaType    = "$($pd.MediaType)"
        busType      = "$($pd.BusType)"
        size         = [double]$pd.Size
        health       = "$($pd.HealthStatus)"
        operational  = "$($pd.OperationalStatus)"
        temperature  = $temp
        wear         = $wear
        powerOnHours = $hours
        readErrors   = $errors
    }
}

[Console]::Out.Write(([pscustomobject]@{ disk = $disk } | ConvertTo-Json -Depth 5 -Compress))
