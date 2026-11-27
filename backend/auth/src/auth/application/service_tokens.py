from collections.abc import Callable
from uuid import UUID

from auth.application.errors import AccountNotFound, InvalidAccessToken, InvalidServiceCredentials
from auth.application.ports import AccessToken, AccessTokens, ServiceClients, UnitOfWork

EMAIL_READ = "email:read"


class IssueServiceToken:
    """A service proves who it is with its secret and gets a token that may read emails (0045)."""

    def __init__(self, clients: ServiceClients, access_tokens: AccessTokens):
        self._clients = clients
        self._access_tokens = access_tokens

    def __call__(self, client_id: str, secret: str) -> AccessToken:
        if not self._clients.verify(client_id, secret):
            raise InvalidServiceCredentials
        return self._access_tokens.issue_service(client_id, frozenset({EMAIL_READ}))


class LookUpEmail:
    """The email of an account, for a service whose token has the scope `email:read` and for nobody else."""

    def __init__(self, unit_of_work: Callable[[], UnitOfWork], access_tokens: AccessTokens):
        self._unit_of_work = unit_of_work
        self._access_tokens = access_tokens

    async def __call__(self, token: str, account_id: UUID) -> str:
        if EMAIL_READ not in self._access_tokens.verify_service(token).scopes:
            raise InvalidAccessToken
        async with self._unit_of_work() as unit_of_work:
            account = await unit_of_work.accounts.find_by_id(account_id)
        if account is None:
            raise AccountNotFound
        return account.email.value
