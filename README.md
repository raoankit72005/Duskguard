# DuskGuard

**Don't just track the journey. Protect it.**

An invite-only winter walking escort prototype. Compare routes, start a timed walk, then get a check-in if movement changes or the arrival time passes. The cloud can escalate a missed check-in after the phone disconnects. It cannot locate an offline phone.

This implementation began before Winter Hacks 2026 opened. It is a standalone project and should not be submitted as work built during that event.

## Run a no-send demonstration

Use Python 3.12 and Node 22 with npm. From the repository root in a terminal run

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python demo.py
```

In PowerShell use `.venv\Scripts\Activate.ps1` for activation. In another terminal run

```sh
npm ci
npm run dev
```

Open the Vite localhost URL with no VITE variables set. The development proxy connects to a loopback-only Python server with Moto DynamoDB, synthetic route alternatives and weather, a virtual clock and no SNS delivery. Map tiles still require internet. Never expose this development server or use real locations in the simulator. Restart Python to reset it.

1. Compare the sample routes. Pick a route, consent and start.
2. Select **Deviation** or **Stop** to request an early check-in. **Arrival** tests the 45 m geofence. Continue or end safely.
3. On another walk select **Offline**, then **Missed check**. The simulator stops GPS updates and advances the server clock through the response window. Inspect the last fix or planned origin.
4. Open the contact dashboard in a new tab. Acknowledge, return to the traveller tab and confirm safety. The contact link loses access on the next refresh. Test **Silent SOS** independently during a walk.

## Deploy on AWS

Use a dedicated sandbox, a spending budget and consenting test contacts. You need GitHub access to connect Amplify, AWS CLI v2, SAM CLI, Python 3.12, Node 22, an OpenRouteService directions key and authorized AWS credentials. Use one region throughout. Shell examples use bash.

1. In Amplify Hosting connect this repository and main branch. Record the exact HTTPS branch origin without a trailing slash. The first build intentionally fails without deployment settings. The root amplify.yml configures subsequent builds. Use a domain without a path.
2. Store the ORS key in Parameter Store as a SecureString with the default SSM encryption key. Never put this key in Git, Amplify variables or browser code. Run the following, replacing the origin.

```sh
export AWS_DEFAULT_REGION=ap-south-1
export ORIGIN=https://main.REPLACE.amplifyapp.com
aws sts get-caller-identity
read -rsp "OpenRouteService key " ORS_KEY
aws ssm put-parameter --name /duskguard/ors --type SecureString --value "$ORS_KEY"
unset ORS_KEY
sam validate --lint
sam build
sam deploy --stack-name duskguard --resolve-s3 --capabilities CAPABILITY_IAM \
  --parameter-overrides FrontendOrigin="$ORIGIN" --confirm-changeset
aws cloudformation describe-stacks --stack-name duskguard --query 'Stacks[0].Outputs' --output table
```

3. In Amplify set the three public build variables below from the stack outputs. Redeploy the latest commit. Keep the API URL free of trailing slashes. If the frontend domain changes, redeploy SAM with the new origin for CORS and incident links.

| Amplify variable | Stack output |
|---|---|
| VITE_API | ApiUrl |
| VITE_POOL | PoolId |
| VITE_CLIENT | ClientId |

4. Activate the Python environment above. Run the operator script once per traveller, replacing the example emails. This sends Cognito invitations and real SNS confirmation emails. The operator needs CloudFormation DescribeStacks, Cognito AdminGetUser and AdminCreateUser, SNS CreateTopic and Subscribe permissions.

```sh
python provision.py walker@example.org trusted@example.org second@example.org
```

Each traveller gets a separate SNS topic named duskguard- followed by their Cognito sub. Confirm the subscriptions from the contact inboxes. Review and remove unwanted subscriptions in SNS. Re-running the script can add contacts and does not remove existing ones. At least one confirmed email subscription is required. Contacts on a topic receive the same incident link. The operator manages membership and should verify identities and consent before onboarding.

5. Sign in using the temporary password and choose a permanent one. Allow browser location access. Choose A and B, compare routes and start a walk. Check for a running Standard execution under the Workflow output. Keep the traveller tab open for GPS and prompts. During an agreed test with a dedicated test inbox, close the tab and wait for the ETA plus two minutes. Verify the email, link, acknowledgement, sign-in recovery and revocation after safe closure. Review Lambda logs, the execution history and CloudWatch alarm. No alarm destination is configured by default. Verify the deployment before relying on any behaviour.

## How the escort works

- React, Tailwind and Leaflet display OpenStreetMap tiles. API Gateway validates Cognito JWTs on POST /journey. POST /incident accepts only view and acknowledge requests with a random 256-bit bearer secret. The email carries the secret in the URL fragment. The browser submits it in the request body. Anyone with the link can access the incident for up to one hour or until closure. Do not forward or log it.
- Lambda obtains up to three walking paths from OpenRouteService and current visibility, daylight and sunset at the origin from Open-Meteo. Providers may return a single route. Failed requests require retry. Routes must be 80 m to 15 km apart by endpoint distance. Plans expire after 15 minutes.
- Cost adds metres / 200, 12 points per walking hour, 16 per hour if dark or crossing sunset, up to 25 per hour as visibility falls from 2 km to zero, plus reports within 60 m of route segments. Dark road adds 10, broken light 8, dense fog 12 and obstruction 7. The lowest cost wins. These are heuristic weights, not validated safety probabilities. Reports are unverified, shared across the deployment and capped at 200 for 24 hours.
- The browser sends heartbeats every 20 seconds. GPS fixes over 20 seconds old or with reported error above 80 m are omitted. Missing heartbeats for 75 seconds indicate lost updates, not a diagnosis of phone failure. Three minutes within 25 m, more than 100 m off route, a sudden speed increase or a step over 45 m away from the destination can trigger an early check. Turns, GPS drift and ordinary stops can cause false positives.
- One DynamoDB journey per traveller. Conditional revisions reject concurrent overwrites. A Step Functions Standard execution checks the journey ID and deadlines about every 15 seconds. The check-in window is 120 seconds from the server trigger. Continue grants at least five more minutes up to an eight-hour journey limit. SOS bypasses the wait. A short send lease limits duplicate SNS publishes. Retries can still duplicate a message after a crash. SNS acceptance does not prove inbox delivery. Contact acknowledgement never closes a journey.
- Route plans, incident lookups and trips have DynamoDB TTL. Closed records are scheduled for deletion after one hour and other trips after 48 hours. Physical deletion is asynchronous. Trail storage is capped at 400 points. Email copies persist outside the app. Step Functions receives the user and trip identifiers, not coordinates. Map providers can observe viewed areas.

## Verification and limits

```sh
python -m unittest discover -s tests -v
npm ci
npm run build
sam validate --lint
```

Tests use mocked AWS and service calls. Check-ins appear in the open web app only. Sleep, background throttling and loss of signal can prevent prompts or fresh GPS. Signing out does not stop the countdown. Explicitly end the walk. An active internet connection is required for manual SOS. Cloud outages, permission failures, unconfirmed contacts and spam filtering can delay or prevent alerts. No emergency services are contacted. This prototype cannot guarantee route safety or replace emergency services.

For broader deployment add abuse controls, moderated reports, stronger contact verification, delivery monitoring, independent failure alerts, privacy review and field testing. Each active walk incurs repeated Step Functions transitions, Lambda calls and DynamoDB operations. Hosting, logs, notifications and external APIs can also incur charges. Stop all test journeys, delete provisioned SNS topics, remove Amplify Hosting, run `sam delete --stack-name duskguard` and delete the dedicated SSM parameter when no longer needed. Stack removal deletes application data.

## Credits

Built with OpenAI Codex assistance. Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). Routing by [openrouteservice](https://openrouteservice.org/) using OpenStreetMap. Weather by [Open-Meteo](https://open-meteo.com/). Review provider usage policies, licences and quotas before hosting. Dependencies are listed in package.json and requirements-dev.txt.
