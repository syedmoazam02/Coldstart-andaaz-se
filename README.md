# Andaaz Se

Andaaz Se turns spoken Hinglish or English family recipes into beginner-friendly cooking guides. It was built by Team ColdStart for WeMakeDevs and AWS Winter Hacks 2026.

## How it works

The Next.js frontend submits a dish name, transcript and serving count to the FastAPI backend. With AWS credentials available, Strands uses Amazon Bedrock to produce a structured recipe. The backend checks that quoted phrases occur in the transcript. Optional S3 storage saves a JSON snapshot.

The microphone button uses the browser's Web Speech API where supported.
Microphone permission is required. Depending on the browser, speech may be
processed by its online speech service.

Without live translation, the two bundled samples use curated local recipes. Other transcripts return HTTP 503 until Bedrock is available. Estimated quantities and cooking times should be checked against the ingredients and equipment in your kitchen.

## Local development

Use Python 3.12 and Node.js 22 or newer. Run commands from the repository root in separate terminals.

### Backend

~~~powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
uvicorn main:app --reload --port 8000
~~~

On macOS or Linux, activate with `source .venv/bin/activate`. The health endpoint is `http://localhost:8000/health`.

For live translation, copy `backend/.env.example` to `backend/.env` and configure an AWS profile or IAM role with Bedrock access. Set `AWS_REGION` and, if needed, `BEDROCK_MODEL_ID` to a model or inference profile available in that region. The AWS SDK resolves credentials through its standard provider chain. Set `S3_BUCKET_NAME` to enable snapshot uploads with an identity permitted to write to that bucket. Keep credentials out of version control.

### Frontend

~~~powershell
cd frontend
npm ci
npm run dev
~~~

Open `http://localhost:3000` and select either sample, choose servings and translate. To connect to another backend, set `NEXT_PUBLIC_API_URL` in `frontend/.env.local`. Set `FRONTEND_ORIGIN` in the backend environment when using a different frontend origin. Keep `samples.json` alongside the backend and frontend directories when deploying or building.

## Render and Vercel

Render can deploy the backend using the root `render.yaml` blueprint. Configure
`FRONTEND_ORIGIN` with the exact frontend origin and add the AWS settings for
live translation. The backend health endpoint is `/health`.

For a separate Vercel frontend, select the `frontend` root directory and enable
including source files outside the root directory so the build can read
`samples.json`. Set `NEXT_PUBLIC_API_URL` to the deployed backend URL and
redeploy after changing it.

## Checks

~~~powershell
# From the repository root, with the backend virtual environment active
python -m unittest discover -s backend -v
cd frontend
npm run lint
npm run typecheck
npm run build
~~~

The tests mock AWS calls. Live Bedrock and S3 access require your own AWS configuration. Before exposing the API publicly, add authentication, request rate limits and appropriate controls for storing private transcripts and recipes.

## Host on AWS

The Docker image serves the website and API from one address. The CloudFormation
template in `aws/website.yaml` provisions ECS Fargate, an application load
balancer, networking, logging and an IAM task role for Bedrock. These resources
incur charges. Deployment requires Docker, the AWS CLI, an authenticated AWS
account and access to the selected Bedrock model in the chosen Region.

From PowerShell in the repository root, replace the example values and run

```powershell
.\aws\deploy.ps1 -Region us-east-1 -BedrockModelId "YOUR_MODEL_OR_PROFILE_ID" -AllowedCidr "YOUR_PUBLIC_IP/32"
```

The script asks for confirmation before creating resources. It builds and pushes
the image to ECR and deploys the CloudFormation stack. The stack output contains
the load balancer DNS name. Without a certificate, open
`http://LOAD_BALANCER_DNS_NAME` from the allowed IP.

For HTTPS, pass `-CertificateArn` with an ACM certificate in the same Region
and point your domain to the load balancer. Open the domain over HTTPS. The
template restricts inbound access to `AllowedCidr`. Add authentication and
rate limiting before making the site public. The task role permits Bedrock
inference across resources; narrow it to your model and inference profile for
production.

To remove the deployment, delete the CloudFormation stack. Delete the
`andaaz-se-website` ECR repository and its images separately when no longer
needed. The template does not enable S3 uploads.

## Team ColdStart

- SYED MOAZAM - Team Lead, backend architecture and Strands integration
- MOHAMMED MUBEEN AHMED (@mohammed-ma01) - Frontend UI/UX, voice input, timers and demo walkthrough

Google Antigravity was used for scaffolding, iteration and documentation.
