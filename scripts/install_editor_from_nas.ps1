[CmdletBinding()]
param(
    [ValidatePattern('^(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})$')][string]$Version,
    [string]$HomeDirectory = (Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'SunnyTool'),
    [switch]$VerifyOnly,
    [switch]$SkipRegistration
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
Add-Type -AssemblyName System.IO.Compression.FileSystem
$origin = 'https://barotool.indevs.in/updates/'
$trust = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('eyJzY2hlbWEiOiAxLCAiYWxnb3JpdGhtIjogIlJTMjU2IiwgImtleV9pZCI6ICJiYmUyY2RjOGYxZGMzMGI3MWI0OWJhNzFhMTk1ZDRhMDEwNDExYTVhZGUzZjYwZDcyMjMxZmM1ZWJhYTBhNjk5IiwgIm1vZHVsdXMiOiAic0R1YTRYUW1IVUpiUzFlZmRwMDVSdCs5OFNBMU9vSVFoWWd5ZmJqeENFVU42ZmQvUVkyMkRvY3VKTUoxZ2FhWWhONHZ4eVRub3FDRWhCYWJXQklqWXl6a0lXaTluNVl4K3A3UEIvbHdpcDdwUlNKaGtFT2ZzS2RGR1lBak9uUHBxSzN1U01MdWEzYWx5UHpDUlRwcTF5TmhXWHg1b1lYcGtXdEtPdlo1dTdwNFpxVllteW1ET3pUVU9jRzNKTHloWWQ3VGVCNlh3cEwwc0hBTEs4cGdKWC9zYldvTk5IRzZxa0w0bjFLTk9TSk8xVWR2MFdzZFdtZ0NnZS9Vb0EvVnRYVWkraHNNRTBPOUtzRnBHYnRrNEdveXB0c0VnMWZ5c1F2V3VTRWRYR01jOE8xUEk3YVZ6SlBqWFhmbzhCOExOWFJSL3JGaVZTTXN2Rjg2TEJROTlZQWJnU3E3Z0xwTHB6cm1Fa3gwNWRoQjFJbkV2Uk1ncCtzMnJsY0Z6TTF4d0pXdVFHYjVWcFNNaTVObDN5TUU0Myt0OUtUTHBsNzB1QzNPbU5sd0dPTXpaZEowNHpNYnZuQmY3OEFwZ1lOSDV5VkNPekNRb0dkSW0vRzhZQktBTmZ0QndRRUhWNGZIVnBuSEdTUXVjb0UxSUY5ZFhMU20ySzNCS1plbEpsRWwiLCAiZXhwb25lbnQiOiAiQVFBQiJ9')) | ConvertFrom-Json

function Receive-ReleaseFile([string]$RelativePath, [string]$Target, [long]$Limit) {
    $request = [Net.HttpWebRequest]::Create($origin + $RelativePath)
    $request.AllowAutoRedirect = $false
    $request.Proxy = $null
    $request.Timeout = 15000
    $request.ReadWriteTimeout = 30000
    $response = $null
    $inputStream = $null
    $outputStream = $null
    try {
        $response = $request.GetResponse()
        if ([int]$response.StatusCode -ne 200 -or $response.ContentLength -gt $Limit) { throw 'Unexpected update response or size.' }
        $inputStream = $response.GetResponseStream()
        $outputStream = [IO.File]::Open($Target, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::None)
        $buffer = New-Object byte[] 65536
        $count = 0L
        $timer = [Diagnostics.Stopwatch]::StartNew()
        while (($received = $inputStream.Read($buffer, 0, $buffer.Length)) -gt 0) {
            $count += $received
            if ($count -gt $Limit -or $timer.Elapsed.TotalSeconds -gt 180) { throw 'Update download exceeded its limit.' }
            $outputStream.Write($buffer, 0, $received)
        }
    }
    finally {
        if ($outputStream) { $outputStream.Dispose() }
        if ($inputStream) { $inputStream.Dispose() }
        if ($response) { $response.Dispose() }
    }
}

$temporary = Join-Path ([IO.Path]::GetTempPath()) ('sunny-nas-' + [Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $temporary | Out-Null
$feed = if ($Version) { $Version + '/release.json' } else { 'stable.json' }
$manifestPath = Join-Path $temporary 'signed-release.json'
Receive-ReleaseFile $feed $manifestPath 24000
$envelope = [IO.File]::ReadAllText($manifestPath) | ConvertFrom-Json
if ($envelope.schema -ne 1 -or $envelope.key_id -ne $trust.key_id -or $envelope.payload.Length -gt 16000 -or $envelope.signature.Length -gt 1024) { throw 'Release signing identity is not trusted.' }
$payload = [Convert]::FromBase64String($envelope.payload)
$signature = [Convert]::FromBase64String($envelope.signature)
$parameters = [Security.Cryptography.RSAParameters]::new()
$parameters.Modulus = [Convert]::FromBase64String($trust.modulus)
$parameters.Exponent = [Convert]::FromBase64String($trust.exponent)
$rsa = [Security.Cryptography.RSA]::Create()
try {
    $rsa.ImportParameters($parameters)
    if ($rsa.KeySize -lt 3072 -or -not $rsa.VerifyData($payload, $signature, [Security.Cryptography.HashAlgorithmName]::SHA256, [Security.Cryptography.RSASignaturePadding]::Pkcs1)) { throw 'Release signature verification failed; nothing installed.' }
}
finally { $rsa.Dispose() }
$release = [Text.Encoding]::UTF8.GetString($payload) | ConvertFrom-Json
if ($release.schema -ne 1 -or $release.kind -ne 'editor' -or $release.protocol -ne 1 -or $release.version -notmatch '^(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})$' -or $release.archive -ne 'sunny-editor.zip' -or $release.sha256 -notmatch '^[a-f0-9]{64}$' -or $release.size -le 0 -or $release.size -gt 128MB -or ($Version -and $release.version -ne $Version)) { throw 'Release manifest is not compatible.' }
$archivePath = Join-Path $temporary 'sunny-editor.zip'
Receive-ReleaseFile ($release.version + '/sunny-editor.zip') $archivePath $release.size
if ((Get-Item -LiteralPath $archivePath).Length -ne $release.size -or (Get-FileHash -LiteralPath $archivePath -Algorithm SHA256).Hash -ne $release.sha256) { throw 'Archive SHA256 verification failed; nothing installed.' }
$zip = [IO.Compression.ZipFile]::OpenRead($archivePath)
try {
    $entry = @($zip.Entries | Where-Object FullName -eq 'scripts/install_sunny_editor.ps1')
    if ($entry.Count -ne 1 -or $entry[0].Length -gt 1MB) { throw 'Verified package installer is missing or ambiguous.' }
    $installer = Join-Path $temporary 'install_sunny_editor.ps1'
    [IO.Compression.ZipFileExtensions]::ExtractToFile($entry[0], $installer, $false)
}
finally { $zip.Dispose() }
Unblock-File -LiteralPath $installer
& $installer -Archive $archivePath -ExpectedSha256 $release.sha256 -HomeDirectory $HomeDirectory -VerifyOnly:$VerifyOnly -SkipRegistration:$SkipRegistration
