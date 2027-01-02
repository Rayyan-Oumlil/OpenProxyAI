---
title: Microsoft Entra ID
description: Sign in to the console with Entra ID and let it create and deactivate users through SCIM.
---

# Microsoft Entra ID

Console sign-in (OpenID Connect) and user provisioning (SCIM). Both need an Enterprise organization and an admin. The
background is in [Single sign-on and SCIM](/guides/sso-and-scim).

**These steps were written from the gateway's code and Microsoft's documentation, and not yet tried against a real
tenant.** Entra's menu names change; the values are what matters.

## Before you start

| You need | |
|---|---|
| The API's public https address | Set as `APP_BASE_URL`, for example `https://ai-api.example.com` |
| The console's address | Set as `FRONTEND_BASE_URL` |
| In Entra | The Application Administrator role or higher |

## Sign-in

1. **Entra admin center → App registrations → New registration.** Name it, keep "this organizational directory only".
2. **Redirect URI**, platform Web: `https://ai-api.example.com/api/v1/auth/sso/callback`. It must match exactly.
3. **Certificates and secrets → New client secret.** Copy the value now, and note when it expires: sign-in stops then.
4. **Token configuration → Add optional claim → ID → `email`.** The gateway requires an `email` claim, and Entra does not
   send one for member accounts unless you ask. Accounts with no mail address in the directory cannot sign in.
5. Copy the **Directory (tenant) ID** and **Application (client) ID** from Overview.
6. Create the connection:

```bash
curl -X POST https://ai-api.example.com/api/v1/sso/connections \
  -H "Authorization: Bearer $ADMIN_TOKEN" -H "Content-Type: application/json" \
  -d '{
    "provider_name": "Entra ID",
    "issuer_url": "https://login.microsoftonline.com/<tenant-id>/v2.0",
    "client_id": "<application-id>",
    "client_secret": "<secret value>"
  }'
```

Use your tenant id in the address, not `common` or `organizations`: the issuer in the token must match it.

7. Send people to:

```
https://ai-api.example.com/api/v1/auth/sso/initiate?connection_id=<id from step 6>&redirect_uri=https://ai-api.example.com/api/v1/auth/sso/callback
```

A person who is not yet a user is created as a **developer**. To limit who gets in, set **Enterprise applications →
your app → Properties → Assignment required** to Yes, then assign people or groups.

The `email` claim is whatever the directory holds, and the gateway matches users by it. Only connect a tenant you trust
to set these addresses, and keep guest accounts out unless you want them.

## Provisioning (SCIM)

1. In the console: **Organization settings → User provisioning (SCIM) → Create token.** It is shown once.
2. **Entra → Enterprise applications → New application → Create your own → Integrate any other application.**
3. **Provisioning → Automatic.** Tenant URL `https://ai-api.example.com/scim/v2`, Secret Token the token from step 1.
   Choose **Test connection**, then save.
4. Under **Mappings**, keep `userPrincipalName → userName` only if it is the person's email address; otherwise map
   `mail → userName`. Remove mappings that send roles: the gateway refuses them.
5. Assign people or groups, then start provisioning. Entra runs about every 40 minutes; **Provision on demand** tries one
   person at once.

Provisioned users are **viewers**. Raise their role in the console. Removing an assignment deactivates the user, and
their sessions and keys stop working on the next request.

## When it does not work

| You see | Cause |
|---|---|
| `400 No email claim in id_token` | Step 4 is missing, or the account has no mail address |
| `400 SSO authentication failed` | The issuer uses `common` or the wrong tenant id, or the client id is wrong |
| `502 IdP token exchange failed` | Wrong or expired client secret, or the redirect URI differs |
| `409` while provisioning | A user with that email already exists and was not created by SCIM |
