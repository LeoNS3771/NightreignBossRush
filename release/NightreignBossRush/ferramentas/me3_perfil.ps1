# Nightreign Boss Rush - adiciona/remove o mod no perfil padrão do ME3 (o que o ME3 Manager usa).
# Uso: me3_perfil.ps1 -Acao instalar|remover [-Perfil <caminho do .me3>]
param(
    [Parameter(Mandatory = $true)][ValidateSet('instalar', 'remover')][string]$Acao,
    [string]$Perfil = (Join-Path $env:LOCALAPPDATA 'garyttierney\me3\config\profiles\nightreign-default.me3'),
    [switch]$SemDialogo
)
$ErrorActionPreference = 'Stop'
$ModId = 'nightreign-bossrush'
$Marca = '# [nightreign-bossrush]'
$Raiz = Split-Path -Parent $PSScriptRoot          # pasta NightreignBossRush
$ModDir = Join-Path $Raiz 'mod'
$Seamless = Join-Path (Split-Path -Parent $Raiz) 'SeamlessCoop\nrsc.dll'
$Utf8 = New-Object System.Text.UTF8Encoding($false)

function Write-Profile([string]$texto) {
    $dir = Split-Path -Parent $Perfil
    if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Force $dir | Out-Null }
    [IO.File]::WriteAllText($Perfil, $texto, $Utf8)
}

function Split-Blocks([string]$texto) {
    # divide o TOML em blocos que começam em uma linha de cabeçalho ([x] ou [[x]]),
    # levando junto os comentários logo acima do cabeçalho
    $linhas = $texto -split "`r?`n"
    $blocos = New-Object System.Collections.Generic.List[string]
    $atual = New-Object System.Collections.Generic.List[string]
    $pendentes = New-Object System.Collections.Generic.List[string]
    foreach ($l in $linhas) {
        if ($l -match '^\s*\[') {
            $blocos.Add(($atual -join "`r`n")); $atual = New-Object System.Collections.Generic.List[string]
            $atual.AddRange($pendentes); $pendentes.Clear(); $atual.Add($l)
        } elseif ($l -match '^\s*#') {
            $pendentes.Add($l)
        } else {
            $atual.AddRange($pendentes); $pendentes.Clear(); $atual.Add($l)
        }
    }
    $atual.AddRange($pendentes)
    $blocos.Add(($atual -join "`r`n"))
    return $blocos
}

function Remove-OurBlocks([string]$texto) {
    $saida = foreach ($b in (Split-Blocks $texto)) {
        if ($b -match [regex]::Escape($Marca)) { continue }                # blocos marcados por este script
        if ($b -match "id\s*=\s*[`"']$ModId[`"']") { continue }            # pacote do mod adicionado à mão
        $b
    }
    return (($saida -join "`r`n") -replace "(`r`n){3,}", "`r`n`r`n").TrimEnd() + "`r`n"
}

function Format-TomlPath([string]$p) { return '"' + ($p -replace '\\', '\\') + '"' }

if ($Acao -eq 'remover') {
    if (-not (Test-Path $Perfil)) { Write-Host "Perfil do ME3 não encontrado: $Perfil"; exit 0 }
    Copy-Item $Perfil "$Perfil.antes-de-remover-bossrush" -Force
    Write-Profile (Remove-OurBlocks ([IO.File]::ReadAllText($Perfil)))
    Write-Host "Nightreign Boss Rush removido do perfil do ME3:"
    Write-Host "  $Perfil"
    exit 0
}

if (-not (Test-Path (Join-Path $ModDir 'regulation.bin'))) {
    throw "Não achei a pasta 'mod' do Nightreign Boss Rush em: $ModDir"
}

$original = ''
if (Test-Path $Perfil) {
    Copy-Item $Perfil "$Perfil.antes-do-bossrush" -Force
    $original = [IO.File]::ReadAllText($Perfil)
    $texto = Remove-OurBlocks $original
} else {
    $texto = "profileVersion = `"v1`"`r`n`r`n[[supports]]`r`ngame = `"nightreign`"`r`n"
}

# --- onde está o Seamless Co-op (nrsc.dll)? ---
function Find-Seamless([string]$perfilOriginal) {
    $m = [regex]::Match($perfilOriginal, "path\s*=\s*(['`"])([^'`"\r\n]*nrsc\.dll)\1")
    if ($m.Success) {
        $p = $m.Groups[2].Value
        if ($m.Groups[1].Value -eq '"') { $p = $p -replace '\\\\', '\' }
        if (Test-Path $p) { return @{ Path = $p; InProfile = ($script:texto -match 'nrsc\.dll') } }
    }
    if (Test-Path $Seamless) { return @{ Path = (Resolve-Path $Seamless).Path; InProfile = $false } }
    if ($SemDialogo) { return $null }
    try {
        Add-Type -AssemblyName System.Windows.Forms
        $dlg = New-Object System.Windows.Forms.OpenFileDialog
        $dlg.Title = 'Para jogar em COOP: escolha o nrsc.dll do Seamless Co-op (Cancelar = só solo)'
        $dlg.Filter = 'Seamless Co-op (nrsc.dll)|nrsc.dll'
        if ($dlg.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) { return @{ Path = $dlg.FileName; InProfile = $false } }
    } catch { }
    return $null
}
$seam = Find-Seamless $original

$novo = New-Object System.Text.StringBuilder
[void]$novo.Append($texto.TrimEnd() + "`r`n")
if ($seam -and -not $seam.InProfile) {
    [void]$novo.Append("`r`n$Marca Seamless Co-op (load_early evita o erro `"SignIn is not available`")`r`n")
    [void]$novo.Append("[[natives]]`r`nenabled = true`r`npath = $(Format-TomlPath $seam.Path)`r`nload_early = true`r`n")
}
[void]$novo.Append("`r`n$Marca mod Nightreign Boss Rush`r`n")
[void]$novo.Append("[[packages]]`r`nid = `"$ModId`"`r`nenabled = true`r`npath = $(Format-TomlPath $ModDir)`r`nload_after = []`r`nload_before = []`r`n")
Write-Profile $novo.ToString()

# o "Jogar COOP (Seamless).me3" desta pasta passa a apontar para o Seamless encontrado
$coop = Join-Path $Raiz 'Jogar COOP (Seamless).me3'
if ($seam) {
    $c = "profileVersion = `"v1`"`r`n`r`n[[supports]]`r`ngame = `"nightreign`"`r`n`r`n"
    $c += "# Seamless Co-op (load_early evita o erro `"SignIn is not available`")`r`n"
    $c += "[[natives]]`r`npath = $(Format-TomlPath $seam.Path)`r`nload_early = true`r`n`r`n"
    $c += "# Nightreign Boss Rush (caminho relativo a este arquivo)`r`n[[packages]]`r`nid = `"$ModId`"`r`npath = `"mod`"`r`n"
    [IO.File]::WriteAllText($coop, $c, $Utf8)
}

Write-Host "Nightreign Boss Rush adicionado ao perfil do ME3:"
Write-Host "  $Perfil"
Write-Host "  mod: $ModDir"
if (-not $seam) { Write-Host "  Seamless Co-op: NÃO encontrado -> só dá para jogar SOLO." }
elseif ($seam.InProfile) { Write-Host "  Seamless Co-op: já estava no perfil ($($seam.Path))" }
else { Write-Host "  Seamless Co-op: adicionado ($($seam.Path))" }
if ($seam) { Write-Host "  'Jogar COOP (Seamless).me3' atualizado com esse caminho." }
Write-Host "Backup do perfil anterior: $Perfil.antes-do-bossrush"
