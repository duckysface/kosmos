# Kosmos (anciennement design-to-dev) — installation Windows sans npm ni clone, version publiée et vérifiée.
#   irm https://github.com/duckysface/kosmos/releases/latest/download/install.ps1 | iex   (voir RELEASING.md)
#   $env:KOSMOS_AGENTS = "codex"; .\install.ps1     (claude, codex ou all ; défaut : all)
#   $env:KOSMOS_REF = "main"; .\install.ps1         (branche ou tag choisi : NON vérifié, à tes risques)
# Avec Node 18+, délègue à bin/cli.js ; sinon copie la skill directement.
$ErrorActionPreference = "Stop"

$Repo = "duckysface/kosmos"
$Name = "kosmos"
$OldName = "design-to-dev"   # ancien nom de la skill
# Clé publique minisign (vide : signature non encore publiée). Voir RELEASING.md.
$MinisignPubKey = ""
$Ref = if ($env:KOSMOS_REF) { $env:KOSMOS_REF } elseif ($env:DESIGN_TO_DEV_REF) { $env:DESIGN_TO_DEV_REF } else { "" }
$Choice = if ($env:KOSMOS_AGENTS) { $env:KOSMOS_AGENTS.ToLower() } elseif ($env:DESIGN_TO_DEV_AGENTS) { $env:DESIGN_TO_DEV_AGENTS.ToLower() } else { "all" }
$Agents = switch ($Choice) {
    "claude" { @("claude") }
    "codex" { @("codex") }
    "all" { @("claude", "codex") }
    default { throw "KOSMOS_AGENTS (ou DESIGN_TO_DEV_AGENTS) doit valoir claude, codex ou all (reçu : $Choice)" }
}

$Tmp = Join-Path ([IO.Path]::GetTempPath()) "kosmos-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $Tmp | Out-Null
try {
    $Extract = Join-Path $Tmp "x"
    New-Item -ItemType Directory -Path $Extract | Out-Null
    $Zip = Join-Path $Tmp "src.zip"
    if ($Ref) {
        Write-Warning "KOSMOS_REF=$Ref : version choisie, NON vérifié (aucune empreinte contrôlée)."
        Write-Host "Téléchargement de $Repo ($Ref)…"
        Invoke-WebRequest -UseBasicParsing "https://codeload.github.com/$Repo/zip/$Ref" -OutFile $Zip
    } else {
        $Tag = $null
        $ApiErr = $false
        # 404 = rien de publié ; toute autre erreur (403 limite, réseau) = API injoignable
        try { $Tag = (Invoke-RestMethod -UseBasicParsing "https://api.github.com/repos/$Repo/releases/latest").tag_name }
        catch { if ($_.Exception.Response -and [int]$_.Exception.Response.StatusCode -eq 404) { } else { $ApiErr = $true } }
        if (-not $Tag -and -not $ApiErr) {
            try { $Tag = @(Invoke-RestMethod -UseBasicParsing "https://api.github.com/repos/$Repo/tags?per_page=1")[0].name }
            catch { $ApiErr = $true }
        }
        if (-not $Tag -and $ApiErr) {
            throw "impossible de joindre l'API GitHub (limite ou réseau) : installation refusée. Réessayer plus tard, ou, non vérifié : `$env:KOSMOS_REF = 'main'"
        }
        if (-not $Tag) {
            throw "aucune version publiée trouvée pour $Repo. Pour installer quand même la branche principale (non vérifié) : `$env:KOSMOS_REF = 'main'"
        }
        if ($Tag -notmatch '^[A-Za-z0-9._-]+$') { throw "nom de version inattendu : $Tag" }
        $Ref = $Tag
        $Base = "https://github.com/$Repo/releases/download/$Tag"
        $Archive = "kosmos-$Tag.zip"
        Write-Host "Téléchargement de $Repo ($Tag)…"
        $Sums = Join-Path $Tmp "SHA256SUMS"
        try { Invoke-WebRequest -UseBasicParsing "$Base/SHA256SUMS" -OutFile $Sums }
        catch { throw "SHA256SUMS introuvable pour $Tag : installation refusée. (Non vérifié : `$env:KOSMOS_REF = '$Tag')" }
        Invoke-WebRequest -UseBasicParsing "$Base/$Archive" -OutFile $Zip
        if ($MinisignPubKey) {
            if (Get-Command minisign -ErrorAction SilentlyContinue) {
                $Sig = Join-Path $Tmp "SHA256SUMS.minisig"
                try { Invoke-WebRequest -UseBasicParsing "$Base/SHA256SUMS.minisig" -OutFile $Sig }
                catch { throw "SHA256SUMS.minisig introuvable : installation refusée." }
                & minisign -Vm $Sums -P $MinisignPubKey | Out-Null
                if ($LASTEXITCODE -ne 0) { throw "signature de SHA256SUMS invalide : installation refusée." }
                Write-Host "  ✓ signature minisign vérifiée"
            } else {
                Write-Warning "minisign absent : signature non vérifiée (l'empreinte l'est)."
            }
        } else {
            Write-Host "  signature : non encore publiée (l'empreinte SHA-256 est vérifiée)"
        }
        $Line = Get-Content $Sums | Where-Object { $_ -match '\S' -and ($_ -split '\s+', 2)[1].TrimStart('*') -eq $Archive } | Select-Object -First 1
        if (-not $Line) { throw "$Archive absent de SHA256SUMS : installation refusée." }
        $Expected = ($Line -split '\s+')[0].ToLower()
        $Actual = (Get-FileHash -Algorithm SHA256 -Path $Zip).Hash.ToLower()
        if ($Expected -ne $Actual) { throw "empreinte différente pour $Archive (attendue $Expected, obtenue $Actual) : installation refusée." }
        Write-Host "  ✓ empreinte SHA-256 vérifiée"
    }
    Expand-Archive -Path $Zip -DestinationPath $Extract
    $Src = (Get-ChildItem -Path $Extract -Directory | Select-Object -First 1).FullName
    if (-not $Src -or -not (Test-Path (Join-Path $Src "SKILL.md"))) { throw "Archive inattendue : SKILL.md introuvable." }

    $Node = Get-Command node -ErrorAction SilentlyContinue
    if ($Node -and [int]((& node -p "process.versions.node").Split(".")[0]) -ge 18) {
        $Flags = $Agents | ForEach-Object { "--$_" }
        & node (Join-Path $Src "bin/cli.js") install -y @Flags
        return  # pas d'exit : via iex, il fermerait la fenêtre PowerShell de l'utilisateur
    }

    foreach ($Agent in $Agents) {
        $Base = if ($Agent -eq "claude") {
            if ($env:CLAUDE_CONFIG_DIR) { $env:CLAUDE_CONFIG_DIR } else { Join-Path $HOME ".claude" }
        } else { Join-Path $HOME ".agents" }
        $Dst = Join-Path (Join-Path $Base "skills") $Name
        $Skill = Join-Path $Dst "SKILL.md"
        $Old = Join-Path (Join-Path $Base "skills") $OldName
        if (Test-Path (Join-Path $Old "SKILL.md")) {
            Write-Warning "Ancien dossier $Old trouvé (laissé intact) : le retirer seul avec « kosmos uninstall --legacy » si l'ancien nom n'est plus utile (« kosmos uninstall » retirerait aussi la nouvelle)."
        }
        if ((Test-Path $Dst) -and -not ((Test-Path $Skill) -and (Select-String -Path $Skill -Pattern "^name:\s*$Name\s*$" -Quiet))) {
            Write-Warning "$Dst existe et ne contient pas $Name : ignoré."
            continue
        }
        $Stage = "$Dst.tmp"
        if (Test-Path $Stage) { Remove-Item -Recurse -Force $Stage }
        New-Item -ItemType Directory -Force -Path $Stage | Out-Null
        foreach ($Item in "SKILL.md", "LICENSE", "README.md", "scripts", "references", "templates") {
            $P = Join-Path $Src $Item
            if (Test-Path $P) { Copy-Item -Recurse -Path $P -Destination $Stage }
        }
        Get-ChildItem -Path $Stage -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force
        Set-Content -Path (Join-Path $Stage ".version") -Value $Ref
        if (Test-Path $Dst) { Remove-Item -Recurse -Force $Dst }
        Move-Item -Path $Stage -Destination $Dst
        Write-Host "  ✓ $Agent : $Dst"
    }
    if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
        Write-Warning "Python 3.9+ introuvable : l'installer avant d'utiliser la skill."
    }
    Write-Host 'Redémarrer l''agent. Claude Code : /kosmos <dossier> — Codex : $kosmos <dossier>'
}
finally {
    Remove-Item -Recurse -Force $Tmp -ErrorAction SilentlyContinue
}
