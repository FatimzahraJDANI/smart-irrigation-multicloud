param(
  [string]$Suffix = "fz417",
  [string]$RG = "rg-irrigation",
  [string]$Loc = "francecentral",
  [switch]$HubExiste
)
$HUB = "irrig-iothub-$Suffix"
$NS  = "irrig-ehns-$Suffix"

function Run($etape, [scriptblock]$cmd) {
  Write-Host ">> $etape"
  & $cmd
  if ($LASTEXITCODE -ne 0) { throw "Echec a l'etape : $etape" }
}

if (-not $HubExiste) {
  Run "IoT Hub" { az iot hub create -n $HUB -g $RG --sku F1 --partition-count 2 -l $Loc -o none }
  az cache purge
  Run "Autoriser les cles partagees" { az iot hub update -n $HUB -g $RG --set properties.disableLocalAuth=false -o none }
  Run "Appareil gateway-01" { az iot hub device-identity create -n $HUB -d gateway-01 -o none }
}

Run "Namespace Event Hubs" { az eventhubs namespace create -n $NS -g $RG -l $Loc --sku Standard -o none }
Run "Event hub mesures" { az eventhubs eventhub create -n mesures -g $RG --namespace-name $NS --partition-count 2 -o none }
Run "Consumer group" { az eventhubs eventhub consumer-group create -g $RG --namespace-name $NS --eventhub-name mesures -n cg-functions -o none }
Run "Regle iothub-send" { az eventhubs eventhub authorization-rule create -g $RG --namespace-name $NS --eventhub-name mesures -n iothub-send --rights Send -o none }
Run "Regle functions-listen" { az eventhubs eventhub authorization-rule create -g $RG --namespace-name $NS --eventhub-name mesures -n functions-listen --rights Listen -o none }

$ehcs = az eventhubs eventhub authorization-rule keys list -g $RG --namespace-name $NS --eventhub-name mesures --authorization-rule-name iothub-send --query primaryConnectionString -o tsv
$SUB  = az account show --query id -o tsv
Run "Endpoint IoT Hub" { az iot hub routing-endpoint create --hub-name $HUB -g $RG --endpoint-name ep-eventhub --endpoint-type eventhub --endpoint-resource-group $RG --endpoint-subscription-id $SUB --connection-string $ehcs -o none }
Run "Route" { az iot hub route create --hub-name $HUB -g $RG --route-name route-mesures --source devicemessages --endpoint-name ep-eventhub --enabled true --condition true -o none }

# Fichiers de secrets locaux (ignores par Git)
$cs = az iot hub device-identity connection-string show -n $HUB -d gateway-01 -o tsv
Set-Content -Path "$PSScriptRoot\..\edge\.env" -Value "IOTHUB_DEVICE_CONNECTION_STRING=$cs"

$stcs = az storage account show-connection-string -n "stirrig$Suffix" -g $RG --query connectionString -o tsv
$ehl  = az eventhubs eventhub authorization-rule keys list -g $RG --namespace-name $NS --eventhub-name mesures --authorization-rule-name functions-listen --query primaryConnectionString -o tsv
$cfg  = @{ IsEncrypted = $false; Values = @{ AzureWebJobsStorage = $stcs; FUNCTIONS_WORKER_RUNTIME = "python"; EVENTHUB_CONNECTION = $ehl } } | ConvertTo-Json -Depth 3
Set-Content -Path "$PSScriptRoot\..\azure\functions\local.settings.json" -Value $cfg

Write-Host "Termine. Chaines presentes : $([bool]($cs -and $stcs -and $ehl))"