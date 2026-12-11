# Deploys the integration to Home Assistant via the .132 jump host.
# laptop --(PS remoting)--> 192.168.178.132 --(SMB)--> \\192.168.178.8\config\custom_components
#
# Credentials come from env vars or are prompted:
#   JUMP_USER / JUMP_PASS   - Windows account on the jump host
#   HA_SMB_USER / HA_SMB_PASS - Samba add-on share credentials
#   HA_TOKEN                - long-lived access token (only needed with -Restart)

[CmdletBinding()]
param(
    [string]$JumpHost = "192.168.178.132",
    [string]$HaHost = "192.168.178.8",
    [string]$JumpUser = $env:JUMP_USER,
    [string]$JumpPass = $env:JUMP_PASS,
    [string]$HaShareUser = $env:HA_SMB_USER,
    [string]$HaSharePass = $env:HA_SMB_PASS,
    [string]$HaToken = $env:HA_TOKEN,
    [string]$Component = "enigma2_remote",
    [switch]$Restart
)

$ErrorActionPreference = "Stop"

$src = Join-Path (Join-Path $PSScriptRoot "custom_components") $Component
if (-not (Test-Path $src)) { throw "Not found: $src" }

if ($JumpUser -and $JumpPass) {
    $jumpCred = New-Object PSCredential(
        $JumpUser, (ConvertTo-SecureString $JumpPass -AsPlainText -Force))
} else {
    $jumpCred = Get-Credential -Message "Windows credentials for $JumpHost"
}
if (-not ($HaShareUser -and $HaSharePass)) {
    $haCred = Get-Credential -Message "Samba credentials for \\$HaHost\config"
    $HaShareUser = $haCred.UserName
    $HaSharePass = $haCred.GetNetworkCredential().Password
}

$session = New-PSSession -ComputerName $JumpHost -Credential $jumpCred
try {
    $stage = "C:\Temp\ha-deploy-$Component"
    Invoke-Command -Session $session -ArgumentList $stage -ScriptBlock {
        param($d) Remove-Item -Recurse -Force $d -ErrorAction SilentlyContinue
    }
    Write-Host "Copying $Component to $JumpHost..."
    Copy-Item -ToSession $session -Path $src -Destination $stage -Recurse

    Invoke-Command -Session $session -ScriptBlock {
        param($HaHost, $User, $Pass, $Stage, $Component, $Token, $DoRestart)
        $share = "\\$HaHost\config"
        net use $share /user:$User $Pass | Out-Null
        try {
            $dest = Join-Path $share "custom_components\$Component"
            robocopy $Stage $dest /MIR /NFL /NDL /NJH | Out-Null
            if ($LASTEXITCODE -gt 7) { throw "robocopy failed: $LASTEXITCODE" }
            Write-Host "Deployed to $dest"
        } finally {
            net use $share /delete | Out-Null
            Remove-Item -Recurse -Force $Stage -ErrorAction SilentlyContinue
        }
        if ($Token) {
            # "restart required" notification in the HA UI after every deploy
            $body = @{
                title           = "Enigma2 Remote updated"
                message         = "New files were deployed to custom_components. Restart Home Assistant to load them."
                notification_id = "enigma2_remote_update"
            } | ConvertTo-Json -Compress
            $code = curl.exe -s -o NUL -w "%{http_code}" -X POST `
                "http://${HaHost}/api/services/persistent_notification/create" `
                -H "Authorization: Bearer $Token" `
                -H "Content-Type: application/json" -d $body
            Write-Host "Restart notification: HTTP $code"
        }
        if ($DoRestart) {
            if (-not $Token) {
                Write-Warning "-Restart needs HA_TOKEN / -HaToken (long-lived access token)"
            } else {
                $code = curl.exe -s -o NUL -w "%{http_code}" -X POST `
                    "http://${HaHost}/api/services/homeassistant/restart" `
                    -H "Authorization: Bearer $Token"
                Write-Host "HA restart: HTTP $code"
            }
        }
    } -ArgumentList $HaHost, $HaShareUser, $HaSharePass, $stage,
                    $Component, $HaToken, $Restart.IsPresent
} finally {
    Remove-PSSession $session
}
Write-Host "Done. Restart HA if not using -Restart."
