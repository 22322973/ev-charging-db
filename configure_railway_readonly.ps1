[CmdletBinding()]
param([switch]$IncludeAppLogin)

$ErrorActionPreference = 'Stop'
$directory = Join-Path $PSScriptRoot '.local-railway'
$profile = Join-Path $directory 'read-only.env'

function Read-RequiredValue([string]$Label) {
    $value = (Read-Host $Label).Trim()
    if (-not $value) { throw "$Label is required." }
    return $value
}

function Read-PrivateValue([string]$Label) {
    $secure = Read-Host $Label -AsSecureString
    try {
        if ($secure.Length -eq 0) { throw "$Label is required." }
        return [System.Net.NetworkCredential]::new('', $secure).Password
    } finally {
        $secure.Dispose()
    }
}

function Format-ProfileValue([string]$Value) {
    if ($Value -match "[`r`n]") { throw 'Profile values must be one line.' }
    return "'" + $Value.Replace('\', '\\').Replace("'", "\'") + "'"
}

Write-Host 'Enter the existing Railway MySQL endpoint and the account approved for SELECT access.'
$dbHost = Read-RequiredValue 'Database host'
$dbPort = Read-RequiredValue 'Database port'
if ($dbPort -notmatch '^\d{1,5}$' -or [int]$dbPort -lt 1 -or [int]$dbPort -gt 65535) {
    throw 'Database port must be between 1 and 65535.'
}
$dbName = Read-RequiredValue 'Existing database name'
$dbUser = Read-RequiredValue 'Read-only database username'
if ($dbUser -ieq 'root') { throw 'Use the dedicated read-only account.' }
$dbPassword = Read-PrivateValue 'Read-only database password'
$caPath = (Read-Host 'MySQL CA PEM path, if provided by the owner (optional)').Trim().Trim('"')
$serverName = ''
if ($caPath) {
    $caPath = (Get-Item -LiteralPath $caPath).FullName
    $serverName = (Read-Host 'Trusted MySQL certificate name if it differs from the host (optional)').Trim()
}

$values = [ordered]@{
    DB_HOST = $dbHost
    DB_PORT = $dbPort
    DB_NAME = $dbName
    DB_USER = $dbUser
    DB_PASSWORD = $dbPassword
    DB_SSL_CA = $caPath
    DB_SSL_SERVER_NAME = $serverName
}

if ($IncludeAppLogin) {
    $values['REVIEW_APP_USERNAME'] = Read-RequiredValue 'Approved Admin or Employee app username'
    $values['REVIEW_APP_PASSWORD'] = Read-PrivateValue 'Approved app password'
}

if (-not (Test-Path -LiteralPath $directory)) {
    New-Item -ItemType Directory -Path $directory | Out-Null
}
foreach ($path in @($directory, $profile)) {
    if ((Test-Path -LiteralPath $path) -and
        ((Get-Item -Force -LiteralPath $path).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw 'Use a regular local directory and profile file.'
    }
}

# Keep the local profile readable by the current Windows user.
$identity = [Security.Principal.WindowsIdentity]::GetCurrent().User
$directoryAcl = [Security.AccessControl.DirectorySecurity]::new()
$directoryAcl.SetOwner($identity)
$directoryAcl.SetAccessRuleProtection($true, $false)
$inheritance = [Security.AccessControl.InheritanceFlags]'ContainerInherit, ObjectInherit'
$allow = [Security.AccessControl.AccessControlType]::Allow
$directoryAcl.AddAccessRule([Security.AccessControl.FileSystemAccessRule]::new(
    $identity, 'FullControl', $inheritance, 'None', $allow
))
Set-Acl -LiteralPath $directory -AclObject $directoryAcl

if (Test-Path -LiteralPath $profile -PathType Leaf) {
    $fileAcl = [Security.AccessControl.FileSecurity]::new()
    $fileAcl.SetOwner($identity)
    $fileAcl.SetAccessRuleProtection($true, $false)
    $fileAcl.AddAccessRule([Security.AccessControl.FileSystemAccessRule]::new($identity, 'FullControl', $allow))
    Set-Acl -LiteralPath $profile -AclObject $fileAcl
}
$lines = foreach ($key in $values.Keys) {
    "$key=$(Format-ProfileValue $values[$key])"
}
[IO.File]::WriteAllLines($profile, [string[]]$lines, [Text.UTF8Encoding]::new($false))
Write-Host 'Saved the Railway review profile locally. Tell Codex when the profile is ready.'
