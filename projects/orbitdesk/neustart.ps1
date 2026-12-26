<#
.SYNOPSIS
    Alias für orbitdesk.ps1
#>
[CmdletBinding()]
param(
    [switch]$NurLeiste,
    [switch]$NurUebersicht,
    [switch]$Stop,
    [switch]$Status
)
& "$PSScriptRoot\orbitdesk.ps1" @PSBoundParameters
