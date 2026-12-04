#requires -Version 7
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Python,
    [Parameter(Mandatory)][string]$Models,
    [Parameter(Mandatory)][string]$ExifToolDirectory,
    [Parameter(Mandatory)][string]$Destination,
    [Parameter(Mandatory)][string]$BuildDirectory
)
$ErrorActionPreference='Stop'
$pythonExe=(Resolve-Path -LiteralPath $Python).Path
$modelsPath=(Resolve-Path -LiteralPath $Models).Path
$toolPath=(Resolve-Path -LiteralPath $ExifToolDirectory).Path
foreach($asset in 'subject.onnx','birds.onnx','birds.json','YOLOX-LICENSE.txt','BirdTrace-README.md'){
    if(-not [IO.File]::Exists((Join-Path $modelsPath $asset))){throw "Missing $asset"}
}
if(-not [IO.File]::Exists((Join-Path $toolPath 'exiftool.exe'))){throw 'Missing exiftool.exe'}
$out=[IO.Path]::GetFullPath($Destination)
$build=[IO.Path]::GetFullPath($BuildDirectory)
$bundle=Join-Path $out '选片工作台'
if(Test-Path -LiteralPath $bundle){throw "Choose a new output directory: $bundle"}
$null=[IO.Directory]::CreateDirectory($build)
$env:PYINSTALLER_CONFIG_DIR=Join-Path $build 'cache'
$appIcon=Join-Path $build 'studio.ico'
& $pythonExe -c "import sys; sys.path.insert(0,sys.argv[1]); from ui_theme import brand_image; brand_image(256).save(sys.argv[2],sizes=[(s,s) for s in (16,24,32,40,48,64,128,256)])" $PSScriptRoot $appIcon
if($LASTEXITCODE){throw 'Could not build the application icon.'}
& $pythonExe -m PyInstaller --icon $appIcon --onedir --windowed --contents-directory '程序' --name '选片工作台' --distpath $out --workpath (Join-Path $build 'work') --specpath $build --collect-binaries rawpy --collect-binaries onnxruntime --hidden-import PIL._tkinter_finder --exclude-module sympy --exclude-module pytest (Join-Path $PSScriptRoot 'main.py')
if($LASTEXITCODE){throw "PyInstaller failed ($LASTEXITCODE)"}
$data=Join-Path $bundle '程序'
$notices=Join-Path $data '许可'
$null=[IO.Directory]::CreateDirectory($notices)
$sitePackages=(& $pythonExe -c "import sysconfig; print(sysconfig.get_paths()['purelib'])").Trim()
foreach($dist in Get-ChildItem -LiteralPath $sitePackages -Directory -Filter '*.dist-info'){
    if($dist.Name -notmatch '^(pillow|pillow_heif|onnxruntime_directml|rawpy|numpy)-'){continue}
    $licenses=Join-Path $dist.FullName 'licenses'
    if(Test-Path -LiteralPath $licenses){Copy-Item -LiteralPath $licenses -Destination (Join-Path $notices $dist.BaseName) -Recurse}
}
$pythonLicense=(& $pythonExe -c "import sys; from pathlib import Path; print(Path(sys.base_prefix)/'LICENSE.txt')").Trim()
if(Test-Path -LiteralPath $pythonLicense){Copy-Item -LiteralPath $pythonLicense -Destination (Join-Path $notices 'Python-LICENSE.txt')}
$ort=Join-Path $notices 'ONNX Runtime'
$null=[IO.Directory]::CreateDirectory($ort)
foreach($name in 'LICENSE','ThirdPartyNotices.txt'){
    Copy-Item -LiteralPath (Join-Path $sitePackages "onnxruntime/$name") -Destination $ort
}
$repo=Split-Path $PSScriptRoot -Parent
Copy-Item -LiteralPath (Join-Path $repo 'toolkit') -Destination (Join-Path $data 'legacy') -Recurse
$legacy=Join-Path $data 'legacy'
if(-not (Test-Path -LiteralPath (Join-Path $legacy 'tools/exiftool'))){
    Copy-Item -LiteralPath $toolPath -Destination (Join-Path $legacy 'tools/exiftool') -Recurse
}
Copy-Item -LiteralPath (Join-Path $repo 'README.zh-CN.md') -Destination (Join-Path $legacy 'README.md')
Copy-Item -LiteralPath (Join-Path $repo 'README.md') -Destination (Join-Path $legacy 'README.en.md')
Copy-Item -LiteralPath (Join-Path $repo 'LICENSE') -Destination (Join-Path $data 'LICENSE')
foreach($name in 'studio-transfer.ps1','使用说明.md','模型与许可.txt'){
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot $name) -Destination $data
}
$assets=Join-Path $data 'models'
$null=[IO.Directory]::CreateDirectory($assets)
foreach($name in 'subject.onnx','birds.onnx','birds.json','birds-zh.json','YOLOX-LICENSE.txt','BirdTrace-README.md'){
    if(Test-Path -LiteralPath (Join-Path $modelsPath $name)){
        Copy-Item -LiteralPath (Join-Path $modelsPath $name) -Destination $assets
    }
}
Copy-Item -LiteralPath (Join-Path $PSScriptRoot '打开选片工具.bat') -Destination (Join-Path $bundle '00-选片工具.bat')
Write-Output "Built $bundle"
