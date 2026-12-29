# ClaimReady Windows PowerShell 5.1 Module

function Invoke-ClaimReadyCli {
    param(
        [Parameter(Mandatory = $true)]
        [string[]]$Arguments
    )
    $pythonCmd = Get-Command python -ErrorAction SilentlyContinue
    if (-not $pythonCmd) {
        throw "Python 3.10+ is required on PATH to run ClaimReady."
    }
    $output = & $pythonCmd.Source -m claimready.cli @Arguments 2>&1
    if ($LASTEXITCODE -ne 0) {
        throw "ClaimReady CLI failed (exit code $LASTEXITCODE): $($output -join "`n")"
    }
    return ($output -join "`n")
}

function Invoke-ClaimReadyScan {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)]
        [string]$InputPath,
        [string]$Practice = "Independent Clinic",
        [string]$OutDir = "reports",
        [string]$ExceptionsPath = "",
        [string]$ReferenceDate = "",
        [switch]$NoPhiSafe
    )
    $argsList = @("scan", "--input", $InputPath, "--practice", $Practice, "--out-dir", $OutDir)
    if ($ExceptionsPath) { $argsList += @("--exceptions", $ExceptionsPath) }
    if ($ReferenceDate) { $argsList += @("--reference-date", $ReferenceDate) }
    if ($NoPhiSafe) { $argsList += "--no-phi-safe" }
    $raw = Invoke-ClaimReadyCli -Arguments $argsList
    return ($raw | ConvertFrom-Json)
}

function Invoke-ClaimReadyDemo {
    [CmdletBinding()]
    param(
        [string]$Practice = "Summit Multi-Specialty & Dental Group (Demo)",
        [string]$OutDir = "reports",
        [string]$ReferenceDate = ""
    )
    $argsList = @("demo", "--practice", $Practice, "--out-dir", $OutDir)
    if ($ReferenceDate) { $argsList += @("--reference-date", $ReferenceDate) }
    $raw = Invoke-ClaimReadyCli -Arguments $argsList
    return ($raw | ConvertFrom-Json)
}

function Compare-ClaimReadyRuns {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)]
        [string]$BaselinePath,
        [Parameter(Mandatory = $true)]
        [string]$CurrentPath,
        [string]$OutPath = ""
    )
    $argsList = @("diff", "--baseline", $BaselinePath, "--current", $CurrentPath)
    if ($OutPath) { $argsList += @("--out", $OutPath) }
    $raw = Invoke-ClaimReadyCli -Arguments $argsList
    return ($raw | ConvertFrom-Json)
}

function Test-ClaimReadyDoctor {
    [CmdletBinding()]
    param()
    $raw = Invoke-ClaimReadyCli -Arguments @("doctor")
    return ($raw | ConvertFrom-Json)
}

function Test-ClaimReadyCatalog {
    [CmdletBinding()]
    param()
    $raw = Invoke-ClaimReadyCli -Arguments @("catalog", "verify")
    return ($raw | ConvertFrom-Json)
}

function Invoke-ClaimReadyRemediate {
    [CmdletBinding()]
    param(
        [string]$AssessmentPath = "",
        [string]$OutDir = "reports/remediations",
        [string]$BackupDir = "backups",
        [switch]$Apply,
        [string]$Approver = "",
        [string]$Ticket = "",
        [string]$RollbackManifest = ""
    )
    $argsList = @("remediate", "--out-dir", $OutDir, "--backup-dir", $BackupDir)
    if ($RollbackManifest) {
        $argsList += @("--rollback", $RollbackManifest)
    } else {
        if (-not $AssessmentPath) { throw "AssessmentPath is required unless RollbackManifest is provided." }
        $argsList += @("--assessment", $AssessmentPath)
        if ($Apply) {
            if (-not $Approver -or -not $Ticket) {
                throw "-Apply requires both -Approver and -Ticket for audit governance."
            }
            $argsList += @("--apply", "--approver", $Approver, "--ticket", $Ticket)
        }
    }
    $raw = Invoke-ClaimReadyCli -Arguments $argsList
    return ($raw | ConvertFrom-Json)
}

Export-ModuleMember -Function @(
    "Invoke-ClaimReadyScan",
    "Invoke-ClaimReadyDemo",
    "Compare-ClaimReadyRuns",
    "Test-ClaimReadyDoctor",
    "Test-ClaimReadyCatalog",
    "Invoke-ClaimReadyRemediate"
)
