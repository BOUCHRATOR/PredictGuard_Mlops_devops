$ErrorActionPreference = 'Stop'

$Kubeconfig = 'C:\Users\LENOVO\.kube\config-azure'
$MonitoringDir = $PSScriptRoot

$DashboardPath = Join-Path $MonitoringDir 'predictguard-dashboard.json'

function Invoke-Kubectl {
  param([Parameter(ValueFromRemainingArguments = $true)][string[]]$KubectlArgs)
  & kubectl --kubeconfig $Kubeconfig @KubectlArgs
  if ($LASTEXITCODE -ne 0) {
    throw "kubectl failed: $($KubectlArgs -join ' ')"
  }
}

Invoke-Kubectl apply -f (Join-Path $MonitoringDir 'namespace.yaml')
Invoke-Kubectl apply -f (Join-Path $MonitoringDir 'rbac.yaml')

$DashboardConfig = & kubectl --kubeconfig $Kubeconfig create configmap predictguard-dashboard `
  --namespace monitoring `
  "--from-file=predictguard-dashboard.json=$DashboardPath" `
  --dry-run=client -o yaml |
  Out-String
if ($LASTEXITCODE -ne 0) { throw 'Could not apply the PredictGuard dashboard ConfigMap.' }
$DashboardConfig | & kubectl --kubeconfig $Kubeconfig apply -f -
if ($LASTEXITCODE -ne 0) { throw 'Could not apply the PredictGuard dashboard ConfigMap.' }

Invoke-Kubectl apply -f (Join-Path $MonitoringDir 'prometheus.yaml')
Invoke-Kubectl apply -f (Join-Path $MonitoringDir 'kube-state-metrics.yaml')
Invoke-Kubectl apply -f (Join-Path $MonitoringDir 'grafana.yaml')

Invoke-Kubectl rollout status deployment/kube-state-metrics -n monitoring --timeout=180s
Invoke-Kubectl rollout status deployment/prometheus -n monitoring --timeout=180s
Invoke-Kubectl rollout status deployment/grafana -n monitoring --timeout=180s
