param(
    [Parameter(Mandatory = $true)][string]$Region,
    [Parameter(Mandatory = $true)][string]$BedrockModelId,
    [Parameter(Mandatory = $true)][string]$AllowedCidr,
    [string]$StackName = "andaaz-se-website",
    [string]$CertificateArn = ""
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
foreach ($command in @("aws", "docker")) {
    if (-not (Get-Command $command -ErrorAction SilentlyContinue)) {
        throw "Install $command and make it available on PATH first."
    }
}
if ($AllowedCidr -eq "0.0.0.0/0") {
    throw "Use a restricted IPv4 CIDR for this unauthenticated demo."
}

$account = aws sts get-caller-identity --query Account --output text --region $Region
if ($LASTEXITCODE -ne 0) { throw "AWS authentication failed." }
Write-Host "This creates billable ECR, ECS Fargate, load balancer, networking and log resources."
if ((Read-Host "Type DEPLOY to continue in account $account, region $Region") -ne "DEPLOY") {
    Write-Host "Deployment cancelled."
    exit 0
}

$repository = "andaaz-se-website"
$uri = "$account.dkr.ecr.$Region.amazonaws.com/$repository"
aws ecr describe-repositories --repository-names $repository --region $Region 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
    aws ecr create-repository --repository-name $repository --region $Region | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "ECR repository creation failed." }
}
aws ecr get-login-password --region $Region | docker login --username AWS --password-stdin "$account.dkr.ecr.$Region.amazonaws.com"
if ($LASTEXITCODE -ne 0) { throw "ECR login failed." }
$tag = [DateTime]::UtcNow.ToString("yyyyMMddHHmmss")
$image = "${uri}:$tag"
docker build --platform linux/amd64 -t $image $root
if ($LASTEXITCODE -ne 0) { throw "Docker build failed." }
docker push $image
if ($LASTEXITCODE -ne 0) { throw "Image push failed." }

$parameters = @("ImageUri=$image", "BedrockModelId=$BedrockModelId", "AllowedCidr=$AllowedCidr")
if ($CertificateArn) { $parameters += "CertificateArn=$CertificateArn" }
aws cloudformation deploy --template-file "$PSScriptRoot/website.yaml" --stack-name $StackName --region $Region --capabilities CAPABILITY_IAM --parameter-overrides @parameters
if ($LASTEXITCODE -ne 0) { throw "CloudFormation deployment failed. Check the stack events in AWS." }
aws cloudformation describe-stacks --stack-name $StackName --region $Region --query "Stacks[0].Outputs" --output table
