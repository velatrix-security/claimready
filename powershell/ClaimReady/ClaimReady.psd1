@{
    RootModule        = 'ClaimReady.psm1'
    ModuleVersion     = '1.0.0'
    GUID              = 'b4f2a8c1-7d3e-4a9b-8f12-9e5c6d7a1b2c'
    Author            = 'ClaimReady Contributors'
    CompanyName       = 'ClaimReady'
    Copyright         = '(c) 2026 ClaimReady Contributors. Apache-2.0 License.'
    Description       = 'Windows PowerShell 5.1 wrapper module for the ClaimReady Healthcare Claim Scrubber and Denial Recovery Engine.'
    PowerShellVersion = '5.1'
    FunctionsToExport = @(
        'Invoke-ClaimReadyScan',
        'Invoke-ClaimReadyDemo',
        'Compare-ClaimReadyRuns',
        'Test-ClaimReadyDoctor',
        'Test-ClaimReadyCatalog',
        'Invoke-ClaimReadyRemediate'
    )
    CmdletsToExport   = @()
    VariablesToExport = @()
    AliasesToExport   = @()
}
