param(
  [string[]]$Files = @(
    "app.py",
    "README.md",
    "tools.py",
    "github_backup.py",
    "advanced_reasoning.py",
    "external_knowledge.py",
    "multi_agent.py",
    "ADVANCED_AI_STACK.md",
    ".env.example",
    "autonomous_thinking.py",
    "AUTONOMOUS_THINKING.md",
    "STORY_MODE.md",
    "one_shot_task.py",
    "eval_harness.py",
    "ONE_SHOT_TASK.md",
    "LONGFORM_WRITING.md",
    "BOOK_READER.md",
    "SELF_BRAIN.md",
    "book_typesetter.py",
    "self_brain.py",
    "tech_radar.py",
    "image_compositor.py",
    "cartoon_studio.py",
    "visual_designer.py",
    "real_photo.py",
    "nano_banana.py",
  "world_learning.py",
  "zy_brain.py",
  "world_knowledge_map.py",
  "design_studio.py",
  "jarvis_scorecard.py",
    "index.html",
    "EVAL_HARNESS.md",
    "auto_upload_after_edit.ps1",
    "upload_patched_to_github.ps1"
  ),
  [string]$Repo = "",
  [string]$Branch = "",
  [string]$Message = "chore: auto-sync after code update"
)

$ErrorActionPreference = "Stop"
$BaseDir = "C:\Users\vornl\zyphere-ai-agent"

function Get-EnvValue {
  param([string]$Name, [string]$Default = "")
  # Prefer the persistent User environment (setx), then current process, then default.
  $v = [Environment]::GetEnvironmentVariable($Name, "User")
  if ([string]::IsNullOrWhiteSpace($v)) { $v = [Environment]::GetEnvironmentVariable($Name, "Process") }
  if ([string]::IsNullOrWhiteSpace($v)) { $v = $Default }
  return $v
}

$token = Get-EnvValue "GITHUB_TOKEN"
if ([string]::IsNullOrWhiteSpace($token)) {
  throw "Missing GITHUB_TOKEN in User/Process environment. Set it with: setx GITHUB_TOKEN '...'"
}
if ([string]::IsNullOrWhiteSpace($Repo)) { $Repo = Get-EnvValue "GITHUB_BACKUP_REPO" "Vorakan-yakham/zyphere-ai-agent" }
if ([string]::IsNullOrWhiteSpace($Branch)) { $Branch = Get-EnvValue "GITHUB_BACKUP_BRANCH" "main" }

$headers = @{
  Authorization          = "Bearer $token"
  Accept                 = "application/vnd.github+json"
  "User-Agent"           = "zyphere-auto-upload"
  "X-GitHub-Api-Version" = "2022-11-28"
}

# Preflight (never prints the token)
try {
  $repoInfo = Invoke-RestMethod -Method Get -Uri "https://api.github.com/repos/$Repo" -Headers $headers
  Write-Host "Auto-upload target: $($repoInfo.full_name) @ $Branch"
} catch {
  $detail = ""
  try { $detail = $_.ErrorDetails.Message } catch {}
  throw "Cannot access repo '$Repo'. Check token Contents: Read and write. $detail"
}

$uploaded = 0
$skipped = 0
foreach ($rel in $Files) {
  $local = Join-Path $BaseDir $rel
  if (!(Test-Path -LiteralPath $local)) {
    Write-Host "SKIP (missing local file): $rel"
    $skipped++
    continue
  }
  $bytes = [System.IO.File]::ReadAllBytes($local)
  $content = [Convert]::ToBase64String($bytes)
  $api = "https://api.github.com/repos/$Repo/contents/$($rel -replace '\\','/')"

  $sha = $null
  try {
    $existing = Invoke-RestMethod -Method Get -Uri ($api + "?ref=$Branch") -Headers $headers
    $sha = $existing.sha
  } catch {
    # File does not exist yet — create it.
  }

  $body = @{ message = $Message; content = $content; branch = $Branch }
  if ($sha) { $body.sha = $sha }

  $json = $body | ConvertTo-Json -Depth 5
  try {
    $res = Invoke-RestMethod -Method Put -Uri $api -Headers $headers -ContentType "application/json" -Body $json
    Write-Host "OK  $($res.content.path)"
    $uploaded++
  } catch {
    $detail = ""
    try { $detail = $_.ErrorDetails.Message } catch {}
    throw "Upload failed for '$rel': $detail"
  }
}

Write-Host "Auto-upload done: $uploaded uploaded, $skipped skipped -> https://github.com/$Repo/tree/$Branch"
