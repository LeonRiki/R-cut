param([string]$Version = '1.1.1')
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
Set-Location "$PSScriptRoot/.."
New-Item -Type Directory -Force build,dist/app/windows | Out-Null
python -m PyInstaller --noconfirm --onedir --name studio-service --collect-all av --distpath dist/app studio_service.py
if (Test-Path dist/app/service) { Remove-Item -Recurse -Force dist/app/service }
Rename-Item dist/app/studio-service service
Copy-Item workspace.html,index.html,trim.html,README.md dist/app
Copy-Item windows/pick.ps1 dist/app/windows
python -c "from PIL import Image; Image.open('macos/StudioIcon.png').save('build/studio.ico')"
$archive = 'ffmpeg-9.1-full_build-shared.7z'
Invoke-WebRequest "https://www.gyan.dev/ffmpeg/builds/packages/$archive" -OutFile "build/$archive"
if ((Get-FileHash "build/$archive").Hash -ne '6bc6f09cd4379ed914489728044c1e0115861a9d47f7a1c07d71b8bec02708d7') { throw 'Unexpected FFmpeg checksum' }
$media = 'ffmpeg-9.1-full_build-shared'
7z x "build/$archive" -obuild -y "$media/bin/ffmpeg.exe" "$media/bin/ffprobe.exe" "$media/bin/*.dll" "$media/LICENSE" | Out-Null
Copy-Item "build/$media/bin/ffmpeg.exe","build/$media/bin/ffprobe.exe","build/$media/bin/*.dll" dist/app
Copy-Item "build/$media/LICENSE" dist/app/FFmpeg-LICENSE.txt
nuget install Microsoft.Web.WebView2 -Version 1.0.4191.47 -OutputDirectory build -ExcludeVersion -NonInteractive
$wv = 'build/Microsoft.Web.WebView2'
Copy-Item "$wv/lib/net462/Microsoft.Web.WebView2.Core.dll","$wv/lib/net462/Microsoft.Web.WebView2.WinForms.dll","$wv/runtimes/win-x64/native/WebView2Loader.dll" dist/app
Copy-Item "$wv/LICENSE.txt" dist/app/WebView2-LICENSE.txt
& "$env:WINDIR/Microsoft.NET/Framework64/v4.0.30319/csc.exe" /target:winexe /platform:x64 /codepage:65001 /win32icon:build\studio.ico /out:dist\app\R-cut.exe /reference:dist\app\Microsoft.Web.WebView2.Core.dll /reference:dist\app\Microsoft.Web.WebView2.WinForms.dll "$PSScriptRoot\Studio.cs"
& "${env:ProgramFiles(x86)}/Inno Setup 6/ISCC.exe" "/DVersion=$Version" "$PSScriptRoot\setup.iss"
