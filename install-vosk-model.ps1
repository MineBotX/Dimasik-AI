$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$PackageRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$AppRoot = if (Test-Path (Join-Path $PackageRoot 'Dimasik.exe')) { $PackageRoot } else { Join-Path $PackageRoot 'Dimasik' }
$ModelName = 'vosk-model-small-ru-0.22'
$ModelsRoot = Join-Path $AppRoot 'models'
$Target = Join-Path $ModelsRoot $ModelName
$Zip = Join-Path $env:TEMP ($ModelName + '.zip')

function Test-VoskModel($Path) {
    return (
        (Test-Path (Join-Path $Path 'conf\model.conf')) -and
        (Test-Path (Join-Path $Path 'am\final.mdl')) -and
        (Test-Path (Join-Path $Path 'graph\words.txt')) -and
        ((Test-Path (Join-Path $Path 'graph\HCLr.fst')) -or (Test-Path (Join-Path $Path 'graph\HCLG.fst')))
    )
}

try {
    if (!(Test-Path $AppRoot)) { throw "Папка приложения не найдена: $AppRoot" }
    New-Item -ItemType Directory -Force -Path $ModelsRoot | Out-Null
    if (Test-VoskModel $Target) {
        Write-Host 'Модель Vosk уже установлена и структура файлов корректна.' -ForegroundColor Green
        exit 0
    }
    Write-Host 'Загружаю официальную русскую модель Vosk...' -ForegroundColor Cyan
    Invoke-WebRequest 'https://alphacephei.com/vosk/models/vosk-model-small-ru-0.22.zip' -OutFile $Zip
    if ((Get-Item $Zip).Length -lt 10000000) { throw 'Архив модели подозрительно мал; загрузка могла оборваться.' }
    $Stage = Join-Path $ModelsRoot ($ModelName + '.installing')
    if (Test-Path $Stage) { Remove-Item $Stage -Recurse -Force }
    New-Item -ItemType Directory -Force -Path $Stage | Out-Null
    Expand-Archive -LiteralPath $Zip -DestinationPath $Stage -Force
    $Extracted = Join-Path $Stage $ModelName
    if (!(Test-VoskModel $Extracted)) { throw 'Архив распакован, но обязательные файлы модели не найдены.' }
    if (Test-Path $Target) { Remove-Item $Target -Recurse -Force }
    Move-Item -LiteralPath $Extracted -Destination $Target
    Remove-Item $Stage -Recurse -Force
    Write-Host 'Модель Vosk успешно установлена.' -ForegroundColor Green
    Write-Host "Путь: $Target"
} catch {
    Write-Host ('Не удалось установить Vosk: ' + $_.Exception.Message) -ForegroundColor Red
    exit 1
} finally {
    if (Test-Path $Zip) { Remove-Item $Zip -Force -ErrorAction SilentlyContinue }
}