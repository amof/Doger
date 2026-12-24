# Doger lets people in with a password too, beside authentik

Not everyone runs an SSO, and those who do may want to share Doger with someone who is not in it. So Doger now keeps Local Users of its own, with a username and a password: they come in by an Invitation from the Local Admin, or by registering when the Local Admin has opened registration (off by default). authentik stays optional beside them. Each side decides for its own people only, where until now authentik alone decided who may use Doger.

A Local User can link authentik to sign in either way. Both then work, and only a session started through authentik is checked against it again.

## Considered Options

- **authentik only, plus one Local Admin with a password.** We did this, and dropped it because it shut out everyone without an SSO.
- **Linking switches the password off**, so that authentik alone decides again for that User. The Local Admin would need an exception, to stay reachable when authentik is down.
- **Matching an authentik sign-in to a Local User by email address.** Doger does not verify addresses, so a matching one could give someone another person's gear.
- **Approving each registration.** Doger sends no email, so neither the Local Admin nor the person would know when to come back. An Invitation already lets the Local Admin choose who comes in.

## Consequences

- Removing someone from authentik does not close a password they also have: the Local Admin disables them in Doger too.
- Someone who came in through authentik cannot add a password, which would be a way in that outlives their removal there.
- Open registration lets strangers in, so registrations per hour and the storage of each User are limited.
- Without email, a forgotten password is reset with a link the Local Admin makes and sends.
