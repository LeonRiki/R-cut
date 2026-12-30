param([switch]$CheckOnly, [switch]$LocalPythonOnly)
$ErrorActionPreference = 'Stop'
Set-Location "$PSScriptRoot/.."
$env:PYTHONUTF8 = '1'
$local = Join-Path (Get-Location) '.rcut-runtime'
$python = Join-Path $local 'python/tools/python.exe'
function Test-Python([string]$exe) {
    if (!(Test-Path -LiteralPath $exe -PathType Leaf)) { return $false }
    & $exe -c "import sys,venv,ssl,ensurepip;sys.exit(0 if sys.version_info[:2] in [(3,12),(3,13)] and sys.maxsize>2**32 else 1)" 2>$null
    return ($LASTEXITCODE -eq 0)
}
if (!(Test-Python $python)) {
    $found = $null
    foreach ($cmd in @('python.exe','python3.exe','py.exe')) {
        if ($LocalPythonOnly) { break }
        $entry = Get-Command $cmd -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if (!$entry -or $entry.Source -like '*\WindowsApps\*') { continue }
        if ($cmd -eq 'py.exe') {
            foreach ($ver in @('-3.12','-3.13')) {
                $path = & $entry.Source $ver -c "import sys;print(sys.executable)" 2>$null
                if ($path -and (Test-Python $path)) { $found = $path; break }
            }
        } elseif (Test-Python $entry.Source) { $found = $entry.Source }
        if ($found) { break }
    }
    if ($found) { $python = $found }
    else {
        Write-Host 'Downloading Python 3.12 x64 ...'
        New-Item -Type Directory -Force $local | Out-Null
        $archive = Join-Path $local 'python.zip'
        $ProgressPreference = 'SilentlyContinue'
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        try {
            Invoke-WebRequest -UseBasicParsing 'https://api.nuget.org/v3-flatcontainer/python/3.12.10/python.3.12.10.nupkg' -OutFile $archive
            $sha = [Security.Cryptography.SHA256]::Create()
            try { $digest = [BitConverter]::ToString($sha.ComputeHash([IO.File]::ReadAllBytes($archive))).Replace('-', '') }
            finally { $sha.Dispose() }
            if ($digest -ne '0eb85c2dfccccf1b17352de4c397f69194035b7d37149eacc16f1147d93de3b8') { throw 'Python checksum mismatch' }
            Add-Type -AssemblyName System.IO.Compression.FileSystem
            $stage = Join-Path $local ([Guid]::NewGuid().ToString())
            try {
                [IO.Compression.ZipFile]::ExtractToDirectory($archive, $stage)
                if (!(Test-Python "$stage/tools/python.exe")) { throw 'Python cannot start' }
                if (Test-Path "$local/python") { Remove-Item "$local/python" -Recurse -Force }
                Move-Item $stage "$local/python"
            } finally { Remove-Item $stage -Force -Recurse -ErrorAction SilentlyContinue }
        } finally { Remove-Item $archive -Force -ErrorAction SilentlyContinue }
        if (!(Test-Python $python)) { throw 'Python cannot start' }
    }
}
& $python windows/bootstrap.py
if ($LASTEXITCODE) { exit $LASTEXITCODE }
if (!$CheckOnly) {
    $env:PATH = "$local\media;$env:PATH"
    & $python app.py
    exit $LASTEXITCODE
}
