# Acme Cloud API Documentation (Sample Product)

## Authentication
Every Acme Cloud API request must include an API key in the Authorization header as a Bearer token. API keys are created in the developer console under Settings and API Keys. Keys can be scoped to read-only or read-write access. Never commit API keys to source control or share them in chat.

## Rate Limits
The API rate limit for the Acme Cloud API is 600 requests per minute per API key. Requests above the rate limit receive an HTTP 429 response with a Retry-After header. Burst traffic up to 100 requests per second is allowed for short periods. Enterprise plans can request a higher rate limit through support.

## Rotating API Keys
To rotate an API key, create a new key in the developer console, deploy the new key to your services, verify traffic is using the new key, and then revoke the old key. Rotate API keys at least every 90 days and immediately if a key may have leaked. The console shows the last used time for each key to help with safe rotation.

## Errors
The API returns JSON errors with a code, message, and request id. A 401 error means the API key is missing or invalid. A 404 error means the resource does not exist or is not visible to your key.
