param(
 [Parameter(Mandatory=$true)][string]$DownloadUrl,
 [Parameter(Mandatory=$true)][string]$TargetDir,
 [Parameter(Mandatory=$true)][int]$ProcessId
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
