# Incident Response Runbook — Acme Cloud (Sample Company)

## Severity Levels
A SEV-1 incident is a complete outage or data loss affecting all customers. A SEV-2 incident is a major degradation affecting many customers. A SEV-3 incident is a minor issue with a workaround available.

## First Response for SEV-1
During a SEV-1 incident, the on-call engineer should first declare the incident in the incident channel and page the incident commander. The incident commander coordinates the response, assigns roles, and owns customer communication. The on-call engineer then checks the deployment dashboard for recent changes, because most SEV-1 incidents follow a bad deploy. Roll back the most recent deployment first if errors started within 30 minutes of a release.

## Communication
Post a status update in the incident channel every 30 minutes during a SEV-1. Update the public status page within 15 minutes of declaring a SEV-1 incident. After resolution, the incident commander schedules a blameless postmortem within 5 working days. The postmortem must list action items with owners and due dates.
