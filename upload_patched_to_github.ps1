param(
  [string]$Repo = $env:GITHUB_BACKUP_REPO,
  [string]$Branch = $(if ($env:GITHUB_BACKUP_BRANCH) { $env:GITHUB_BACKUP_BRANCH } else { "main" })
)

$ErrorActionPreference = "Stop"
if ([string]::IsNullOrWhiteSpace($Repo)) {
  $Repo = [Environment]::GetEnvironmentVariable("GITHUB_BACKUP_REPO", "User")
}
if ([string]::IsNullOrWhiteSpace($Repo)) { $Repo = "Vorakan-yakham/zyphere-ai-agent" }
if ([string]::IsNullOrWhiteSpace($Branch)) {
  $Branch = [Environment]::GetEnvironmentVariable("GITHUB_BACKUP_BRANCH", "User")
}
if ([string]::IsNullOrWhiteSpace($Branch)) { $Branch = "main" }

$token = $env:GITHUB_TOKEN
if ([string]::IsNullOrWhiteSpace($token)) {
  $token = [Environment]::GetEnvironmentVariable("GITHUB_TOKEN", "User")
}
if ([string]::IsNullOrWhiteSpace($token)) {
  Write-Error "Missing GITHUB_TOKEN env var. Set it with: setx GITHUB_TOKEN 'YOUR_TOKEN'"
}

$headers = @{
  Authorization          = "Bearer $token"
  Accept                 = "application/vnd.github+json"
  "User-Agent"           = "zyphere-upload-script"
  "X-GitHub-Api-Version" = "2022-11-28"
}

# Preflight: verify token can access the target repo (does not print token)
try {
  $repoInfo = Invoke-RestMethod -Method Get -Uri "https://api.github.com/repos/$Repo" -Headers $headers
  Write-Host "Repo access OK: $($repoInfo.full_name)"
} catch {
  $detail = ""
  try { $detail = $_.ErrorDetails.Message } catch {}
  Write-Error "Cannot access repo '$Repo'. Check token Repository access + Contents: Read and write. $detail"
  throw
}

$files = @(
  @{ Local = "C:\Users\vornl\zyphere-ai-agent\app.py"; RepoPath = "app.py" },
  @{ Local = "C:\Users\vornl\zyphere-ai-agent\tools.py"; RepoPath = "tools.py" },
  @{ Local = "C:\Users\vornl\zyphere-ai-agent\github_backup.py"; RepoPath = "github_backup.py" },
  @{ Local = "C:\Users\vornl\zyphere-ai-agent\advanced_reasoning.py"; RepoPath = "advanced_reasoning.py" },
  @{ Local = "C:\Users\vornl\zyphere-ai-agent\external_knowledge.py"; RepoPath = "external_knowledge.py" },
  @{ Local = "C:\Users\vornl\zyphere-ai-agent\multi_agent.py"; RepoPath = "multi_agent.py" },
  @{ Local = "C:\Users\vornl\zyphere-ai-agent\ADVANCED_AI_STACK.md"; RepoPath = "ADVANCED_AI_STACK.md" },
  @{ Local = "C:\Users\vornl\zyphere-ai-agent\.env.example"; RepoPath = ".env.example" },
  @{ Local = "C:\Users\vornl\zyphere-ai-agent\autonomous_thinking.py"; RepoPath = "autonomous_thinking.py" },
  @{ Local = "C:\Users\vornl\zyphere-ai-agent\AUTONOMOUS_THINKING.md"; RepoPath = "AUTONOMOUS_THINKING.md" },
  @{ Local = "C:\Users\vornl\zyphere-ai-agent\STORY_MODE.md"; RepoPath = "STORY_MODE.md" },
  @{ Local = "C:\Users\vornl\zyphere-ai-agent\one_shot_task.py"; RepoPath = "one_shot_task.py" },
  @{ Local = "C:\Users\vornl\zyphere-ai-agent\eval_harness.py"; RepoPath = "eval_harness.py" },
  @{ Local = "C:\Users\vornl\zyphere-ai-agent\ONE_SHOT_TASK.md"; RepoPath = "ONE_SHOT_TASK.md" },
  @{ Local = "C:\Users\vornl\zyphere-ai-agent\EVAL_HARNESS.md"; RepoPath = "EVAL_HARNESS.md" },
  @{ Local = "C:\Users\vornl\zyphere-ai-agent\auto_upload_after_edit.ps1"; RepoPath = "auto_upload_after_edit.ps1" }
)

foreach ($f in $files) {
  if (!(Test-Path $f.Local)) { throw "File not found: $($f.Local)" }
  $bytes = [System.IO.File]::ReadAllBytes($f.Local)
  $content = [Convert]::ToBase64String($bytes)
  $api = "https://api.github.com/repos/$Repo/contents/$($f.RepoPath)"

  $sha = $null
  try {
    $existing = Invoke-RestMethod -Method Get -Uri ($api + "?ref=$Branch") -Headers $headers
    $sha = $existing.sha
  } catch {
    # file may not exist yet; create
  }

  $body = @{
    message = "feat: multi-agent orchestration + external knowledge + advanced reasoning"
    content = $content
    branch  = $Branch
  }
  if ($sha) { $body.sha = $sha }

  $json = $body | ConvertTo-Json -Depth 5
  try {
    $res = Invoke-RestMethod -Method Put -Uri $api -Headers $headers -ContentType "application/json" -Body $json
    Write-Host "Uploaded $($f.RepoPath) -> $($res.content.html_url)"
  } catch {
    $detail = ""
    try { $detail = $_.ErrorDetails.Message } catch {}
    throw "Upload failed for $($f.RepoPath) on $Repo ($Branch). $detail"
  }
}

Write-Host "Done. Check repo: https://github.com/$Repo/tree/$Branch"