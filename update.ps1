param(
 [Parameter(Mandatory=$true)][string]$DownloadUrl,
 [Parameter(Mandatory=$true)][string]$TargetDir,
 [Parameter(Mandatory=$true)][int]$ProcessId,
 [Parameter(Mandatory=$true)][ValidatePattern("^[0-9a-fA-F]{40}$")][string]$ExpectedVersion,
 [Parameter(Mandatory=$true)][ValidatePattern("^[0-9a-fA-F]{40}$")][string]$LocalVersion
)
$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
$temp=$null
try {
 $uri = [Uri]$DownloadUrl
 if ($uri.Scheme -ne 'https' -or $uri.Host -ne 'github.com') {
   throw 'Update URL must be an HTTPS GitHub release asset.'
 }

 # Wait until the running executable has released its files.
 $running = Get-Process -Id $ProcessId -ErrorAction SilentlyContinue
 if ($running) {
   try { Wait-Process -InputObject $running -Timeout 60 -ErrorAction Stop }
   catch {
     if (Get-Process -Id $ProcessId -ErrorAction SilentlyContinue) {
       throw 'Dimasik is still running. Close it and retry the update.'
     }
   }
 }

 $temp=Join-Path $env:TEMP ('DimasikUpdate-'+[guid]::NewGuid().ToString('N'))
 $zip=Join-Path $temp 'update.zip'
 $expanded=Join-Path $temp 'expanded'
 New-Item -ItemType Directory -Force -Path $expanded | Out-Null

 # curl.exe follows GitHub's signed asset redirect and retries transient failures.
 $curl=Get-Command curl.exe -ErrorAction SilentlyContinue
 if ($curl) {
   & $curl.Source -L --fail --silent --show-error --retry 3 --retry-delay 1 --connect-timeout 20 --output $zip $DownloadUrl
   if ($LASTEXITCODE -ne 0) { throw "Download failed (curl exit code $LASTEXITCODE)." }
 } else {
   [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
   Invoke-WebRequest -Uri $DownloadUrl -OutFile $zip -UseBasicParsing
 }
 if (!(Test-Path -LiteralPath $zip) -or (Get-Item -LiteralPath $zip).Length -lt 1024) {
   throw 'Downloaded update archive is empty or incomplete.'
 }

 Expand-Archive -LiteralPath $zip -DestinationPath $expanded -Force

 # The release ZIP is created from dist/Dimasik/*, so its EXE is at the
 # archive root. Also support older archives that contain a nested folder.
 $exe=Get-ChildItem -LiteralPath $expanded -Filter 'Dimasik.exe' -File -Recurse |
      Select-Object -First 1
 if (!$exe) { throw 'Downloaded package does not contain Dimasik.exe.' }
 $source=Split-Path -Parent $exe.FullName

 # Never install an archive whose embedded build SHA differs from the release
 # metadata, or overwrite a folder that changed while the updater was waiting.
 $packageVersionPath=Join-Path $source 'VERSION'
 if (!(Test-Path -LiteralPath $packageVersionPath -PathType Leaf)) {
   throw 'Downloaded package has no VERSION file. Installation was cancelled.'
 }
 $packageVersion=(Get-Content -LiteralPath $packageVersionPath -Raw).Trim()
 if ($packageVersion -notmatch '^[0-9a-fA-F]{40}
 # Preserve user configuration and local data; copy new files without deleting extras.
 robocopy $source $TargetDir /E /MT:8 /R:1 /W:1 /XF config.json | Out-Null
 if ($LASTEXITCODE -ge 8) { throw "Could not replace application files (robocopy exit code $LASTEXITCODE)." }

 Start-Process (Join-Path $TargetDir 'Dimasik.exe') -WorkingDirectory $TargetDir
} catch {
 try {
   Add-Type -AssemblyName PresentationFramework
   [System.Windows.MessageBox]::Show(('Update failed: '+$_.Exception.Message),'Dimasik updater') | Out-Null
 } catch {
   Write-Error $_
 }
 exit 1
} finally {
 if ($temp -and (Test-Path -LiteralPath $temp)) {
   Remove-Item -LiteralPath $temp -Recurse -Force -ErrorAction SilentlyContinue
 }
}
 -or $packageVersion -ine $ExpectedVersion) {
   throw 'Downloaded package version does not match the verified release. Installation was cancelled.'
 }
 $installedVersionPath=Join-Path $TargetDir 'VERSION'
 if (!(Test-Path -LiteralPath $installedVersionPath -PathType Leaf)) {
   throw 'Installed VERSION file is missing. Automatic update is unsafe; reinstall the current package manually.'
 }
 $installedVersion=(Get-Content -LiteralPath $installedVersionPath -Raw).Trim()
 if ($installedVersion -ine $LocalVersion) {
   throw 'Installed version changed during update preparation. No files were replaced; check for updates again.'
 }

 New-Item -ItemType Directory -Force -Path $TargetDir | Out-Null
 # Preserve user configuration and local data; copy new files without deleting extras.
 robocopy $source $TargetDir /E /MT:8 /R:1 /W:1 /XF config.json | Out-Null
 if ($LASTEXITCODE -ge 8) { throw "Could not replace application files (robocopy exit code $LASTEXITCODE)." }

 Start-Process (Join-Path $TargetDir 'Dimasik.exe') -WorkingDirectory $TargetDir
} catch {
 try {
   Add-Type -AssemblyName PresentationFramework
   [System.Windows.MessageBox]::Show(('Update failed: '+$_.Exception.Message),'Dimasik updater') | Out-Null
 } catch {
   Write-Error $_
 }
 exit 1
} finally {
 if ($temp -and (Test-Path -LiteralPath $temp)) {
   Remove-Item -LiteralPath $temp -Recurse -Force -ErrorAction SilentlyContinue
 }
}
