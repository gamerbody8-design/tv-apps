$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$version = '0.2.28'
$electron = '33.4.11'
$bundle = 'https://raw.githubusercontent.com/gamerbody8-design/tv-apps/8337e5a77ec4109602a066833ce4ca4902a5f66a/nova-desktop-update-0.2.28.zip'
$appHash = '51e5a248078cd63c47ad7f4a9a3c582f7f2eb9e88d27f761694f804b56eeef77'
$out = Join-Path (Get-Location) 'out'
$staging = Join-Path $out 'NOVA'
$application = Join-Path $staging 'resources/app'
$bin = Join-Path $staging 'resources/bin'
$work = Join-Path $out 'vendor'
New-Item $out, $staging, $work -ItemType Directory -Force | Out-Null

$url = "https://github.com/electron/electron/releases/download/v$electron/electron-v$electron-win32-x64.zip"
$mpv = 'https://github.com/shinchiro/mpv-winbuild-cmake/releases/download/20261111/mpv-x86_64-20261111-git-bcde6b93cc.7z'
$ffmpeg = 'https://www.gyan.dev/ffmpeg/builds/packages/ffmpeg-9.1-essentials_build.zip'
curl.exe -fLsS --retry 3 $url -o "$work/electron.zip"
curl.exe -fLsS --retry 3 $mpv -o "$work/mpv.7z"
curl.exe -fLsS --retry 3 $ffmpeg -o "$work/ffmpeg.zip"
Expand-Archive "$work/electron.zip" $staging
Rename-Item "$staging/electron.exe" NOVA.exe
New-Item $application, $bin -ItemType Directory -Force | Out-Null
curl.exe -fLsS --retry 3 $bundle -o "$work/app.zip"
if ((Get-FileHash "$work/app.zip" -Algorithm SHA256).Hash.ToLowerInvariant() -ne $appHash) {
  throw 'NOVA app checksum mismatch'
}
Expand-Archive "$work/app.zip" $application
if ((Get-Content "$application/package.json" -Raw | ConvertFrom-Json).version -ne $version) {
  throw 'NOVA app version mismatch'
}
7z x "$work/mpv.7z" "-o$work/mpv" -y
Expand-Archive "$work/ffmpeg.zip" "$work/ffmpeg"
Get-ChildItem "$work/mpv" -Filter mpv.exe -Recurse | Select-Object -First 1 | Copy-Item -Destination $bin
foreach ($exe in 'ffmpeg.exe','ffprobe.exe') {
  Get-ChildItem "$work/ffmpeg" -Filter $exe -Recurse | Select-Object -First 1 | Copy-Item -Destination $bin
}
Copy-Item "$application/dist/icons/nova.ico" $bin
@"
NOVA $version for Windows x64
Extract this entire folder, then open NOVA.exe.

Third-party binaries and source:
Electron: https://github.com/electron/electron/tree/v$electron
mpv and build recipe: https://github.com/shinchiro/mpv-winbuild-cmake/releases/tag/20261111
mpv source: https://github.com/mpv-player/mpv/tree/bcde6b93cc
FFmpeg: https://ffmpeg.org/releases/ffmpeg-9.1.tar.xz
FFmpeg Windows builds: https://www.gyan.dev/ffmpeg/builds/
"@ | Set-Content "$staging/README.txt"
Get-ChildItem "$work/mpv" -File -Recurse | Where-Object Name -Match '^(license|copying)' |
  Select-Object -First 1 | Copy-Item -Destination "$staging/LICENSE-mpv.txt"
Get-ChildItem "$work/ffmpeg" -File -Recurse | Where-Object Name -Match '^(license|copying)' |
  Select-Object -First 1 | Copy-Item -Destination "$staging/LICENSE-ffmpeg.txt"
& "$bin/mpv.exe" --version | Out-Host
& "$bin/ffprobe.exe" -version | Select-Object -First 1 | Out-Host
if (!(Test-Path "$application/dist/index.html") -or !(Test-Path "$application/node_modules/koffi")) {
  throw 'Incomplete portable app'
}
$archive = Join-Path $out "NOVA-Windows-$version-x64.zip"
7z a -tzip -mx=5 $archive $staging
7z t $archive
(Get-FileHash $archive -Algorithm SHA256).Hash.ToLowerInvariant() | Set-Content "$archive.sha256"
